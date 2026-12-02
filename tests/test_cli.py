import csv
import io
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.api.server import create_api_server
from app.cli import main
from app.config.loader import load_config


def test_health_command_checks_explicit_api_url(tmp_path: Path, capsys):
    config = load_config(Path("config/examples/city-lab.yaml"))
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(tmp_path / "health.sqlite")}
            )
        }
    )
    server = create_api_server(config, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/api/v1/internal/health"

    try:
        exit_code = main(["health", "--url", url])
        captured = capsys.readouterr()
        assert exit_code == 0
        assert captured.out == f"API: OK · {url}\n"
        assert captured.err == ""

        exit_code = main(["health", "--url", url + "-missing"])
        captured = capsys.readouterr()
        assert exit_code == 1
        assert captured.out == ""
        assert "health endpoint not found or disabled" in captured.err

        database_path = tmp_path / "health.sqlite"
        database_path.unlink()
        exit_code = main(["health", "--url", url])
        captured = capsys.readouterr()
        assert exit_code == 1
        assert "API cannot read its SQLite database" in captured.err
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_health_command_uses_config_and_loopback_for_wildcard_bind(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    config = load_config(Path("config/examples/city-lab.yaml"))
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(tmp_path / "health.sqlite")}
            )
        }
    )
    server = create_api_server(config, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    config = config.model_copy(
        update={
            "api": config.api.model_copy(
                update={"host": "0.0.0.0", "port": server.server_port}
            )
        }
    )
    monkeypatch.setattr("app.cli.load_config", lambda _path: config)

    try:
        exit_code = main(
            ["health", "--config", "config/examples/city-lab.yaml"]
        )
        captured = capsys.readouterr()
        expected_url = (
            f"http://127.0.0.1:{server.server_port}/api/v1/internal/health"
        )
        assert exit_code == 0
        assert captured.out == f"API: OK · {expected_url}\n"
        assert captured.err == ""
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_config_validate_prints_site_and_node(capsys):
    exit_code = main(["config", "validate", "config/examples/city-lab.yaml"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out == "Configuration valid\nsite: city-lab\nnode: city-lab-core\n"
    assert captured.err == ""


def test_config_validate_reports_invalid_config(tmp_path: Path, capsys):
    path = tmp_path / "invalid.yaml"
    path.write_text("site: {}\n", encoding="utf-8")

    exit_code = main(["config", "validate", str(path)])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "Configuration validation failed" in captured.err


def test_zigbee2mqtt_ingest_requires_enabled_module_before_connecting(
    monkeypatch, capsys
):
    config = load_config(Path("config/examples/core-bunker.yaml"))
    monkeypatch.setattr("app.cli.load_config", lambda _path: config)
    monkeypatch.setattr(
        "app.cli.create_mqtt_client",
        lambda *_args: pytest.fail("MQTT client must not be created"),
    )

    exit_code = main(["zigbee2mqtt", "ingest"])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "modules.zigbee2mqtt.enabled must be true" in captured.err


def test_rtl433_replay_prints_reading_and_metric_counts(capsys):
    exit_code = main([
        "rtl433", "replay",
        "--config", "config/examples/city-lab.yaml",
        "--input", "tests/fixtures/rtl433-bresser-sample.jsonl",
    ])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out == "Replay complete\nreadings: 5\nmetrics: 15\n"
    assert captured.err == ""


def test_rtl433_replay_persists_to_configured_database(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    import sqlite3

    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "outpost.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )
    monkeypatch.setattr("app.cli.load_config", lambda _path: config)

    exit_code = main(
        [
            "rtl433",
            "replay",
            "--config",
            "config/examples/city-lab.yaml",
            "--input",
            "tests/fixtures/rtl433-bresser-sample.jsonl",
        ]
    )

    captured = capsys.readouterr()
    with sqlite3.connect(database_path) as connection:
        raw_event_count = connection.execute(
            "SELECT COUNT(*) FROM raw_events"
        ).fetchone()[0]
        measurement_count = connection.execute(
            "SELECT COUNT(*) FROM measurements"
        ).fetchone()[0]

    assert exit_code == 0
    assert captured.out == "Replay complete\nreadings: 5\nmetrics: 15\n"
    assert captured.err == ""
    assert raw_event_count == 5
    assert measurement_count == 15


def test_rtl433_ingest_persists_jsonl_from_stdin(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    import io
    import sqlite3

    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "outpost.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )
    monkeypatch.setattr("app.cli.load_config", lambda _path: config)

    fixture_line = (
        Path("tests/fixtures/rtl433-bresser-sample.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()[1]
    )
    monkeypatch.setattr(
        "app.cli.sys.stdin",
        io.StringIO("{}\n" + f"{fixture_line}\n{fixture_line}\n"),
    )

    exit_code = main(
        [
            "rtl433",
            "ingest",
            "--config",
            "config/examples/city-lab.yaml",
        ]
    )

    captured = capsys.readouterr()
    with sqlite3.connect(database_path) as connection:
        raw_event_count = connection.execute(
            "SELECT COUNT(*) FROM raw_events"
        ).fetchone()[0]
        measurement_count = connection.execute(
            "SELECT COUNT(*) FROM measurements"
        ).fetchone()[0]

    assert exit_code == 0
    assert captured.out == "Ingest complete\nreadings: 1\nmetrics: 3\n"
    assert "discarded invalid RTL-433 frame" in captured.err
    assert "stored reading: device=rtl433:Bresser-3CH:1:241 metrics=3" in captured.err
    assert raw_event_count == 1
    assert measurement_count == 3


def test_api_serve_starts_server(monkeypatch, capsys):
    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))

    class FakeServer:
        server_address = ("127.0.0.1", 8000)
        started = False

        def serve_forever(self):
            self.started = True

        def server_close(self):
            pass

    server = FakeServer()
    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr(
        cli,
        "create_api_server",
        lambda _config, **_kwargs: server,
        raising=False,
    )

    exit_code = cli.main(
        ["api", "serve", "--config", "config/examples/city-lab.yaml"]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out == "API listening at http://127.0.0.1:8000\n"
    assert captured.err == ""
    assert server.started


def test_api_serve_passes_host_override_to_server(monkeypatch, capsys):
    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    server_options = {}

    class FakeServer:
        server_address = ("192.168.1.249", 8000)

        def serve_forever(self):
            pass

        def server_close(self):
            pass

    server = FakeServer()

    def create_server(_config, *, host=None):
        server_options["host"] = host
        return server

    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr(cli, "create_api_server", create_server)

    exit_code = cli.main(
        [
            "api",
            "serve",
            "--config",
            "config/examples/city-lab.yaml",
            "--host",
            "192.168.1.249",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert server_options["host"] == "192.168.1.249"
    assert captured.out == "API listening at http://192.168.1.249:8000\n"
    assert captured.err == ""


def test_weather_current_prints_latest_reading(monkeypatch, capsys):
    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    reading = {
        "device_key": "rtl433:Bresser-3CH:1:241",
        "measured_at": "2026-10-19T14:48:31+00:00",
        "received_at": "2026-10-19T14:48:32+00:00",
        "measurements": {
            "temperature": {"value": 10.444, "unit": "C"},
            "humidity": {"value": 79.0, "unit": "%"},
            "battery_ok": {"value": 1.0, "unit": "bool"},
        },
    }

    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr(
        cli,
        "get_latest_reading",
        lambda _database_path, _device_key: reading,
        raising=False,
    )

    exit_code = cli.main(
        ["weather", "current", "--config", "config/examples/city-lab.yaml"]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert config.site.name in captured.out
    assert "Pomiar: 19.10.2026, 16:48" in captured.out
    assert "Temperatura: 10,4 °C" in captured.out
    assert "Wilgotność: 79%" in captured.out
    assert "Punkt rosy: 7,0 °C" in captured.out
    assert "Bateria: OK" in captured.out
    assert captured.err == ""


def test_weather_current_reports_when_no_reading_exists(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "outpost.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )

    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr(
        cli,
        "get_latest_reading",
        lambda _database_path, _device_key: None,
    )

    exit_code = cli.main(
        ["weather", "current", "--config", "config/examples/city-lab.yaml"]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out == "Brak zapisanych pomiarów.\n"
    assert captured.err == ""


def test_weather_current_fetches_and_formats_api_response(
    monkeypatch,
    capsys,
):
    import json
    from io import BytesIO

    from app import cli

    payload = {
        "site": {
            "id": "city-lab",
            "name": "City Lab",
            "timezone": "Europe/Warsaw",
        },
        "devices": [
            {
                "key": "rtl433:Bresser-3CH:1:241",
                "name": "City Lab weather sensor",
                "type": "weather_sensor",
                "measured_at": "2026-10-19T14:48:31+00:00",
                "received_at": "2026-10-19T14:48:32+00:00",
                "measurements": {
                    "temperature": {"value": 10.444, "unit": "C"},
                    "humidity": {"value": 79.0, "unit": "%"},
                    "battery_ok": {"value": 1.0, "unit": "bool"},
                },
            }
        ],
    }
    requested = {}

    def fake_urlopen(url, *, timeout):
        requested["url"] = url
        requested["timeout"] = timeout
        return BytesIO(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr(cli, "urlopen", fake_urlopen, raising=False)

    exit_code = cli.main(
        [
            "weather",
            "current",
            "--url",
            "http://192.168.1.249:8000/api/v1/public/current",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert requested == {
        "url": "http://192.168.1.249:8000/api/v1/public/current",
        "timeout": 2,
    }
    assert "City Lab" in captured.out
    assert "Pomiar: 19.10.2026, 16:48" in captured.out
    assert "Temperatura: 10,4 °C" in captured.out
    assert "Wilgotność: 79%" in captured.out
    assert "Punkt rosy: 7,0 °C" in captured.out
    assert "Bateria: OK" in captured.out
    assert captured.err == ""


def test_weather_current_uses_environment_config_without_flag(
    monkeypatch,
    capsys,
    tmp_path: Path,
):
    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    environment_path = tmp_path / "city-lab.yaml"
    loaded_paths = []

    monkeypatch.setenv("OUTPOST_CONFIG", str(environment_path))
    monkeypatch.setattr(
        cli,
        "load_config",
        lambda path: loaded_paths.append(path) or config,
    )
    monkeypatch.setattr(cli, "initialize_database", lambda _path: None)
    monkeypatch.setattr(cli, "get_latest_reading", lambda *_args: None)

    exit_code = cli.main(["weather", "current"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert loaded_paths == [environment_path]
    assert captured.out == "Brak zapisanych pomiarów.\n"
    assert captured.err == ""



def test_weather_history_formats_aggregates_in_site_timezone(
    monkeypatch,
    capsys,
):
    from datetime import timedelta

    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    calls = []
    point = {
        "at": "2026-11-25T12:00:00+00:00",
        "measurements": {
            "temperature": {
                "average": 10.25,
                "min": 9.5,
                "max": 11.0,
                "unit": "C",
                "samples": 4,
            },
            "humidity": {
                "average": 63.0,
                "min": 60.0,
                "max": 66.0,
                "unit": "%",
                "samples": 5,
            },
        },
    }

    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr(cli, "initialize_database", lambda _path: None)

    def fake_history(database_path, device_key, *, start_at, end_at, bucket_seconds):
        calls.append((device_key, start_at, end_at, bucket_seconds))
        return [point]

    monkeypatch.setattr(cli, "get_reading_history", fake_history)

    exit_code = cli.main(
        [
            "weather",
            "history",
            "--period",
            "week",
            "--config",
            "config/examples/city-lab.yaml",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Kraków, Ugorek, PL — historia: ostatnie 7 dni" in captured.out
    assert "25.11.2026 13:00" in captured.out
    assert "10,2 [9,5–11,0] °C (n=4)" in captured.out
    assert "63,0 [60,0–66,0] % (n=5)" in captured.out
    assert len(calls) == 1
    assert calls[0][0] == config.devices[0].key
    assert calls[0][2] - calls[0][1] == timedelta(days=7)
    assert calls[0][3] == 3600
    assert captured.err == ""


def test_weather_history_reports_empty_range(monkeypatch, capsys):
    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr(cli, "initialize_database", lambda _path: None)
    monkeypatch.setattr(
        cli,
        "get_reading_history",
        lambda *_args, **_kwargs: [],
    )

    exit_code = cli.main(["weather", "history"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Brak zapisanych pomiarów w wybranym zakresie." in captured.out
    assert captured.err == ""

def test_weather_history_exports_csv(monkeypatch, capsys):
    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    point = {
        "at": "2026-11-25T12:00:00+00:00",
        "measurements": {
            "temperature": {
                "average": 10.25,
                "min": 9.5,
                "max": 11.0,
                "unit": "C",
                "samples": 4,
            },
            "humidity": {
                "average": 63.0,
                "min": 60.0,
                "max": 66.0,
                "unit": "%",
                "samples": 5,
            },
        },
    }

    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr(cli, "initialize_database", lambda _path: None)
    monkeypatch.setattr(
        cli,
        "get_reading_history",
        lambda *_args, **_kwargs: [point],
    )

    exit_code = cli.main(
        [
            "weather",
            "history",
            "--period",
            "week",
            "--format",
            "csv",
            "--config",
            "config/examples/city-lab.yaml",
        ]
    )

    captured = capsys.readouterr()
    rows = list(csv.reader(io.StringIO(captured.out)))
    assert exit_code == 0
    assert rows[0] == [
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
    assert rows[1] == [
        "2026-11-25T12:00:00+00:00",
        config.devices[0].name,
        "10.25",
        "9.5",
        "11.0",
        "4",
        "63.0",
        "60.0",
        "66.0",
        "5",
    ]
    assert captured.err == ""

def test_weather_history_csv_writes_to_output_file(tmp_path, monkeypatch, capsys):
    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    output_path = tmp_path / "weather.csv"
    point = {
        "at": "2026-11-25T12:00:00+00:00",
        "measurements": {
            "temperature": {
                "average": 10.0,
                "min": 9.0,
                "max": 11.0,
                "samples": 2,
            },
            "humidity": {
                "average": 63.0,
                "min": 60.0,
                "max": 66.0,
                "samples": 3,
            },
        },
    }
    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr(cli, "initialize_database", lambda _path: None)
    monkeypatch.setattr(
        cli,
        "get_reading_history",
        lambda *_args, **_kwargs: [point],
    )

    exit_code = cli.main(
        [
            "weather",
            "history",
            "--format",
            "csv",
            "--output",
            str(output_path),
            "--config",
            "config/examples/city-lab.yaml",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert output_path.read_text(encoding="utf-8").startswith("timestamp_utc,sensor,")
    assert "2026-11-25T12:00:00+00:00" in output_path.read_text(encoding="utf-8")
    assert captured.out == ""
    assert captured.err == f"History written to {output_path}\n"

def test_weather_history_accepts_custom_range_and_bucket(monkeypatch, capsys):
    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    calls = []
    point = {
        "at": "2026-11-24T11:00:00+00:00",
        "measurements": {},
    }
    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr(cli, "initialize_database", lambda _path: None)

    def fake_history(database_path, device_key, *, start_at, end_at, bucket_seconds):
        calls.append((start_at, end_at, bucket_seconds))
        return [point]

    monkeypatch.setattr(cli, "get_reading_history", fake_history)

    exit_code = cli.main(
        [
            "weather",
            "history",
            "--from",
            "2026-11-24T12:00:00+01:00",
            "--to",
            "2026-11-24T14:00:00+01:00",
            "--bucket",
            "15m",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert calls[0][0].isoformat() == "2026-11-24T11:00:00+00:00"
    assert calls[0][1].isoformat() == "2026-11-24T13:00:00+00:00"
    assert calls[0][2] == 15 * 60
    assert "zakres 24.11.2026 12:00–24.11.2026 14:00 · kubełek 15m" in captured.out
    assert captured.err == ""


def test_weather_history_requires_timezone_offset_for_custom_range(
    monkeypatch,
    capsys,
):
    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr(cli, "initialize_database", lambda _path: None)

    exit_code = cli.main(
        [
            "weather",
            "history",
            "--from",
            "2026-11-24T12:00:00",
            "--to",
            "2026-11-24T14:00:00",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 2
    assert "--from must include a timezone offset" in captured.err




def test_backup_creates_verified_timestamped_database_copy(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    import sqlite3

    from app import cli
    from app.config.loader import load_config
    from app.storage.database import initialize_database

    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "outpost-live.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )
    initialize_database(database_path)
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "INSERT INTO system_events (level, component, message) "
            "VALUES ('INFO', 'test', 'preserve me')"
        )

    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    exit_code = cli.main(["backup"])

    captured = capsys.readouterr()
    backup_path = Path(
        captured.out.removeprefix("Backup created: ").strip()
    )
    assert exit_code == 0
    assert backup_path.parent == tmp_path / "backups"
    assert backup_path.name.startswith("outpost-live-")
    with sqlite3.connect(backup_path) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute(
            "SELECT message FROM system_events"
        ).fetchall() == [("preserve me",)]
    assert captured.err == ""


def test_backup_does_not_overwrite_existing_output(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    from app import cli
    from app.config.loader import load_config
    from app.storage.database import initialize_database

    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "outpost.sqlite"
    backup_path = tmp_path / "existing.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )
    initialize_database(database_path)
    backup_path.write_text("keep this file", encoding="utf-8")
    monkeypatch.setattr(cli, "load_config", lambda _path: config)

    exit_code = cli.main(["backup", "--output", str(backup_path)])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "File exists" in captured.err
    assert backup_path.read_text(encoding="utf-8") == "keep this file"


def test_backup_reports_missing_database_without_creating_backup(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "missing.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )
    monkeypatch.setattr(cli, "load_config", lambda _path: config)

    exit_code = cli.main(["backup"])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "Database does not exist" in captured.err
    assert not database_path.exists()
    assert not (tmp_path / "backups").exists()



def test_restore_creates_verified_database_copy(tmp_path: Path, capsys):
    import sqlite3

    from app import cli
    from app.storage.database import initialize_database

    backup_path = tmp_path / "backup.sqlite"
    restored_path = tmp_path / "restored" / "outpost.sqlite"
    initialize_database(backup_path)
    with sqlite3.connect(backup_path) as connection:
        connection.execute(
            "INSERT INTO system_events (level, component, message) "
            "VALUES ('INFO', 'test', 'restored data')"
        )

    exit_code = cli.main(
        ["restore", "--input", str(backup_path), "--output", str(restored_path)]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out == f"Database restored and verified: {restored_path}\n"
    assert captured.err == ""
    with sqlite3.connect(restored_path) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute(
            "SELECT message FROM system_events"
        ).fetchall() == [("restored data",)]


def test_restore_does_not_overwrite_existing_output(tmp_path: Path, capsys):
    from app import cli
    from app.storage.database import initialize_database

    backup_path = tmp_path / "backup.sqlite"
    restored_path = tmp_path / "existing.sqlite"
    initialize_database(backup_path)
    restored_path.write_text("keep this file", encoding="utf-8")

    exit_code = cli.main(
        ["restore", "--input", str(backup_path), "--output", str(restored_path)]
    )

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "File exists" in captured.err
    assert restored_path.read_text(encoding="utf-8") == "keep this file"


def test_restore_rejects_invalid_database_and_removes_partial_output(
    tmp_path: Path, capsys
):
    from app import cli

    backup_path = tmp_path / "not-a-database.sqlite"
    restored_path = tmp_path / "restored.sqlite"
    backup_path.write_text("not sqlite", encoding="utf-8")

    exit_code = cli.main(
        ["restore", "--input", str(backup_path), "--output", str(restored_path)]
    )

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert captured.err
    assert not restored_path.exists()


def _seed_status_database(database_path: Path, config, received_at, battery_ok: int):
    import sqlite3

    from app.storage.database import initialize_database

    initialize_database(database_path)
    device = next(item for item in config.devices if item.type == "weather_sensor")
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "INSERT INTO nodes (node_id, site_id, role) VALUES (?, ?, ?)",
            (config.node.id, config.site.id, config.node.role),
        )
        connection.execute(
            "INSERT INTO devices (device_key, node_id, name, type, public) "
            "VALUES (?, ?, ?, ?, ?)",
            (device.key, config.node.id, device.name, device.type, device.public),
        )
        cursor = connection.execute(
            "INSERT INTO raw_events (source, device_key, received_at, raw_json) "
            "VALUES ('rtl433', ?, ?, '{}')",
            (device.key, received_at.isoformat()),
        )
        raw_event_id = cursor.lastrowid
        connection.executemany(
            "INSERT INTO measurements "
            "(device_key, metric, value, unit, measured_at, received_at, raw_event_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    device.key,
                    "temperature",
                    12.5,
                    "C",
                    received_at.isoformat(),
                    received_at.isoformat(),
                    raw_event_id,
                ),
                (
                    device.key,
                    "humidity",
                    65,
                    "%",
                    received_at.isoformat(),
                    received_at.isoformat(),
                    raw_event_id,
                ),
                (
                    device.key,
                    "battery_ok",
                    battery_ok,
                    "bool",
                    received_at.isoformat(),
                    received_at.isoformat(),
                    raw_event_id,
                ),
            ],
        )


def test_status_reports_database_sensor_battery_and_latest_backup(
    tmp_path: Path, monkeypatch, capsys
):
    from datetime import UTC, datetime

    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "outpost.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )
    _seed_status_database(database_path, config, datetime.now(UTC), 1)
    backup_path = tmp_path / "backups" / "outpost-latest.sqlite"
    backup_path.parent.mkdir()
    backup_path.write_bytes(b"backup marker")
    monkeypatch.setattr(
        "app.status.shutil.disk_usage",
        lambda _path: SimpleNamespace(
            total=10 * 1024**3,
            used=8 * 1024**3,
            free=2 * 1024**3,
        ),
    )
    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr("app.status._systemd_is_available", lambda: False)

    exit_code = cli.main(["status"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Baza: OK · integralność OK · migracja 1/1" in captured.out
    assert f"Czujnik {config.devices[0].name}: OK" in captured.out
    assert "bateria OK" in captured.out
    assert "Backup: outpost-latest.sqlite" in captured.out
    assert captured.err == ""


def test_status_warns_for_stale_sensor_and_low_battery(
    tmp_path: Path, monkeypatch, capsys
):
    from datetime import UTC, datetime, timedelta

    from app import cli
    from app.config.loader import load_config

    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "outpost.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )
    old_reading = datetime.now(UTC) - timedelta(hours=1)
    _seed_status_database(database_path, config, old_reading, 0)
    backup_path = tmp_path / "backups" / "outpost-latest.sqlite"
    backup_path.parent.mkdir()
    backup_path.write_bytes(b"backup marker")
    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr("app.status._systemd_is_available", lambda: False)

    exit_code = cli.main(["status"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "NIEAKTUALNY" in captured.out
    assert "niska bateria" in captured.out


def test_status_reports_missing_database_without_creating_it(
    tmp_path: Path, monkeypatch, capsys
):
    from app import cli
    from app.config.loader import load_config

    database_path = tmp_path / "missing.sqlite"
    config = load_config(Path("config/examples/city-lab.yaml"))
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )
    monkeypatch.setattr(cli, "load_config", lambda _path: config)
    monkeypatch.setattr("app.status._systemd_is_available", lambda: False)

    exit_code = cli.main(["status"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Baza: BŁĄD" in captured.out
    assert "Backup: BRAK" in captured.out
    assert not database_path.exists()
