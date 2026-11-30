import pytest

from app.derived import dew_point_c, dew_point_from_measurements


def test_dew_point_c_uses_magnus_approximation():
    assert dew_point_c(10, 80) == pytest.approx(6.7, abs=0.1)


def test_saturated_air_has_dew_point_equal_to_air_temperature():
    assert dew_point_c(10, 100) == pytest.approx(10)


@pytest.mark.parametrize("humidity", [0, -1, 101, float("nan"), float("inf")])
def test_invalid_humidity_returns_none(humidity):
    assert dew_point_c(10, humidity) is None


def test_missing_or_incompatible_measurements_return_none():
    assert dew_point_from_measurements({}) is None
    assert dew_point_from_measurements(
        {
            "temperature": {"value": 10, "unit": "F"},
            "humidity": {"value": 80, "unit": "%"},
        }
    ) is None


def test_dew_point_from_normalized_measurements():
    result = dew_point_from_measurements(
        {
            "temperature": {"value": 10, "unit": "C"},
            "humidity": {"value": 80, "unit": "%"},
        }
    )
    assert result == pytest.approx(6.7, abs=0.1)
