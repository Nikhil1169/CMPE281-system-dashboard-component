"""Decision Table 5: report request check (Table 25).

R1 may not report on house -> 403; R2 bad range -> 400; R3 key already used -> old job;
R4 3 or more running jobs -> 429; R5 -> 202 accepted.
"""
from datetime import date

MAX_RUNNING = 3
MAX_DAYS = 366  # "up to 12 months"


def range_valid(frm: date, to: date) -> bool:
    return to >= frm and (to - frm).days <= MAX_DAYS


def check_report(may_report: bool, frm: date, to: date, key_used: bool, running: int) -> str:
    if not may_report:
        return "403"
    if not range_valid(frm, to):
        return "400"
    if key_used:
        return "old_job"
    if running >= MAX_RUNNING:
        return "429"
    return "202"
