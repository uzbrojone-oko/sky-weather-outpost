# Configuration

Configuration is YAML. Ingest/data payloads are JSON.

Each installation should be configured by site, node, enabled modules, devices, storage, API and dashboard settings.

Secrets must not be committed to git. Use environment variables or a local secrets file outside the repository.

## Example: City Lab

```yaml
site:
  id: city-lab
  name: "Kraków, Ugorek, PL"
  type: lab
  timezone: Europe/Warsaw

node:
  id: city-lab-core
  name: "City Lab"
  role: hub

modules:
  rtl433:
    enabled: true
    mode: jsonl_replay
    replay_path: ./data/raw_data/rtl433-live.jsonl

  system_metrics:
    enabled: true
    interval_seconds: 60

storage:
  sqlite_path: ./data/outpost.sqlite
  backup_max_age_days: 7
  min_free_disk_mb: 1024

logging:
  level: INFO
  mode: stdout_json

api:
  host: 127.0.0.1
  port: 8000
  public_enabled: true
  internal_enabled: true

devices:
  - key: rtl433:Bresser-3CH:1:241
    name: "Bresser"
    type: weather_sensor
    public: true
    match:
      source: rtl433
      model: Bresser-3CH
      id: 241
      channel: 1
    metrics:
      - temperature
      - humidity

dashboard:
  cards:
    - current_weather
    - system_status
```

## Example: Core Bunker

```yaml
site:
  id: core-bunker
  name: "Core Bunker"
  type: field
  timezone: Europe/Warsaw

node:
  id: core-bunker-core
  role: hub

modules:
  rtl433:
    enabled: false
    mode: jsonl_replay

  zigbee2mqtt:
    enabled: false
    host: 127.0.0.1
    port: 1883
    topic_prefix: zigbee2mqtt

  system_metrics:
    enabled: true
    interval_seconds: 60

storage:
  sqlite_path: /var/lib/sky-weather-outpost/outpost.sqlite
  backup_max_age_days: 7
  min_free_disk_mb: 1024

api:
  host: 127.0.0.1
  port: 8000
  public_enabled: true
  internal_enabled: true

devices: []

dashboard:
  cards:
    - current_weather
    - wind_rain
    - allsky_latest
    - top_night
    - system_status
```

## Zigbee2MQTT devices

Zigbee2MQTT connects to the configured MQTT broker. Only device friendly names
declared in `devices` are ingested; bridge messages and unknown devices are
ignored. Keep home devices private with `public: false`.

```yaml
modules:
  zigbee2mqtt:
    enabled: true
    host: 127.0.0.1
    port: 1883
    topic_prefix: zigbee2mqtt
    username: outpost
    password_env: OUTPOST_MQTT_PASSWORD
    keepalive_seconds: 60
    qos: 0

devices:
  - key: zigbee2mqtt:living-room
    name: "Living room"
    type: weather_sensor
    public: false
    match:
      source: zigbee2mqtt
      friendly_name: living-room
    metrics:
      - temperature
      - humidity
      - battery
      - linkquality
      - battery_ok
```

Set `OUTPOST_MQTT_PASSWORD` in the service environment rather than putting the
password in YAML. The adapter stores temperature in °C, humidity and battery
in percent, link quality as `lqi`, and `battery_low` as the existing boolean
`battery_ok` metric. If Zigbee2MQTT supplies `last_seen`, it is used as the
measurement timestamp; otherwise Outpost records the receive time.

Before a device is configured or a broker is available, preview a sample
payload without connecting or writing to SQLite:

```bash
outpost zigbee2mqtt preview \
  --topic zigbee2mqtt/living-room \
  --payload '{"temperature": 21.5, "humidity": 48, "battery": 92, "linkquality": 145}'
```

The preview reports if the topic's friendly name is not yet declared in the
selected config.

`storage.backup_max_age_days` controls when `outpost status` reports an
existing backup as stale. It defaults to 7 days and must be a positive integer.
`storage.min_free_disk_mb` sets the minimum free space required on the
filesystem that contains the database. It defaults to 1024 MiB.
