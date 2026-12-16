# Runbook

Operational notes for running and debugging Sky Weather Outpost.

## Run as systemd services

Install and start both services:

```bash
sudo install -m 644 deploy/systemd/sky-weather-outpost-ingest.service /etc/systemd/system/
sudo install -m 644 deploy/systemd/sky-weather-outpost-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now sky-weather-outpost-ingest.service sky-weather-outpost-api.service
```

Check status:

```bash
sudo systemctl status sky-weather-outpost-ingest.service
sudo systemctl status sky-weather-outpost-api.service
```

Read recent logs or follow them live:

```bash
sudo journalctl -u sky-weather-outpost-ingest.service -n 50 --no-pager
sudo journalctl -u sky-weather-outpost-api.service -n 50 --no-pager
sudo journalctl -u sky-weather-outpost-ingest.service -f
sudo journalctl -u sky-weather-outpost-api.service -f
```

After updating code or service files, reload systemd and restart the app:

```bash
sudo systemctl daemon-reload
sudo systemctl restart sky-weather-outpost-ingest.service sky-weather-outpost-api.service
```

The ingest service supervises both `rtl_433` and `outpost rtl433 ingest`; if
either process exits, systemd restarts the full pipeline. `outpost doctor`
checks that both processes are present under the active service. A temporary
SQLite lock during ingestion is retried before the reader exits.

For Zigbee2MQTT, install and enable its independent ingester when the broker
and device definitions are ready:

```bash
sudo install -m 644 deploy/systemd/sky-weather-outpost-zigbee2mqtt.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now sky-weather-outpost-zigbee2mqtt.service
sudo systemctl status sky-weather-outpost-zigbee2mqtt.service --no-pager
sudo journalctl -u sky-weather-outpost-zigbee2mqtt.service -n 50 --no-pager
```

The unit expects the live config at
`$HOME/.config/sky-weather-outpost/live.yaml` for the `dev` service account.
Edit the unit if this installation uses a different account or config path.
If the broker requires credentials, set `username` and `password_env` in YAML
and create `/etc/sky-weather-outpost/zigbee2mqtt.env` with the referenced
variable (for example `OUTPOST_MQTT_PASSWORD=...`). Keep the file root-owned
with mode `600`; systemd reads it before starting the service.
After changing Zigbee config, restart the ingester and API:

```bash
sudo systemctl restart sky-weather-outpost-zigbee2mqtt.service sky-weather-outpost-api.service
```

When `dashboard.home_enabled: true` and Zigbee2MQTT is enabled, the dashboard
shows a **Dom** tab. It polls the local endpoint every 30 seconds; home-device
data stays out of the public weather API as long as those devices use
`public: false`. The local endpoint has no authentication, so keep the API on
the trusted LAN and do not port-forward it to the internet.

## Local status

Check the configured database, latest sensor signal and battery, and the newest SQLite backup:

```bash
outpost status --config "$HOME/.config/sky-weather-outpost/live.yaml"
```

The command is read-only. It reports a warning (exit code 1) when the database is unavailable, the database filesystem has less free space than `storage.min_free_disk_mb` (1024 MiB by default), a configured weather sensor has no recent reading, a battery is low, no backup file exists, the newest backup is older than `storage.backup_max_age_days` (7 days by default), or either Outpost systemd service is not active. Backups are checked in the database's `backups/` directory. Systemd checks are skipped when `systemd` is unavailable. The command does not restart services.

For scripts and monitoring, request structured JSON instead:

```bash
outpost status --format json --config "$HOME/.config/sky-weather-outpost/live.yaml"
```

The JSON includes an overall `status`, location and node names, and individual
database, sensor, disk, backup and (when available) systemd service checks. The command keeps the same exit codes as
text output: `0` for healthy and `1` when a check reports a problem.

To fetch the shared report from the authenticated API, save the token once in
the owner-only client token file. The prompt below does not echo the token:

```bash
python3 - <<'PY'
from getpass import getpass
import os
from pathlib import Path

path = Path.home() / ".config" / "sky-weather-outpost" / "internal-token"
path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
if path.exists():
    raise SystemExit(f"Token file already exists: {path}")
os.umask(0o077)
token = getpass("Paste the internal status token: ").strip()
if not token:
    raise SystemExit("Token is empty")
path.write_text(token + "\n", encoding="utf-8")
path.chmod(0o600)
print(f"Saved private token file: {path}")
PY
```

Then request local status without entering the token again:

```bash
outpost status --url http://127.0.0.1:8000/api/v1/internal/status
```

The CLI also accepts `OUTPOST_INTERNAL_TOKEN` or `--token-file`. For a remote
host, use an HTTPS URL; plain HTTP is accepted only for loopback addresses.

## Diagnose the local Outpost

Run the read-only doctor for configuration, database and sensor status, disk
space, backups, systemd services, API health and the configured RTL-433 input:

```bash
outpost doctor --config "$HOME/.config/sky-weather-outpost/live.yaml"
```

Use JSON output for scripts:

```bash
outpost doctor --format json --config "$HOME/.config/sky-weather-outpost/live.yaml"
```

The command exits `0` when checks pass, `1` when a diagnostic reports a
warning or error, and `2` when configuration or report generation fails. It
does not restart services or probe SDR hardware.

`outpost showoff` runs its self-check against the selected local config and
fetches measurements from the API host in that config. If the API service was
started with a different config, pass the service's config to `showoff` too:

```bash
outpost showoff --all --config "$HOME/.config/sky-weather-outpost/live.yaml"
```

The summary warns when the API returns weather sensors that are not declared
in the selected local config.

## Ingest Zigbee2MQTT measurements

Install the updated package so the MQTT dependency is present:

```bash
python -m pip install -e ".[dev]"
```

Set `modules.zigbee2mqtt.enabled: true`, configure the local broker and add
each sensor by its Zigbee2MQTT friendly name. Keep private home sensors set to
`public: false`. If the broker requires a password, set `password_env` in YAML
and provide that environment variable to the shell or systemd service.

To inspect an example payload without connecting to MQTT or writing to the
database, run:

```bash
outpost zigbee2mqtt preview \
  --topic zigbee2mqtt/living-room \
  --payload '{"temperature": 21.5, "humidity": 48, "battery": 92, "linkquality": 145}'
```

The preview works before the device has been added to the config; it will label
that device as not configured.

Run the ingester in the foreground while commissioning sensors:

```bash
outpost zigbee2mqtt ingest --config "$HOME/.config/sky-weather-outpost/core-bunker.yaml"
```

It prints each stored reading to stderr and totals on exit. Stop it with
Ctrl+C. Malformed or unsupported messages are skipped; SQLite write failures
stop ingestion with an error. This command is separate from the RTL-433
systemd service.

## Dashboard

Open the weather dashboard locally at `http://127.0.0.1:8000/` or from another device on the LAN at `http://<host-ip>:8000/`. It shows the latest reading and temperature and humidity history for the selected period.

## Check API

Check that the API can read its SQLite schema:

```bash
outpost health --config "$HOME/.config/sky-weather-outpost/live.yaml"
```

The command reads the API host and port from config and uses loopback when the
API is bound to a wildcard address. To check a specific host or port, pass the
full health endpoint URL with `--url`. A healthy API prints `API: OK`; a
failed check exits with status 1. The endpoint is controlled by
`api.internal_enabled` and returns only a minimal status response.

The detailed status endpoint uses the shared status report and requires a
Bearer token. Create a root-readable environment file for the API service:

```bash
sudo install -d -m 750 /etc/sky-weather-outpost
sudo install -m 600 /dev/null /etc/sky-weather-outpost/api.env
sudoedit /etc/sky-weather-outpost/api.env
```

Add `OUTPOST_INTERNAL_TOKEN=<long-random-token>` to that file, then reload
systemd and restart the API service:

```bash
sudo systemctl daemon-reload
sudo systemctl restart sky-weather-outpost-api.service
```

Request the report with:

```bash
curl -H "Authorization: Bearer <long-random-token>" \
  http://127.0.0.1:8000/api/v1/internal/status
```

The status endpoint returns `404` when internal endpoints are disabled and
`503` when the API has no token configured.

The current public readings endpoint is available locally and to clients on the LAN:

```bash
curl http://127.0.0.1:8000/api/v1/public/current
```

Public weather history is available at:

```text
GET /api/v1/public/history?period=day
GET /api/v1/public/history?period=week
GET /api/v1/public/history?period=month
GET /api/v1/public/history?period=year
```

History periods are rolling windows ending at the current time:

| Period | Window | Bucket |
| --- | --- | --- |
| `day` | 24 hours | 15 minutes |
| `week` | 7 days | 1 hour |
| `month` | 30 days | 6 hours |
| `year` | 365 days | 1 day |

The response contains temperature and humidity aggregates for each non-empty bucket. Each metric includes `average`, `min`, `max`, `unit`, and `samples`. The `from` and `to` timestamps and each point's `at` timestamp are UTC; use `site.timezone` when displaying them locally.

View the same history locally in a readable terminal table:

```bash
outpost weather history --period day
outpost weather history --period week
outpost weather history --period month
outpost weather history --period year
outpost weather history --period month --format csv --output weather-month.csv
# Or pipe CSV to stdout with: outpost weather history --period month --format csv > weather-month.csv
outpost weather history --from 2026-11-24T00:00:00+01:00 --to 2026-11-25T00:00:00+01:00 --bucket 15m --format csv --output weather-custom.csv
```

The default output is a readable table. Use `--format csv` to write CSV to stdout; timestamps in CSV are UTC. Add `--output PATH` to save it directly, or redirect stdout to a file. Use `--from` and `--to` together for a custom ISO-8601 range with an explicit timezone offset; the start is inclusive and the end is exclusive. Select a bucket with `--bucket` (`15m`, `1h`, `6h` or `1d`). A custom range defaults to hourly buckets.

For example, export one local day to CSV:

```bash
outpost weather history \
  --from "2026-11-25T00:00:00+01:00" \
  --to "2026-11-26T00:00:00+01:00" \
  --bucket 1h --format csv --output weather-day.csv
```

Use `--config PATH` to select a config explicitly; without it, the CLI uses `OUTPOST_CONFIG` or the default user config path.

## Check rtl_433 manually

```bash
rtl_433 -F json -C si
```

For the City Lab sensor:

```bash
rtl_433 -F json -C si | jq -c 'select(.model=="Bresser-3CH" and .id==241 and .channel==1)'
```

## Replay data

Use the replay subcommand and pass the input file explicitly:

```bash
outpost rtl433 replay --config config/examples/city-lab.yaml --input tests/fixtures/rtl433-bresser-sample.jsonl
```

Replay writes to the SQLite database selected by the supplied config. Use a test config with a separate database path when you do not want to add replayed readings to the live database.

## Backup

Create a verified SQLite backup using the configured database path:

```bash
outpost backup --config "$HOME/.config/sky-weather-outpost/live.yaml"
```

By default, the command writes a timestamped file to a `backups/` directory beside the database. Use `--output PATH` to choose a destination. The command uses SQLite's online backup API, checks the resulting database integrity, and refuses to overwrite an existing file. The current command backs up the database only; it does not copy configuration or secrets.

The shell wrapper accepts the same options:

```bash
./scripts/backup.sh --config "$HOME/.config/sky-weather-outpost/live.yaml"
```

## Restore

Restore a backup to a **new path** first. This verifies the file and leaves the configured live database and running services untouched:

```bash
outpost restore \
  --input data/backups/outpost-live-YYYYMMDD-HHMMSS.sqlite \
  --output data/outpost-restore-check.sqlite
```

The restore command uses SQLite's backup API, checks database integrity and the Outpost schema, and refuses to overwrite an existing file. Inspect the restored database before planning any live replacement. The command does not switch the configured database, run migrations, or restart services.

The shell wrapper accepts the same options:

```bash
./scripts/restore.sh --input <backup-file> --output <new-database-path>
```

## Add new rtl_433 device

1. Capture raw JSON.
2. Identify `model`, `id`/native id, `channel`.
3. Build `device_key` as `rtl433:<model>:<channel>:<native_id>`.
4. Add device to config.
5. Add/adjust normalizer mapping if needed.
6. Restart/reload app.
7. Check internal devices/status.
8. Confirm public API only exposes intended devices.

## Common failures

### No sensor data

- Check `rtl_433` manually.
- Check SDR USB device.
- Check known devices config.
- Check logs for unknown device events.
- Check last measurement age.

If systemd reports the ingest service as active but `outpost doctor` reports
that the `rtl_433` or ingest process is missing, restart the service after
updating the systemd unit:

```bash
sudo systemctl daemon-reload
sudo systemctl restart sky-weather-outpost-ingest.service
outpost doctor
```

### NAS unavailable

- Hub should continue working.
- Archive jobs should become pending/failed.
- Check mount and credentials.

### Disk filling up

- Check media dump retention.
- Check log rotation.
- Check DB size.
- Stop media capture if necessary.
