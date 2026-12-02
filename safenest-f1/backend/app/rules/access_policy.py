"""AccessPolicy (Fig. 6) and the access control matrix of Table 13.

own = houses of the owner, assigned = houses assigned to the device-team user, all = every house.
"""
from dataclasses import dataclass, field

# API group -> scope for each role: "all", "own"/"assigned" (= user's houseIds), "yes", or None (no access).
MATRIX = {
    "session":        {"owner": "yes", "device_team": "yes", "staff": "yes"},
    "house_read":     {"owner": "own", "device_team": "assigned", "staff": "all"},
    "house_create":   {"owner": "yes", "device_team": None, "staff": "yes"},
    "house_update":   {"owner": "own", "device_team": None, "staff": "all"},
    "house_close":    {"owner": None, "device_team": None, "staff": "all"},
    "floor_read":     {"owner": "own", "device_team": "assigned", "staff": "all"},
    "floor_write":    {"owner": None, "device_team": "assigned", "staff": "all"},
    "room_monitor":   {"owner": "own", "device_team": "assigned", "staff": "all"},
    "summary_charts": {"owner": "own", "device_team": "assigned", "staff": "all"},
    "admin_stats":    {"owner": None, "device_team": None, "staff": "yes"},
    "reports":        {"owner": "own", "device_team": None, "staff": "all"},
    "settings":       {"owner": "own", "device_team": None, "staff": "all"},
    "alert_act":      {"owner": "own", "device_team": None, "staff": "all"},
    "devices":        {"owner": None, "device_team": "assigned", "staff": "all"},
    "devices_read":   {"owner": "own", "device_team": "assigned", "staff": "all"},
    # Screens of the neighbors in the one GUI (roles from paper Table 38 L4, L8-L11 and Table 48 P18)
    "patterns":       {"owner": "own", "device_team": None, "staff": "all"},   # F3 L8
    "alert_escalate": {"owner": None, "device_team": None, "staff": "all"},    # F3 L4, L9
    "ai_models":      {"owner": None, "device_team": None, "staff": "yes"},    # F3 L10, L11
    "simulator":      {"owner": None, "device_team": None, "staff": "yes"},    # F3 operations (demo gateway)
    "backups":        {"owner": None, "device_team": None, "staff": "yes"},    # F4 P17, P18
}


@dataclass
class User:
    id: str
    name: str
    email: str
    role: str                      # owner | device_team | staff
    house_ids: list[str] = field(default_factory=list)


class AccessPolicy:
    @staticmethod
    def can(user: User, group: str, house_id: str | None = None) -> bool:
        scope = MATRIX[group].get(user.role)
        if scope is None:
            return False
        if scope in ("all", "yes"):
            return True
        # own / assigned
        return house_id is None or house_id in user.house_ids

    @staticmethod
    def can_read(user: User, house_id: str) -> bool:
        return AccessPolicy.can(user, "house_read", house_id)

    @staticmethod
    def can_write(user: User, house_id: str) -> bool:
        """Write access to the floor plan (device team, staff)."""
        return AccessPolicy.can(user, "floor_write", house_id)

    @staticmethod
    def scope_of(user: User) -> list[str] | None:
        """House ids the user may see; None means all houses (staff)."""
        return None if user.role == "staff" else list(user.house_ids)

    @staticmethod
    def role_of(user: User) -> str:
        return user.role
