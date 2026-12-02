"""Helpers shared by the routers added for the dashboard (P1, P4, P9, P12, P14, P23).

Those endpoints use camelCase JSON, as the paper's data-name contract asks (Table 52 notes: house_id <-> houseId).
"""
from fastapi import HTTPException

from ..tenant import Ctx


def guard(ctx: Ctx, house_id: str) -> None:
    """Tenant access (Table 53): staff, or a house in the token's list; else 403."""
    if not ctx.allows(house_id):
        raise HTTPException(403, "forbidden")


def self_or_staff(ctx: Ctx, user_id: str) -> None:
    if ctx.role != "staff" and str(ctx.user_id) != str(user_id):
        raise HTTPException(403, "forbidden")


def iso(v):
    return v.isoformat() if v is not None and hasattr(v, "isoformat") else v
