"""StatsRouter (Fig. 6): D1-D4 of Table 9."""
from fastapi import APIRouter, Depends, Query

from app.errors import ApiError
from app.rules.access_policy import User
from app.routers.deps import current_user, house_guard, require
from app.services.stats_service import stats_service

router = APIRouter(tags=["dashboard and statistics"])


@router.get("/dashboard/owner/{house_id}")
async def owner_summary(house_id: str, user: User = Depends(current_user)):
    if user.role == "device_team":
        raise ApiError(403, "The owner summary is for owners and staff.")
    await house_guard(user, "summary_charts", house_id)
    return await stats_service.owner(house_id)


@router.get("/dashboard/admin/stats")
async def admin_stats(range: str = Query("24h"), user: User = Depends(require("admin_stats"))):
    return await stats_service.admin(range, user)


@router.get("/stats/alerts")
async def alert_stats(houseId: str | None = None, period: str = "week", groupBy: str = "severity",
                      frm: str | None = Query(None, alias="from"), to: str | None = None,
                      user: User = Depends(current_user)):
    if houseId:
        await house_guard(user, "summary_charts", houseId)
    elif user.role != "staff":
        raise ApiError(400, "houseId is required", [{"field": "houseId", "message": "Choose a home"}])
    return await stats_service.buckets(houseId, period, groupBy, frm, to)


@router.get("/stats/devices")
async def device_stats(houseId: str | None = None, period: str = "week", user: User = Depends(current_user)):
    if houseId:
        await house_guard(user, "summary_charts", houseId)
    elif user.role != "staff":
        raise ApiError(400, "houseId is required", [{"field": "houseId", "message": "Choose a home"}])
    return await stats_service.devices(houseId, period, user)
