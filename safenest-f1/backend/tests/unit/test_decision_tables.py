"""Unit tests of the five decision tables (paper section D) and the access matrix (Table 13).
Each test names the column (rule) of the table it checks."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app.rules.access_policy import AccessPolicy, User
from app.rules.alert_actions import allowed_actions
from app.rules.landing_rule import landing_page, menu_for
from app.rules.report_check import check_report, range_valid
from app.rules.room_rule import camera_locked, check_room_profile
from app.rules.status_rule import StatusRule, offline_minutes

NOW = datetime(2026, 11, 1, 3, 14, tzinfo=timezone.utc)
ON = {"state": "online"}


def off(minutes):
    return {"state": "offline", "offlineSince": (NOW - timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")}


def al(sev, status="notified"):
    return {"severity": sev, "status": status}


# ---------------- Decision Table 1: house status color (Table 21) ----------------
class TestHouseStatus:
    def test_R1_alert_data_missing_is_gray(self):
        assert StatusRule.house_status(None, [ON], NOW) == "gray"

    def test_R2_device_data_missing_or_empty_is_gray(self):
        assert StatusRule.house_status([], None, NOW) == "gray"
        assert StatusRule.house_status([], [], NOW) == "gray"

    def test_R3_open_emergency_is_red(self):
        assert StatusRule.house_status([al("emergency")], [ON], NOW) == "red"

    def test_R3_emergency_beats_warning_and_offline(self):
        assert StatusRule.house_status([al("security"), al("emergency")], [off(30)], NOW) == "red"

    @pytest.mark.parametrize("sev", ["security", "safety"])
    def test_R4_open_security_or_safety_is_yellow(self, sev):
        assert StatusRule.house_status([al(sev)], [ON], NOW) == "yellow"

    def test_R5_device_offline_more_than_10_min_is_yellow(self):
        assert StatusRule.house_status([], [ON, off(11)], NOW) == "yellow"

    def test_R5_boundary_offline_exactly_10_min_is_green(self):
        assert StatusRule.house_status([], [ON, off(10)], NOW) == "green"

    def test_R6_all_well_is_green(self):
        assert StatusRule.house_status([al("info")], [ON, ON], NOW) == "green"

    @pytest.mark.parametrize("st", ["resolved", "false_alarm"])
    def test_closed_alerts_do_not_color(self, st):
        assert StatusRule.house_status([al("emergency", st)], [ON], NOW) == "green"

    def test_acknowledged_emergency_is_still_open(self):
        assert StatusRule.house_status([al("emergency", "acknowledged")], [ON], NOW) == "red"

    def test_room_without_devices_is_gray_unless_alert(self):
        assert StatusRule.room_status([], [], NOW) == "gray"
        assert StatusRule.room_status([al("emergency")], [], NOW) == "red"
        assert StatusRule.room_status(None, [ON], NOW) == "gray"
        assert StatusRule.room_status([], [ON], NOW) == "green"

    def test_offline_minutes(self):
        assert offline_minutes(ON, NOW) == 0
        assert 29.9 < offline_minutes(off(30), NOW) < 30.1
        assert offline_minutes({"state": "offline"}, NOW) == 0

    def test_severity_rank(self):
        assert StatusRule.severity_rank("emergency") > StatusRule.severity_rank("security") > StatusRule.severity_rank("info")


# ---------------- Decision Table 2: room monitoring (Table 22) ----------------
class TestRoomRule:
    ALL = {"audio", "video"}

    @pytest.mark.parametrize("room", ["bathroom", "bedroom"])
    def test_R1_camera_in_private_room_refused(self, room):
        v = check_room_profile(room, camera_requested=True, audio_requested=True, active_services=self.ALL)
        assert v["camera"] == "refuse" and v["message"] == "Locked"
        assert camera_locked(room)

    def test_R2_audio_in_private_room_allowed(self):
        v = check_room_profile("bathroom", False, True, self.ALL)
        assert v == {"camera": "off", "audio": "allow", "message": "OK", "reason": None}

    def test_R3_camera_in_kitchen_allowed(self):
        v = check_room_profile("kitchen", True, False, self.ALL)
        assert v["camera"] == "allow" and v["message"] == "OK"

    def test_R4_audio_in_kitchen_allowed(self):
        assert check_room_profile("kitchen", False, True, self.ALL)["audio"] == "allow"

    def test_R5_audio_not_requested_is_off(self):
        v = check_room_profile("hall", False, False, set())
        assert v["audio"] == "off" and v["camera"] == "off" and v["message"] == "OK"

    def test_camera_needs_video_subscription(self):
        assert check_room_profile("hall", True, False, {"audio"})["message"] == "Subscription"

    def test_audio_needs_audio_subscription(self):
        assert check_room_profile("kitchen", False, True, {"video"})["message"] == "Subscription"

    def test_hall_camera_not_locked(self):
        assert not camera_locked("hall")


# ---------------- Decision Table 3: alert actions (Table 23) ----------------
class TestAlertActions:
    def test_R1_owner_new(self):
        assert allowed_actions("owner", True, "new") == {"acknowledge": True, "resolve": False, "false_alarm": False, "hide": False}

    def test_R1_owner_notified_counts_as_new(self):
        assert allowed_actions("owner", True, "notified")["acknowledge"]

    def test_R2_owner_ack(self):
        assert allowed_actions("owner", True, "acknowledged") == {"acknowledge": False, "resolve": True, "false_alarm": True, "hide": False}

    def test_R3_staff_new(self):
        assert allowed_actions("staff", True, "new") == {"acknowledge": True, "resolve": True, "false_alarm": True, "hide": False}

    def test_R4_staff_ack(self):
        assert allowed_actions("staff", True, "acknowledged") == {"acknowledge": False, "resolve": True, "false_alarm": True, "hide": False}

    @pytest.mark.parametrize("st", ["new", "acknowledged", "resolved"])
    def test_R5_device_team_nothing(self, st):
        assert not any(allowed_actions("device_team", True, st).values())

    @pytest.mark.parametrize("role", ["owner", "staff", "device_team"])
    def test_R6_not_visible_hidden(self, role):
        a = allowed_actions(role, False, "new")
        assert a["hide"] and not a["acknowledge"] and not a["resolve"]

    def test_closed_alert_no_actions(self):
        assert not any(allowed_actions("staff", True, "resolved").values())


# ---------------- Decision Table 4: landing page (Table 24) ----------------
class TestLanding:
    def test_R1_staff_ops(self):
        assert landing_page("staff", [], None) == "/ops"

    def test_R2_device_team_map(self):
        assert landing_page("device_team", ["H-1"], None) == "/map"

    def test_R3_owner_one_house(self):
        assert landing_page("owner", ["H-1042"], None) == "/home/H-1042"

    def test_R4_owner_many_saved_house(self):
        assert landing_page("owner", ["H-1", "H-2"], "H-2") == "/home/H-2"

    def test_R4_owner_many_no_saved_house_map(self):
        assert landing_page("owner", ["H-1", "H-2"], None) == "/map"
        assert landing_page("owner", ["H-1", "H-2"], "H-9") == "/map"

    def test_R5_owner_no_house_add_home(self):
        assert landing_page("owner", [], None) == "/houses/new"

    def test_menus_by_role(self):
        assert [m["key"] for m in menu_for("staff")][:2] == ["ops", "map"]
        assert "devices" in [m["key"] for m in menu_for("device_team")]
        assert "devices" not in [m["key"] for m in menu_for("owner")]
        assert menu_for("nobody") == []


# ---------------- Decision Table 5: report request (Table 25) ----------------
class TestReportCheck:
    F, T = date(2026, 10, 26), date(2026, 11, 1)

    def test_R1_not_allowed_403(self):
        assert check_report(False, self.F, self.T, False, 0) == "403"

    def test_R2_bad_range_400(self):
        assert check_report(True, self.T, self.F, False, 0) == "400"
        assert check_report(True, date(2025, 1, 1), date(2026, 11, 1), False, 0) == "400"

    def test_R3_key_used_old_job(self):
        assert check_report(True, self.F, self.T, True, 5) == "old_job"

    def test_R4_three_running_429(self):
        assert check_report(True, self.F, self.T, False, 3) == "429"

    def test_R5_accepted_202(self):
        assert check_report(True, self.F, self.T, False, 2) == "202"

    def test_range_valid_same_day(self):
        assert range_valid(self.T, self.T)


# ---------------- Access control matrix (Table 13) ----------------
class TestAccessPolicy:
    owner = User("U-1", "o", "o@x", "owner", ["H-1"])
    dev = User("U-2", "d", "d@x", "device_team", ["H-1", "H-2"])
    staff = User("U-3", "s", "s@x", "staff", [])

    def test_owner_own_only(self):
        assert AccessPolicy.can_read(self.owner, "H-1") and not AccessPolicy.can_read(self.owner, "H-2")

    def test_dev_assigned_only(self):
        assert AccessPolicy.can_read(self.dev, "H-2") and not AccessPolicy.can_read(self.dev, "H-3")

    def test_staff_all(self):
        assert AccessPolicy.can_read(self.staff, "H-999") and AccessPolicy.scope_of(self.staff) is None

    def test_floor_write(self):
        assert not AccessPolicy.can_write(self.owner, "H-1")
        assert AccessPolicy.can_write(self.dev, "H-1") and AccessPolicy.can_write(self.staff, "H-5")

    @pytest.mark.parametrize("group,owner,dev,staff", [
        ("house_create", True, False, True), ("house_close", False, False, True), ("admin_stats", False, False, True),
        ("reports", True, False, True), ("settings", True, False, True), ("alert_act", True, False, True),
        ("devices", False, True, True), ("room_monitor", True, True, True),
    ])
    def test_matrix(self, group, owner, dev, staff):
        assert AccessPolicy.can(self.owner, group, "H-1") is owner
        assert AccessPolicy.can(self.dev, group, "H-1") is dev
        assert AccessPolicy.can(self.staff, group, "H-1") is staff

    def test_role_of(self):
        assert AccessPolicy.role_of(self.dev) == "device_team"
