"""Settings (F1.14): subscriptions D8-D10, billing D13, and the alert rules of F3 shown on the settings page."""
from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field

from app.errors import ApiError
from app.gateways.neighbors import gateways
from app.rules.access_policy import User
from app.routers.deps import current_user, house_guard

router = APIRouter(tags=["settings"])


class SubIn(BaseModel):
    serviceType: str = Field(pattern="^(audio|video|pattern)$")
    plan: str = Field("standard", pattern="^(basic|standard|premium)$")


@router.get("/houses/{house_id}/subscriptions")
async def list_subs(house_id: str, user: User = Depends(current_user)):
    await house_guard(user, "settings", house_id)
    return {"items": await gateways().f4.subscriptions(house_id)}


@router.post("/houses/{house_id}/subscriptions", status_code=201)
async def add_sub(house_id: str, body: SubIn, user: User = Depends(current_user)):
    await house_guard(user, "settings", house_id)
    contacts = await gateways().f4.contacts(house_id)
    if not any(c["type"] == "emergency" for c in contacts):
        raise ApiError(400, "Add an emergency contact before subscribing.", [{"field": "contacts", "message": "No emergency contact yet"}])
    sub = await gateways().f4.add_subscription(house_id, body.model_dump())
    await gateways().f4.audit(user.id, "subscription.add", house_id, body.serviceType)
    return sub


@router.delete("/houses/{house_id}/subscriptions/{sub_id}", status_code=204)
async def cancel_sub(house_id: str, sub_id: str, user: User = Depends(current_user)):
    await house_guard(user, "settings", house_id)
    await gateways().f4.cancel_subscription(house_id, sub_id)
    await gateways().f4.audit(user.id, "subscription.cancel", house_id, sub_id)
    return Response(status_code=204)


@router.get("/billing/{house_id}")
async def billing(house_id: str, month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
                  user: User = Depends(current_user)):
    await house_guard(user, "settings", house_id)
    return await gateways().f4.billing(house_id, month)


@router.get("/houses/{house_id}/alert-rules")
async def get_rules(house_id: str, user: User = Depends(current_user)):
    await house_guard(user, "settings", house_id)
    return await gateways().f3.alert_rules(house_id)


@router.put("/houses/{house_id}/alert-rules")
async def put_rules(house_id: str, body: dict, user: User = Depends(current_user)):
    await house_guard(user, "settings", house_id)
    out = await gateways().f3.put_alert_rules(house_id, body)
    await gateways().f4.audit(user.id, "alert-rules.save", house_id)
    return out
