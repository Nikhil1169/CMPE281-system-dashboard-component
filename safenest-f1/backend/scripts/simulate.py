"""Simulator: pushes new alerts and device state changes into the neighbor stubs, as the real alert
monitor (F3) and device manager (F2) would, so the live updates can be shown.

  python -m scripts.simulate alert --house H-1042 --room Kitchen --type glass_break   # one alert
  python -m scripts.simulate device --house H-1042 --state offline                    # one device change
  python -m scripts.simulate device --house H-1002 --state online                     # all its offline devices back
  python -m scripts.simulate run --rate 6                                             # random events, ~6 per minute
  python -m scripts.simulate scenario                                                 # the demo storyline

STUBS_URL defaults to http://localhost:8000/stubs (dev-lite); in Docker it is http://localhost:9000.
With F3_URL set (Docker: http://localhost:8003) alerts come from the real alert monitor: the simulator sends it a
sound event (paper F3.1: eventId, houseId, deviceId, description, level) from a microphone in the room, and F3's
classifier and rules decide the label and severity. It signs its calls with a service token (JWT_SECRET).
"""
import argparse
import os
import random
import time

import httpx

STUBS = os.environ.get("STUBS_URL", "http://localhost:8000/stubs").rstrip("/")
F3 = os.environ.get("F3_URL", "").rstrip("/")
# With F2_URL set (Docker: the real device manager) device changes go to F2; else to the stub
F2 = os.environ.get("F2_URL", "").rstrip("/")
# Sound descriptions the edge gateway would send for each alert type (F3 classifies the text)
SOUND = {"glass_break": ("Sharp crash of shattering glass followed by two seconds of silence", 92),
         "fall": ("Heavy thud of a person falling, then a groan", 78), "scream": ("A loud scream", 88),
         "cough": ("A brief cough", 55), "unknown_voice": ("An unknown voice talking near the front door", 62),
         "door": ("The garage door opens", 60), "call_for_help": ("Someone calls for help", 80)}
F3_TYPES = ["glass_break", "fall", "scream", "cough", "cough", "cough", "unknown_voice", "door", "call_for_help"]
ROOM_FOR_F3 = {"scream": "bedroom", "call_for_help": "bedroom"}


def _token(aud: str = "f3") -> str:
    import jwt
    now = int(time.time())
    return jwt.encode({"iss": "f1", "aud": aud, "sub": "simulator", "name": "SafeNest simulator", "role": "service",
                       "houses": [], "iat": now, "exp": now + 120},
                      os.environ.get("JWT_SECRET", "dev-only-change-me"), algorithm="HS256")
TYPES = ["glass_break", "fall", "smoke_alarm", "door_forced", "window_open", "water_leak", "no_motion", "stove_on",
         "cough", "cough", "cough", "door", "tv_loud", "unknown_voice"]
ROOM_FOR = {"glass_break": "kitchen", "smoke_alarm": "kitchen", "stove_on": "kitchen", "fall": "bathroom", "water_leak": "bathroom",
            "door_forced": "hall", "unknown_voice": "hall", "window_open": "garage", "no_motion": "living", "tv_loud": "living",
            "cough": "bedroom", "door": "garage"}


def f2_url(path: str) -> str:
    return F2 + path if F2 else f"{STUBS}/f2{path}"


def f2_headers() -> dict:
    return {"authorization": f"Bearer {_token('f2')}"} if F2 else {}


def rooms(c: httpx.Client, house: str) -> list[dict]:
    return c.get(f"{STUBS}/f4/houses/{house}/rooms").json()["items"]


def pick_room(c, house, name=None, rtype=None):
    rs = rooms(c, house)
    for r in rs:
        if name and r["name"].lower() == name.lower():
            return r
    for r in rs:
        if rtype and r["type"] == rtype:
            return r
    return random.choice(rs)


def sound_event(c, house, room=None, atype="glass_break"):
    """Real F3: a sound event from a microphone in the room; F3 turns it into an alert (or not)."""
    r = pick_room(c, house, room, ROOM_FOR_F3.get(atype) or ROOM_FOR.get(atype))
    devs = [d for d in c.get(f2_url(f"/houses/{house}/devices"), headers=f2_headers()).json()["items"] if d["roomId"] == r["roomId"]]
    mic = next((d for d in devs if d["type"] == "microphone"), devs[0] if devs else None)
    if not mic:
        print(f"no device in {house} {r['name']}")
        return None
    text, level = SOUND.get(atype, (atype.replace("_", " "), 70))
    ev = {"eventId": f"sim-{random.getrandbits(48):012x}", "houseId": house, "deviceId": mic["deviceId"],
          "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "description": text, "levelDb": level,
          "durationSec": 2}
    out = c.post(f"{F3}/events", json=ev, headers={"Authorization": f"Bearer {_token()}"})
    out.raise_for_status()
    res = out.json()
    print(f"{time.strftime('%H:%M:%S')}  event   {ev['eventId']}  {house}  {r['name']:<12} \"{text}\" -> {res}")
    return res


def alert(c, house, room=None, atype="glass_break"):
    if F3:
        return sound_event(c, house, room, atype)
    r = pick_room(c, house, room, ROOM_FOR.get(atype))
    a = c.post(f"{STUBS}/f3/sim/alerts", json={"houseId": house, "roomId": r["roomId"], "type": atype}).json()
    print(f"{time.strftime('%H:%M:%S')}  alert   {a['alertId']}  {house}  {r['name']:<12} {atype} ({a['severity']})")
    return a


def device(c, house, state="offline", device_id=None, minutes_ago=0):
    if state == "online" and not device_id:  # bring back every offline device of the home
        off = c.get(f2_url(f"/houses/{house}/devices"), params={"status": "offline"},
                    headers=f2_headers()).json()["items"]
        if not off:
            print("no offline devices in", house)
        return [device(c, house, "online", d["deviceId"]) for d in off][-1:] or None
    devs = c.get(f2_url(f"/houses/{house}/devices"), headers=f2_headers()).json()["items"]
    if not devs:
        print("no devices in", house)
        return None
    d = next((x for x in devs if x["deviceId"] == device_id), None) or random.choice(devs)
    since = None
    if state == "offline" and minutes_ago:
        since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - minutes_ago * 60))
    out = c.post(f2_url(f"/sim/devices/{d['deviceId']}/state"), json={"state": state, "offlineSince": since},
                 headers=f2_headers()).json()
    print(f"{time.strftime('%H:%M:%S')}  device  {out['deviceId']}  {house}  {out['name']:<12} -> {state}")
    return out


def run(c, rate: float, houses: list[str]):
    all_houses = houses or [h["houseId"] for h in c.get(f"{STUBS}/f4/houses", params={"size": 500}).json()["items"]]
    print(f"simulating ~{rate}/min on {len(all_houses)} homes. Ctrl+C to stop.")
    while True:
        time.sleep(random.expovariate(rate / 60))
        h = random.choice(all_houses)
        if random.random() < 0.75:
            alert(c, h, atype=random.choice(F3_TYPES if F3 else TYPES))
        else:
            device(c, h, random.choice(["offline", "online", "online", "degraded"]))


def scenario(c, house="H-1042"):
    """Demo storyline for DEMO_SCRIPT.md: a quiet home, then glass breaks in the kitchen."""
    print("1) a cough in the bedroom (stub: info, pin stays green; real F3: its rules decide, by default safety)")
    alert(c, house, "Bedroom", "cough")
    time.sleep(4)
    print("2) glass breaks in the kitchen (emergency, pin turns red)")
    alert(c, house, "Kitchen", "glass_break")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("alert"); a.add_argument("--house", default="H-1042"); a.add_argument("--room"); a.add_argument("--type", default="glass_break")
    d = sub.add_parser("device"); d.add_argument("--house", default="H-1042"); d.add_argument("--state", default="offline"); d.add_argument("--device"); d.add_argument("--minutes-ago", type=int, default=0)
    r = sub.add_parser("run"); r.add_argument("--rate", type=float, default=6); r.add_argument("--houses", default="")
    s = sub.add_parser("scenario"); s.add_argument("--house", default="H-1042")
    args = p.parse_args()
    with httpx.Client(timeout=5) as c:
        if args.cmd == "alert":
            alert(c, args.house, args.room, args.type)
        elif args.cmd == "device":
            device(c, args.house, args.state, args.device, args.minutes_ago)
        elif args.cmd == "run":
            run(c, args.rate, [h for h in args.houses.split(",") if h])
        else:
            scenario(c, args.house)


if __name__ == "__main__":
    main()
