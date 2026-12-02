"""Settings from the environment (12-factor). Defaults suit `docker compose` on one machine."""
import os


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


class Settings:
    f4_url = _env("F4_URL", "http://f4:8004/api/v1")
    f3_url = _env("F3_URL", "http://f3:8000")
    redis_url = _env("REDIS_URL", "redis://redis:6379/0")
    jwt_secret = _env("JWT_SECRET", "change-me-in-production")
    mqtt_host = _env("MQTT_HOST", "mosquitto")
    mqtt_port = int(_env("MQTT_PORT", "1883"))
    mqtt_admin_user = _env("MQTT_ADMIN_USER", "admin")
    mqtt_admin_password = _env("MQTT_ADMIN_PASSWORD", "change-me-mqtt")
    # Address a real device would be given (paper: mqtt over TLS on 8883). In the demo the broker is internal only.
    public_mqtt_host = _env("PUBLIC_MQTT_HOST", "mqtt.safenest.example")
    public_mqtt_port = int(_env("PUBLIC_MQTT_PORT", "8883"))
    # Edge gateways (one per house) are provisioned with a key derived from this factory secret (F2.10).
    gateway_secret = _env("GATEWAY_SECRET", "change-me-gateway")
    heartbeat_sec = float(_env("HEARTBEAT_SEC", "30"))      # Table 29: /telemetry every 30 s
    missed_limit = int(_env("MISSED_LIMIT", "3"))            # F2.8: offline after 3 missed heartbeats
    command_ttl_sec = int(_env("COMMAND_TTL_SEC", "600"))    # a command expires after 10 minutes
    ack_timeout_sec = float(_env("ACK_TIMEOUT_SEC", "30"))   # the device must answer on /ack within 30 s
    wifi_timeout_sec = float(_env("WIFI_TIMEOUT_SEC", "8"))  # V11 answers 408 when the device does not answer
    flush_sec = float(_env("FLUSH_SEC", "15"))               # batch writes of state to F4
    seen_flush_sec = float(_env("SEEN_FLUSH_SEC", "300"))    # lastSeen-only updates (every heartbeat) to F4
    missed_repeat_sec = float(_env("MISSED_REPEAT_SEC", "60"))   # remind F3 while a device stays offline
    telemetry_every_sec = float(_env("TELEMETRY_EVERY_SEC", "300"))  # one stored telemetry sample per device per 5 min


settings = Settings()
