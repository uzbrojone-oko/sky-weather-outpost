# Sky Weather Outpost

Sky Weather Outpost is a configurable local outpost hub for collecting, normalizing, storing and exposing telemetry, environmental sensor data, node health and future sky/media observations.

The first target is a small City Lab MVP: read temperature and humidity from one known `rtl_433` sensor, store normalized measurements in SQLite, expose a simple API, and render a one-page dashboard.

The long-term direction is wider: weather stations, all-sky media, node health, astro telemetry, garden sensors, lightning detection, NAS archiving, energy/PV and EV telemetry, Home Assistant/smart-home integration, optional observability integrations and future distributed agents.

## Sky / Weather / Outpost

The project name is also its scope model:

- **Sky** — sky and astronomy observations: all-sky imaging, astro telemetry, cloud information, observation readiness, Astro Score and related media.
- **Weather** — local environment: temperature, humidity, wind, rain, dew conditions, lightning, garden/environment sensors and historical weather data.
- **Outpost** — the installation itself: nodes and computers, service health, storage, backup, network and web availability, TLS status, NAS, energy/PV, EV charging and selected smart-home/site infrastructure.

`Outpost` is not a miscellaneous bucket. It represents the physical site as an autonomous technical installation. The hub should be able to answer both "what is happening outside?" and "is the outpost itself healthy?" while keeping automation/control responsibilities separate from the generic telemetry core.

## Core principles

- Build small, design wide.
- The core is a generic local hub, not a weather-only app.
- Every installation is autonomous and configured by site/node/device definitions.
- Raw input is preserved separately from normalized measurements.
- Public and internal APIs are separated.
- Logging, health checks, and system status are first-class features.
- Media files are stored as files and indexed in the database.
- NAS is for backup and selected archive, not the active database.
- Native/systemd is the first deployment target; Docker/Kubernetes readiness should not be blocked by design.
- Future integrations should extend the generic model rather than add vendor-specific concepts to the core.

## MVP v0.1

City Lab only:

- `Bresser-3CH` sensor via `rtl_433` JSON/JSONL.
- Temperature and humidity.
- SQLite storage.
- `raw_events`, `measurements`, `devices`, `nodes`, `system_events`.
- `/api/v1/public/current`.
- `/api/v1/internal/health`.
- One-page dashboard.
- Structured logging.

## Zigbee2MQTT ingest

The Core Bunker can ingest configured Zigbee2MQTT devices from a local MQTT
broker. Configure the broker under `modules.zigbee2mqtt` and give each device
its Zigbee2MQTT `friendly_name`; sensor readings are normalized and stored in
the same SQLite pipeline as RTL-433. Home devices should use `public: false`
until their dashboard visibility is intentionally configured.

Run the foreground ingester with:

```bash
outpost zigbee2mqtt ingest --config "$HOME/.config/sky-weather-outpost/core-bunker.yaml"
```

Preview a payload locally without an MQTT broker or database write:

```bash
outpost zigbee2mqtt preview --config config/examples/core-bunker.yaml \
  --topic zigbee2mqtt/living-room \
  --payload '{"temperature": 21.5, "humidity": 48, "battery": 92, "linkquality": 145}'
```

City Lab can also show configured favorite Kraków departures in its dashboard
and CLI. The first example favorite is line 128 from Meissnera toward Zajezdnia
Płaszów; configure it under `modules.transit` in `config/examples/city-lab.yaml`.
Check it with:

```bash
outpost transit departures
```

## Development setup

On Debian/Ubuntu, install the required development packages:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git
```

Clone the repository and create a virtual environment:

```bash
git clone https://github.com/uzbrojone-oko/sky-weather-outpost.git
cd sky-weather-outpost

python3 -m venv .venv
source .venv/bin/activate
```

Install Sky Weather Outpost in editable mode with development dependencies:

```bash
python -m pip install -e ".[dev]"
```

Run the test suite:

```bash
pytest -v
```

Validate the example City Lab configuration:

```bash
outpost config validate config/examples/city-lab.yaml
```

Expected output:

```text
Configuration valid
site: city-lab
node: city-lab-core
```

## Planned command shape

```bash
outpost server --config config/examples/city-lab.yaml
outpost rtl433 replay --config config/examples/city-lab.yaml --input tests/fixtures/rtl433-bresser-sample.jsonl
outpost health --config config/examples/city-lab.yaml
outpost migrate --config config/examples/city-lab.yaml
outpost backup --config config/examples/city-lab.yaml
```

Replay writes to the database selected by the supplied config. Use a test config with a separate SQLite path to avoid adding sample readings to the live database.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [MVP](docs/MVP.md)
- [Tech stack](docs/TECH_STACK.md)
- [Configuration](docs/CONFIG.md)
- [Requirements](docs/REQUIREMENTS.md)
- [Runbook](docs/RUNBOOK.md)
- [Security](docs/SECURITY.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Handbook](docs/HANDBOOK.md)
- [Copilot instructions](copilot-instructions.md)
- [Changelog](docs/CHANGELOG.md)
