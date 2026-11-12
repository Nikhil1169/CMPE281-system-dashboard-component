"""JobWorker (Fig. 7, Fig. 13 and 17): reads the data for the range, writes CSV or PDF, uploads it,
and sends report.ready on evt:user:{id}. Job states: queued -> building -> ready | failed (expired after 24 h)."""
import asyncio
import json

from app.gateways.neighbors import gateways
from app.infra.kv import get_redis
from app.jobs.report_builder import report_builder


class JobWorker:
    def __init__(self):
        self.queue: asyncio.Queue = asyncio.Queue()

    async def enqueue(self, job: dict):
        await self.queue.put(job)

    async def run(self):
        while True:
            job = await self.queue.get()
            try:
                await self.build(job)
            except Exception as e:  # pragma: no cover - logged as failed job
                await self.finish(job, None, failed=str(e))

    async def _progress(self, job, status, progress):
        await gateways().f4.save_job({"jobId": job["jobId"], "status": status, "progress": progress})
        await get_redis().set(f"job:{job['jobId']}", json.dumps({"status": status, "progress": progress}), ex=24 * 3600)

    async def build(self, job: dict):
        gw = gateways()
        await self._progress(job, "building", 10)
        q = {"from": job["from"] + "T00:00:00Z", "to": job["to"] + "T23:59:59Z", "size": 5000}
        if job["houseId"] != "all":
            q["houseId"] = job["houseId"]
        alerts = (await gw.f3.alerts(q))["items"]
        alerts.sort(key=lambda a: a["time"])
        room_names = {}
        houses = [job["houseId"]] if job["houseId"] != "all" else []
        for h in houses:
            for r in await gw.f4.rooms(h):
                room_names[r["roomId"]] = r["name"]
        await self._progress(job, "building", 60)
        title = f"Home {job['houseId']}" if job["houseId"] != "all" else "All homes"
        period = f"{job['type'].title()} report, {job['from']} to {job['to']}"
        if job["format"] == "csv":
            data = report_builder.csv(alerts, room_names)
        else:
            data = await asyncio.to_thread(report_builder.pdf, alerts, room_names, title, period)
        key = f"reports/{job['userId']}/{job['jobId']}.{job['format']}"
        report_builder.upload(key, data, job["format"])
        await self.finish(job, key)

    async def finish(self, job: dict, key: str | None, failed: str | None = None):
        status = "failed" if failed else "ready"
        await gateways().f4.save_job({"jobId": job["jobId"], "status": status, "progress": 100, "fileKey": key})
        await get_redis().set(f"job:{job['jobId']}", json.dumps({"status": status, "progress": 100}), ex=24 * 3600)
        await get_redis().publish(f"evt:user:{job['userId']}", json.dumps(
            {"type": "report.ready", "data": {"jobId": job["jobId"], "status": status}}))


job_worker = JobWorker()
