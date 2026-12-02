"""DeviceManager: the logic of F2 (paper section III, functions F2.1-F2.12).

Records live in the data service (F4); this class keeps a mirror of them joined with the live state (F2.4: "joins
the stored record with the state cache"). Devices talk MQTT only (Table 29): sn/{houseId}/{deviceId}/{suffix}.

- heartbeats (/telemetry every 30 s) keep a device online; 3 missed -> offline (F2.8), which is told to the
  dashboard (device.state on evt:house:{id}) and to the alert monitor (device.missed);
- a configuration is a numbered version, Pending until the device answers on /ack, then Applied (F2.5). A device
  that is offline gets it when it comes back;
- commands go out on /cmd; the device answers on /ack within 30 s; a command expires after 10 minutes and must
  never run after that (F2.6). Operational commands are refused while the device is offline;
- credentials: one MQTT login per device, limited to its own topics; rotation on request (F2.9).

Dependencies are passed in (f4, f3, events, bus, clock) so the rules can be tested without a broker.
"""
import asyncio
import hashlib
import json
import logging
import random
import secrets
import time
import uuid
from datetime import datetime, timezone

from app.config import settings
from app.neighbors import NeighborDown, NeighborError

log = logging.getLogger("f2")

TYPES = ("microphone", "camera", "motion", "door", "smoke", "sensor", "gateway", "speaker")
COMMANDS = ("reboot", "startStream", "stopStream", "applyConfig", "update")   # V9
STATUS = {"sent": "sent", "done": "acked", "failed": "failed", "expired": "timeout"}   # F4 command log -> V10
SAMPLE_RATES = (8000, 16000, 44100, 48000)
DEGRADED_DBM = -80   # below this signal the device is "degraded" (weak link), still reporting


class Refused(Exception):
    """A request the paper's rules refuse: status and message for the API."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def iso(t: float | None) -> str | None:
    return None if t is None else datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(ts: str | None) -> float | None:
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def key_hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def gateway_key(house_id: str) -> str:
    """Factory key of a house's edge gateway (F2.10), derived from the provisioning secret."""
    return hashlib.sha256(f"{settings.gateway_secret}:{house_id}".encode()).hexdigest()[:32]


class DeviceManager:
    def __init__(self, f4, f3, events, bus, clock=time.time):
        self.f4, self.f3, self.events, self.bus, self.clock = f4, f3, events, bus, clock
        self.devices: dict[str, dict] = {}       # deviceId -> record + live state (API shape)
        self.last_hb: dict[str, float] = {}      # deviceId -> time of the last heartbeat
        self.gateways: dict[str, dict] = {}      # houseId -> edge gateway status
        self.waiters: dict[str, asyncio.Future] = {}   # commandId -> future answered by /ack
        self.commands: dict[str, dict] = {}      # open commands: commandId -> {deviceId, expiresAt, kind, ...}
        self.dirty: set[str] = set()             # devices whose state changed: written to F4 within FLUSH_SEC
        self.seen: set[str] = set()              # devices with only a new lastSeen: written every SEEN_FLUSH_SEC
        self.last_seen_flush = 0.0
        self.listening_since = 0.0               # when F2 could hear every gateway (connected, logins ready)
        self.missed_told: dict[str, float] = {}  # deviceId -> when F3 was last told it is missing
        self._bg: set[asyncio.Task] = set()
        self._f3_slots = asyncio.Semaphore(4)
        self.tele_buf: list[dict] = []
        self.tele_last: dict[str, float] = {}
        self.provisioned_houses: set[str] = set()
        self.loaded = False                      # records read from F4 (an empty fleet is still loaded)

    # ---------- loading ----------

    async def load(self):
        """Mirror the records from F4. Devices stored as online get one heartbeat period of grace."""
        items = await self.f4.devices()
        now = self.clock()
        self.devices = {d["deviceId"]: d for d in items}
        self.last_hb = {d["deviceId"]: now for d in items if d["state"] in ("online", "degraded")}
        # spread the 5-minute telemetry samples over the period instead of storing 1,770 at once
        self.tele_last = {d["deviceId"]: now - random.uniform(0, settings.telemetry_every_sec) for d in items}
        self.loaded = True
        log.info("loaded %d devices", len(items))
        return len(items)

    def house(self, house_id: str) -> list[dict]:
        return sorted((d for d in self.devices.values() if d["houseId"] == house_id and d["state"] != "closed"),
                      key=lambda d: d["deviceId"])

    def get(self, device_id: str) -> dict:
        d = self.devices.get(device_id)
        if not d or d["state"] == "closed":
            raise Refused(404, "device not found")
        return d

    @staticmethod
    def topic(d: dict, suffix: str) -> str:
        return f"sn/{d['houseId']}/{d['deviceId']}/{suffix}"

    async def _emit(self, d: dict, **extra):
        data = {k: d.get(k) for k in ("deviceId", "houseId", "roomId", "state", "signalDbm", "lastSeen",
                                      "offlineSince", "appliedVersion", "applyState", "configVersion")}
        data.update(extra)
        try:
            await self.events.cache(d)
            await self.events.publish(f"evt:house:{d['houseId']}", "device.state", data)
        except Exception as e:  # live updates are best effort; the record is already stored
            log.warning("could not publish device.state: %s", e)

    # ---------- F2.1-F2.3 records ----------

    async def register(self, house_id: str, body: dict, actor: str | None) -> dict:
        t = body.get("type")
        if t not in TYPES:
            raise Refused(400, f"type must be one of {', '.join(TYPES)}")
        if not body.get("roomId"):
            raise Refused(400, "roomId is required")
        serial = body.get("serial") or f"SN-{uuid.uuid4().hex[:10].upper()}"
        if any(d.get("serial") == serial for d in self.devices.values()):
            raise Refused(409, "serial already used")
        did = "D-" + str(random.randint(3000, 99999))
        while did in self.devices:
            did = "D-" + str(random.randint(3000, 99999))
        key = secrets.token_urlsafe(18)
        rec = {"deviceId": did, "houseId": house_id, "roomId": body["roomId"], "type": t,
               "model": body.get("model") or f"SN-{t[:4].title()}-2", "serial": serial,
               "name": body.get("name") or t.replace("_", " ").title(), "state": "registered",
               "x": body.get("x", 0.5), "y": body.get("y", 0.5), "firmware": body.get("firmware", "1.5.0"),
               "signalDbm": None, "config": {}, "configVersion": 1, "appliedVersion": 1, "applyState": "applied",
               "mqttUsername": did, "keyHash": key_hash(key), "actor": actor}
        try:
            d = await self.f4.create(rec)
        except NeighborError as e:
            raise Refused(e.status, e.detail)
        self.devices[did] = d
        await self.bus.dynsec([{"command": "createClient", "username": did, "password": key,
                                "roles": [{"rolename": "device"}], "textname": f"{house_id} {d['name']}"}])
        # /provision: first config, sent once; the house's gateway adopts the device and starts its heartbeats
        await self.bus.publish(self.topic(d, "provision"),
                               {"deviceId": did, "type": t, "configVersion": 1, "config": {}}, qos=1)
        await self._emit(d)
        return {**d, "mqtt": {"host": settings.public_mqtt_host, "port": settings.public_mqtt_port,
                              "username": did, "key": key, "topicPrefix": f"sn/{house_id}/{did}"}}

    async def update(self, device_id: str, body: dict, actor: str | None) -> dict:
        d = self.get(device_id)
        allowed = {k: body[k] for k in ("name", "roomId", "x", "y", "type", "firmware") if k in body}
        if "type" in allowed and allowed["type"] not in TYPES:
            raise Refused(400, f"type must be one of {', '.join(TYPES)}")
        if body.get("targetFirmware"):
            allowed["targetFirmware"] = body["targetFirmware"]
        if not allowed:
            return d
        d = await self.f4.patch(device_id, {**allowed, "audit": "device.update", "actor": actor})
        self.devices[device_id] = {**self.devices[device_id], **d}
        if body.get("targetFirmware") and d["state"] != "offline":   # F2.11: tell the device about its target
            await self.command(device_id, "update", {"version": body["targetFirmware"]}, actor)
        return self.devices[device_id]

    async def close(self, device_id: str, reason: str | None, actor: str | None):
        d = self.get(device_id)
        if not reason or len(reason.strip()) < 3:
            raise Refused(400, "reason is required")
        await self.f4.patch(device_id, {"state": "closed", "closedReason": reason, "audit": "device.close",
                                        "actor": actor})
        await self.bus.dynsec([{"command": "deleteClient", "username": device_id}])     # revoke credentials
        await self.bus.publish(self.topic(d, "cmd"), {"commandId": f"C-{uuid.uuid4().hex[:8]}", "cmd": "stopStream",
                                                      "args": {"reason": "closed"}}, qos=1)
        self.devices[device_id] = {**d, "state": "closed"}
        self.last_hb.pop(device_id, None)
        await self.events.publish(f"evt:house:{d['houseId']}", "device.state",
                                  {"deviceId": device_id, "houseId": d["houseId"], "roomId": d["roomId"],
                                   "state": "removed"})

    # ---------- F2.8 heartbeats and the offline rule ----------

    async def heartbeat(self, device_id: str, p: dict):
        d = self.devices.get(device_id)
        if not d or d["state"] == "closed":
            return
        now = self.clock()
        self.last_hb[device_id] = now
        was = d["state"]
        sig = p.get("signalDbm", d.get("signalDbm"))
        d.update(signalDbm=sig, battery=p.get("battery", d.get("battery")), lastSeen=iso(now),
                 firmware=p.get("firmware") or d.get("firmware"))
        d["state"] = "degraded" if sig is not None and sig < DEGRADED_DBM else "online"
        if was != d["state"]:
            d["offlineSince"] = None
            self.missed_told.pop(device_id, None)
            self.dirty.add(device_id)
            await self._emit(d)
            if was in ("offline", "registered") and d.get("applyState") == "pending":
                await self._send_config(d)          # a pending version is delivered after reconnection
        else:
            self.seen.add(device_id)
        if now - self.tele_last.get(device_id, 0) >= settings.telemetry_every_sec:
            self.tele_last[device_id] = now
            self.tele_buf.append({"houseId": d["houseId"], "deviceId": device_id, "ts": iso(now), "signalDbm": sig,
                                  "battery": p.get("battery"), "cpu": p.get("cpu"), "firmware": p.get("firmware"),
                                  "configVersion": p.get("configVersion")})

    async def sweep(self):
        """Every few seconds: devices without a heartbeat for 3 periods go offline; old commands expire."""
        now = self.clock()
        limit = settings.missed_limit * settings.heartbeat_sec
        # Only judge silence while F2 can hear the gateways: not while its own broker link is down, and not until
        # three periods after it (re)connected and the gateway logins exist (a restart is not a mass outage).
        link = getattr(self.bus, "connected", None)
        hearing = link is None or link.is_set()
        if hearing and self.listening_since and now - self.listening_since > limit:
            for did, t in list(self.last_hb.items()):
                d = self.devices.get(did)
                if not d or d["state"] not in ("online", "degraded"):
                    continue
                if now - max(t, self.listening_since) > limit:
                    await self.mark_offline(d, since=t)
        for did, told in list(self.missed_told.items()):   # remind F3 while the device stays offline
            d = self.devices.get(did)
            if not d or d["state"] != "offline":
                self.missed_told.pop(did, None)
            elif now - told >= settings.missed_repeat_sec:
                self._tell_f3(d)
        for cid, c in list(self.commands.items()):
            if c["kind"] == "command" and c["attempts"] == 1 and now - c["sentAt"] > settings.ack_timeout_sec \
                    and now <= c["expiresAt"]:
                d = self.devices.get(c["deviceId"])          # no /ack within 30 s: send it once more
                if d and d["state"] in ("online", "degraded"):
                    c["attempts"] = 2
                    try:
                        await self.bus.publish(self.topic(d, "cmd"), c["msg"], qos=1)
                    except Exception as e:
                        log.info("resend of %s failed: %s", cid, e)
            if now > c["expiresAt"]:
                self.commands.pop(cid, None)
                fut = self.waiters.pop(cid, None)
                if fut and not fut.done():
                    fut.set_exception(asyncio.TimeoutError())
                if c["kind"] == "command":
                    await self._finish(cid, "expired", {"message": "no answer within 10 minutes"})

    async def mark_offline(self, d: dict, since: float):
        d["state"], d["offlineSince"] = "offline", iso(since)
        self.dirty.add(d["deviceId"])
        await self._emit(d)
        try:
            await self.events.publish("evt:device:missed", "device.missed",
                                      {"deviceId": d["deviceId"], "houseId": d["houseId"], "since": iso(since)})
        except Exception:
            pass
        self._tell_f3(d)                             # the alert monitor raises a warning when it lasts (F3.10)

    def _tell_f3(self, d: dict):
        """device.missed to F3 in the background (a few at a time), so the sweep never waits on it."""
        self.missed_told[d["deviceId"]] = self.clock()

        async def call():
            async with self._f3_slots:
                try:
                    await self.f3.device_missed(d["deviceId"], last_seen=d.get("lastSeen"),
                                                offline_since=d.get("offlineSince"),
                                                event_id=f"M-{d['deviceId']}-{int(self.clock())}")
                except (NeighborDown, NeighborError) as e:
                    log.info("alert monitor not told about %s: %s", d["deviceId"], e)
        t = asyncio.create_task(call())
        self._bg.add(t)
        t.add_done_callback(self._bg.discard)

    async def flush(self):
        """Write changed states and the telemetry samples to F4 in batches."""
        now = self.clock()
        if self.seen and now - self.last_seen_flush >= settings.seen_flush_sec:
            self.last_seen_flush = now
            self.dirty |= self.seen
            self.seen = set()
        if self.dirty:
            ids, self.dirty = self.dirty, set()
            self.seen -= ids
            items = [{"deviceId": i, **{k: self.devices[i].get(k) for k in
                                        ("state", "signalDbm", "battery", "lastSeen", "offlineSince", "firmware")}}
                     for i in ids if i in self.devices]
            try:
                await self.f4.patch_states(items)
            except Exception as e:
                self.dirty |= ids
                log.warning("state flush failed, will retry: %s", e)
        if self.tele_buf:
            buf, self.tele_buf = self.tele_buf, []
            try:
                await self.f4.telemetry(buf)
            except Exception as e:
                log.warning("telemetry flush failed, dropped %d samples: %s", len(buf), e)

    # ---------- F2.5 configuration ----------

    @staticmethod
    def validate_config(cfg: dict):
        audio = cfg.get("audio") if isinstance(cfg.get("audio"), dict) else {}
        sens = cfg.get("sensitivity", audio.get("sensitivity"))
        if sens is not None and not (isinstance(sens, int) and 1 <= sens <= 5):
            raise Refused(400, "sensitivity must be 1 to 5")
        if "sampleRate" in cfg and cfg["sampleRate"] not in SAMPLE_RATES:
            raise Refused(400, f"sampleRate must be one of {SAMPLE_RATES}")

    async def set_config(self, device_id: str, cfg: dict, actor: str | None) -> dict:
        d = self.get(device_id)
        self.validate_config(cfg)
        v = await self.f4.add_config(device_id, cfg, actor)
        d.update(configVersion=v["version"], applyState="pending", pendingConfig=cfg)
        if d["state"] in ("online", "degraded"):
            await self._send_config(d)
        await self._emit(d)
        return {"deviceId": device_id, "version": v["version"], "applyState": "pending",
                "delivery": "sent" if d["state"] in ("online", "degraded") else "when the device is back online"}

    async def _send_config(self, d: dict):
        cfg = d.get("pendingConfig")
        if cfg is None:
            hist = await self.f4.configs(d["deviceId"])
            pending = [c for c in hist if c["state"] == "pending"]
            if not pending:
                return
            cfg = pending[0]["config"]
        cid = f"C-{uuid.uuid4().hex[:8]}"
        self.commands[cid] = {"deviceId": d["deviceId"], "kind": "config", "version": d["configVersion"],
                              "expiresAt": self.clock() + settings.command_ttl_sec}
        await self.bus.publish(self.topic(d, "cmd"), {"commandId": cid, "cmd": "config", "version": d["configVersion"],
                                                      "config": cfg, "expiresAt": iso(self.commands[cid]["expiresAt"])},
                               qos=1)

    async def rollback(self, device_id: str, to_version: int, actor: str | None) -> dict:
        hist = await self.f4.configs(device_id)
        old = next((c for c in hist if c["version"] == to_version), None)
        if not old:
            raise Refused(404, f"version {to_version} not found")
        return await self.set_config(device_id, old["config"], actor)

    # ---------- F2.6 commands, F2.7 Wi-Fi test ----------

    async def command(self, device_id: str, cmd: str, args: dict | None, actor: str | None) -> dict:
        d = self.get(device_id)
        if cmd not in COMMANDS:
            raise Refused(400, f"cmd must be one of {', '.join(COMMANDS)}")
        if d["state"] not in ("online", "degraded"):
            raise Refused(409, "device is offline; commands are refused until it reconnects")
        if cmd == "update" and not (args or {}).get("version"):
            raise Refused(400, "update needs args.version")
        if cmd == "applyConfig":                     # send the wanted version again (no new version)
            if d.get("applyState") != "pending":
                raise Refused(409, "no pending configuration to apply")
            await self._send_config(d)
            return {"commandId": None, "status": "sent", "deviceId": device_id, "cmd": cmd}
        cid = f"C-{uuid.uuid4().hex[:8]}"
        rec = await self.f4.add_command({"commandId": cid, "deviceId": device_id, "cmd": cmd, "args": args or {},
                                         "actor": actor, "ttlSec": settings.command_ttl_sec})
        expires = self.clock() + settings.command_ttl_sec
        msg = {"commandId": cid, "cmd": cmd, "args": args or {}, "expiresAt": iso(expires)}
        self.commands[cid] = {"deviceId": device_id, "kind": "command", "expiresAt": expires, "msg": msg,
                              "sentAt": self.clock(), "attempts": 1}
        await self.bus.publish(self.topic(d, "cmd"), msg, qos=1)
        return {**rec, "attempts": 1}

    async def wifi_test(self, device_id: str, body: dict) -> dict:
        d = self.get(device_id)
        if d["state"] not in ("online", "degraded"):
            raise Refused(409, "device is offline")
        cid = f"C-{uuid.uuid4().hex[:8]}"
        fut = asyncio.get_running_loop().create_future()
        self.waiters[cid] = fut
        self.commands[cid] = {"deviceId": device_id, "kind": "wifi", "expiresAt": self.clock() + settings.wifi_timeout_sec}
        args = {k: body[k] for k in ("ssid", "secret") if body.get(k)}
        await self.bus.publish(self.topic(d, "cmd"), {"commandId": cid, "cmd": "wifi_test", "args": args}, qos=1)
        try:
            ack = await asyncio.wait_for(fut, settings.wifi_timeout_sec)
        except asyncio.TimeoutError:
            raise Refused(408, "the device did not answer")
        finally:
            self.waiters.pop(cid, None)
            self.commands.pop(cid, None)
        r = ack.get("result") or {}
        return {"deviceId": device_id, "ok": bool(ack.get("ok")), "signalDbm": r.get("signalDbm"),
                "latencyMs": r.get("latencyMs"), "message": r.get("message") or ("Connected" if ack.get("ok") else
                                                                                  "Could not connect"), "testId": cid}

    async def _finish(self, cid: str, status: str, result: dict | None):
        try:
            await self.f4.finish_command(cid, status, result)
        except Exception as e:
            log.warning("could not store result of %s: %s", cid, e)

    async def ack(self, device_id: str, p: dict):
        """/ack from a device: answers a command, a config version or a Wi-Fi test."""
        cid = p.get("commandId")
        c = self.commands.get(cid)
        if not c or c["deviceId"] != device_id:
            return                                    # unknown, expired or someone else's: ignored
        self.commands.pop(cid, None)
        fut = self.waiters.pop(cid, None)
        if fut and not fut.done():
            fut.set_result(p)
        d = self.devices.get(device_id)
        if c["kind"] == "command":
            await self._finish(cid, "done" if p.get("ok") else "failed", p.get("result") or {"error": p.get("error")})
            if d and p.get("ok") and p.get("result", {}).get("firmware"):
                d["firmware"] = p["result"]["firmware"]
                self.dirty.add(device_id)
        elif c["kind"] == "config" and d:
            v = c["version"]
            state = "applied" if p.get("ok") else "failed"
            try:
                await self.f4.config_state(device_id, v, state)
            except Exception as e:
                log.warning("could not store config %s v%s: %s", device_id, v, e)
            if v == d.get("configVersion"):
                d["applyState"] = state
                if state == "applied":
                    d["appliedVersion"] = v
                    d["config"] = d.pop("pendingConfig", d.get("config"))
            await self._emit(d, appliedVersion=d.get("appliedVersion"), applyState=d["applyState"])

    # ---------- F2.9 credentials, F2.10 gateway ----------

    async def rotate(self, device_id: str, actor: str | None) -> dict:
        d = self.get(device_id)
        key = secrets.token_urlsafe(18)
        # seeded devices may have no login yet: create it, else set the new password (old key stops working)
        await self.bus.dynsec([{"command": "createClient", "username": device_id, "password": key,
                                "roles": [{"rolename": "device"}]},
                               {"command": "setClientPassword", "username": device_id, "password": key}])
        await self.f4.patch(device_id, {"keyHash": key_hash(key), "mqttUsername": device_id,
                                        "audit": "device.credentials.rotate", "actor": actor})
        d["keyHash"] = key_hash(key)
        return {"deviceId": device_id, "username": device_id, "key": key,
                "note": "Shown once. The old key no longer works."}

    async def gateway_status(self, house_id: str, p: dict):
        self.gateways[house_id] = {"houseId": house_id, "state": p.get("state", "online"),
                                   "linkQuality": p.get("linkQuality"), "bufferedItems": p.get("bufferedItems", 0),
                                   "lastSync": iso(self.clock()), "firmware": p.get("firmware"),
                                   "devices": p.get("devices")}

    def gateway(self, house_id: str) -> dict:
        g = self.gateways.get(house_id)
        if not g:
            raise Refused(404, "no gateway has reported for this home")
        stale = self.clock() - (parse(g["lastSync"]) or 0) > settings.missed_limit * settings.heartbeat_sec
        return {**g, "state": "offline" if stale else g["state"]}

    async def provision_gateways(self):
        """One MQTT login and topic rule per house gateway (sn/{houseId}/#), for every house with devices."""
        houses = sorted({d["houseId"] for d in self.devices.values()} - self.provisioned_houses)
        done = 0
        for i in range(0, len(houses), 10):          # small batches: each new login costs the broker a hash
            batch = houses[i:i + 10]
            await self.bus.dynsec(self._gateway_cmds(batch))
            self.provisioned_houses |= set(batch)
            done += len(batch)
        return done

    @staticmethod
    def _gateway_cmds(houses: list[str]) -> list[dict]:
        cmds = []
        for h in houses:
            role = f"house-{h}"
            cmds += [{"command": "createRole", "rolename": role, "acls": [
                {"acltype": "publishClientSend", "topic": f"sn/{h}/#", "allow": True},
                {"acltype": "subscribePattern", "topic": f"sn/{h}/#", "allow": True},
                {"acltype": "subscribePattern", "topic": f"sim/control/{h}", "allow": True}]},
                {"command": "createClient", "username": f"gw-{h}", "password": gateway_key(h),
                 "roles": [{"rolename": role}], "textname": f"edge gateway {h}"}]
        return cmds

    # ---------- simulator support (clearly not part of the paper's API) ----------

    async def sim_state(self, device_id: str, state: str, offline_since: str | None) -> dict:
        """Demo control: offline stops the device's heartbeats in the simulator (and may back-date the start,
        to show the dashboard's 10-minute rule at once); online / degraded resumes them."""
        d = self.get(device_id)
        if state not in ("online", "offline", "degraded"):
            raise Refused(400, "state must be online, offline or degraded")
        await self.bus.publish(f"sim/control/{d['houseId']}", {"deviceId": device_id, "state": state}, qos=1)
        if state == "offline":
            self.last_hb.pop(device_id, None)
            await self.mark_offline(d, since=parse(offline_since) or self.clock())
        else:
            d["state"] = state
            d["offlineSince"] = None
            d["signalDbm"] = -86 if state == "degraded" else random.randint(-65, -45)
            d["lastSeen"] = iso(self.clock())
            self.last_hb[device_id] = self.clock()
            self.dirty.add(device_id)
            await self._emit(d)
        return d

    # ---------- MQTT entry point ----------

    async def on_message(self, topic: str, payload: bytes):
        parts = topic.split("/")
        if len(parts) != 4 or parts[0] != "sn":
            return
        _, house_id, who, suffix = parts
        try:
            p = json.loads(payload or b"{}")
        except ValueError:
            return
        d = self.devices.get(who)
        if who == "gateway":
            if suffix == "status":
                await self.gateway_status(house_id, p)
            return
        if not d or d["houseId"] != house_id:
            return                                     # topic does not match the device's own prefix
        if suffix == "telemetry":
            await self.heartbeat(who, p)
        elif suffix == "ack":
            await self.ack(who, p)
        elif suffix == "status" and p.get("state") == "offline":
            await self.mark_offline(d, since=self.last_hb.get(who, self.clock()))   # broker's last will
