"""ReportRouter (Fig. 6): D5-D7 of Table 9, plus the signed file links that stand in for S3."""
import os

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from app.errors import ApiError
from app.gateways.neighbors import gateways
from app.infra.storage import DiskStorage
from app.rules.access_policy import User
from app.routers.deps import current_user, require
from app.services.report_service import report_service

router = APIRouter(tags=["reports"])


class ReportIn(BaseModel):
    type: str
    houseId: str
    from_: str | None = None
    to: str
    format: str
    sections: list[str] = []

    model_config = {"populate_by_name": True}


@router.post("/reports", status_code=202)
async def create_report(body: dict, idempotency_key: str | None = Header(None),
                        user: User = Depends(require("reports"))):
    out, _ = await report_service.submit(user, body, idempotency_key)
    return out


@router.get("/reports/{job_id}")
async def report_status(job_id: str, user: User = Depends(current_user)):
    return await report_service.status(user, job_id)


@router.get("/reports")
async def report_list(page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200),
                      user: User = Depends(current_user)):
    return await report_service.list(user, page, size)


@router.get("/files/{key:path}")
async def download(key: str, exp: int, sig: str):
    """Signed link (valid 300 s). Only for STORAGE=disk; with S3 the browser downloads from S3 directly."""
    st = DiskStorage()
    if not st.verify(key, exp, sig):
        raise ApiError(403, "This download link has expired. Open the report again for a new link.")
    path = st.path(key)
    if not os.path.exists(path):
        raise ApiError(404, "File not found")
    return FileResponse(path, filename=os.path.basename(key))


@router.get("/media/{name}")
async def media(name: str, exp: int, sig: str):
    """Signed clip/snapshot link of F3 (stands in for S3, valid 300 s)."""
    r = await gateways().f3.http.get(f"/media/{name}", params={"exp": exp, "sig": sig})
    if r.status_code != 200:
        raise ApiError(403, "This clip link has expired. Open the alert again.")
    return Response(r.content, media_type=r.headers.get("content-type", "application/octet-stream"))
