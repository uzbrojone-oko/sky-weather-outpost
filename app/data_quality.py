"""Conservative quality flags for current weather readings."""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import UTC, datetime

READING_STALE_AFTER_SECONDS = 15 * 60
SUSPECT_TEMPERATURE_MIN_C = -50.0
SUSPECT_TEMPERATURE_MAX_C = 60.0


def assess_reading_quality(
    measurements: Mapping[str, Mapping[str, object]],
    received_at: object,
    *,
    measured_at: object = None,
    now: datetime | None = None,
) -> dict[str, object]:
    """Return coarse quality flags without changing or discarding stored data.

    Humidity outside 0–100% is invalid. Values at either boundary and
    temperatures outside the sensor's broad -50–60 °C operating envelope are
    marked suspect. A reading becomes stale 15 minutes after receipt.
    """
    flags: list[str] = []
    current_time = now or datetime.now(UTC)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("now must be timezone-aware")

    received_time = _parse_timestamp(received_at)
    age_seconds: int | None = None
    if received_time is None:
        flags.append("invalid")
    else:
        age_seconds = int((current_time.astimezone(UTC) - received_time).total_seconds())
        if age_seconds > READING_STALE_AFTER_SECONDS:
            flags.append("stale")

    if _has_invalid_measurement(measurements):
        flags.append("invalid")
    if _has_suspect_measurement(measurements):
        flags.append("suspect")

    measured_time = _parse_timestamp(measured_at) if measured_at is not None else None
    if measured_at is not None and measured_time is None:
        if "invalid" not in flags:
            flags.append("invalid")
    elif measured_time is not None:
        skew_seconds = (measured_time - current_time.astimezone(UTC)).total_seconds()
        if skew_seconds > 5 * 60 and "suspect" not in flags:
            flags.append("suspect")

    status = next(
        (candidate for candidate in ("invalid", "suspect", "stale") if candidate in flags),
        "ok",
    )
    return {"status": status, "flags": flags, "age_seconds": age_seconds}


def _parse_timestamp(value: object) -> datetime | None:
    if value is None:
        return None
    try:
        timestamp = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        return timestamp.replace(tzinfo=UTC)
    return timestamp.astimezone(UTC)


def _has_invalid_measurement(measurements: Mapping[str, Mapping[str, object]]) -> bool:
    expected_units = {"temperature": "C", "humidity": "%", "battery_ok": "bool"}
    for metric, expected_unit in expected_units.items():
        measurement = measurements.get(metric)
        if measurement is None:
            continue
        if not isinstance(measurement, Mapping):
            return True
        value = measurement.get("value")
        if isinstance(value, bool) or not isinstance(value, int | float):
            return True
        if not math.isfinite(float(value)) or measurement.get("unit") != expected_unit:
            return True
        if metric == "humidity" and not 0 <= float(value) <= 100:
            return True
        if metric == "battery_ok" and float(value) not in (0, 1):
            return True
    return False


def _has_suspect_measurement(measurements: Mapping[str, Mapping[str, object]]) -> bool:
    temperature = measurements.get("temperature")
    if isinstance(temperature, Mapping):
        value = temperature.get("value")
        if (
            isinstance(value, int | float)
            and not isinstance(value, bool)
            and math.isfinite(float(value))
            and not SUSPECT_TEMPERATURE_MIN_C <= float(value) <= SUSPECT_TEMPERATURE_MAX_C
        ):
            return True

    humidity = measurements.get("humidity")
    if isinstance(humidity, Mapping):
        value = humidity.get("value")
        if (
            isinstance(value, int | float)
            and not isinstance(value, bool)
            and math.isfinite(float(value))
            and float(value) in (0, 100)
        ):
            return True
    return False
