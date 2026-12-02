"""Who the dashboard is calling a neighbor for.

The router dependency `current_user` puts the signed-in user here for the length of the request. The gateways
turn it into a short-lived service token (paper Table 38 role "sv"; P21 "service forwards the authenticated
context"), so the neighbor scopes its answer to that user's houses exactly as it would for its own users.
Background work (jobs, the live bridge, alert links) has no user and calls with role "service".
"""
import time
from contextvars import ContextVar

import jwt

from app.config import settings

current_actor: ContextVar[object | None] = ContextVar("current_actor", default=None)

TOKEN_TTL = 120  # seconds; minted per call, so it never needs refreshing


def service_token(audience: str) -> str:
    user = current_actor.get()
    now = int(time.time())
    claims = {"iss": "f1", "aud": audience, "iat": now, "exp": now + TOKEN_TTL}
    if user is None:
        # F3 knows a service role (Table 38 "sv"). F4's tenant rule (Table 53) knows staff and non-staff only,
        # and its audit keeps numeric user ids: background calls to F4 use staff scope as user 0.
        if audience == "f4":
            claims.update(sub="0", name="SafeNest dashboard", role="staff", houses=[])
        else:
            claims.update(sub="f1-service", name="SafeNest dashboard", role="service", houses=[])
    else:
        claims.update(sub=user.id, name=user.name, email=user.email, role=user.role,
                      houses=[] if user.role == "staff" else list(user.house_ids))
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")
