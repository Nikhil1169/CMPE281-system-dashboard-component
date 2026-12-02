"""Error model of paper section 2.6 / Table 14: every error uses one body
{"error": {"code", "message", "requestId", "details"}}."""
import uuid
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

CODES = {
    400: "BAD_REQUEST", 401: "UNAUTHENTICATED", 403: "FORBIDDEN", 404: "NOT_FOUND",
    409: "CONFLICT", 410: "GONE", 423: "LOCKED", 429: "RATE_LIMITED",
    502: "UPSTREAM", 503: "SERVICE_UNAVAILABLE", 504: "UPSTREAM",
}


class ApiError(Exception):
    def __init__(self, status: int, message: str, details: Any = None, headers: dict | None = None,
                 code: str | None = None):
        self.status = status
        self.code = code or CODES.get(status, "ERROR")
        self.message = message
        self.details = details
        self.headers = headers or {}


def error_body(status: int, message: str, details: Any = None, code: str | None = None) -> dict:
    return {"error": {"code": code or CODES.get(status, "ERROR"), "message": message,
                      "requestId": "req-" + uuid.uuid4().hex[:12], "details": details}}


async def api_error_handler(_: Request, exc: ApiError):
    return JSONResponse(error_body(exc.status, exc.message, exc.details, exc.code),
                        status_code=exc.status, headers=exc.headers)


async def validation_handler(_: Request, exc: RequestValidationError):
    # 400 BAD_REQUEST with the field names in details, so the form can show the message next to the field.
    fields = [{"field": ".".join(str(p) for p in e["loc"] if p not in ("body", "query", "path")),
               "message": e["msg"]} for e in exc.errors()]
    return JSONResponse(error_body(400, "A field is wrong.", fields), status_code=400)
