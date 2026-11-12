"""Simulator: pushes new alerts and device state changes into the neighbor stubs, as the real alert
monitor (F3) and device manager (F2) would, so the live updates can be shown.

  python -m scripts.simulate alert --house H-1042 --room Kitchen --type glass_break   # one alert
  python -m scripts.simulate device --house H-1042 --state offline                    # one device change
  python -m scripts.simulate run --rate 6                                             # random events, ~6 per minute
  python -m scripts.simulate scenario                                                 # the demo storyline

STUBS_URL defaults to http://localhost:8000/stubs (dev-lite); in Docker it is http://localhost:9000.
"""
import argparse
import os
import random
import time

import httpx

STUBS = os.environ.get("STUBS_URL", "http://localhost:8000/stubs").rstrip("/")
TYPES = ["glass_break", "fall", "smoke_alarm", "door_forced", "window_open", "water_leak", "no_motion", "stove_on",
         "cough", "cough", "cough", "door", "tv_loud", "unknown_voice"]
ROOM_FOR = {"glass_break": "kitchen", "smoke_alarm": "kitchen", "stove_on": "kitchen", "fall": "bathroom", "water_leak": "bathroom",
            "door_forced": "hall", "unknown_voice": "hall", "window_open": "garage", "no_motion": "living", "tv_loud": "living",
            "cough": "bedroom", "door": "garage"}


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


def alert(c, house, room=None, atype="glass_break"):
    r = pick_room(c, house, room, ROOM_FOR.get(atype))
    a = c.post(f"{STUBS}/f3/sim/alerts", json={"houseId": house, "roomId": r["roomId"], "type": atype}).json()
    print(f"{time.strftime('%H:%M:%S')}  alert   {a['alertId']}  {house}  {r['name']:<12} {atype} ({a['severity']})")
    return a


def device(c, house, state="offline", device_id=None, minutes_ago=0):
    devs = c.get(f"{STUBS}/f2/houses/{house}/devices").json()["items"]
    if not devs:
        print("no devices in", house)
        return None
    d = next((x for x in devs if x["deviceId"] == device_id), None) or random.choice(devs)
    since = None
    if state == "offline" and minutes_ago:
        since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - minutes_ago * 60))
    out = c.post(f"{STUBS}/f2/sim/devices/{d['deviceId']}/state", json={"state": state, "offlineSince": since}).json()
    print(f"{time.strftime('%H:%M:%S')}  device  {out['deviceId']}  {house}  {out['name']:<12} -> {state}")
    return out


def run(c, rate: float, houses: list[str]):
    all_houses = houses or [h["houseId"] for h in c.get(f"{STUBS}/f4/houses", params={"size": 500}).json()["items"]]
    print(f"simulating ~{rate}/min on {len(all_houses)} homes. Ctrl+C to stop.")
    while True:
        time.sleep(random.expovariate(rate / 60))
        h = random.choice(all_houses)
        if random.random() < 0.75:
            alert(c, h, atype=random.choice(TYPES))
        else:
            device(c, h, random.choice(["offline", "online", "online", "degraded"]))


def scenario(c, house="H-1042"):
    """Demo storyline for DEMO_SCRIPT.md: a quiet home, then glass breaks in the kitchen."""
    print("1) a cough in the bedroom (info, pin stays green)")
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
