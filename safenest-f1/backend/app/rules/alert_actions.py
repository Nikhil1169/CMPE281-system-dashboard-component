"""Decision Table 3: what a user may do with an alert (Table 23).

        R1   R2   R3    R4    R5   R6
sees    Y    Y    Y     Y     Y    N
role    own  own  staff staff dev  -
status  new  ack  new   ack   -    -
ack     Y    N    Y     N     N    N
resolve N    Y    Y     Y     N    N
false   N    Y    Y     Y     N    N
hide    N    N    N     N     N    Y

"new" covers F3's new, notified and escalated (open, nobody acknowledged yet).
The alert monitor owns the lifecycle (paper Table 45): resolve needs an acknowledged alert, false alarm needs one
that was at least notified. When Table 23 lets staff resolve or dismiss an alert Table 45 would refuse in its
current status, the dashboard first acknowledges it in the staff member's name (f3_steps).
"""
NEW = {"new", "notified", "escalated"}
ACK = {"acknowledged"}


def allowed_actions(role: str, sees_house: bool, status: str) -> dict:
    out = {"acknowledge": False, "resolve": False, "false_alarm": False, "hide": False}
    if not sees_house:
        out["hide"] = True                                      # R6
        return out
    if role == "owner":
        if status in NEW:
            out["acknowledge"] = True                           # R1
        elif status in ACK:
            out["resolve"] = out["false_alarm"] = True          # R2
    elif role == "staff":
        if status in NEW:
            out["acknowledge"] = out["resolve"] = out["false_alarm"] = True  # R3
        elif status in ACK:
            out["resolve"] = out["false_alarm"] = True          # R4
    # device team (R5): no alert actions
    return out


ACTION_TO_STATUS = {"acknowledge": "acknowledged", "resolve": "resolved", "false_alarm": "false_alarm"}

# Table 45 of the alert monitor: action -> statuses it is allowed from
F3_ACTION = {"acknowledge": "acknowledge", "resolve": "resolve", "false_alarm": "falseAlarm"}
F3_FROM = {"acknowledge": {"new", "notified", "escalated"}, "resolve": {"acknowledged"},
           "falseAlarm": {"notified", "escalated", "acknowledged"}}


def f3_steps(action: str, status: str) -> list[str]:
    """The L3 calls that carry out a dashboard action on an alert in this status."""
    step = F3_ACTION[action]
    if status in F3_FROM[step]:
        return [step]
    if status in F3_FROM["acknowledge"]:
        return ["acknowledge", step]
    return [step]                       # let F3 refuse it with its own 409
