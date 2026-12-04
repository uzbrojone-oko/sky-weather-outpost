from __future__ import annotations

import shutil
import sqlite3
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config.models import OutpostConfig
from app.data_quality import READING_STALE_AFTER_SECONDS
from app.storage.database import CURRENT_SCHEMA_VERSION
from app.storage.repository import get_latest_reading

SENSOR_STALE_AFTER_SECONDS = READING_STALE_AFTER_SECONDS
SYSTEMD_UNITS = (
    "sky-weather-outpost-api.service",
    "sky-weather-outpost-ingest.service",
)


@dataclass(frozen=True)
class StatusCheck:
    component: str
    status: str
    message: str
    details: dict[str, object]


@dataclass(frozen=True)
class StatusReport:
    lines: tuple[str, ...]
    exit_code: int
    location: str
    node: str
    checks: tuple[StatusCheck, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "status": "ok" if self.exit_code == 0 else "warning",
            "location": self.location,
            "node": self.node,
            "checks": [
                {
                    "component": check.component,
                    "status": check.status,
                    "message": check.message,
                    **check.details,
                }
                for check in self.checks
            ],
        }


def build_status_report(
    config: OutpostConfig,
    *,
    now: datetime | None = None,
) -> StatusReport:
    """Read local database, sensor and backup state without changing anything."""
    current_time = now or datetime.now(UTC)
    if current_time.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    lines = [
        "Sky Weather Outpost — status",
        f"Lokalizacja: {config.site.name}",
        f"Węzeł: {config.node.name or config.node.id}",
    ]
    checks: list[StatusCheck] = []
    has_warning = False
    database_path = Path(config.storage.sqlite_path)

    try:
        schema_version = _check_database(database_path)
    except (OSError, sqlite3.Error, ValueError) as exc:
        message = f"Baza: BŁĄD · {exc}"
        lines.append(message)
        checks.append(StatusCheck("database", "error", message, {}))
        has_warning = True
    else:
        message = (
            "Baza: OK · integralność OK · "
            f"migracja {schema_version}/{CURRENT_SCHEMA_VERSION}"
        )
        lines.append(message)
        checks.append(
            StatusCheck(
                "database",
                "ok",
                message,
                {
                    "schema_version": schema_version,
                    "expected_schema_version": CURRENT_SCHEMA_VERSION,
                },
            )
        )
        for device in config.devices:
            if device.type != "weather_sensor":
                continue
            try:
                reading = get_latest_reading(database_path, device.key)
            except (OSError, sqlite3.Error) as exc:
                message = f"Czujnik {device.name}: BŁĄD · {exc}"
                lines.append(message)
                checks.append(
                    StatusCheck(
                        "sensor",
                        "error",
                        message,
                        {"device_key": device.key, "device_name": device.name},
                    )
                )
                has_warning = True
                continue

            if reading is None:
                message = f"Czujnik {device.name}: BRAK POMIARÓW"
                lines.append(message)
                checks.append(
                    StatusCheck(
                        "sensor",
                        "missing",
                        message,
                        {"device_key": device.key, "device_name": device.name},
                    )
                )
                has_warning = True
                continue

            received_at = _parse_timestamp(reading["received_at"])
            age_seconds = max(
                0, int((current_time.astimezone(UTC) - received_at).total_seconds())
            )
            freshness = "OK"
            if age_seconds > SENSOR_STALE_AFTER_SECONDS:
                freshness = "NIEAKTUALNY"
                has_warning = True

            battery = reading["measurements"].get("battery_ok")
            if battery is None:
                battery_text = "bateria nieznana"
                battery_ok = None
            elif float(battery["value"]) >= 1:
                battery_text = "bateria OK"
                battery_ok = True
            else:
                battery_text = "niska bateria"
                battery_ok = False
                has_warning = True

            local_time = received_at.astimezone(ZoneInfo(config.site.timezone))
            message = (
                f"Czujnik {device.name}: {freshness} · sygnał "
                f"{local_time:%d.%m %H:%M} ({_format_age(age_seconds)}) · "
                f"{battery_text}"
            )
            lines.append(message)
            check_status = "warning" if freshness != "OK" or battery_ok is False else "ok"
            checks.append(
                StatusCheck(
                    "sensor",
                    check_status,
                    message,
                    {
                        "device_key": device.key,
                        "device_name": device.name,
                        "freshness": "stale" if freshness != "OK" else "fresh",
                        "received_at": received_at.isoformat(),
                        "age_seconds": age_seconds,
                        "battery_ok": battery_ok,
                    },
                )
            )

    disk_path = database_path.parent
    while not disk_path.exists() and disk_path != disk_path.parent:
        disk_path = disk_path.parent
    try:
        disk_usage = shutil.disk_usage(disk_path)
    except OSError as exc:
        message = f"Dysk: BŁĄD · {exc}"
        lines.append(message)
        checks.append(StatusCheck("disk", "error", message, {}))
        has_warning = True
    else:
        minimum_free_bytes = config.storage.min_free_disk_mb * 1024 * 1024
        disk_is_low = disk_usage.free < minimum_free_bytes
        if disk_is_low:
            has_warning = True
            message = (
                f"Dysk: MAŁO MIEJSCA · {disk_usage.free // (1024 * 1024)} MiB "
                f"wolne (minimum: {config.storage.min_free_disk_mb} MiB)"
            )
        else:
            message = f"Dysk: OK · {disk_usage.free // (1024 * 1024)} MiB wolne"
        lines.append(message)
        checks.append(
            StatusCheck(
                "disk",
                "warning" if disk_is_low else "ok",
                message,
                {
                    "free_bytes": disk_usage.free,
                    "total_bytes": disk_usage.total,
                    "free_percent": round(
                        disk_usage.free / disk_usage.total * 100, 1
                    )
                    if disk_usage.total
                    else 0.0,
                    "minimum_free_bytes": minimum_free_bytes,
                },
            )
        )

    try:
        backup = _latest_backup(database_path)
    except OSError as exc:
        message = f"Backup: BŁĄD · {exc}"
        lines.append(message)
        checks.append(StatusCheck("backup", "error", message, {}))
        has_warning = True
    else:
        if backup is None:
            message = "Backup: BRAK"
            lines.append(message)
            checks.append(StatusCheck("backup", "missing", message, {}))
            has_warning = True
        else:
            backup_path, modified_at = backup
            backup_age = max(
                0,
                int(
                    (
                        current_time.astimezone(UTC)
                        - datetime.fromtimestamp(modified_at, UTC)
                    ).total_seconds()
                ),
            )
            local_backup_time = datetime.fromtimestamp(
                modified_at, ZoneInfo(config.site.timezone)
            )
            max_backup_age_seconds = config.storage.backup_max_age_days * 86400
            backup_is_stale = backup_age > max_backup_age_seconds
            if backup_is_stale:
                has_warning = True
            freshness_note = (
                f" · NIEAKTUALNY (> {config.storage.backup_max_age_days} dni)"
                if backup_is_stale
                else ""
            )
            message = (
                f"Backup: {backup_path.name} · "
                f"{local_backup_time:%d.%m.%Y %H:%M} "
                f"({_format_age(backup_age)}){freshness_note}"
            )
            lines.append(message)
            checks.append(
                StatusCheck(
                    "backup",
                    "warning" if backup_is_stale else "ok",
                    message,
                    {
                        "file": backup_path.name,
                        "modified_at": datetime.fromtimestamp(
                            modified_at, UTC
                        ).isoformat(),
                        "age_seconds": backup_age,
                        "max_age_seconds": max_backup_age_seconds,
                        "freshness": "stale" if backup_is_stale else "fresh",
                    },
                )
            )

    if _systemd_is_available():
        for unit in SYSTEMD_UNITS:
            try:
                result = subprocess.run(
                    ["systemctl", "is-active", unit],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=5,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                service_state = "error"
                message = f"Usługa {unit}: BŁĄD · {exc}"
                check_status = "error"
            else:
                service_state = result.stdout.strip() or "unknown"
                check_status = (
                    "ok"
                    if result.returncode == 0 and service_state == "active"
                    else "warning"
                )
                pipeline_status = None
                if unit == "sky-weather-outpost-ingest.service" and check_status == "ok":
                    pipeline_status = _rtl433_ingest_pipeline_is_healthy()
                    if pipeline_status is False:
                        check_status = "warning"
                message = (
                    f"Usługa {unit}: OK · aktywna"
                    if check_status == "ok"
                    else (
                        f"Usługa {unit}: active · brak procesu rtl_433 lub outpost ingest"
                        if service_state == "active" and pipeline_status is False
                        else f"Usługa {unit}: {service_state}"
                    )
                )

            lines.append(message)
            checks.append(
                StatusCheck(
                    "service",
                    check_status,
                    message,
                    {
                        "unit": unit,
                        "active_state": service_state,
                        **(
                            {"pipeline_healthy": pipeline_status}
                            if pipeline_status is not None
                            else {}
                        ),
                    },
                )
            )
            if check_status != "ok":
                has_warning = True

    return StatusReport(
        tuple(lines),
        1 if has_warning else 0,
        config.site.name,
        config.node.name or config.node.id,
        tuple(checks),
    )


def _systemd_is_available() -> bool:
    return (
        Path("/run/systemd/system").is_dir()
        and shutil.which("systemctl") is not None
    )


def _rtl433_ingest_pipeline_is_healthy() -> bool | None:
    """Check both children of the supervised RTL-433 ingest unit."""
    unit = "sky-weather-outpost-ingest.service"
    try:
        main_result = subprocess.run(
            ["systemctl", "show", "--property=MainPID", "--value", unit],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        main_pid = int(main_result.stdout.strip())
        if main_result.returncode != 0 or main_pid <= 0:
            return False
        process_result = subprocess.run(
            ["ps", "-eo", "pid=,ppid=,args="],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    if process_result.returncode != 0:
        return None

    processes: dict[int, tuple[int, str]] = {}
    for line in process_result.stdout.splitlines():
        fields = line.strip().split(maxsplit=2)
        if len(fields) != 3:
            continue
        try:
            pid, parent_pid = int(fields[0]), int(fields[1])
        except ValueError:
            continue
        processes[pid] = (parent_pid, fields[2])

    descendants = {main_pid}
    while True:
        children = {
            pid for pid, (parent_pid, _) in processes.items() if parent_pid in descendants
        }
        new_descendants = children - descendants
        if not new_descendants:
            break
        descendants.update(new_descendants)

    commands = [
        command
        for pid, (_, command) in processes.items()
        if pid in descendants and pid != main_pid
    ]
    has_rtl433 = any("rtl_433" in command for command in commands)
    has_ingest = any(
        "outpost" in command and "rtl433" in command and "ingest" in command
        for command in commands
    )
    return has_rtl433 and has_ingest


def _check_database(database_path: Path) -> int:
    if not database_path.is_file():
        raise FileNotFoundError(f"brak pliku {database_path}")

    uri = database_path.resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()
        if integrity is None or integrity[0] != "ok":
            result = integrity[0] if integrity else "brak wyniku"
            raise sqlite3.DatabaseError(f"integralność: {result}")

        versions = {
            row[0]
            for row in connection.execute(
                "SELECT version FROM schema_migrations"
            ).fetchall()
        }

    if not versions:
        raise sqlite3.DatabaseError("brak zastosowanych migracji")
    if max(versions) != CURRENT_SCHEMA_VERSION:
        raise sqlite3.DatabaseError(
            f"oczekiwano migracji {CURRENT_SCHEMA_VERSION}, "
            f"znaleziono {max(versions)}"
        )
    return max(versions)


def _latest_backup(database_path: Path) -> tuple[Path, float] | None:
    backup_directory = database_path.parent / "backups"
    if not backup_directory.is_dir():
        return None

    candidates = list(backup_directory.glob("*.sqlite"))
    if not candidates:
        return None

    latest = max(candidates, key=lambda path: path.stat().st_mtime)
    return latest, latest.stat().st_mtime


def _parse_timestamp(value: object) -> datetime:
    timestamp = datetime.fromisoformat(str(value))
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=UTC)
    return timestamp.astimezone(UTC)


def _format_age(seconds: int) -> str:
    if seconds < 60:
        return "mniej niż minutę temu"
    if seconds < 3600:
        return f"{seconds // 60} min temu"
    if seconds < 86400:
        return f"{seconds // 3600} godz. temu"
    return f"{seconds // 86400} dni temu"
