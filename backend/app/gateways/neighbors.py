"""F2Gateway, F3Gateway, F4Gateway: method names follow Figure 6."""
import asyncio

from app.config import settings
from app.gateways.base import Gateway


class F2Gateway(Gateway):
    """Home IoT device manager."""
    name, prefix, health_path = "F2 device manager", "/f2", "/devices/state?houseIds="

    async def devices(self, house_id: str) -> list[dict]:
        return (await self.call("GET", f"/houses/{house_id}/devices"))["items"]

    async def states(self, house_ids: list[str]) -> dict[str, list[dict]]:
        """Device states of many houses in one call (Algorithm 2: F2.states(ids))."""
        out: dict[str, list[dict]] = {}
        for i in range(0, len(house_ids), 200):
            chunk = house_ids[i:i + 200]
            out.update((await self.call("GET", "/devices/state", params={"houseIds": ",".join(chunk)}))["byHouse"])
        return out

    async def device_state(self, device_id: str) -> dict:
        return await self.call("GET", f"/devices/{device_id}/state")

    async def add_device(self, house_id: str, body: dict) -> dict:
        return await self.call("POST", f"/houses/{house_id}/devices", json=body)

    async def update_device(self, device_id: str, body: dict) -> dict:
        return await self.call("PUT", f"/devices/{device_id}", json=body)

    async def delete_device(self, device_id: str):
        return await self.call("DELETE", f"/devices/{device_id}")

    async def apply_config(self, device_id: str, cfg: dict) -> dict:
        return await self.call("PUT", f"/devices/{device_id}/config", json=cfg)

    async def wifi_test(self, device_id: str) -> dict:
        return await self.call("POST", f"/devices/{device_id}/wifi-test")


class F3Gateway(Gateway):
    """Alert tracking and monitor."""
    name, prefix, health_path = "F3 alert monitor", "/f3", "/ai/models"

    async def open_alerts(self, house_ids: list[str]) -> dict[str, list[dict]]:
        """Open alerts grouped by house (Algorithm 2: F3.openAlerts(ids))."""
        out: dict[str, list[dict]] = {h: [] for h in house_ids}
        for i in range(0, len(house_ids), 200):
            chunk = house_ids[i:i + 200]
            res = await self.call("GET", "/alerts", params={"houseIds": ",".join(chunk), "open": "true", "size": 5000})
            for a in res["items"]:
                out.setdefault(a["houseId"], []).append(a)
        return out

    async def alerts(self, q: dict) -> dict:
        return await self.call("GET", "/alerts", params={k: v for k, v in q.items() if v is not None})

    async def alert(self, alert_id: str) -> dict:
        return await self.call("GET", f"/alerts/{alert_id}")

    async def patch_alert(self, alert_id: str, status: str, by: str) -> dict:
        return await self.call("PATCH", f"/alerts/{alert_id}", json={"status": status, "by": by})

    async def ai_models(self) -> dict:
        return await self.call("GET", "/ai/models")

    async def alert_rules(self, house_id: str) -> dict:
        return await self.call("GET", f"/houses/{house_id}/alert-rules")

    async def put_alert_rules(self, house_id: str, rules: dict) -> dict:
        return await self.call("PUT", f"/houses/{house_id}/alert-rules", json=rules)


class F4Gateway(Gateway):
    """System database management."""
    name, prefix, health_path = "F4 data management", "/f4", "/db/health"

    async def user_by_email(self, email: str) -> dict:
        return await self.call("GET", "/users", params={"email": email})

    async def user(self, user_id: str) -> dict:
        return await self.call("GET", f"/users/{user_id}")

    async def houses(self, ids: list[str] | None = None, bbox: str | None = None, q: str | None = None,
                     include_closed: bool = False) -> list[dict]:
        params: dict = {"size": 500, "includeClosed": str(include_closed).lower()}
        if ids is not None:
            params["ids"] = ",".join(ids)
        if bbox:
            params["bbox"] = bbox
        if q:
            params["q"] = q
        items, page_no = [], 1
        while True:  # F1 fetches multiple F4 pages as needed (Table 6, Paging)
            res = await self.call("GET", "/houses", params={**params, "page": page_no})
            items += res["items"]
            if page_no * res["size"] >= res["total"]:
                return items
            page_no += 1

    async def house(self, house_id: str) -> dict:
        return await self.call("GET", f"/houses/{house_id}")

    async def create_house(self, body: dict) -> dict:
        return await self.call("POST", "/houses", json=body)

    async def update_house(self, house_id: str, body: dict) -> dict:
        return await self.call("PUT", f"/houses/{house_id}", json=body)

    async def close_house(self, house_id: str, reason: str):
        return await self.call("DELETE", f"/houses/{house_id}", params={"reason": reason})

    async def rooms(self, house_id: str, floor: int | None = None) -> list[dict]:
        params = {"floor": floor} if floor is not None else None
        return (await self.call("GET", f"/houses/{house_id}/rooms", params=params))["items"]

    async def save_rooms(self, house_id: str, rooms: list[dict]) -> list[dict]:
        return (await self.call("PUT", f"/houses/{house_id}/rooms", json={"rooms": rooms}))["items"]

    async def contacts(self, house_id: str) -> list[dict]:
        return (await self.call("GET", f"/houses/{house_id}/contacts"))["items"]

    async def put_contacts(self, house_id: str, contacts: list[dict]) -> list[dict]:
        return (await self.call("PUT", f"/houses/{house_id}/contacts", json={"contacts": contacts}))["items"]

    async def subscriptions(self, house_id: str) -> list[dict]:
        return (await self.call("GET", f"/houses/{house_id}/subscriptions"))["items"]

    async def add_subscription(self, house_id: str, body: dict) -> dict:
        return await self.call("POST", f"/houses/{house_id}/subscriptions", json=body)

    async def cancel_subscription(self, house_id: str, sub_id: str):
        return await self.call("DELETE", f"/houses/{house_id}/subscriptions/{sub_id}")

    async def billing(self, house_id: str, month: str | None) -> dict:
        return await self.call("GET", f"/billing/{house_id}", params={"month": month} if month else None)

    async def events(self, house_id: str | None, frm: str, to: str) -> list[dict]:
        params = {"from": frm, "to": to}
        if house_id:
            params["houseId"] = house_id
        return (await self.call("GET", "/events", params=params))["items"]

    async def rollups(self, q: dict) -> list[dict]:
        return (await self.call("GET", "/rollups", params={k: v for k, v in q.items() if v is not None}))["items"]

    async def save_rollups(self, docs: list[dict]):
        return await self.call("POST", "/rollups", json={"items": docs})

    async def db_health(self) -> dict:
        return await self.call("GET", "/db/health")

    async def jobs(self, user_id: str | None = None) -> list[dict]:
        return (await self.call("GET", "/report-jobs", params={"userId": user_id} if user_id else None))["items"]

    async def job(self, job_id: str) -> dict:
        return await self.call("GET", f"/report-jobs/{job_id}")

    async def save_job(self, job: dict) -> dict:
        if "jobId" in job:
            return await self.call("PUT", f"/report-jobs/{job['jobId']}", json=job)
        return await self.call("POST", "/report-jobs", json=job)

    async def prefs(self, user_id: str) -> dict:
        return await self.call("GET", f"/dashboard-prefs/{user_id}")

    async def put_prefs(self, user_id: str, prefs: dict) -> dict:
        return await self.call("PUT", f"/dashboard-prefs/{user_id}", json=prefs)

    async def audit(self, user_id: str | None, action: str, target: str | None = None, detail: str | None = None):
        try:
            await self.call("POST", "/audit-logs", json={"userId": user_id, "action": action, "target": target,
                                                         "detail": detail})
        except Exception:
            pass  # auditing must never break the user's action

    async def audit_list(self) -> list[dict]:
        return (await self.call("GET", "/audit-logs"))["items"]


class Gateways:
    """Holds one gateway per neighbor; created once at startup."""

    def __init__(self):
        self.f2 = F2Gateway(settings.f2_url)
        self.f3 = F3Gateway(settings.f3_url)
        self.f4 = F4Gateway(settings.f4_url)

    async def health(self) -> dict:
        f2, f3, f4 = await asyncio.gather(self.f2.up(), self.f3.up(), self.f4.up())
        return {"f2": "up" if f2 else "down", "f3": "up" if f3 else "down", "f4": "up" if f4 else "down"}


_gw: Gateways | None = None


def gateways() -> Gateways:
    global _gw
    if _gw is None:
        _gw = Gateways()
    return _gw


def reset_gateways():
    global _gw
    _gw = None
