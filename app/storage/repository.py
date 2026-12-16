import json
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path

from app.config.models import DeviceConfig, NodeConfig
from app.normalizers.rtl433 import NormalizedFrame

_LOCK_RETRIES = 3
_LOCK_RETRY_DELAY_SECONDS = 0.2


def store_frame(
    database_path: Path,
    frame: NormalizedFrame,
    *,
    site_id: str,
    node: NodeConfig,
    device: DeviceConfig,
) -> None:
    if device.key != frame.device_key:
        raise ValueError(
            f"Device {device.key!r} does not match frame {frame.device_key!r}"
        )

    received_at = frame.received_at.isoformat()
    measured_at = (
        frame.measured_at.isoformat() if frame.measured_at is not None else None
    )
    raw_json = json.dumps(frame.raw, separators=(",", ":"), sort_keys=True)

    for attempt in range(_LOCK_RETRIES):
        try:
            _store_frame_transaction(
                database_path,
                frame,
                site_id=site_id,
                node=node,
                device=device,
                received_at=received_at,
                measured_at=measured_at,
                raw_json=raw_json,
            )
        except sqlite3.OperationalError as exc:
            message = str(exc).casefold()
            if attempt == _LOCK_RETRIES - 1 or not any(
                phrase in message for phrase in ("database is locked", "database is busy")
            ):
                raise
            time.sleep(_LOCK_RETRY_DELAY_SECONDS * (2**attempt))
        else:
            return


def _store_frame_transaction(
    database_path: Path,
    frame: NormalizedFrame,
    *,
    site_id: str,
    node: NodeConfig,
    device: DeviceConfig,
    received_at: str,
    measured_at: str | None,
    raw_json: str,
) -> None:
    with sqlite3.connect(database_path) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            """
            INSERT INTO nodes (node_id, site_id, role)
            VALUES (?, ?, ?)
            ON CONFLICT (node_id) DO UPDATE SET
                site_id = excluded.site_id,
                role = excluded.role
            """,
            (node.id, site_id, node.role),
        )
        connection.execute(
            """
            INSERT INTO devices (device_key, node_id, name, type, public)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (device_key) DO UPDATE SET
                node_id = excluded.node_id,
                name = excluded.name,
                type = excluded.type,
                public = excluded.public
            """,
            (device.key, node.id, device.name, device.type, device.public),
        )
        cursor = connection.execute(
            """
            INSERT INTO raw_events (source, device_key, received_at, raw_json)
            VALUES (?, ?, ?, ?)
            """,
            (frame.source, frame.device_key, received_at, raw_json),
        )
        raw_event_id = cursor.lastrowid

        connection.executemany(
            """
            INSERT INTO measurements (
                device_key,
                metric,
                value,
                unit,
                measured_at,
                received_at,
                raw_event_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    frame.device_key,
                    measurement.metric,
                    measurement.value,
                    measurement.unit,
                    measured_at,
                    received_at,
                    raw_event_id,
                )
                for measurement in frame.measurements
            ],
        )


def get_latest_reading(
    database_path: Path,
    device_key: str,
) -> dict[str, object] | None:
    with sqlite3.connect(database_path) as connection:
        event = connection.execute(
            """
            SELECT raw_event_id
            FROM measurements
            WHERE device_key = ?
            ORDER BY COALESCE(measured_at, received_at) DESC, measurement_id DESC
            LIMIT 1
            """,
            (device_key,),
        ).fetchone()

        if event is None:
            return None

        rows = connection.execute(
            """
            SELECT metric, value, unit, measured_at, received_at
            FROM measurements
            WHERE raw_event_id = ?
            ORDER BY measurement_id
            """,
            (event[0],),
        ).fetchall()

    if not rows:
        return None

    return {
        "device_key": device_key,
        "measured_at": rows[0][3],
        "received_at": rows[0][4],
        "measurements": {
            row[0]: {"value": row[1], "unit": row[2]}
            for row in rows
        },
    }


def get_latest_measurements(
    database_path: Path,
    device_key: str,
) -> dict[str, object] | None:
    """Return the latest value of each metric, even when MQTT sends partial updates."""
    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(
            """
            SELECT measurement.metric, measurement.value, measurement.unit,
                   measurement.measured_at, measurement.received_at
            FROM measurements AS measurement
            JOIN (
                SELECT metric, MAX(measurement_id) AS measurement_id
                FROM measurements
                WHERE device_key = ?
                GROUP BY metric
            ) AS latest USING (measurement_id)
            ORDER BY measurement.metric
            """,
            (device_key,),
        ).fetchall()

    if not rows:
        return None

    measurements: dict[str, dict[str, object]] = {}
    for metric, value, unit, measured_at, received_at in rows:
        measurements.setdefault(metric, {"value": value, "unit": unit})

    return {
        "device_key": device_key,
        "measured_at": rows[0][3],
        "received_at": rows[0][4],
        "measurements": measurements,
    }


def get_reading_history(
    database_path: Path,
    device_key: str,
    *,
    start_at: datetime,
    end_at: datetime,
    bucket_seconds: int,
    metrics: tuple[str, ...] = ("temperature", "humidity"),
) -> list[dict[str, object]]:
    """Return metric aggregates for a UTC time range."""
    if start_at.tzinfo is None or end_at.tzinfo is None:
        raise ValueError("History range timestamps must be timezone-aware")
    if end_at <= start_at:
        raise ValueError("History end_at must be later than start_at")
    if bucket_seconds <= 0:
        raise ValueError("bucket_seconds must be positive")
    if not metrics or any(not metric for metric in metrics):
        raise ValueError("metrics must contain at least one non-empty name")

    start_utc = start_at.astimezone(UTC)
    end_utc = end_at.astimezone(UTC)
    metric_placeholders = ", ".join("?" for _ in metrics)

    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(
            f"""
            SELECT metric, value, unit, COALESCE(measured_at, received_at)
            FROM measurements
            WHERE device_key = ?
              AND metric IN ({metric_placeholders})
              AND COALESCE(measured_at, received_at) >= ?
              AND COALESCE(measured_at, received_at) < ?
            ORDER BY COALESCE(measured_at, received_at), measurement_id
            """,
            (device_key, *metrics, start_utc.isoformat(), end_utc.isoformat()),
        ).fetchall()

    buckets: dict[int, dict[str, dict[str, object]]] = {}
    for metric, value, unit, timestamp in rows:
        measured_at = datetime.fromisoformat(timestamp)
        if measured_at.tzinfo is None:
            measured_at = measured_at.replace(tzinfo=UTC)

        bucket_start = (
            int(measured_at.astimezone(UTC).timestamp()) // bucket_seconds
        ) * bucket_seconds
        metric_values = buckets.setdefault(bucket_start, {})
        aggregate = metric_values.setdefault(
            metric,
            {
                "sum": 0.0,
                "min": value,
                "max": value,
                "unit": unit,
                "samples": 0,
            },
        )
        aggregate["sum"] = float(aggregate["sum"]) + value
        aggregate["min"] = min(float(aggregate["min"]), value)
        aggregate["max"] = max(float(aggregate["max"]), value)
        aggregate["samples"] = int(aggregate["samples"]) + 1

    points: list[dict[str, object]] = []
    for bucket_start in sorted(buckets):
        measurements = {}
        for metric, aggregate in buckets[bucket_start].items():
            count = int(aggregate["samples"])
            measurements[metric] = {
                "average": round(float(aggregate["sum"]) / count, 3),
                "min": aggregate["min"],
                "max": aggregate["max"],
                "unit": aggregate["unit"],
                "samples": count,
            }

        points.append(
            {
                "at": datetime.fromtimestamp(bucket_start, UTC).isoformat(),
                "measurements": measurements,
            }
        )

    return points
