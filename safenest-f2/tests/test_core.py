"""Unit tests of the device manager's rules (paper section III) with a fake clock and fake neighbors."""
import asyncio
import json

import pytest

from app import core
from app.config import settings
from app.core import DeviceManager, Refused
from app.neighbors import NeighborError


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


class FakeF4:
    def __init__(self, devices):
        self.devs = {d["deviceId"]: d for d in devices}
        self.cfgs, self.cmds, self.states, self.tele, self.patches = {}, {}, [], [], []

    async def devices(self, house_ids=None, include_closed=False):
        return [dict(d) for d in self.devs.values()]

    async def create(self, body):
        if any(d.get("serial") == body.get("serial") for d in self.devs.values()):
            raise NeighborError(409, "serial already used")
        d = {k: v for k, v in body.items() if k != "actor"}
        self.devs[d["deviceId"]] = d
        return dict(d)

    async def patch(self, device_id, body):
        self.patches.append((device_id, body))
        self.devs[device_id].update({k: v for k, v in body.items() if k not in ("audit", "actor")})
        return dict(self.devs[device_id])

    async def patch_states(self, items):
        self.states += items

    async def add_config(self, device_id, config, actor):
        v = len([k for k in self.cfgs if k[0] == device_id]) + 2
        self.cfgs[(device_id, v)] = {"deviceId": device_id, "version": v, "config": config, "state": "pending"}
        return self.cfgs[(device_id, v)]

    async def configs(self, device_id):
        return sorted((c for (d, _), c in self.cfgs.items() if d == device_id), key=lambda c: -c["version"])

    async def config_state(self, device_id, version, state):
        self.cfgs[(device_id, version)]["state"] = state

    async def add_command(self, body):
        self.cmds[body["commandId"]] = {**body, "status": "sent"}
        return self.cmds[body["commandId"]]

    async def finish_command(self, cid, status, result):
        self.cmds[cid].update(status=status, result=result)

    async def telemetry(self, items):
        self.tele += items


class FakeF3:
    def __init__(self):
        self.missed = []

    async def device_missed(self, device_id, last_seen=None, offline_since=None, event_id=None):
        self.missed.append(device_id)
        self.since = offline_since


class FakeEvents:
    def __init__(self):
        self.sent = []

    async def cache(self, d):
        pass

    async def publish(self, channel, type_, data):
        self.sent.append((channel, type_, data))


class FakeBus:
    def __init__(self):
        self.out, self.admin = [], []

    async def publish(self, topic, payload, qos=1):
        self.out.append((topic, payload))

    async def dynsec(self, commands):
        self.admin += commands


def dev(did="D-1", house="H-1", state="online", **kw):
    return {"deviceId": did, "houseId": house, "roomId": "R-1", "type": "microphone", "name": "Mic", "state": state,
            "signalDbm": -50, "configVersion": 1, "appliedVersion": 1, "applyState": "applied", "serial": f"S-{did}",
            **kw}


@pytest.fixture
def m():
    async def make(*devices):
        clock = Clock()
        mgr = DeviceManager(FakeF4(list(devices) or [dev()]), FakeF3(), FakeEvents(), FakeBus(), clock=clock)
        await mgr.load()
        mgr.listening_since = clock.t
        return mgr, clock
    return make


def states(mgr, type_="device.state"):
    return [d for _, t, d in mgr.events.sent if t == type_]


async def test_offline_after_three_missed_heartbeats(m):
    mgr, clock = await m()
    limit = settings.missed_limit * settings.heartbeat_sec
    clock.t += limit - 1
    await mgr.sweep()
    assert mgr.devices["D-1"]["state"] == "online"            # 2.9 periods: still fine
    clock.t += 2
    await mgr.sweep()
    d = mgr.devices["D-1"]
    assert d["state"] == "offline" and d["offlineSince"] is not None
    assert states(mgr)[-1]["state"] == "offline"                # told to the dashboard (evt:house)
    assert ("evt:device:missed" in [c for c, _, _ in mgr.events.sent])
    await asyncio.sleep(0)                                      # F3 is told in the background
    assert mgr.f3.missed == ["D-1"]                             # and to the alert monitor
    await mgr.flush()
    assert mgr.f4.states[-1]["state"] == "offline"              # stored in F4


async def test_heartbeat_keeps_online_and_weak_signal_is_degraded(m):
    mgr, clock = await m()
    for _ in range(5):
        clock.t += settings.heartbeat_sec
        await mgr.heartbeat("D-1", {"signalDbm": -55})
        await mgr.sweep()
    assert mgr.devices["D-1"]["state"] == "online"
    await mgr.heartbeat("D-1", {"signalDbm": -86})
    assert mgr.devices["D-1"]["state"] == "degraded"


async def test_config_is_pending_until_ack_then_applied(m):
    mgr, _ = await m()
    r = await mgr.set_config("D-1", {"audio": {"sensitivity": 4}}, "maria")
    assert r == {"deviceId": "D-1", "version": 2, "applyState": "pending", "delivery": "sent"}
    topic, cmd = mgr.bus.out[-1]
    assert topic == "sn/H-1/D-1/cmd" and cmd["cmd"] == "config" and cmd["version"] == 2
    assert mgr.devices["D-1"]["applyState"] == "pending"
    await mgr.ack("D-1", {"commandId": cmd["commandId"], "ok": True})
    d = mgr.devices["D-1"]
    assert (d["applyState"], d["appliedVersion"]) == ("applied", 2)
    assert mgr.f4.cfgs[("D-1", 2)]["state"] == "applied"
    assert states(mgr)[-1]["applyState"] == "applied"          # the dashboard marks the room Applied


async def test_offline_device_gets_its_pending_config_when_back(m):
    mgr, _ = await m(dev(state="offline"))
    r = await mgr.set_config("D-1", {"sensitivity": 2}, "dev")
    assert r["delivery"] == "when the device is back online"
    assert not [t for t, _ in mgr.bus.out if t.endswith("/cmd")]
    await mgr.heartbeat("D-1", {"signalDbm": -50})               # reconnects
    assert mgr.devices["D-1"]["state"] == "online"
    assert mgr.bus.out[-1][1]["cmd"] == "config"


async def test_invalid_config_is_refused(m):
    mgr, _ = await m()
    with pytest.raises(Refused) as e:
        await mgr.set_config("D-1", {"sensitivity": 9}, None)
    assert e.value.status == 400
    with pytest.raises(Refused):
        await mgr.set_config("D-1", {"sampleRate": 12345}, None)


async def test_commands_refused_offline_and_expire_after_ten_minutes(m):
    mgr, clock = await m(dev(), dev("D-2", state="offline"))
    with pytest.raises(Refused) as e:
        await mgr.command("D-2", "reboot", None, "dev")
    assert e.value.status == 409
    with pytest.raises(Refused):
        await mgr.command("D-1", "format_disk", None, "dev")
    with pytest.raises(Refused):
        await mgr.command("D-1", "update", {}, "dev")           # update needs a version
    with pytest.raises(Refused) as e:
        await mgr.command("D-1", "applyConfig", None, "dev")    # nothing pending
    assert e.value.status == 409
    rec = await mgr.command("D-1", "reboot", None, "dev")
    cid = rec["commandId"]
    assert mgr.bus.out[-1][1]["expiresAt"]                      # the device can check the expiry itself
    clock.t += settings.command_ttl_sec + 1
    await mgr.heartbeat("D-1", {})
    await mgr.sweep()
    assert mgr.f4.cmds[cid]["status"] == "expired"
    await mgr.ack("D-1", {"commandId": cid, "ok": True})        # a late answer changes nothing
    assert mgr.f4.cmds[cid]["status"] == "expired"


async def test_ack_from_another_device_is_ignored(m):
    mgr, _ = await m(dev(), dev("D-2"))
    rec = await mgr.command("D-1", "reboot", None, "dev")
    await mgr.ack("D-2", {"commandId": rec["commandId"], "ok": True})
    assert mgr.f4.cmds[rec["commandId"]]["status"] == "sent"
    await mgr.ack("D-1", {"commandId": rec["commandId"], "ok": True})
    assert mgr.f4.cmds[rec["commandId"]]["status"] == "done"


async def test_wifi_test_answer_and_timeout(m, monkeypatch):
    mgr, _ = await m()

    async def answer():
        await asyncio.sleep(0.05)
        cid = mgr.bus.out[-1][1]["commandId"]
        await mgr.ack("D-1", {"commandId": cid, "ok": True, "result": {"signalDbm": -51, "latencyMs": 22}})
    asyncio.create_task(answer())
    r = await mgr.wifi_test("D-1", {})
    assert (r["ok"], r["signalDbm"], r["latencyMs"]) == (True, -51, 22)
    monkeypatch.setattr(settings, "wifi_timeout_sec", 0.1)
    with pytest.raises(Refused) as e:
        await mgr.wifi_test("D-1", {})
    assert e.value.status == 408


async def test_register_gives_own_credentials_and_topic(m):
    mgr, _ = await m()
    r = await mgr.register("H-1", {"type": "camera", "roomId": "R-1", "serial": "CAM-9"}, "dev")
    assert r["mqtt"]["topicPrefix"] == f"sn/H-1/{r['deviceId']}" and r["mqtt"]["username"] == r["deviceId"]
    assert r["state"] == "registered"
    create = [c for c in mgr.bus.admin if c["command"] == "createClient"][-1]
    assert create["roles"] == [{"rolename": "device"}] and create["password"] == r["mqtt"]["key"]
    assert mgr.f4.devs[r["deviceId"]]["keyHash"] == core.key_hash(r["mqtt"]["key"])   # only the hash is stored
    assert mgr.bus.out[-1][0].endswith("/provision")
    with pytest.raises(Refused) as e:
        await mgr.register("H-1", {"type": "camera", "roomId": "R-1", "serial": "CAM-9"}, "dev")
    assert e.value.status == 409
    with pytest.raises(Refused):
        await mgr.register("H-1", {"type": "toaster", "roomId": "R-1"}, "dev")


async def test_close_revokes_credentials_and_needs_a_reason(m):
    mgr, _ = await m()
    with pytest.raises(Refused):
        await mgr.close("D-1", "", "dev")
    await mgr.close("D-1", "replaced by a new unit", "dev")
    assert {"command": "deleteClient", "username": "D-1"} in mgr.bus.admin
    assert states(mgr)[-1]["state"] == "removed"
    await mgr.heartbeat("D-1", {"signalDbm": -40})              # a closed device's messages are ignored
    assert mgr.devices["D-1"]["state"] == "closed"
    with pytest.raises(Refused):
        mgr.get("D-1")


async def test_rotate_sets_a_new_key(m):
    mgr, _ = await m()
    r = await mgr.rotate("D-1", "dev")
    cmds = {c["command"]: c for c in mgr.bus.admin}
    assert cmds["setClientPassword"]["password"] == r["key"]
    assert mgr.f4.devs["D-1"]["keyHash"] == core.key_hash(r["key"])


async def test_topic_must_match_the_devices_own_house(m):
    mgr, _ = await m()
    await mgr.on_message("sn/H-2/D-1/telemetry", json.dumps({"signalDbm": -88}).encode())   # wrong house
    assert mgr.devices["D-1"]["signalDbm"] == -50
    await mgr.on_message("sn/H-1/D-1/telemetry", json.dumps({"signalDbm": -60}).encode())
    assert mgr.devices["D-1"]["signalDbm"] == -60


async def test_gateways_get_one_login_and_rule_per_house(m):
    mgr, _ = await m(dev(), dev("D-2", house="H-2"))
    assert await mgr.provision_gateways() == 2
    roles = {c["rolename"]: c for c in mgr.bus.admin if c["command"] == "createRole"}
    assert [a["topic"] for a in roles["house-H-1"]["acls"]][:2] == ["sn/H-1/#", "sn/H-1/#"]
    assert await mgr.provision_gateways() == 0                  # idempotent


async def test_gateway_logins_go_in_small_batches(m):
    mgr, _ = await m(*[dev(f"D-{i}", house=f"H-{1000 + i}") for i in range(25)])
    sent = []

    async def dynsec(cmds):
        sent.append(len(cmds))
    mgr.bus.dynsec = dynsec
    assert await mgr.provision_gateways() == 25
    assert sent == [20, 20, 10]                                 # 10 houses (2 commands each) per message


async def test_telemetry_is_sampled_and_flushed(m):
    mgr, clock = await m()
    for _ in range(int(settings.telemetry_every_sec // settings.heartbeat_sec)):   # one 5-minute period
        clock.t += settings.heartbeat_sec
        await mgr.heartbeat("D-1", {"signalDbm": -50, "battery": 80})
    await mgr.flush()
    assert len(mgr.f4.tele) == 1                                # one sample per 5 minutes, not every beat
    assert mgr.f4.tele[0]["deviceId"] == "D-1"


async def test_no_mass_offline_until_f2_can_hear_the_gateways(m):
    mgr, clock = await m()
    mgr.listening_since = 0.0                                   # logins not ready yet (restart)
    clock.t += 10 * settings.heartbeat_sec
    await mgr.sweep()
    assert mgr.devices["D-1"]["state"] == "online"
    mgr.listening_since = clock.t                               # ready now: a full grace period starts
    clock.t += settings.missed_limit * settings.heartbeat_sec - 1
    await mgr.sweep()
    assert mgr.devices["D-1"]["state"] == "online"
    clock.t += 2
    await mgr.sweep()
    assert mgr.devices["D-1"]["state"] == "offline"


async def test_f3_gets_offline_since_and_reminders_while_offline(m):
    mgr, clock = await m()
    clock.t += settings.missed_limit * settings.heartbeat_sec + 1
    await mgr.sweep()
    await asyncio.sleep(0)
    assert mgr.f3.missed == ["D-1"] and mgr.f3.since == mgr.devices["D-1"]["offlineSince"]
    clock.t += settings.missed_repeat_sec
    await mgr.sweep()
    await asyncio.sleep(0)
    assert mgr.f3.missed == ["D-1", "D-1"]                      # F3 counts its own 10 minutes from offlineSince
    await mgr.heartbeat("D-1", {"signalDbm": -50})              # back: no more reminders
    clock.t += settings.missed_repeat_sec
    await mgr.sweep()
    await asyncio.sleep(0)
    assert len(mgr.f3.missed) == 2


async def test_heartbeats_alone_are_written_to_f4_rarely(m):
    mgr, clock = await m()
    mgr.last_seen_flush = clock.t
    clock.t += settings.heartbeat_sec
    await mgr.heartbeat("D-1", {"signalDbm": -50})              # no state change: lastSeen only
    await mgr.flush()
    assert mgr.f4.states == []
    clock.t += settings.seen_flush_sec
    await mgr.flush()
    assert [i["deviceId"] for i in mgr.f4.states] == ["D-1"]


async def test_command_without_answer_is_sent_once_more_after_30_s(m):
    mgr, clock = await m()
    rec = await mgr.command("D-1", "reboot", None, "dev")
    sent = [p for t, p in mgr.bus.out if p.get("commandId") == rec["commandId"]]
    assert len(sent) == 1
    clock.t += settings.ack_timeout_sec + 1
    await mgr.heartbeat("D-1", {})
    await mgr.sweep()
    await mgr.sweep()
    sent = [p for t, p in mgr.bus.out if p.get("commandId") == rec["commandId"]]
    assert len(sent) == 2 and mgr.commands[rec["commandId"]]["attempts"] == 2   # once more, not every sweep
