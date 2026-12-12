"""ADDITION, not in the paper: the remote-party alert link.

The paper (1.1, Table 2, Table 13) has a fourth user group, the remote party who gets an alert by SMS or e-mail and
opens a link to the detail of that single alert, but it defines no endpoint for it. This adds the smallest version:
  POST /api/v1/alerts/{alertId}/link      owner or staff who may see the alert -> {url, token, expiresAt}
  GET  /api/v1/alert-link/{token}         anyone with the link -> read-only summary of that ONE alert
The token is a signed JWT (typ alert_link, alertId, exp 24 h). It grants nothing else: no other alert, no house data,
no actions. Expired -> 410, invalid -> 404.

The same page also opens the alert monitor's care-center link (F3, paper Table 13 role "link"): when F3 escalates to
the care center its message carries /a/f3:{alertId}:{token}. That token is F3's own (24 h); F3 checks it, and it
may acknowledge that one alert:
  POST /api/v1/alert-link/{token}/acknowledge   F3 links only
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


def _f3_link(token: str) -> tuple[str, str] | None:
    if not token.startswith("f3:"):
        return None
    parts = token.split(":", 2)
    if len(parts) != 3 or not parts[1] or not parts[2]:
        raise ApiError(404, "This link is not valid.")
    return parts[1], parts[2]


async def _summary(a: dict) -> dict:
    house = await gateways().f4.house(a["houseId"])
    rooms = {r["roomId"]: r["name"] for r in await gateways().f4.rooms(a["houseId"])}
    contacts = await gateways().f4.contacts(a["houseId"])
    emergency = next((c for c in contacts if c["type"] == "emergency"), None)
    return {"alertId": a["alertId"], "type": a["type"], "severity": a["severity"], "status": a["status"], "time": a["time"],
            "room": rooms.get(a["roomId"], a.get("roomName") or "a room"), "houseName": house["name"],
            "city": house["city"], "clipUrl": a.get("clipUrl"),
            "clipLabel": a.get("clipLabel"), "clipCredit": a.get("clipCredit"),
            "callFirst": {"name": emergency["name"], "phone": emergency["phone"]} if emergency else None}


@router.get("/alert-link/{token}")
async def read_link(token: str):
    f3 = _f3_link(token)
    if f3:
        a = await gateways().f3.link_alert(*f3)
        return {**await _summary(a), "expiresAt": int(f3[1].split(".")[0]) if f3[1].split(".")[0].isdigit() else None,
                "readOnly": False, "source": "care-center",
                "canAcknowledge": a["status"] in ("new", "notified", "escalated")}
    try:
        p = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise ApiError(410, "This alert link has expired. Ask the family for a new one.")
    except jwt.PyJWTError:
        raise ApiError(404, "This link is not valid.")
    if p.get("typ") != "alert_link":
        raise ApiError(404, "This link is not valid.")
    a = await gateways().f3.alert(p["alertId"])
    return {**await _summary(a), "expiresAt": p["exp"], "readOnly": True, "source": "family",
            "canAcknowledge": False}


@router.post("/alert-link/{token}/acknowledge")
async def acknowledge_by_link(token: str):
    """Care-center links only (F3 Table 13: a link may acknowledge, nothing else). Family links stay read-only."""
    f3 = _f3_link(token)
    if not f3:
        raise ApiError(403, "This link is read-only.")
    alert_id, tok = f3
    a = await gateways().f3.link_alert(alert_id, tok)
    done = await gateways().f3.link_acknowledge(alert_id, tok, a["version"])
    await gateways().f4.audit(None, "alert.acknowledge.link", alert_id, "care center")
    return {"alertId": alert_id, "status": done["status"]}
