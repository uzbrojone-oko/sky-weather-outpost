from __future__ import annotations

import argparse
import csv
import io
import ipaddress
import json
import os
import sqlite3
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from zoneinfo import ZoneInfo

from app.api.server import create_api_server
from app.config.loader import ConfigError, load_config, resolve_config_path
from app.data_quality import assess_reading_quality
from app.derived import dew_point_from_measurements
from app.doctor import build_doctor_report
from app.history import HISTORY_PERIODS, history_window
from app.ingest.replay import replay_jsonl
from app.ingest.rtl433 import Rtl433FrameProcessor
from app.ingest.zigbee2mqtt import (
    create_mqtt_client,
    preview_message,
    run_mqtt_ingest,
)
from app.showoff import run_showoff
from app.status import build_status_report
from app.storage.database import (
    backup_database,
    initialize_database,
    restore_database,
)
from app.storage.repository import (
    get_latest_reading,
    get_reading_history,
    store_frame,
)
from app.transit import get_favorite_departures


def _is_secure_status_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    if not parsed.hostname or parsed.username or parsed.password:
        return False
    if parsed.query or parsed.fragment:
        return False
    if parsed.scheme == "https":
        return True
    if parsed.scheme != "http":
        return False
    host = parsed.hostname.lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _load_status_token(token_file: str | None) -> str:
    token = os.environ.get("OUTPOST_INTERNAL_TOKEN", "").strip()
    if token:
        return token

    path = (
        Path(token_file).expanduser()
        if token_file
        else Path.home() / ".config" / "sky-weather-outpost" / "internal-token"
    )
    try:
        token = path.read_text(encoding="utf-8").strip()
        mode = path.stat().st_mode
    except OSError as exc:
        raise ValueError(
            "Set OUTPOST_INTERNAL_TOKEN or create a private token file at "
            f"{path}"
        ) from exc

    if os.name == "posix" and mode & 0o077:
        raise ValueError(f"Token file permissions must be 600 or stricter: {path}")
    if not token:
        raise ValueError(f"Token file is empty: {path}")
    return token


def _remote_status(url: str, output_format: str, token_file: str | None) -> int:
    if not _is_secure_status_url(url):
        print(
            "API: ERROR · status URLs must use HTTPS, except for localhost",
            file=sys.stderr,
        )
        return 2

    try:
        token = _load_status_token(token_file)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    request = Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    try:
        opener = build_opener(_NoRedirect)
        with opener.open(request, timeout=5) as response:
            payload = json.load(response)
    except HTTPError as exc:
        if exc.code == 401:
            detail = "internal status token is missing or invalid"
        elif exc.code == 404:
            detail = "internal status endpoint not found or disabled"
        elif exc.code == 503:
            detail = "API internal status authentication is not configured"
        else:
            detail = f"HTTP {exc.code} {exc.reason}"
        print(f"API: ERROR · {detail}", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError) as exc:
        print(f"API: ERROR · {exc}", file=sys.stderr)
        return 1

    if (
        not isinstance(payload, dict)
        or payload.get("status") not in {"ok", "warning"}
        or not isinstance(payload.get("checks"), list)
    ):
        print("API: ERROR · invalid status response", file=sys.stderr)
        return 1

    if output_format == "json":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        lines = [
            "Sky Weather Outpost — status",
            f"Lokalizacja: {payload.get('location', '—')}",
            f"Węzeł: {payload.get('node', '—')}",
        ]
        lines.extend(
            str(check["message"])
            for check in payload["checks"]
            if isinstance(check, dict) and isinstance(check.get("message"), str)
        )
        print("\n".join(lines))

    return 0 if payload["status"] == "ok" else 1


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args: object, **_kwargs: object) -> None:
        return None


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="outpost")
    commands = parser.add_subparsers(dest="command", required=True)

    showoff_parser = commands.add_parser(
        "showoff", help="Animated Outpost self-check and live data demo"
    )
    showoff_parser.add_argument("--config")
    showoff_parser.add_argument(
        "--all",
        action="store_true",
        help="Also download and summarize the last 24 hours of history",
    )

    config_parser = commands.add_parser("config", help="Configuration commands")
    config_commands = config_parser.add_subparsers(
        dest="config_command", required=True
    )
    validate_parser = config_commands.add_parser(
        "validate", help="Validate a YAML config"
    )
    validate_parser.add_argument("path")

    backup_parser = commands.add_parser(
        "backup", help="Create a verified SQLite database backup"
    )
    backup_parser.add_argument("--config")
    backup_parser.add_argument(
        "--output",
        help="Backup file path (default: a timestamped file beside the database)",
    )

    restore_parser = commands.add_parser(
        "restore", help="Restore a verified SQLite backup to a new file"
    )
    restore_parser.add_argument("--input", required=True, help="Backup database path")
    restore_parser.add_argument("--output", required=True, help="New database path")

    status_parser = commands.add_parser(
        "status", help="Show local or remote Outpost status"
    )
    status_parser.add_argument("--config")
    status_parser.add_argument(
        "--url",
        help="Authenticated internal status endpoint URL (HTTPS or localhost)",
    )
    status_parser.add_argument(
        "--token-file",
        help="Token file (default: ~/.config/sky-weather-outpost/internal-token)",
    )
    status_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text)",
    )

    doctor_parser = commands.add_parser(
        "doctor", help="Run local Outpost diagnostics with actionable results"
    )
    doctor_parser.add_argument("--config")
    doctor_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text)",
    )

    health_parser = commands.add_parser(
        "health", help="Check the Outpost API health endpoint"
    )
    health_source = health_parser.add_mutually_exclusive_group()
    health_source.add_argument("--config")
    health_source.add_argument(
        "--url",
        help="Full internal health endpoint URL (overrides config host and port)",
    )

    rtl433_parser = commands.add_parser("rtl433", help="RTL-433 commands")
    rtl433_commands = rtl433_parser.add_subparsers(
        dest="rtl433_command", required=True
    )
    replay_parser = rtl433_commands.add_parser(
        "replay", help="Replay frames from a JSONL file"
    )
    replay_parser.add_argument("--config")
    replay_parser.add_argument("--input", required=True)
    ingest_parser = rtl433_commands.add_parser(
        "ingest", help="Ingest live RTL-433 JSONL from stdin"
    )
    ingest_parser.add_argument("--config")

    zigbee_parser = commands.add_parser(
        "zigbee2mqtt", help="Zigbee2MQTT commands"
    )
    zigbee_commands = zigbee_parser.add_subparsers(
        dest="zigbee2mqtt_command", required=True
    )
    zigbee_ingest_parser = zigbee_commands.add_parser(
        "ingest", help="Ingest configured Zigbee2MQTT devices from an MQTT broker"
    )
    zigbee_ingest_parser.add_argument("--config")
    zigbee_preview_parser = zigbee_commands.add_parser(
        "preview", help="Preview a Zigbee2MQTT payload without connecting or storing it"
    )
    zigbee_preview_parser.add_argument("--config")
    zigbee_preview_parser.add_argument("--topic", required=True)
    zigbee_preview_parser.add_argument(
        "--payload",
        required=True,
        help="One Zigbee2MQTT JSON payload",
    )

    transit_parser = commands.add_parser(
        "transit", help="Kraków public-transport departures"
    )
    transit_commands = transit_parser.add_subparsers(
        dest="transit_command", required=True
    )
    transit_departures_parser = transit_commands.add_parser(
        "departures", help="Show configured favorite departures"
    )
    transit_departures_parser.add_argument("--config")
    transit_departures_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text)",
    )

    api_parser = commands.add_parser("api", help="API commands")
    api_commands = api_parser.add_subparsers(
        dest="api_command", required=True
    )
    serve_parser = api_commands.add_parser("serve", help="Serve the API")
    serve_parser.add_argument("--config")
    serve_parser.add_argument("--host")

    weather_parser = commands.add_parser("weather", help="Weather commands")
    weather_commands = weather_parser.add_subparsers(
        dest="weather_command", required=True
    )
    current_parser = weather_commands.add_parser(
        "current", help="Show the latest weather reading"
    )
    current_source = current_parser.add_mutually_exclusive_group()
    current_source.add_argument("--config")
    current_source.add_argument("--url")
    current_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text)",
    )

    history_parser = weather_commands.add_parser(
        "history", help="Show aggregated weather history"
    )
    history_parser.add_argument(
        "--period",
        choices=tuple(HISTORY_PERIODS),
        default=None,
    )
    history_parser.add_argument(
        "--from",
        dest="range_from",
        help="ISO-8601 start timestamp with timezone",
    )
    history_parser.add_argument(
        "--to",
        dest="range_to",
        help="ISO-8601 end timestamp with timezone",
    )
    history_parser.add_argument(
        "--bucket",
        choices=("15m", "1h", "6h", "1d"),
        help="Aggregation bucket for a custom date range",
    )
    history_parser.add_argument("--config")
    history_parser.add_argument(
        "--format",
        choices=("table", "csv"),
        default="table",
        help="Output format (default: table)",
    )
    history_parser.add_argument(
        "--output",
        help="Write the result to a file instead of stdout",
    )

    return parser



def _format_number(value: object, *, compact: bool = False) -> str:
    number = float(value)
    if compact and number.is_integer():
        return str(int(number))
    return f"{number:.1f}".replace(".", ",")


def _format_current_weather(
    site_name: str,
    timezone: str,
    readings: list[dict],
) -> str:
    if not readings:
        return "Brak zapisanych pomiarów.\n"

    lines = []
    for reading in readings:
        measurements = reading["measurements"]
        timestamp = reading.get("measured_at") or reading["received_at"]
        local_time = datetime.fromisoformat(str(timestamp)).astimezone(
            ZoneInfo(timezone)
        )

        lines.extend((site_name, f"Pomiar: {local_time:%d.%m.%Y, %H:%M}", ""))

        temperature = measurements.get("temperature")
        if temperature is not None:
            unit = "°C" if temperature.get("unit") == "C" else temperature["unit"]
            lines.append(
                f"Temperatura: {_format_number(temperature['value'])} {unit}"
            )

        humidity = measurements.get("humidity")
        if humidity is not None:
            lines.append(
                f"Wilgotność: {_format_number(humidity['value'], compact=True)}%"
            )

        quality = reading.get("quality") or assess_reading_quality(
            measurements,
            reading.get("received_at"),
            measured_at=reading.get("measured_at"),
        )
        dew_point = (
            None
            if quality["status"] == "invalid"
            else dew_point_from_measurements(measurements)
        )
        if dew_point is not None:
            lines.append(f"Punkt rosy: {_format_number(dew_point)} °C")

        battery = measurements.get("battery_ok")
        if battery is not None:
            status = "OK" if float(battery["value"]) >= 1 else "niska"
            lines.append(f"Bateria: {status}")

        quality_labels = {
            "stale": "nieaktualne",
            "suspect": "podejrzane",
            "invalid": "niepoprawne",
        }
        quality_flags = quality.get("flags", [])
        quality_label = (
            ", ".join(quality_labels.get(flag, flag) for flag in quality_flags)
            if quality_flags
            else "OK"
        )
        lines.append(f"Jakość: {quality_label}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


_HISTORY_LABELS = {
    "day": "ostatnie 24 godziny",
    "week": "ostatnie 7 dni",
    "month": "ostatnie 30 dni",
    "year": "ostatnie 365 dni",
}

_HISTORY_BUCKETS = {
    "15m": 15 * 60,
    "1h": 60 * 60,
    "6h": 6 * 60 * 60,
    "1d": 24 * 60 * 60,
}


def _parse_history_timestamp(value: str, option: str) -> datetime:
    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{option} must be an ISO-8601 timestamp") from exc
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError(f"{option} must include a timezone offset, for example +01:00")
    return timestamp.astimezone(UTC)


def _format_history_number(value: object) -> str:
    return f"{float(value):.1f}".replace(".", ",")


def _format_history(
    site_name: str,
    timezone: str,
    period: str,
    devices: list[tuple[str, list[dict[str, object]]]],
    *,
    title: str | None = None,
) -> str:
    lines = [f"{site_name} — historia: {title or _HISTORY_LABELS[period]}"]
    rows: list[list[str]] = []
    for device_name, points in devices:
        for point in points:
            local_time = datetime.fromisoformat(str(point["at"])).astimezone(
                ZoneInfo(timezone)
            )
            measurements = point["measurements"]
            cells = [
                f"{local_time:%d.%m.%Y %H:%M}",
                device_name,
            ]
            for metric in ("temperature", "humidity"):
                value = measurements.get(metric)
                if value is None:
                    cells.append("—")
                    continue
                average = _format_history_number(value["average"])
                minimum = _format_history_number(value["min"])
                maximum = _format_history_number(value["max"])
                samples = int(value["samples"])
                unit = "°C" if metric == "temperature" else "%"
                cells.append(
                    f"{average} [{minimum}–{maximum}] {unit} (n={samples})"
                )
            rows.append(cells)

    if not rows:
        lines.append("Brak zapisanych pomiarów w wybranym zakresie.")
        return "\n".join(lines) + "\n"

    headers = ["Czas lokalny", "Czujnik", "Temperatura", "Wilgotność"]
    widths = [
        max(len(headers[index]), *(len(row[index]) for row in rows))
        for index in range(len(headers))
    ]
    lines.append(
        "  ".join(
            header.ljust(widths[index])
            for index, header in enumerate(headers)
        )
    )
    lines.append("  ".join("─" * width for width in widths))
    lines.extend(
        "  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row))
        for row in rows
    )
    return "\n".join(lines) + "\n"


def _format_history_csv(
    devices: list[tuple[str, list[dict[str, object]]]],
) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "timestamp_utc",
            "sensor",
            "temperature_average_C",
            "temperature_min_C",
            "temperature_max_C",
            "temperature_samples",
            "humidity_average_percent",
            "humidity_min_percent",
            "humidity_max_percent",
            "humidity_samples",
        ]
    )
    for device_name, points in devices:
        for point in points:
            measurements = point["measurements"]
            temperature = measurements.get("temperature", {})
            humidity = measurements.get("humidity", {})
            writer.writerow(
                [
                    point["at"],
                    device_name,
                    temperature.get("average", ""),
                    temperature.get("min", ""),
                    temperature.get("max", ""),
                    temperature.get("samples", ""),
                    humidity.get("average", ""),
                    humidity.get("min", ""),
                    humidity.get("max", ""),
                    humidity.get("samples", ""),
                ]
            )
    return output.getvalue()


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.command == "backup":
        try:
            config = load_config(resolve_config_path(args.config))
            database_path = Path(config.storage.sqlite_path)
            if args.output:
                backup_path = Path(args.output)
            else:
                backup_directory = database_path.parent / "backups"
                timestamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
                backup_path = backup_directory / (
                    f"{database_path.stem}-{timestamp}.sqlite"
                )
                suffix = 1
                while backup_path.exists():
                    backup_path = backup_directory / (
                        f"{database_path.stem}-{timestamp}-{suffix}.sqlite"
                    )
                    suffix += 1
            backup_database(database_path, backup_path)
        except (
            ConfigError,
            OSError,
            ValueError,
            sqlite3.Error,
        ) as exc:
            print(str(exc), file=sys.stderr)
            return 2

        print(f"Backup created: {backup_path}")
        return 0

    if args.command == "restore":
        try:
            restore_database(Path(args.input), Path(args.output))
        except (OSError, ValueError, sqlite3.Error) as exc:
            print(str(exc), file=sys.stderr)
            return 2

        print(f"Database restored and verified: {args.output}")
        return 0

    if args.command == "status":
        if args.url:
            return _remote_status(args.url, args.format, args.token_file)

        try:
            config = load_config(resolve_config_path(args.config))
            report = build_status_report(config)
        except (ConfigError, OSError, ValueError, sqlite3.Error) as exc:
            print(str(exc), file=sys.stderr)
            return 2

        if args.format == "json":
            print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
        else:
            print("\n".join(report.lines))
        return report.exit_code

    if args.command == "doctor":
        config_path = resolve_config_path(args.config)
        try:
            config = load_config(config_path)
            report = build_doctor_report(config, config_path=config_path)
        except (ConfigError, OSError, ValueError, sqlite3.Error) as exc:
            print(f"✗ Konfiguracja lub diagnostyka: {exc}", file=sys.stderr)
            return 2

        if args.format == "json":
            print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
        else:
            print(report.as_text())
        return report.exit_code

    if args.command == "health":
        try:
            if args.url:
                health_url = args.url
            else:
                config = load_config(resolve_config_path(args.config))
                host = config.api.host
                if host in {"0.0.0.0", "::"}:
                    host = "127.0.0.1"
                if ":" in host and not host.startswith("["):
                    host = f"[{host}]"
                health_url = (
                    f"http://{host}:{config.api.port}/api/v1/internal/health"
                )

            with urlopen(health_url, timeout=3) as response:
                payload = json.load(response)
            if (
                response.status != 200
                or not isinstance(payload, dict)
                or payload.get("status") != "ok"
            ):
                print(f"API: ERROR · {health_url}", file=sys.stderr)
                return 1
        except HTTPError as exc:
            if exc.code == 404:
                detail = (
                    "health endpoint not found or disabled; check --config, "
                    "restart the API service, and verify api.internal_enabled"
                )
            elif exc.code == 503:
                detail = "API cannot read its SQLite database"
            else:
                detail = f"HTTP {exc.code} {exc.reason}"
            print(f"API: ERROR · {detail}", file=sys.stderr)
            return 1
        except (ConfigError, OSError, ValueError, KeyError, TypeError) as exc:
            if isinstance(exc, ConfigError):
                print(str(exc), file=sys.stderr)
                return 2
            print(f"API: ERROR · {exc}", file=sys.stderr)
            return 1

        print(f"API: OK · {health_url}")
        return 0

    if args.command == "showoff":
        try:
            return run_showoff(
                resolve_config_path(args.config),
                include_all=args.all,
            )
        except (ConfigError, OSError, ValueError, sqlite3.Error) as exc:
            print(f"Showoff: ERROR · {exc}", file=sys.stderr)
            return 2

    if args.command == "config" and args.config_command == "validate":
        try:
            config = load_config(args.path)
        except ConfigError as exc:
            print(str(exc), file=sys.stderr)
            return 2

        print("Configuration valid")
        print(f"site: {config.site.id}")
        print(f"node: {config.node.id}")
        return 0

    if args.command == "rtl433" and args.rtl433_command == "replay":
        try:
            config = load_config(resolve_config_path(args.config))
            processor = Rtl433FrameProcessor(
                devices=config.devices,
                site_timezone=config.site.timezone,
            )
            frames = list(
                replay_jsonl(
                    Path(args.input),
                    processor,
                    datetime.now(UTC),
                )
            )

            database_path = Path(config.storage.sqlite_path)
            initialize_database(database_path)
            devices = {device.key: device for device in config.devices}
            for frame in frames:
                store_frame(
                    database_path,
                    frame,
                    site_id=config.site.id,
                    node=config.node,
                    device=devices[frame.device_key],
                )
        except (ConfigError, OSError, ValueError, sqlite3.Error) as exc:
            print(str(exc), file=sys.stderr)
            return 2

        metric_count = sum(len(frame.measurements) for frame in frames)
        print("Replay complete")
        print(f"readings: {len(frames)}")
        print(f"metrics: {metric_count}")
        return 0

    if args.command == "rtl433" and args.rtl433_command == "ingest":
        try:
            config = load_config(resolve_config_path(args.config))
            processor = Rtl433FrameProcessor(
                devices=config.devices,
                site_timezone=config.site.timezone,
            )
            database_path = Path(config.storage.sqlite_path)
            initialize_database(database_path)
            devices = {device.key: device for device in config.devices}
            reading_count = 0
            metric_count = 0
            interrupted = False

            try:
                for line in sys.stdin:
                    if not line.strip():
                        continue

                    try:
                        frame = processor.process_line(line, datetime.now(UTC))
                    except ValueError as exc:
                        print(
                            f"discarded invalid RTL-433 frame: {exc}",
                            file=sys.stderr,
                            flush=True,
                        )
                        continue

                    if frame is None:
                        continue

                    store_frame(
                        database_path,
                        frame,
                        site_id=config.site.id,
                        node=config.node,
                        device=devices[frame.device_key],
                    )
                    print(
                        f"stored reading: device={frame.device_key} "
                        f"metrics={len(frame.measurements)} "
                        f"received_at={frame.received_at.isoformat()}",
                        file=sys.stderr,
                        flush=True,
                    )
                    reading_count += 1
                    metric_count += len(frame.measurements)
            except KeyboardInterrupt:
                interrupted = True
        except (ConfigError, OSError, ValueError, sqlite3.Error) as exc:
            print(str(exc), file=sys.stderr)
            return 2

        message = "Ingest interrupted" if interrupted else "Ingest complete"
        print(message)
        print(f"readings: {reading_count}")
        print(f"metrics: {metric_count}")
        return 130 if interrupted else 0

    if args.command == "zigbee2mqtt" and args.zigbee2mqtt_command == "preview":
        try:
            config = load_config(resolve_config_path(args.config))
            frame, device = preview_message(config, args.topic, args.payload)
        except (ConfigError, ValueError) as exc:
            print(f"Zigbee2MQTT preview: ERROR · {exc}", file=sys.stderr)
            return 2

        timestamp = frame.measured_at or frame.received_at
        local_time = timestamp.astimezone(ZoneInfo(config.site.timezone))
        print("Zigbee2MQTT preview: OK · bez połączenia i bez zapisu do bazy")
        if device is None:
            print(f"Urządzenie: {frame.device_key} · nie ma go jeszcze w konfiguracji")
        else:
            print(f"Urządzenie: {device.name} · {device.key}")
        print(f"Pomiar: {local_time:%d.%m.%Y %H:%M:%S}")
        for measurement in frame.measurements:
            if measurement.unit == "bool":
                value = "OK" if measurement.value >= 1 else "niska"
                unit = ""
            else:
                value = _format_number(measurement.value)
                unit = "°C" if measurement.unit == "C" else measurement.unit
                if unit:
                    unit = f" {unit}"
            print(f"  {measurement.metric}: {value}{unit}")
        return 0

    if args.command == "zigbee2mqtt" and args.zigbee2mqtt_command == "ingest":
        try:
            config = load_config(resolve_config_path(args.config))
            if not config.modules.zigbee2mqtt.enabled:
                raise ValueError("modules.zigbee2mqtt.enabled must be true")
            if not any(
                device.match.source == "zigbee2mqtt" for device in config.devices
            ):
                raise ValueError("No Zigbee2MQTT devices are configured")
            client = create_mqtt_client(config.modules.zigbee2mqtt, config.node.id)
            reading_count, metric_count = run_mqtt_ingest(config, client)
        except (
            ConfigError,
            OSError,
            RuntimeError,
            ValueError,
            sqlite3.Error,
        ) as exc:
            print(f"Zigbee2MQTT: ERROR · {exc}", file=sys.stderr)
            return 2

        print("Zigbee2MQTT ingest complete")
        print(f"readings: {reading_count}")
        print(f"metrics: {metric_count}")
        return 0

    if args.command == "transit" and args.transit_command == "departures":
        try:
            config = load_config(resolve_config_path(args.config))
            payload = get_favorite_departures(
                config.modules.transit,
                config.site.timezone,
            )
        except (ConfigError, OSError, RuntimeError, ValueError) as exc:
            print(f"Transport: ERROR · {exc}", file=sys.stderr)
            return 2

        if args.format == "json":
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0

        if not payload.get("enabled"):
            print("Transport: wyłączony w konfiguracji (modules.transit.enabled)")
            return 1

        local_zone = ZoneInfo(config.site.timezone)
        print(f"Odjazdy · {config.site.name}")
        for favorite in payload.get("favorites", []):
            print(f"\n{favorite['name']}")
            if favorite["status"] != "ok":
                print(f"  {favorite.get('message', 'Brak danych')}")
                continue
            for departure in favorite["departures"]:
                arrival = datetime.fromisoformat(departure["predicted_at"]).astimezone(
                    local_zone
                )
                minutes = departure["minutes"]
                eta = "teraz" if minutes == 0 else f"za {minutes} min"
                delay_seconds = departure["delay_seconds"]
                delay = (
                    f" · opóźnienie {delay_seconds // 60} min"
                    if delay_seconds >= 60
                    else f" · przed czasem {abs(delay_seconds) // 60} min"
                    if delay_seconds <= -60
                    else ""
                )
                source = {
                    "vehicle_position": "GPS + rozkład",
                    "trip_update": "predykcja live",
                    "schedule": "rozkład",
                }.get(departure["source"], departure["source"])
                print(f"  {arrival:%H:%M} ({eta}) · {source}{delay}")
        return 0

    if args.command == "weather" and args.weather_command == "history":
        try:
            config = load_config(resolve_config_path(args.config))
            database_path = Path(config.storage.sqlite_path)
            initialize_database(database_path)
            has_range_start = args.range_from is not None
            has_range_end = args.range_to is not None
            if has_range_start != has_range_end:
                raise ValueError("--from and --to must be provided together")

            if has_range_start:
                if args.period is not None:
                    raise ValueError("--period cannot be combined with --from/--to")
                start_at = _parse_history_timestamp(args.range_from, "--from")
                end_at = _parse_history_timestamp(args.range_to, "--to")
                if end_at <= start_at:
                    raise ValueError("--to must be later than --from")
                bucket_label = args.bucket or "1h"
                bucket_seconds = _HISTORY_BUCKETS[bucket_label]
                history_period = "day"
                start_local = start_at.astimezone(ZoneInfo(config.site.timezone))
                end_local = end_at.astimezone(ZoneInfo(config.site.timezone))
                history_title = (
                    f"zakres {start_local:%d.%m.%Y %H:%M}–"
                    f"{end_local:%d.%m.%Y %H:%M} · kubełek {bucket_label}"
                )
            else:
                if args.bucket is not None:
                    raise ValueError("--bucket requires --from and --to")
                history_period = args.period or "day"
                start_at, end_at, bucket_seconds = history_window(history_period)
                history_title = None

            devices = []
            for device in config.devices:
                if device.type != "weather_sensor":
                    continue
                points = get_reading_history(
                    database_path,
                    device.key,
                    start_at=start_at,
                    end_at=end_at,
                    bucket_seconds=bucket_seconds,
                )
                if points:
                    devices.append((device.name, points))

            output = (
                _format_history_csv(devices)
                if args.format == "csv"
                else _format_history(
                    config.site.name,
                    config.site.timezone,
                    history_period,
                    devices,
                    title=history_title,
                )
            )
            if args.output:
                Path(args.output).write_text(output, encoding="utf-8")
                print(f"History written to {args.output}", file=sys.stderr)
            else:
                print(output, end="")
        except (
            ConfigError,
            OSError,
            ValueError,
            sqlite3.Error,
            KeyError,
            TypeError,
        ) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        return 0

    if args.command == "weather" and args.weather_command == "current":
        try:
            if args.url is not None:
                with urlopen(args.url, timeout=2) as response:
                    payload = json.load(response)
                site_name = payload["site"]["name"]
                timezone = payload["site"]["timezone"]
                readings = [
                    device
                    for device in payload["devices"]
                    if device["type"] == "weather_sensor"
                ]
                json_payload = {
                    **payload,
                    "devices": readings,
                }
            else:
                config = load_config(resolve_config_path(args.config))
                database_path = Path(config.storage.sqlite_path)
                initialize_database(database_path)
                site_name = config.site.name
                timezone = config.site.timezone
                readings = []
                json_devices = []

                for device in config.devices:
                    if device.type != "weather_sensor":
                        continue
                    reading = get_latest_reading(database_path, device.key)
                    if reading is None:
                        continue
                    readings.append(reading)

                    quality = assess_reading_quality(
                        reading["measurements"],
                        reading["received_at"],
                        measured_at=reading["measured_at"],
                    )
                    dew_point = (
                        None
                        if quality["status"] == "invalid"
                        else dew_point_from_measurements(reading["measurements"])
                    )
                    derived = {}
                    if dew_point is not None:
                        derived["dew_point"] = {
                            "value": round(dew_point, 1),
                            "unit": "C",
                        }
                    json_devices.append(
                        {
                            "key": device.key,
                            "name": device.name,
                            "type": device.type,
                            "measured_at": reading["measured_at"],
                            "received_at": reading["received_at"],
                            "measurements": reading["measurements"],
                            "quality": quality,
                            "derived": derived,
                        }
                    )

                json_payload = {
                    "site": {
                        "id": config.site.id,
                        "name": config.site.name,
                        "timezone": config.site.timezone,
                    },
                    "node": {
                        "id": config.node.id,
                        "name": config.node.name or config.site.name,
                    },
                    "devices": json_devices,
                }

            if args.format == "json":
                print(json.dumps(json_payload, ensure_ascii=False, indent=2))
            else:
                print(_format_current_weather(site_name, timezone, readings), end="")
        except (
            ConfigError,
            OSError,
            ValueError,
            sqlite3.Error,
            KeyError,
            TypeError,
        ) as exc:
            print(str(exc), file=sys.stderr)
            return 2

        return 0

    if args.command == "api" and args.api_command == "serve":
        try:
            config = load_config(resolve_config_path(args.config))
            server = create_api_server(config, host=args.host)
        except (ConfigError, OSError, ValueError, sqlite3.Error) as exc:
            print(str(exc), file=sys.stderr)
            return 2

        host, port = server.server_address[:2]
        print(f"API listening at http://{host}:{port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 130
        finally:
            server.server_close()
        return 0

    return 2
