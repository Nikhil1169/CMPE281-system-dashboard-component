"""AuthService (Fig. 6, Table 17, Algorithm 3, Fig. 11 and 14).

verify: looks the user up through F4, compares the password hash, counts failures and locks the
account after 5 failures in 15 minutes (lock lasts 15 minutes).
rotate: a refresh token is accepted only once; reuse ends the whole session.
Redis keys (Table 20): sess:{sid} 7 d, rt:{hash} 7 d, fail:{email} 15 min.
"""
import hashlib
import json
import secrets
import time
import uuid

import bcrypt
import jwt

from app.config import settings
from app.errors import ApiError
from app.gateways.neighbors import gateways
from app.infra.kv import get_redis
from app.rules.access_policy import User

MAX_FAILS = 5
LOCK_SECONDS = 15 * 60


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=10)).decode()


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:
    async def verify(self, email: str, password: str) -> dict:
        r = get_redis()
        email = email.strip().lower()
        lock_until = await r.get(f"lock:{email}")
        if lock_until and float(lock_until) > time.time():
            opens = time.strftime("%H:%M UTC", time.gmtime(float(lock_until)))
            raise ApiError(423, f"Too many failed logins. The account opens again at {opens}.",
                           {"opensAt": float(lock_until)})
        try:
            user = await gateways().f4.user_by_email(email)
        except ApiError as e:
            if e.status == 404:
                user = None
            else:
                raise
        if not user or not bcrypt.checkpw(password.encode(), user["pwHash"].encode()):
            n = await r.incr(f"fail:{email}")
            if n == 1:
                await r.expire(f"fail:{email}", LOCK_SECONDS)
            if n >= MAX_FAILS:
                until = time.time() + LOCK_SECONDS
                await r.set(f"lock:{email}", str(until), ex=LOCK_SECONDS)
                await r.delete(f"fail:{email}")
                await gateways().f4.audit(user["id"] if user else None, "account.locked", email)
                opens = time.strftime("%H:%M UTC", time.gmtime(until))
                raise ApiError(423, f"Too many failed logins. The account opens again at {opens}.",
                               {"opensAt": until})
            raise ApiError(401, "Wrong e-mail or password.", {"attemptsLeft": MAX_FAILS - n})
        await r.delete(f"fail:{email}")
        return user

    async def issue(self, user: dict, sid: str | None = None) -> dict:
        r = get_redis()
        sid = sid or uuid.uuid4().hex
        session = {"id": user["id"], "name": user["name"], "email": user["email"], "role": user["role"],
                   "houseIds": user.get("houseIds", [])}
        await r.set(f"sess:{sid}", json.dumps(session), ex=settings.refresh_ttl)
        now = int(time.time())
        access = jwt.encode({"sub": user["id"], "sid": sid, "role": user["role"], "iat": now,
                             "exp": now + settings.access_ttl}, settings.jwt_secret, algorithm="HS256")
        refresh = "rt_" + secrets.token_urlsafe(32)
        await r.set(f"rt:{_h(refresh)}", json.dumps({"sid": sid, "userId": user["id"], "used": False}),
                    ex=settings.refresh_ttl)
        await r.sadd(f"sessrt:{sid}", _h(refresh))
        await r.expire(f"sessrt:{sid}", settings.refresh_ttl)
        return {"accessToken": access, "refreshToken": refresh, "expiresIn": settings.access_ttl,
                "user": {"id": user["id"], "name": user["name"], "role": user["role"],
                         "houseIds": user.get("houseIds", [])}}

    async def login(self, email: str, password: str) -> dict:
        user = await self.verify(email, password)
        out = await self.issue(user)
        await gateways().f4.audit(user["id"], "login", user["email"])
        return out

    async def rotate(self, refresh: str) -> dict:
        r = get_redis()
        raw = await r.get(f"rt:{_h(refresh)}")
        if not raw:
            raise ApiError(401, "Refresh token expired or revoked.")
        rec = json.loads(raw)
        if rec["used"]:
            await self.revoke_session(rec["sid"])   # reuse = maybe stolen: end the whole session
            raise ApiError(401, "Refresh token reused. The session was ended.")
        rec["used"] = True
        ttl = await r.ttl(f"rt:{_h(refresh)}")
        await r.set(f"rt:{_h(refresh)}", json.dumps(rec), ex=max(ttl, 1))
        sess = await r.get(f"sess:{rec['sid']}")
        if not sess:
            raise ApiError(401, "Session ended.")
        # reload the user so new houses appear in the token's session
        try:
            user = await gateways().f4.user(rec["userId"])
        except Exception:
            user = json.loads(sess)
        return await self.issue(user, sid=rec["sid"])

    async def revoke_session(self, sid: str):
        r = get_redis()
        for h in await r.smembers(f"sessrt:{sid}"):
            await r.delete(f"rt:{h}")
        await r.delete(f"sess:{sid}", f"sessrt:{sid}")

    async def revoke(self, access_payload: dict):
        await self.revoke_session(access_payload["sid"])

    async def session_user(self, token: str) -> tuple[User, dict]:
        try:
            p = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        except jwt.PyJWTError:
            raise ApiError(401, "Token missing or old.")
        raw = await get_redis().get(f"sess:{p['sid']}")
        if not raw:
            raise ApiError(401, "Session ended.")
        s = json.loads(raw)
        return User(id=s["id"], name=s["name"], email=s["email"], role=s["role"], house_ids=s["houseIds"]), p

    async def refresh_session_houses(self, sid: str, user_id: str):
        """After a house is created, update the cached house list of the session."""
        r = get_redis()
        raw = await r.get(f"sess:{sid}")
        if raw:
            s = json.loads(raw)
            u = await gateways().f4.user(user_id)
            s["houseIds"] = u["houseIds"]
            await r.set(f"sess:{sid}", json.dumps(s), keepttl=True)


auth_service = AuthService()
