"""F2Gateway, F3Gateway, F4Gateway: method names follow Figure 6."""
import asyncio
import json

from app.config import settings
from app.errors import ApiError
from app.gateways.actor import service_token
from app.gateways.base import Gateway


class F2Gateway(Gateway):
    """Home IoT device manager."""
    name, prefix, health_path = "F2 device manager", "/f2", "/devices/state?houseIds="

    def auth_headers(self) -> dict:
        """The user (or the dashboard as service) in a short-lived token; F2 checks role and house again."""
        return {"authorization": f"Bearer {service_token('f2')}"}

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

    async def delete_device(self, device_id: str, reason: str | None = None):
        return await self.call("DELETE", f"/devices/{device_id}", params={"reason": reason} if reason else None)

    async def apply_config(self, device_id: str, cfg: dict) -> dict:
        return await self.call("PUT", f"/devices/{device_id}/config", json=cfg)

    async def wifi_test(self, device_id: str) -> dict:
        return await self.call("POST", f"/devices/{device_id}/wifi-test")


# Alert statuses (paper Table 45). "escalated" is open and not yet acknowledged.
F3_OPEN = {"new", "notified", "escalated", "acknowledged"}
F3_CLOSED = {"resolved", "false_alarm"}
F3_PAGE_MAX = 200          # L1 page size limit of the alert monitor
F3_SCAN_LIMIT = 20000      # at most this many alerts are scanned for a filter L1 does not have
HISTORY_EVENT = {"create": "detected", "acknowledge": "acknowledged", "resolve": "resolved", "falseAlarm": "false_alarm",
                 "escalate": "escalated", "auto_escalate": "escalated", "merge": "merged", "notify": "notified"}


def f3_alert(a: dict) -> dict:
    """F3's alert (Table 38: createdAt, ackBy, version, history) in the dashboard's terms (paper 3.8.5: time,
    acknowledgedBy, resolvedAt; F1.10 timeline). F3's own fields are kept, so pages can show them too."""
    a = dict(a)
    a.setdefault("time", a.get("createdAt"))
    a.setdefault("acknowledgedBy", a.get("ackBy"))
    a.setdefault("resolvedAt", a.get("updatedAt") if a.get("status") in F3_CLOSED else None)
    if "history" in a and "timeline" not in a:
        by_ai = a.get("modelVersion") or "alert monitor"
        steps = [{"ts": h["ts"], "event": HISTORY_EVENT.get(h["action"], h["action"]),
                  "by": by_ai if h["action"] == "create" else (h.get("actor") or "system")} for h in a["history"]]
        if not any(h["action"] == "create" for h in a["history"]):
            steps.insert(0, {"ts": a["time"], "event": "detected", "by": by_ai})
        a["timeline"] = steps
    if (a.get("clipUrl") or "").startswith("/alerts/"):      # F3's signed clip link -> through the dashboard (P15)
        a["clipUrl"] = "/api/v1" + a["clipUrl"]
    return a


class F3Gateway(Gateway):
    """Alert tracking and monitor (paper section IV, Table 38)."""
    name, prefix, health_path = "F3 alert monitor", "/f3", "/health"

    def auth_headers(self) -> dict:
        return {"Authorization": f"Bearer {service_token('f3')}"}

    async def open_alerts(self, house_ids: list[str]) -> dict[str, list[dict]]:
        """Open alerts grouped by house (Algorithm 2: F3.openAlerts(ids)), through L5 GET /alerts/open."""
        out: dict[str, list[dict]] = {h: [] for h in house_ids}
        for i in range(0, len(house_ids), 200):
            chunk = house_ids[i:i + 200]
            res = await self.call("GET", "/alerts/open", params={"houseIds": ",".join(chunk)})
            for a in res["items"]:
                out.setdefault(a["houseId"], []).append(f3_alert(a))
        return out

    async def alerts(self, q: dict) -> dict:
        """L1 search. L1 filters by one houseId, severity, type, status, from, to, with pages of at most 200.
        The dashboard also needs several statuses, a room, open-only and bigger pages: for those the gateway
        reads all L1 pages and filters here. The house scope comes from the service token, not from houseIds."""
        q = {k: v for k, v in q.items() if v is not None and k != "houseIds"}
        page, size = int(q.pop("page", 1)), int(q.pop("size", 50))
        statuses = [s for s in str(q.pop("status", "")).split(",") if s]
        if str(q.pop("open", "")).lower() == "true":
            statuses = [s for s in statuses if s in F3_OPEN] or sorted(F3_OPEN)
        room = q.pop("roomId", None)
        if len(statuses) == 1:
            q["status"] = statuses[0]
        for k in ("severity", "type"):           # several values: filter here
            if k in q and "," in str(q[k]):
                q.pop(k)
        local = len(statuses) > 1 or room or size > F3_PAGE_MAX or any(
            "," in str(v) for v in (q.get("severity"), q.get("type")) if v)
        if not local:
            res = await self.call("GET", "/alerts", params={**q, "page": page, "size": size})
            return {**res, "items": [f3_alert(a) for a in res["items"]]}
        items: list[dict] = []
        n = 1
        while True:
            res = await self.call("GET", "/alerts", params={**q, "page": n, "size": F3_PAGE_MAX})
            items += res["items"]
            if n * F3_PAGE_MAX >= res["total"] or len(items) >= F3_SCAN_LIMIT or not res["items"]:
                break
            n += 1
        items = [f3_alert(a) for a in items if (not statuses or a["status"] in statuses)
                 and (not room or a["roomId"] == room)]
        return {"items": items[(page - 1) * size: page * size], "page": page, "size": size, "total": len(items)}

    async def alert(self, alert_id: str) -> dict:
        """L2. F3 answers 403 for an alert of a house the caller may not see; the dashboard hides it (Table 23 R6)."""
        try:
            return f3_alert(await self.call("GET", f"/alerts/{alert_id}"))
        except ApiError as e:
            if e.status == 403:
                raise ApiError(404, "Alert not found")
            raise

    async def patch_alert(self, alert_id: str, action: str, version: int, note: str | None = None) -> dict:
        """L3: action is acknowledge | resolve | falseAlarm; version is the one the caller last read (409 if stale)."""
        body = {"action": action, "version": version}
        if note:
            body["note"] = note
        return f3_alert(await self.call("PATCH", f"/alerts/{alert_id}", json=body))

    async def clip(self, alert_id: str, token: str):
        """The signed clip file (L2 clipUrl, valid 5 minutes); returns the raw httpx response."""
        return await self.http.get(f"/alerts/{alert_id}/clip", params={"token": token})

    async def ai_models(self) -> dict:
        """L10, in the dashboard's terms (name, version, state, latencyMs, errorRate)."""
        res = await self.call("GET", "/ai/models")
        items = res["items"] if isinstance(res, dict) else res
        return {"items": [{**m, "state": m.get("state") or m.get("status"),
                           "latencyMs": m.get("latencyMs", m.get("avgLatencyMs")) or 0,
                           "errorRate": m.get("errorRate") or 0} for m in items]}

    # ---- alert detail extras (L4, L9) ----
    async def notifications(self, alert_id: str) -> list[dict]:
        return await self.call("GET", f"/alerts/{alert_id}/notifications")

    async def escalate(self, alert_id: str, target: str, version: int, note: str | None = None) -> dict:
        res = await self.call("POST", f"/alerts/{alert_id}/escalate",
                              json={"target": target, "version": version, **({"note": note} if note else {})})
        return {**res, "alert": f3_alert(res["alert"])}

    # ---- care-center link (F3's one-alert link; no service token, the link is the credential) ----
    async def link_alert(self, alert_id: str, token: str) -> dict:
        r = await self.http.get(f"/alerts/{alert_id}", params={"link": token})
        if r.status_code != 200:
            raise ApiError(404, "This link is not valid or has expired.")
        return f3_alert(r.json())

    async def link_acknowledge(self, alert_id: str, token: str, version: int) -> dict:
        r = await self.http.patch(f"/alerts/{alert_id}", params={"link": token},
                                  json={"action": "acknowledge", "version": version})
        if r.status_code != 200:
            raise ApiError(r.status_code if r.status_code in (403, 409) else 404,
                           (r.json().get("message") if r.headers.get("content-type", "").startswith("application/json")
                            else None) or "This alert can no longer be acknowledged.")
        return f3_alert(r.json())

    # ---- AI models (L10, L11) ----
    async def register_model(self, tag: str, name: str | None) -> dict:
        return await self.call("POST", "/ai/models", json={"tag": tag, **({"name": name} if name else {})})

    async def sync_models(self) -> list[dict]:
        return await self.call("POST", "/ai/models/sync")

    async def ollama_tags(self) -> list[dict]:
        return await self.call("GET", "/ai/ollama/tags")

    async def evaluate_model(self, model_id: str) -> dict:
        return await self.call("POST", f"/ai/models/{model_id}/evaluate")

    async def deploy_model(self, model_id: str, action: str) -> dict:
        return await self.call("POST", f"/ai/models/{model_id}/deploy", json={"action": action})

    # ---- activity patterns (L8) ----
    async def patterns(self, house_id: str) -> dict:
        return await self.call("GET", f"/houses/{house_id}/patterns")

    async def run_patterns(self, house_id: str) -> dict:
        res = await self.call("POST", "/patterns/run", params={"houseId": house_id})
        return {"created": [f3_alert(a) for a in res.get("created", [])]}

    # ---- operations: status, audit, simulator (the home gateway's stand-in) ----
    async def status(self) -> dict:
        health, features = await asyncio.gather(self.call("GET", "/health"), self.call("GET", "/config/features"))
        return {"health": health, "features": features}

    async def monitor_audit(self, limit: int = 15) -> list[dict]:
        return await self.call("GET", "/audit", params={"limit": limit})

    async def simulate(self, kind: str, body: dict | None = None, params: dict | None = None) -> dict:
        path = {"scenario": "/sim/scenario", "custom": "/sim/custom", "duplicate": "/sim/duplicate",
                "coughs": "/sim/coughs", "outage": "/sim/outage"}[kind]
        return await self.call("POST", path, json=body, params=params)

    async def device_missed(self, device_id: str) -> dict:
        return await self.call("POST", f"/devices/{device_id}/missed", json={})

    async def alert_rules(self, house_id: str) -> dict:
        return await self.call("GET", f"/houses/{house_id}/alert-rules")

    async def put_alert_rules(self, house_id: str, rules: dict) -> dict:
        return await self.call("PUT", f"/houses/{house_id}/alert-rules", json=rules)


def _camel(key: str) -> str:
    head, *rest = key.split("_")
    return head + "".join(w[:1].upper() + w[1:] for w in rest)


def camel_keys(d: dict) -> dict:
    """Top-level keys only: the data service's original endpoints answer in snake_case (house_id), the paper's
    JSON contract and the dashboard use camelCase (houseId). camelCase keys pass unchanged."""
    return {(_camel(k) if "_" in k.strip("_") else k): v for k, v in d.items()}


def f4_house(h: dict) -> dict:
    """A house record in the dashboard's terms: houseId..., plus address and lifecycle (active | closed)."""
    h = camel_keys(h)
    if h.get("ownerId") is not None:
        h["ownerId"] = str(h["ownerId"])
    h.setdefault("lifecycle", h.get("status", "active"))
    h.setdefault("address", ", ".join(x for x in (h.get("addressLine"), h.get("city"), h.get("state")) if x))
    h.setdefault("residents", [])
    return h


def f4_event(e: dict) -> dict:
    """P10 event (event_id, house_id, room_id, label, ts) as the dashboard's chart input (houseId, roomId, type, time)."""
    if "label" not in e:
        return e                                        # already in the dashboard's shape (stub)
    ts = e.get("ts") or ""
    return {"houseId": e.get("house_id"), "roomId": e.get("room_id"), "type": e["label"],
            "severity": e.get("severity", "info"), "time": ts if ts.endswith("Z") or "+" in ts[10:] else ts + "Z"}


def f4_audit(a: dict) -> dict:
    if "log_id" not in a:
        return a
    detail = a.get("details")
    if isinstance(detail, str):
        try:
            detail = json.loads(detail)
        except ValueError:
            pass
    return {"ts": a.get("created_at"), "userId": None if a.get("user_id") is None else str(a["user_id"]),
            "action": a["action"], "target": a.get("entity"),
            "detail": detail if isinstance(detail, str) or detail is None else json.dumps(detail)}


class F4Gateway(Gateway):
    """System database management (paper section V, Table 48). P19 /health is the probe (no token needed)."""
    name, prefix, health_path = "F4 data management", "/f4", "/health"

    def auth_headers(self) -> dict:
        return {"Authorization": f"Bearer {service_token('f4')}"}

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
            items += [f4_house(h) for h in res["items"]]
            if page_no * res["size"] >= res["total"]:
                return items
            page_no += 1

    async def house(self, house_id: str) -> dict:
        return f4_house(await self.call("GET", f"/houses/{house_id}"))

    async def create_house(self, body: dict) -> dict:
        return f4_house(await self.call("POST", "/houses", json=body))

    async def update_house(self, house_id: str, body: dict) -> dict:
        return f4_house(await self.call("PUT", f"/houses/{house_id}", json=body))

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
        """P10, every page (the data service pages by 1000 and gives the total)."""
        params = {"from": frm, "to": to, "size": 1000}
        if house_id:
            params["houseId"] = params["house_id"] = house_id
        items, page_no = [], 1
        while True:
            res = await self.call("GET", "/events", params={**params, "page": page_no})
            items += [f4_event(e) for e in res["items"]]
            if "total" not in res or page_no * res.get("size", 1000) >= res["total"] or not res["items"]:
                return items
            page_no += 1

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

    async def backups(self) -> list[dict]:
        """P18 backup and restore jobs (the data service keeps them in Redis)."""
        return [camel_keys(j) for j in (await self.call("GET", "/db/backups"))["items"]]

    async def start_backup(self, target: str) -> dict:
        return camel_keys(await self.call("POST", "/db/backups", json={"target": target}))

    async def restore(self, target: str, point_in_time: str | None) -> dict:
        return camel_keys(await self.call("POST", "/db/restore", json={"target": target, "point_in_time": point_in_time}))

    async def audit_list(self) -> list[dict]:
        return [f4_audit(a) for a in (await self.call("GET", "/audit-logs"))["items"]]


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
