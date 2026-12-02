#!/bin/sh
# First start: create the dynamic-security file with the admin account the device manager uses.
set -e
if [ ! -f /mosquitto/data/dynamic-security.json ]; then
  mosquitto_ctrl dynsec init /mosquitto/data/dynamic-security.json "${MQTT_ADMIN_USER:-admin}" "${MQTT_ADMIN_PASSWORD:-change-me-mqtt}"
  chown mosquitto:mosquitto /mosquitto/data/dynamic-security.json
fi
exec mosquitto -c /mosquitto/config/mosquitto.conf
