from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.config.loader import load_config
from app.status import SYSTEMD_UNITS, build_status_report
from app.storage.database import initialize_database


@pytest.mark.parametrize(
    ("ingest_state", "pipeline_healthy", "expected_exit_code"),
    [("active", True, 0), ("active", False, 1), ("inactive", None, 1)],
)
def test_status_reports_systemd_api_and_ingest_services(
    tmp_path: Path,
    monkeypatch,
    ingest_state: str,
    pipeline_healthy: bool | None,
    expected_exit_code: int,
):
    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "status.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            ),
            "devices": [],
        }
    )
    initialize_database(database_path)
    backup_directory = tmp_path / "backups"
    backup_directory.mkdir()
    (backup_directory / "status.sqlite").write_bytes(b"backup marker")
    monkeypatch.setattr(
        "app.status.shutil.disk_usage",
        lambda _path: SimpleNamespace(
            total=10 * 1024**3,
            used=8 * 1024**3,
            free=2 * 1024**3,
        ),
    )
    monkeypatch.setattr("app.status._systemd_is_available", lambda: True)

    def fake_run(command, **_kwargs):
        state = "active" if command[-1] == SYSTEMD_UNITS[0] else ingest_state
        return SimpleNamespace(
            stdout=f"{state}\n", returncode=0 if state == "active" else 3
        )

    monkeypatch.setattr("app.status.subprocess.run", fake_run)
    monkeypatch.setattr(
        "app.status._rtl433_ingest_pipeline_is_healthy",
        lambda: pipeline_healthy,
    )

    report = build_status_report(config, now=datetime.now(UTC))
    service_checks = [check for check in report.checks if check.component == "service"]

    assert report.exit_code == expected_exit_code
    assert [check.details["unit"] for check in service_checks] == list(SYSTEMD_UNITS)
    assert [check.status for check in service_checks] == [
        "ok",
        "ok"
        if ingest_state == "active" and pipeline_healthy is not False
        else "warning",
    ]
    if pipeline_healthy is False:
        assert service_checks[1].details["pipeline_healthy"] is False
        assert "brak procesu" in service_checks[1].message


def test_status_skips_systemd_checks_when_systemd_is_unavailable(
    tmp_path: Path,
    monkeypatch,
):
    config = load_config(Path("config/examples/city-lab.yaml"))
    database_path = tmp_path / "status.sqlite"
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            ),
            "devices": [],
        }
    )
    initialize_database(database_path)
    backup_directory = tmp_path / "backups"
    backup_directory.mkdir()
    (backup_directory / "status.sqlite").write_bytes(b"backup marker")
    monkeypatch.setattr(
        "app.status.shutil.disk_usage",
        lambda _path: SimpleNamespace(
            total=10 * 1024**3,
            used=8 * 1024**3,
            free=2 * 1024**3,
        ),
    )
    monkeypatch.setattr("app.status._systemd_is_available", lambda: False)

    report = build_status_report(config, now=datetime.now(UTC))

    assert report.exit_code == 0
    assert all(check.component != "service" for check in report.checks)
