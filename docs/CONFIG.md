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
    enabled: true
    mode: mqtt
    mqtt_topic: rtl_433/+/events

  system_metrics:
    enabled: true
    interval_seconds: 60

  allsky:
    enabled: false

storage:
  sqlite_path: /var/lib/sky-weather-outpost/outpost.sqlite
  backup_max_age_days: 7
  min_free_disk_mb: 1024

archive:
  nas_enabled: true
  path: /mnt/nas/outpost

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

`storage.backup_max_age_days` controls when `outpost status` reports an
existing backup as stale. It defaults to 7 days and must be a positive integer.
`storage.min_free_disk_mb` sets the minimum free space required on the
filesystem that contains the database. It defaults to 1024 MiB.
