from datetime import UTC, datetime, timedelta

import pytest

from app.data_quality import READING_STALE_AFTER_SECONDS, assess_reading_quality
from app.normalizers.rtl433 import FrameError, normalize


NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
GOOD_MEASUREMENTS = {
    "temperature": {"value": 21.5, "unit": "C"},
    "humidity": {"value": 53.0, "unit": "%"},
    "battery_ok": {"value": 1.0, "unit": "bool"},
}


def test_fresh_reading_has_ok_quality():
    quality = assess_reading_quality(
        GOOD_MEASUREMENTS,
        (NOW - timedelta(minutes=1)).isoformat(),
        measured_at=(NOW - timedelta(minutes=1)).isoformat(),
        now=NOW,
    )

    assert quality == {"status": "ok", "flags": [], "age_seconds": 60}


def test_reading_older_than_freshness_window_is_stale():
    quality = assess_reading_quality(
        GOOD_MEASUREMENTS,
        (NOW - timedelta(seconds=READING_STALE_AFTER_SECONDS + 1)).isoformat(),
        now=NOW,
    )

    assert quality["status"] == "stale"
    assert quality["flags"] == ["stale"]


@pytest.mark.parametrize(
    "measurements",
    (
        {
            **GOOD_MEASUREMENTS,
            "humidity": {"value": 100.0, "unit": "%"},
        },
        {
            **GOOD_MEASUREMENTS,
            "temperature": {"value": -55.0, "unit": "C"},
        },
    ),
)
def test_extreme_but_possible_values_are_suspect(measurements):
    quality = assess_reading_quality(
        measurements,
        NOW.isoformat(),
        now=NOW,
    )

    assert quality["status"] == "suspect"
    assert quality["flags"] == ["suspect"]


@pytest.mark.parametrize(
    "measurements",
    (
        {
            **GOOD_MEASUREMENTS,
            "humidity": {"value": 101.0, "unit": "%"},
        },
        {
            **GOOD_MEASUREMENTS,
            "battery_ok": {"value": 0.5, "unit": "bool"},
        },
    ),
)
def test_out_of_domain_measurement_is_invalid(measurements):
    quality = assess_reading_quality(
        measurements,
        NOW.isoformat(),
        now=NOW,
    )

    assert quality["status"] == "invalid"
    assert quality["flags"] == ["invalid"]


def test_non_finite_measurement_is_invalid():
    measurements = {
        **GOOD_MEASUREMENTS,
        "temperature": {"value": float("nan"), "unit": "C"},
    }

    quality = assess_reading_quality(
        measurements,
        NOW.isoformat(),
        now=NOW,
    )

    assert quality["status"] == "invalid"
    assert quality["flags"] == ["invalid"]


def test_missing_or_unparseable_receive_time_is_invalid():
    quality = assess_reading_quality(
        GOOD_MEASUREMENTS,
        "not-a-timestamp",
        now=NOW,
    )

    assert quality == {"status": "invalid", "flags": ["invalid"], "age_seconds": None}


def test_future_source_timestamp_is_suspect():
    quality = assess_reading_quality(
        GOOD_MEASUREMENTS,
        NOW.isoformat(),
        measured_at=(NOW + timedelta(minutes=6)).isoformat(),
        now=NOW,
    )

    assert quality["status"] == "suspect"
    assert quality["flags"] == ["suspect"]


def test_flags_keep_all_findings_and_prioritize_invalid_status():
    measurements = {
        **GOOD_MEASUREMENTS,
        "temperature": {"value": 100.0, "unit": "C"},
        "humidity": {"value": 101.0, "unit": "%"},
    }
    quality = assess_reading_quality(
        measurements,
        (NOW - timedelta(seconds=READING_STALE_AFTER_SECONDS + 1)).isoformat(),
        now=NOW,
    )

    assert quality == {
        "status": "invalid",
        "flags": ["stale", "invalid", "suspect"],
        "age_seconds": READING_STALE_AFTER_SECONDS + 1,
    }


def test_naive_now_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        assess_reading_quality(GOOD_MEASUREMENTS, NOW.isoformat(), now=NOW.replace(tzinfo=None))


def test_non_finite_source_value_is_rejected():
    with pytest.raises(FrameError, match="not finite"):
        normalize(
            {
                "model": "Bresser-3CH",
                "id": 241,
                "temperature_C": float("nan"),
            },
            "Europe/Warsaw",
            NOW,
        )
