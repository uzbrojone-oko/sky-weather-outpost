from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.config.loader import load_config
from app.status import build_status_report
from app.storage.database import initialize_database


@pytest.mark.parametrize(
    ("free_bytes", "expected_status", "expected_exit_code"),
    [
        (2 * 1024**3, "ok", 0),
        (512 * 1024**2, "warning", 1),
    ],
)
def test_status_checks_free_space_against_configured_minimum(
    tmp_path: Path,
    monkeypatch,
    free_bytes: int,
    expected_status: str,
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
    monkeypatch.setattr("app.status._systemd_is_available", lambda: False)
    backup_path = tmp_path / "backups" / "status.sqlite"
    backup_path.parent.mkdir()
    backup_path.write_bytes(b"backup marker")

    total_bytes = 10 * 1024**3
    monkeypatch.setattr(
        "app.status.shutil.disk_usage",
        lambda _path: SimpleNamespace(
            total=total_bytes,
            used=total_bytes - free_bytes,
            free=free_bytes,
        ),
    )

    report = build_status_report(config, now=datetime.now(UTC))
    disk_check = next(check for check in report.checks if check.component == "disk")

    assert report.exit_code == expected_exit_code
    assert disk_check.status == expected_status
    assert disk_check.details["free_bytes"] == free_bytes
    assert disk_check.details["minimum_free_bytes"] == 1024**3
