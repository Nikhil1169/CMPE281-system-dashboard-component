"""AuthRouter (Fig. 6): A1-A8 of Table 7."""
import json
import logging
import secrets

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from app.errors import ApiError
from app.gateways.neighbors import gateways
from app.infra.kv import get_redis
from app.infra.limits import login_rate
from app.rules.access_policy import User
from app.rules.landing_rule import landing_page, menu_for
from app.routers.deps import current_user
from app.services.auth_service import auth_service, hash_password

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger("safenest.auth")


class LoginBody(BaseModel):
    email: str = Field(min_length=3)
    password: str = Field(min_length=1)


class RefreshBody(BaseModel):
    refreshToken: str


class ForgotBody(BaseModel):
    email: str


class ResetBody(BaseModel):
    resetToken: str
    newPassword: str


@router.post("/login")
async def login(body: LoginBody, request: Request):
    await login_rate(request.client.host if request.client else "unknown")
    return await auth_service.login(body.email, body.password)


@router.post("/refresh")
async def refresh(body: RefreshBody):
    return await auth_service.rotate(body.refreshToken)


@router.post("/logout", status_code=204)
async def logout(request: Request, user: User = Depends(current_user)):
    await auth_service.revoke(request.state.token)
    await gateways().f4.audit(user.id, "logout")
    return Response(status_code=204)


@router.get("/me")
async def me(user: User = Depends(current_user)):
    prefs = await gateways().f4.prefs(user.id)
    return {"user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role,
                     "houseIds": user.house_ids},
            "role": user.role, "houseIds": user.house_ids, "menu": menu_for(user.role), "preferences": prefs,
            "landing": landing_page(user.role, user.house_ids, prefs.get("defaultHouseId"))}


@router.post("/password/forgot", status_code=202)
async def forgot(body: ForgotBody, request: Request):
    """Always 202, so nobody can learn which e-mails exist."""
    await login_rate(request.client.host if request.client else "unknown")
    try:
        u = await gateways().f4.user_by_email(body.email.strip().lower())
    except ApiError:
        u = None
    if u:
        token = secrets.token_urlsafe(24)
        await get_redis().set(f"reset:{token}", json.dumps({"userId": u["id"]}), ex=30 * 60)
        # The shared notification service would e-mail this link. Here it goes to the log and the dev outbox.
        link = f"/reset?token={token}"
        log.warning("password reset link for %s: %s", u["email"], link)
        await get_redis().lpush("dev:outbox", json.dumps({"to": u["email"], "subject": "Reset your SafeNest password", "link": link}))
        await get_redis().ltrim("dev:outbox", 0, 19)
    return {"accepted": True}


@router.post("/password/reset", status_code=204)
async def reset(body: ResetBody):
    if len(body.newPassword) < 10:
        raise ApiError(400, "Passwords have at least 10 characters.", [{"field": "newPassword", "message": "At least 10 characters"}])
    raw = await get_redis().get(f"reset:{body.resetToken}")
    if not raw:
        raise ApiError(410, "This reset link has expired. Ask for a new one.")
    uid = json.loads(raw)["userId"]
    await gateways().f4.call("PUT", f"/users/{uid}/password", json={"pwHash": hash_password(body.newPassword)})
    await get_redis().delete(f"reset:{body.resetToken}")
    await gateways().f4.audit(uid, "password.reset")
    return Response(status_code=204)


prefs_router = APIRouter(prefix="/users/me", tags=["preferences"])


class Prefs(BaseModel):
    theme: str = Field(pattern="^(light|dark)$")
    defaultHouseId: str | None = None
    defaultPeriod: str = Field("week", pattern="^(day|week|month)$")
    notify: dict = Field(default_factory=dict)


@prefs_router.get("/preferences")
async def get_prefs(user: User = Depends(current_user)):
    return await gateways().f4.prefs(user.id)


@prefs_router.put("/preferences")
async def put_prefs(body: Prefs, user: User = Depends(current_user)):
    if body.defaultHouseId and user.role != "staff" and body.defaultHouseId not in user.house_ids:
        raise ApiError(400, "Default home must be one of your homes.", [{"field": "defaultHouseId", "message": "Not your home"}])
    saved = await gateways().f4.put_prefs(user.id, body.model_dump())
    await gateways().f4.audit(user.id, "prefs.save")
    return saved
