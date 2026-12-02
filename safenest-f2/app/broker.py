"""The device manager's connection to the MQTT broker (Mosquitto with the dynamic-security plugin).

- subscribes to every house's device topics: sn/+/+/telemetry, /ack, /status (QoS 1 for ack, 0 for heartbeats);
- publishes /cmd and /provision to one device's topic (QoS 1);
- manages device logins and topic rules through the broker's admin API ($CONTROL/dynamic-security/v1): one login per
  device limited to sn/{houseId}/{deviceId}/# (rule sn/+/%u/#), one per house gateway limited to sn/{houseId}/#.
"""
import asyncio
import json
import logging

import aiomqtt

from app.config import settings
from app.neighbors import NeighborDown

log = logging.getLogger("f2.mqtt")
CONTROL = "$CONTROL/dynamic-security/v1"

SETUP = [
    # the service account (admin) may also publish commands to devices and simulator controls
    {"command": "addRoleACL", "rolename": "admin", "acltype": "publishClientSend", "topic": "sn/#", "allow": True},
    {"command": "addRoleACL", "rolename": "admin", "acltype": "publishClientSend", "topic": "sim/#", "allow": True},
    # a device may use only the topics under its own prefix: %u is its username (= deviceId)
    {"command": "createRole", "rolename": "device", "acls": [
        {"acltype": "publishClientSend", "topic": "sn/+/%u/#", "allow": True},
        {"acltype": "subscribePattern", "topic": "sn/+/%u/#", "allow": True}]},
]


class Bus:
    def __init__(self):
        self.client: aiomqtt.Client | None = None
        self.connected = asyncio.Event()
        self.handler = None
        self.on_connect = None

    async def publish(self, topic: str, payload: dict, qos: int = 1, timeout: float = 10):
        if not self.connected.is_set() or self.client is None:
            raise NeighborDown("MQTT broker not connected")
        try:
            await self.client.publish(topic, json.dumps(payload), qos=qos, timeout=timeout)
        except aiomqtt.MqttError as e:
            raise NeighborDown(f"MQTT publish failed: {e}") from e

    async def dynsec(self, commands: list[dict]):
        """Send admin commands; errors such as 'already exists' are expected on restarts and ignored."""
        # the broker hashes every new password, which is slow on a small CPU: allow it time to answer
        await self.publish(CONTROL, {"commands": commands}, qos=1, timeout=60)

    async def run(self):
        """Connect, set up, subscribe and dispatch; reconnect with back-off when the link breaks."""
        delay = 1
        while True:
            try:
                async with aiomqtt.Client(settings.mqtt_host, settings.mqtt_port, identifier="f2-device-manager",
                                          username=settings.mqtt_admin_user, password=settings.mqtt_admin_password,
                                          keepalive=30) as c:
                    self.client = c
                    await c.subscribe([("sn/+/+/telemetry", 0), ("sn/+/+/ack", 1), ("sn/+/+/status", 1),
                                       (f"{CONTROL}/response", 1)])
                    self.connected.set()
                    delay = 1
                    await self.dynsec(SETUP)
                    if self.on_connect:
                        await self.on_connect()
                    log.info("connected to MQTT %s:%s", settings.mqtt_host, settings.mqtt_port)
                    async for m in c.messages:
                        t = str(m.topic)
                        if t.startswith(CONTROL):
                            self._log_control(m.payload)
                            continue
                        if self.handler:
                            try:
                                await self.handler(t, m.payload)
                            except Exception:
                                log.exception("message on %s failed", t)
            except (aiomqtt.MqttError, NeighborDown) as e:
                log.warning("MQTT link lost (%s); retrying in %ss", e, delay)
            except Exception:
                log.exception("MQTT loop failed; retrying in %ss", delay)
            finally:
                self.connected.clear()
                self.client = None
            await asyncio.sleep(delay)
            delay = min(delay * 2, 15)

    @staticmethod
    def _log_control(payload: bytes):
        try:
            for r in json.loads(payload).get("responses", []):
                if r.get("error") and "already exists" not in r["error"] and "not found" not in r["error"]:
                    log.warning("broker admin %s: %s", r.get("command"), r["error"])
        except ValueError:
            pass
