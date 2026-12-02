"""StatusRule: Decision Table 1 (house status color), Algorithm 1, Figure 10.

R1 alert data missing -> gray; R2 device data missing or empty -> gray;
R3 open emergency -> red; R4 open security/safety -> yellow;
R5 known device offline > 10 min -> yellow; R6 -> green.
"""
from datetime import datetime, timezone

OPEN_STATUSES = {"new", "notified", "escalated", "acknowledged"}   # Table 45: escalated is still open
SEVERITY_RANK = {"emergency": 4, "security": 3, "safety": 2, "info": 1}


def is_open(alert: dict) -> bool:
    return alert.get("status") in OPEN_STATUSES


def offline_minutes(device: dict, now: datetime | None = None) -> float:
    """Minutes a device has been offline; 0 when it is online. Uses offlineSince or lastSeen."""
    if device.get("state") != "offline":
        return 0.0
    since = device.get("offlineSince") or device.get("lastSeen")
    if not since:
        return 0.0
    now = now or datetime.now(timezone.utc)
    t = datetime.fromisoformat(since.replace("Z", "+00:00"))
    return (now - t).total_seconds() / 60


class StatusRule:
    @staticmethod
    def severity_rank(sev: str) -> int:
        return SEVERITY_RANK.get(sev, 0)

    @staticmethod
    def house_status(alerts: list[dict] | None, devices: list[dict] | None,
                     now: datetime | None = None) -> str:
        if alerts is None or devices is None or len(devices) == 0:
            return "gray"                                               # R1, R2
        open_alerts = [a for a in alerts if is_open(a)]
        if any(a.get("severity") == "emergency" for a in open_alerts):
            return "red"                                                # R3
        if any(a.get("severity") in ("security", "safety") for a in open_alerts):
            return "yellow"                                             # R4
        if any(offline_minutes(d, now) > 10 for d in devices):
            return "yellow"                                             # R5
        return "green"                                                  # R6

    @staticmethod
    def room_status(alerts: list[dict] | None, devices: list[dict] | None,
                    now: datetime | None = None) -> str:
        """Rooms use the same table (Decision Table 1 applies to every room on the floor map).
        A room without devices has no data (gray) unless it has an open alert, which still colors it."""
        if alerts is None or devices is None:
            return "gray"
        if not devices:
            return StatusRule.house_status(alerts, [{"state": "online"}], now) if any(is_open(a) for a in alerts) else "gray"
        return StatusRule.house_status(alerts, devices, now)
