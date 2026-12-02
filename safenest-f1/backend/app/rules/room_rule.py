"""Decision Table 2: what a room may monitor (Table 22).

Cameras are never allowed in bathrooms and bedrooms (403 LOCKED choice). Audio and camera need the
matching subscription (audio / video) to be active; otherwise the switch stays off.
"""
PRIVATE_ROOM_TYPES = {"bathroom", "bedroom"}


def camera_locked(room_type: str) -> bool:
    return room_type in PRIVATE_ROOM_TYPES


def check_room_profile(room_type: str, camera_requested: bool, audio_requested: bool,
                       active_services: set[str]) -> dict:
    """Return {"camera": allow|refuse|off, "audio": allow|off, "message": ..., "reason": ...}.

    Columns of Table 22:
      R1 private + camera            -> camera Refuse, message Locked
      R2 private, no camera, audio   -> audio Allow (needs audio subscription)
      R3 not private + camera        -> camera Allow (needs video subscription)
      R4 not private + audio         -> audio Allow (needs audio subscription)
      R5 audio not requested         -> audio Off
    """
    result = {"camera": "off", "audio": "off", "message": "OK", "reason": None}
    if camera_requested:
        if camera_locked(room_type):
            return {"camera": "refuse", "audio": "off", "message": "Locked",
                    "reason": f"Cameras are never allowed in a {room_type}."}
        if "video" not in active_services:
            return {"camera": "refuse", "audio": "off", "message": "Subscription",
                    "reason": "The video service is not active for this home."}
        result["camera"] = "allow"
    if audio_requested:
        if "audio" not in active_services:
            return {"camera": "refuse" if camera_requested else "off", "audio": "refuse",
                    "message": "Subscription", "reason": "The audio service is not active for this home."}
        result["audio"] = "allow"
    return result
