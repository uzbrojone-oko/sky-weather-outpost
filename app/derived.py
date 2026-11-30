from __future__ import annotations

from collections.abc import Mapping
from math import isfinite, log


def dew_point_c(
    temperature_c: float,
    relative_humidity_percent: float,
) -> float | None:
    """Calculate dew point in Celsius using the Magnus approximation."""
    try:
        temperature = float(temperature_c)
        humidity = float(relative_humidity_percent)
    except (OverflowError, TypeError, ValueError):
        return None

    if (
        not isfinite(temperature)
        or not isfinite(humidity)
        or humidity <= 0
        or humidity > 100
        or temperature <= -243.12
    ):
        return None

    coefficient_a = 17.62
    coefficient_b = 243.12
    gamma = log(humidity / 100) + (
        coefficient_a * temperature / (coefficient_b + temperature)
    )
    return coefficient_b * gamma / (coefficient_a - gamma)


def dew_point_from_measurements(
    measurements: Mapping[str, object],
) -> float | None:
    temperature = measurements.get("temperature")
    humidity = measurements.get("humidity")
    if not isinstance(temperature, Mapping) or not isinstance(humidity, Mapping):
        return None
    if temperature.get("unit") != "C" or humidity.get("unit") != "%":
        return None

    try:
        return dew_point_c(
            float(temperature["value"]),
            float(humidity["value"]),
        )
    except (KeyError, OverflowError, TypeError, ValueError):
        return None
