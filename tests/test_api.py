import json
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.request import urlopen

from app.api.server import create_api_server
from app.config.loader import load_config
from app.ingest.replay import replay_jsonl
from app.ingest.rtl433 import Rtl433FrameProcessor
from app.storage.database import initialize_database
from app.storage.repository import store_frame


def test_public_current_returns_latest_configured_reading(tmp_path: Path):
    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "outpost.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )
    initialize_database(database_path)

    processor = Rtl433FrameProcessor(config.devices, config.site.timezone)
    received_at = datetime(2026, 9, 24, 20, 0, tzinfo=UTC)
    frames = list(
        replay_jsonl(
            Path("tests/fixtures/rtl433-bresser-sample.jsonl"),
            processor,
            received_at,
        )
    )

    for frame in frames:
        device = next(item for item in config.devices if item.key == frame.device_key)
        store_frame(
            database_path,
            frame,
            site_id=config.site.id,
            node=config.node,
            device=device,
        )

    server = create_api_server(config, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        assert server.server_port != config.api.port
        url = f"http://127.0.0.1:{server.server_port}/api/v1/public/current"
        with urlopen(url, timeout=2) as response:
            payload = json.load(response)
            assert response.status == 200
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert payload["site"] == {
        "id": config.site.id,
        "name": config.site.name,
        "timezone": config.site.timezone,
    }
    assert payload["node"] == {
        "id": config.node.id,
        "name": config.node.name or config.site.name,
    }
    assert len(payload["devices"]) == 1

    latest_device = payload["devices"][0]
    assert latest_device["key"] == frames[-1].device_key
    assert latest_device["measured_at"] == frames[-1].measured_at.isoformat()
    assert latest_device["measurements"]["temperature"]["unit"] == "C"
    assert latest_device["measurements"]["humidity"]["unit"] == "%"
    assert latest_device["derived"]["dew_point"]["unit"] == "C"
    assert latest_device["derived"]["dew_point"]["value"] == 6.4


def test_public_current_returns_empty_devices_before_first_ingest(
    tmp_path: Path,
):
    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "new-outpost.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )

    server = create_api_server(config, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        url = f"http://127.0.0.1:{server.server_port}/api/v1/public/current"
        with urlopen(url, timeout=2) as response:
            payload = json.load(response)
            assert response.status == 200
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert payload["devices"] == []


def test_local_home_current_returns_private_zigbee_readings(tmp_path: Path):
    from app.ingest.zigbee2mqtt import normalize_message

    config = load_config(Path("config/examples/home-zigbee.yaml"))
    database_path = tmp_path / "home.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )
    initialize_database(database_path)
    device = next(
        item for item in config.devices if item.key == "zigbee2mqtt:air_quality"
    )
    frame = normalize_message(
        "zigbee2mqtt/air_quality",
        '{"co2": 2037, "formaldehyd": 234}',
        topic_prefix="zigbee2mqtt",
        site_timezone=config.site.timezone,
        received_at=datetime.now(UTC),
    )
    assert frame is not None
    store_frame(
        database_path,
        frame,
        site_id=config.site.id,
        node=config.node,
        device=device,
    )

    server = create_api_server(config, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/api/v1/local/home/current"
        with urlopen(url, timeout=2) as response:
            payload = json.load(response)
            assert response.headers["Cache-Control"] == "no-store"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    air_device = next(item for item in payload["devices"] if item["key"] == device.key)
    assert air_device["measurements"]["co2"]["value"] == 2037.0
    assert air_device["guidance"]["co2"]["label"] == "Przewietrz"
    assert air_device["guidance"]["formaldehyde"]["level"] == "warning"
    assert all(item["key"].startswith("zigbee2mqtt:") for item in payload["devices"])


def test_local_home_endpoint_is_disabled_without_dashboard_flag(tmp_path: Path):
    from urllib.error import HTTPError

    config = load_config(Path("config/examples/city-lab.yaml"))
    config = config.model_copy(
        update={"dashboard": config.dashboard.model_copy(update={"home_enabled": False})}
    )
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(tmp_path / "home-disabled.sqlite")}
            )
        }
    )
    server = create_api_server(config, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/api/v1/local/home/current"
        try:
            urlopen(url, timeout=2)
        except HTTPError as error:
            assert error.code == 404
        else:
            raise AssertionError("Expected the local home endpoint to be disabled")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_internal_health_checks_database_even_when_public_api_is_disabled(
    tmp_path: Path,
):
    from urllib.error import HTTPError

    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "health.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            ),
            "api": config.api.model_copy(update={"public_enabled": False}),
        }
    )

    server = create_api_server(config, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    health_url = (
        f"http://127.0.0.1:{server.server_port}/api/v1/internal/health"
    )

    try:
        with urlopen(health_url, timeout=2) as response:
            assert response.status == 200
            assert json.load(response) == {"status": "ok"}

        database_path.unlink()
        try:
            urlopen(health_url, timeout=2)
        except HTTPError as exc:
            assert exc.code == 503
            assert json.load(exc) == {"status": "error"}
        else:
            raise AssertionError("health endpoint should fail without its database")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_internal_health_is_disabled_by_config(tmp_path: Path):
    from urllib.error import HTTPError

    config = load_config(Path("config/examples/city-lab.yaml"))
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(tmp_path / "health.sqlite")}
            ),
            "api": config.api.model_copy(update={"internal_enabled": False}),
        }
    )

    server = create_api_server(config, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        try:
            urlopen(
                f"http://127.0.0.1:{server.server_port}/api/v1/internal/health",
                timeout=2,
            )
        except HTTPError as exc:
            assert exc.code == 404
        else:
            raise AssertionError("disabled internal endpoint should return 404")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_public_history_returns_aggregated_weather_buckets(tmp_path: Path):
    from app.normalizers.rtl433 import MeasurementDraft, NormalizedFrame

    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "history.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )
    initialize_database(database_path)
    device = config.devices[0]

    now = datetime.now(UTC)
    bucket_start = datetime.fromtimestamp(
        (int(now.timestamp()) // (15 * 60)) * (15 * 60) - (15 * 60),
        UTC,
    )
    for minute, temperature, humidity in ((1, 1.0, 70.0), (3, 3.0, 80.0)):
        measured_at = bucket_start + timedelta(minutes=minute)
        frame = NormalizedFrame(
            device_key=device.key,
            measured_at=measured_at,
            received_at=measured_at,
            measurements=(
                MeasurementDraft("temperature", temperature, "C"),
                MeasurementDraft("humidity", humidity, "%"),
                MeasurementDraft("battery_ok", 1.0, "bool"),
            ),
            raw={},
        )
        store_frame(
            database_path,
            frame,
            site_id=config.site.id,
            node=config.node,
            device=device,
        )

    server = create_api_server(config, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        url = f"http://127.0.0.1:{server.server_port}/api/v1/public/history?period=day"
        with urlopen(url, timeout=2) as response:
            payload = json.load(response)
            assert response.status == 200
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert payload["period"] == "day"
    assert payload["node"] == {
        "id": config.node.id,
        "name": config.node.name or config.site.name,
    }
    assert payload["bucket_seconds"] == 15 * 60
    assert len(payload["devices"]) == 1
    points = payload["devices"][0]["points"]
    assert len(points) == 1
    assert points[0]["measurements"]["temperature"] == {
        "average": 2.0,
        "min": 1.0,
        "max": 3.0,
        "unit": "C",
        "samples": 2,
    }
    assert points[0]["measurements"]["humidity"] == {
        "average": 75.0,
        "min": 70.0,
        "max": 80.0,
        "unit": "%",
        "samples": 2,
    }


def test_public_history_rejects_unknown_period(tmp_path: Path):
    from urllib.error import HTTPError

    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "history.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )

    server = create_api_server(config, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        url = (
            f"http://127.0.0.1:{server.server_port}"
            "/api/v1/public/history?period=decade"
        )
        try:
            urlopen(url, timeout=2)
        except HTTPError as error:
            assert error.code == 400
            assert json.load(error) == {
                "error": "invalid_period",
                "allowed": ["day", "week", "month", "year"],
            }
        else:
            raise AssertionError("Unknown period should return HTTP 400")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_public_history_periods_return_documented_rolling_windows(
    tmp_path: Path,
):
    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "history-periods.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )

    server = create_api_server(config, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    expected = {
        "day": (1, 15 * 60),
        "week": (7, 60 * 60),
        "month": (30, 6 * 60 * 60),
        "year": (365, 24 * 60 * 60),
    }
    try:
        for period, (days, bucket_seconds) in expected.items():
            url = (
                f"http://127.0.0.1:{server.server_port}"
                f"/api/v1/public/history?period={period}"
            )
            with urlopen(url, timeout=2) as response:
                payload = json.load(response)
                assert response.status == 200

            start_at = datetime.fromisoformat(payload["from"])
            end_at = datetime.fromisoformat(payload["to"])
            assert end_at - start_at == timedelta(days=days)
            assert payload["period"] == period
            assert payload["bucket_seconds"] == bucket_seconds
            assert len(payload["devices"]) == 1
            assert payload["devices"][0]["points"] == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)



def test_dashboard_is_served_from_api_root(tmp_path: Path):
    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "dashboard.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )

    server = create_api_server(config, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        icon_url = f"http://127.0.0.1:{server.server_port}/static/icons/radio-station.png"
        with urlopen(icon_url, timeout=2) as response:
            icon = response.read()
            assert response.status == 200
            assert response.headers.get_content_type() == "image/png"
            assert icon.startswith(bytes.fromhex("89504e470d0a1a0a"))
            assert int.from_bytes(icon[16:20], "big") == 512
            assert int.from_bytes(icon[20:24], "big") == 512

        with urlopen(f"http://127.0.0.1:{server.server_port}/", timeout=2) as response:
            html = response.read().decode("utf-8")
            assert response.status == 200
            assert response.headers.get_content_type() == "text/html"
            assert "Historia pogody" in html
            assert "Punkt rosy" in html
            assert "dew_point" in html
            assert 'rel="icon"' in html
            assert 'href="/static/icons/radio-station.png"' in html
            assert "Radio station — Magnific / Flaticon" in html
            assert 'id="themeToggle"' in html
            assert ':root[data-theme="dark"]' in html
            assert 'prefers-color-scheme: dark' in html
            assert 'localStorage.setItem("swo-theme", theme)' in html
            assert 'data-period="year"' in html
            assert "/api/v1/public/history?period=" in html
            assert '"Czujnik: " + device.name' in html
            assert "midnight-line" in html
            assert "historyRange.from" in html
            assert "historyRange.to" in html
            assert "maxGapMilliseconds" in html
            assert "range-bar" in html
            assert "item.timestamp-previous.timestamp>maxGapMilliseconds" in html
            assert "history.bucket_seconds" in html
            assert 'parts.weekday==="Mon"' in html
            assert "monthBoundaries" in html
            assert 'parts.month==="01"' in html
            assert "function updateDataStatus" in html
            assert "function updateSensorSelector" in html
            assert "picker.hidden=devices.length<2" in html
            assert "selectedDeviceKey" in html
            assert "latestWeather(currentWeather,weather)" in html
            assert "function setBatteryStatus" in html
            assert "Bateria: niska" in html
            assert "Bateria: OK" in html
            assert "bucketGap>1.5" in html
            assert "Puste przedziały (krok " in html
            assert 'bucketSeconds/3600+" h"' in html
            assert 'bucketSeconds/60+" min"' in html
            assert "markerStride" in html
            assert 'className="chart-tooltip"' in html
            assert 'function showTooltip(item,pointX,pointY)' in html
            assert 'dot.addEventListener("pointerenter"' in html
            assert 'dot.addEventListener("pointerleave"' in html
            assert 'range.textContent="Zakres: "' in html
            assert "Próbek: " in html
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
