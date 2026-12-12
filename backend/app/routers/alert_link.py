"""ADDITION, not in the paper: the remote-party alert link.

The paper (1.1, Table 2, Table 13) has a fourth user group, the remote party who gets an alert by SMS or e-mail and
opens a link to the detail of that single alert, but it defines no endpoint for it. This adds the smallest version:
  POST /api/v1/alerts/{alertId}/link      owner or staff who may see the alert -> {url, token, expiresAt}
  GET  /api/v1/alert-link/{token}         anyone with the link -> read-only summary of that ONE alert
The token is a signed JWT (typ alert_link, alertId, exp 24 h). It grants nothing else: no other alert, no house data,
no actions. Expired -> 410, invalid -> 404.
"""
import time

import jwt
from fastapi import APIRouter, Depends

from app.config import settings
from app.errors import ApiError
from app.gateways.neighbors import gateways
from app.rules.access_policy import AccessPolicy, User
from app.routers.deps import current_user

router = APIRouter(tags=["alert link (addition)"])
LINK_TTL = 24 * 3600


@router.post("/alerts/{alert_id}/link", status_code=201)
async def create_link(alert_id: str, user: User = Depends(current_user)):
    a = await gateways().f3.alert(alert_id)
    if not AccessPolicy.can_read(user, a["houseId"]):
        raise ApiError(404, "Alert not found")
    if not AccessPolicy.can(user, "alert_act", a["houseId"]):
        raise ApiError(403, "Only owners and staff can share an alert.")
    exp = int(time.time()) + LINK_TTL
    token = jwt.encode({"typ": "alert_link", "alertId": alert_id, "exp": exp, "by": user.id}, settings.jwt_secret, algorithm="HS256")
    await gateways().f4.audit(user.id, "alert.link", alert_id)
    return {"token": token, "url": f"/a/{token}", "expiresAt": exp}


@router.get("/alert-link/{token}")
async def read_link(token: str):
    try:
        p = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise ApiError(410, "This alert link has expired. Ask the family for a new one.")
    except jwt.PyJWTError:
        raise ApiError(404, "This link is not valid.")
    if p.get("typ") != "alert_link":
        raise ApiError(404, "This link is not valid.")
    a = await gateways().f3.alert(p["alertId"])
    house = await gateways().f4.house(a["houseId"])
    rooms = {r["roomId"]: r["name"] for r in await gateways().f4.rooms(a["houseId"])}
    contacts = await gateways().f4.contacts(a["houseId"])
    emergency = next((c for c in contacts if c["type"] == "emergency"), None)
    return {"alertId": a["alertId"], "type": a["type"], "severity": a["severity"], "status": a["status"], "time": a["time"],
            "room": rooms.get(a["roomId"], "a room"), "houseName": house["name"], "city": house["city"],
            "clipUrl": f"/api/v1/media{a['clipUrl'][len('/media'):]}" if a.get("clipUrl") else None,
            "clipLabel": a.get("clipLabel"), "clipCredit": a.get("clipCredit"),
            "callFirst": {"name": emergency["name"], "phone": emergency["phone"]} if emergency else None,
            "expiresAt": p["exp"], "readOnly": True}
