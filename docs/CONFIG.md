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

  transit:
    enabled: true
    refresh_seconds: 20
    favorites:
      - id: meissnera-128-plaszow
        name: "128 — Meissnera → Zajezdnia Płaszów"
        route_short_name: "128"
        stop_name: "Meissnera"
        direction: "Zajezdnia Płaszów"
        stop_code: "590-04"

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

## Favorite transit departures

The optional `modules.transit` module downloads Kraków static GTFS and
GTFS-Realtime data from ZTP. It resolves configured favorites by line, stop,
and destination. When a matching vehicle position and route shape are available,
the arrival estimate is based on the vehicle's GPS progress along the shape and
the trip timetable. Otherwise it uses a trip update from GTFS-Realtime, then the
static timetable. The dashboard labels the source of each estimate. Keep this
module enabled only in the City Lab configuration if favorite stops should stay
off the public instance.

```yaml
modules:
  transit:
    enabled: true
    refresh_seconds: 20
    favorites:
      - id: meissnera-128-plaszow
        name: "128 — Meissnera → Zajezdnia Płaszów"
        route_short_name: "128"
        stop_name: "Meissnera"
        direction: "Zajezdnia Płaszów"
        stop_code: "590-04"
```

`stop_code` is optional. When provided, it selects a specific platform where
the GTFS feed includes stop codes.

`leave_early_minutes` controls when the dashboard shows a reminder to leave
for that favorite departure. It is the total lead time before the predicted
departure, including preparation, travel to the stop and a safety margin. It
defaults to 12 minutes and can be set per favorite.
`leave_reminder_window_minutes` sets how long the green “good moment to leave”
message is shown before the reminder changes to a light red “bus is leaving”
warning. It defaults to 2 minutes, so the City Lab example shows the green
message between 14 and 12 minutes before the predicted departure.
`leave_reminder_cutoff_minutes` defaults to 9 minutes and marks the start of
the final red “Ucieknie” alert, which remains visible until the predicted
departure. `leave_luck_window_minutes` controls the yellow “Test your luck”
interval immediately above that cutoff and defaults to 2 minutes. In the City
Lab example, “Dobry moment na wyjście” appears from 14 to 12 minutes, there is
no alert from 12 to 11, “Test your luck” appears from 11 to 9, then “Ucieknie”
from 9 minutes until the bus departs. After the predicted departure, the alert
disappears.

Show the configured departures from the CLI with `outpost transit departures`.
The same data is available to the dashboard from
`/api/v1/local/transit/departures` when the module is enabled.

`storage.backup_max_age_days` controls when `outpost status` reports an
existing backup as stale. It defaults to 7 days and must be a positive integer.
`storage.min_free_disk_mb` sets the minimum free space required on the
filesystem that contains the database. It defaults to 1024 MiB.
