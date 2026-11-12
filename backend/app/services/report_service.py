"""ReportService (Fig. 6, Table 17, Decision Table 5, Fig. 13)."""
from datetime import date

from app.errors import ApiError
from app.gateways.neighbors import gateways
from app.infra.limits import idem_get, idem_put
from app.infra.storage import storage
from app.jobs.job_worker import job_worker
from app.rules.access_policy import AccessPolicy, User
from app.rules.report_check import check_report

TYPES = {"daily", "weekly", "monthly", "custom"}
FORMATS = {"csv", "pdf"}


class ReportService:
    async def submit(self, user: User, req: dict, key: str | None) -> tuple[dict, int]:
        if req.get("type") not in TYPES:
            raise ApiError(400, "Bad type", [{"field": "type", "message": "daily, weekly, monthly or custom"}])
        if req.get("format") not in FORMATS:
            raise ApiError(400, "Bad format", [{"field": "format", "message": "csv or pdf"}])
        house = req.get("houseId")
        if house == "all":
            may = user.role == "staff"
        else:
            may = bool(house) and AccessPolicy.can(user, "reports", house)
        try:
            frm, to = date.fromisoformat(req["from"]), date.fromisoformat(req["to"])
        except (KeyError, ValueError):
            raise ApiError(400, "Bad dates", [{"field": "from", "message": "YYYY-MM-DD"}])
        earlier = await idem_get(user.id, key)
        jobs = await gateways().f4.jobs(user.id)
        running = len([j for j in jobs if j["status"] in ("queued", "building")])
        verdict = check_report(may, frm, to, earlier is not None, running)
        if verdict == "403":
            raise ApiError(403, "You may not make reports for this home.")
        if verdict == "400":
            raise ApiError(400, "The range must end after it starts and be at most 12 months.",
                           [{"field": "to", "message": "to >= from, up to 12 months"}])
        if verdict == "old_job":
            return earlier, 202
        if verdict == "429":
            raise ApiError(429, "You already have 3 reports building. Wait for one to finish.",
                           headers={"Retry-After": "10"})
        job = await gateways().f4.save_job({"userId": user.id, "houseId": house, "type": req["type"],
                                            "from": req["from"], "to": req["to"], "format": req["format"]})
        await job_worker.enqueue(job)
        out = {"jobId": job["jobId"], "status": "queued"}
        await idem_put(user.id, key, out)
        await gateways().f4.audit(user.id, "report.export", job["jobId"], f"{req['type']} {req['format']} {house}")
        return out, 202

    async def status(self, user: User, job_id: str) -> dict:
        job = await gateways().f4.job(job_id)
        if job["userId"] != user.id:
            raise ApiError(403, "Only the creator may open this report.")
        out = {"jobId": job_id, "status": job["status"], "progress": job["progress"], "type": job["type"],
               "houseId": job["houseId"], "from": job["from"], "to": job["to"], "format": job["format"],
               "createdAt": job["createdAt"], "downloadUrl": None}
        if job["status"] == "ready" and job.get("fileKey"):
            out["downloadUrl"] = storage().signed_url(job["fileKey"])
        return out

    async def list(self, user: User, page: int, size: int) -> dict:
        jobs = await gateways().f4.jobs(user.id)
        items = [{k: j[k] for k in ("jobId", "type", "houseId", "from", "to", "format", "status", "progress", "createdAt")}
                 for j in jobs]
        size = min(size, 200)
        return {"items": items[(page - 1) * size: page * size], "page": page, "size": size, "total": len(items)}


report_service = ReportService()
