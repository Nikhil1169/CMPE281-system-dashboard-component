"""Decision Table 3: what a user may do with an alert (Table 23).

        R1   R2   R3    R4    R5   R6
sees    Y    Y    Y     Y     Y    N
role    own  own  staff staff dev  -
status  new  ack  new   ack   -    -
ack     Y    N    Y     N     N    N
resolve N    Y    Y     Y     N    N
false   N    Y    Y     Y     N    N
hide    N    N    N     N     N    Y
"""
NEW = {"new", "notified"}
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
