"""Alert monitor (F3) screens in the dashboard: escalation and notifications on an alert (L4, L9), AI model
management (L10, L11), daily-routine patterns (L8) and the staff simulator. The browser calls only these routes;
the dashboard checks the role (Table 13 + the groups for the neighbors' screens) and the house, then calls F3
with the user's service token, so F3 applies its own rules too."""
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.errors import ApiError
from app.gateways.neighbors import gateways
from app.infra.cache import cache
from app.rules.access_policy import AccessPolicy, User
from app.routers.deps import current_user, house_guard, require

router = APIRouter(tags=["alert monitor (F3)"])


async def _alert_for(user: User, alert_id: str) -> dict:
    a = await gateways().f3.alert(alert_id)
    if not AccessPolicy.can_read(user, a["houseId"]):
        raise ApiError(404, "Alert not found")          # Table 23 R6
    return a


# ---------- one alert ----------
@router.get("/alerts/{alert_id}/notifications")
async def notifications(alert_id: str, user: User = Depends(require("alert_escalate"))):
    await _alert_for(user, alert_id)
    return {"items": await gateways().f3.notifications(alert_id)}


class EscalateIn(BaseModel):
    target: str = Field("family", pattern="^(family|careCenter|emergency)$")
    note: str | None = Field(None, max_length=300)


@router.post("/alerts/{alert_id}/escalate", status_code=202)
async def escalate(alert_id: str, body: EscalateIn, user: User = Depends(require("alert_escalate"))):
    a = await _alert_for(user, alert_id)
    res = await gateways().f3.escalate(alert_id, body.target, a["version"], body.note)
    await cache.drop(f"cache:own:{a['houseId']}")
    await gateways().f4.audit(user.id, "alert.escalate", alert_id, body.target)
    return res


# ---------- AI models ----------
class RegisterIn(BaseModel):
    tag: str = Field(min_length=2, max_length=80, pattern=r"^[\w.\-:/]+$")
    name: str | None = Field(None, max_length=80)


class DeployIn(BaseModel):
    action: str = Field("deploy", pattern="^(deploy|rollback)$")


@router.get("/ai/models")
async def models(user: User = Depends(require("ai_models"))):
    return await gateways().f3.ai_models()


@router.post("/ai/models", status_code=201)
async def register(body: RegisterIn, user: User = Depends(require("ai_models"))):
    m = await gateways().f3.register_model(body.tag, body.name)
    await gateways().f4.audit(user.id, "ai.register", body.tag)
    return m


@router.post("/ai/models/sync")
async def sync(user: User = Depends(require("ai_models"))):
    return {"items": await gateways().f3.sync_models()}


@router.get("/ai/ollama-tags")
async def tags(user: User = Depends(require("ai_models"))):
    return {"items": await gateways().f3.ollama_tags()}


@router.post("/ai/models/{model_id}/evaluate", status_code=202)
async def evaluate(model_id: str, user: User = Depends(require("ai_models"))):
    res = await gateways().f3.evaluate_model(model_id)
    await gateways().f4.audit(user.id, "ai.evaluate", model_id)
    return res


@router.post("/ai/models/{model_id}/deploy", status_code=202)
async def deploy(model_id: str, body: DeployIn, user: User = Depends(require("ai_models"))):
    res = await gateways().f3.deploy_model(model_id, body.action)
    await gateways().f4.audit(user.id, f"ai.{body.action}", model_id, res.get("status"))
    return res


# ---------- daily routine ----------
@router.get("/houses/{house_id}/patterns")
async def patterns(house_id: str, user: User = Depends(current_user)):
    await house_guard(user, "patterns", house_id)
    return await gateways().f3.patterns(house_id)


@router.post("/houses/{house_id}/patterns/run")
async def run_patterns(house_id: str, user: User = Depends(current_user)):
    await house_guard(user, "patterns", house_id)
    return await gateways().f3.run_patterns(house_id)


# ---------- simulator (staff; stands in for the home gateway) ----------
class CustomIn(BaseModel):
    description: str = Field(min_length=3, max_length=300)
    houseId: str = "H-1042"
    deviceId: str
    levelDb: float = Field(70, ge=0, le=140)


class OutageIn(BaseModel):
    on: bool


@router.get("/simulator/status")
async def status(user: User = Depends(require("simulator"))):
    gw = gateways().f3
    st = await gw.status()
    return {**st, "audit": await gw.monitor_audit(15)}


@router.post("/simulator/scenarios/{name}")
async def scenario(name: str, user: User = Depends(require("simulator"))):
    kinds = {"duplicate": ("duplicate", None, None), "coughs": ("coughs", None, {"count": 10})}
    kind, body, params = kinds.get(name, ("scenario", None, {"name": name}))
    res = await gateways().f3.simulate(kind, body, params)
    await gateways().f4.audit(user.id, "simulator.run", name)
    return res


@router.post("/simulator/custom")
async def custom(body: CustomIn, user: User = Depends(require("simulator"))):
    if not AccessPolicy.can_read(user, body.houseId):
        raise ApiError(404, "Home not found")
    return await gateways().f3.simulate("custom", body.model_dump())


@router.post("/simulator/outage")
async def outage(body: OutageIn, user: User = Depends(require("simulator"))):
    res = await gateways().f3.simulate("outage", body.model_dump())
    await gateways().f4.audit(user.id, "simulator.outage", "on" if body.on else "off")
    return res


@router.post("/simulator/devices/{device_id}/missed")
async def device_missed(device_id: str, user: User = Depends(require("simulator"))):
    return await gateways().f3.device_missed(device_id)
