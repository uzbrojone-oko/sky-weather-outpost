import json
from pathlib import Path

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
    monkeypatch.setattr(cli, "load_config", lambda _path: config)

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
        "backup",
    ]
    assert report["checks"][0]["status"] == "ok"
    assert report["checks"][0]["schema_version"] == 1
    assert report["checks"][1]["status"] == "missing"
    assert report["checks"][1]["device_key"] == config.devices[0].key
    assert report["checks"][2]["status"] == "missing"
    assert captured.err == ""
