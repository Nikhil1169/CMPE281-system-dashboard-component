"""Router dependencies. Routers only check the token and the input (Fig. 6)."""
from fastapi import Depends, Request

from app.errors import ApiError
from app.gateways.actor import current_actor
from app.gateways.neighbors import gateways
from app.infra.limits import user_rate
from app.rules.access_policy import AccessPolicy, User
from app.services.auth_service import auth_service


async def current_user(request: Request) -> User:
    h = request.headers.get("authorization", "")
    if not h.lower().startswith("bearer "):
        raise ApiError(401, "Token missing or old.")
    user, payload = await auth_service.session_user(h[7:])
    request.state.token = payload
    request.state.user = user
    current_actor.set(user)        # the gateways call the neighbors on behalf of this user
    await user_rate(user.id)
    return user


def require(group: str):
    """Role check for an API group of Table 13 (house scope is checked by house_guard)."""
    async def dep(user: User = Depends(current_user)) -> User:
        if not AccessPolicy.can(user, group):
            await gateways().f4.audit(user.id, "forbidden", group)
            raise ApiError(403, "Your role may not use this page.")
        return user
    return dep


async def house_guard(user: User, group: str, house_id: str):
    """Every call that names a house is checked before any data is read (2.3). Attempts are audited (Table 14)."""
    if not AccessPolicy.can(user, group, house_id):
        await gateways().f4.audit(user.id, "forbidden", house_id, group)
        raise ApiError(403, "You may not open this home.")
