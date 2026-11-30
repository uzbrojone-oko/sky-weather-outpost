import json
from pathlib import Path
from types import SimpleNamespace

from app import cli
from app.config.loader import load_config
from app.storage.database import initialize_database


def test_status_json_contains_machine_readable_check_results(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "status.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            )
        }
    )
    initialize_database(database_path)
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

    exit_code = cli.main(["status", "--format", "json"])

    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert exit_code == 1
    assert report["status"] == "warning"
    assert report["location"] == config.site.name
    assert report["node"] == config.node.name
    assert [check["component"] for check in report["checks"]] == [
        "database",
        "sensor",
        "disk",
        "backup",
    ]
    assert report["checks"][0]["status"] == "ok"
    assert report["checks"][0]["schema_version"] == 1
    assert report["checks"][1]["status"] == "missing"
    assert report["checks"][1]["device_key"] == config.devices[0].key
    assert report["checks"][2]["status"] == "ok"
    assert report["checks"][2]["minimum_free_bytes"] == 1024 * 1024 * 1024
    assert report["checks"][3]["status"] == "missing"
    assert captured.err == ""
