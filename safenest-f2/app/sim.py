"""Device simulator (F2.12): one edge gateway per house (F2.10), speaking MQTT like real hardware would.

Each gateway logs in with its own account (gw-{houseId}, allowed only sn/{houseId}/#) and, for every device of the
house that is running:
- sends /telemetry every HEARTBEAT_SEC (signalDbm, battery, cpu, firmware, configVersion), QoS 0;
- answers /cmd on /ack within about a second (config -> applied version; wifi_test -> signal and latency;
  update -> new firmware); a command past its expiresAt is never executed;
- adopts a new device when the cloud sends /provision, and reports its own status on sn/{houseId}/gateway/status.
Demo control on sim/control/{houseId}: {deviceId, state: offline | online | degraded} stops or resumes a device.

Run: python -m app.sim   (needs F2 for the device list, and the broker)
"""
import asyncio
import json
import logging
import random
import time

import aiomqtt
import httpx
import jwt

from app.config import settings
from app.core import gateway_key, iso, parse

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s sim: %(message)s")
log = logging.getLogger("sim")
F2_URL = __import__("os").environ.get("F2_URL", "http://f2:8002/api/v1")


def token() -> str:
    now = int(time.time())
    return jwt.encode({"sub": "f2-sim", "role": "service", "aud": "f2", "iat": now, "exp": now + 300,
                       "name": "device simulator"}, settings.jwt_secret, algorithm="HS256")


class Gateway:
    def __init__(self, house_id: str, devices: list[dict]):
        self.h = house_id
        self.devices: dict[str, dict] = {}
        for d in devices:
            self.add(d, running=d["state"] in ("online", "degraded"))
        self.client: aiomqtt.Client | None = None

    def add(self, d: dict, running: bool = True):
        self.devices[d["deviceId"]] = {
            "running": running, "firmware": d.get("firmware") or "1.5.0",
            "signal": d.get("signalDbm") if d.get("signalDbm") is not None else random.randint(-68, -45),
            "battery": random.randint(55, 100), "configVersion": d.get("appliedVersion") or 1}

    async def beat(self, did: str):
        s = self.devices[did]
        if not s["running"] or self.client is None:
            return
        if s["signal"] > -80:                       # a little noise on healthy links
            s["signal"] = max(-75, min(-40, s["signal"] + random.randint(-2, 2)))
        await self.client.publish(f"sn/{self.h}/{did}/telemetry", json.dumps({
            "ts": iso(time.time()), "signalDbm": s["signal"], "battery": s["battery"],
            "cpu": random.randint(3, 30), "firmware": s["firmware"], "configVersion": s["configVersion"]}), qos=0)

    async def status(self):
        running = sum(1 for s in self.devices.values() if s["running"])
        await self.client.publish(f"sn/{self.h}/gateway/status", json.dumps({
            "state": "online", "linkQuality": random.randint(88, 100), "bufferedItems": 0, "firmware": "gw-2.1.0",
            "devices": running}), qos=0)

    async def on_cmd(self, did: str, p: dict):
        s = self.devices.get(did)
        exp = parse(p.get("expiresAt"))
        if s is None or not s["running"] or (exp and time.time() > exp):
            return                                  # offline devices do not answer; expired commands never run
        await asyncio.sleep(random.uniform(0.4, 1.2))
        cmd, result, ok = p.get("cmd"), {}, True
        if cmd == "config":
            s["configVersion"] = p.get("version", s["configVersion"])
            result = {"appliedVersion": s["configVersion"]}
        elif cmd == "wifi_test":
            result = {"signalDbm": s["signal"], "latencyMs": random.randint(18, 60), "message": "Connected"}
            ok = s["signal"] > -90
        elif cmd == "update":
            s["firmware"] = (p.get("args") or {}).get("version", s["firmware"])
            result = {"firmware": s["firmware"]}
        elif cmd == "stopStream" and (p.get("args") or {}).get("reason") == "closed":
            self.devices.pop(did, None)
            return
        elif cmd in ("reboot", "startStream", "stopStream"):
            result = {"message": f"{cmd} done"}
        await self.client.publish(f"sn/{self.h}/{did}/ack", json.dumps({
            "commandId": p.get("commandId"), "ok": ok, "appliedVersion": s["configVersion"], "result": result}), qos=1)

    async def on_control(self, p: dict):
        s = self.devices.get(p.get("deviceId"))
        if not s:
            return
        st = p.get("state")
        s["running"] = st != "offline"
        if st == "degraded":
            s["signal"] = -86
        elif st == "online":
            s["signal"] = random.randint(-65, -45)
        if s["running"]:
            await self.beat(p["deviceId"])

    async def run(self):
        delay = 2
        while True:
            try:
                async with aiomqtt.Client(settings.mqtt_host, settings.mqtt_port, identifier=f"gw-{self.h}",
                                          username=f"gw-{self.h}", password=gateway_key(self.h), keepalive=60,
                                          will=aiomqtt.Will(f"sn/{self.h}/gateway/status",
                                                            json.dumps({"state": "offline"}), qos=1)) as c:
                    self.client = c
                    await c.subscribe([(f"sn/{self.h}/+/cmd", 1), (f"sn/{self.h}/+/provision", 1),
                                       (f"sim/control/{self.h}", 1)])
                    delay = 2
                    beats = asyncio.create_task(self.heartbeats())
                    try:
                        async for m in c.messages:
                            t = str(m.topic).split("/")
                            p = json.loads(m.payload or b"{}")
                            if t[0] == "sim":
                                await self.on_control(p)
                            elif t[-1] == "provision":
                                self.add({"deviceId": t[2], **p}, running=True)
                                await self.beat(t[2])
                            elif t[-1] == "cmd":
                                asyncio.create_task(self.on_cmd(t[2], p))
                    finally:
                        beats.cancel()
            except aiomqtt.MqttError as e:
                log.info("gateway %s: %s; retry in %ss", self.h, e, delay)
            self.client = None
            await asyncio.sleep(delay)
            delay = min(delay * 2, 10)

    async def heartbeats(self):
        await asyncio.sleep(random.uniform(0, 3))
        for did in list(self.devices):            # first beat soon after connecting
            await self.beat(did)
        await self.status()
        while True:
            await asyncio.sleep(settings.heartbeat_sec + random.uniform(-1, 1))
            for did in list(self.devices):
                await self.beat(did)
            await self.status()


async def main():
    while True:
        try:
            r = httpx.get(f"{F2_URL}/devices/state", params={"houseIds": "*"},
                          headers={"authorization": f"Bearer {token()}"}, timeout=10)
            r.raise_for_status()
            by_house = r.json()["byHouse"]
            if by_house:
                break
        except Exception as e:
            log.info("waiting for the device manager: %s", e)
        await asyncio.sleep(3)
    gws = [Gateway(h, ds) for h, ds in by_house.items()]
    log.info("simulating %d gateways, %d devices", len(gws), sum(len(g.devices) for g in gws))
    await asyncio.sleep(2)               # let the device manager provision the gateway logins
    await asyncio.gather(*(g.run() for g in gws))


if __name__ == "__main__":
    asyncio.run(main())
