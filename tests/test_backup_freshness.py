import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.config.loader import load_config
from app.status import build_status_report
from app.storage.database import initialize_database


@pytest.mark.parametrize(
    ("backup_age_days", "expected_status", "expected_exit_code"),
    [(3, "ok", 0), (8, "warning", 1)],
)
def test_status_checks_backup_age_against_configured_limit(
    tmp_path: Path,
    monkeypatch,
    backup_age_days: int,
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

    backup_path = tmp_path / "backups" / "outpost.sqlite"
    backup_path.parent.mkdir()
    backup_path.write_bytes(b"backup marker")
    now = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
    modified_at = now - timedelta(days=backup_age_days)
    os.utime(backup_path, (modified_at.timestamp(), modified_at.timestamp()))
    monkeypatch.setattr(
        "app.status.shutil.disk_usage",
        lambda _path: SimpleNamespace(
            total=10 * 1024**3,
            used=8 * 1024**3,
            free=2 * 1024**3,
        ),
    )

    report = build_status_report(config, now=now)
    backup_check = next(
        check for check in report.checks if check.component == "backup"
    )

    assert report.exit_code == expected_exit_code
    assert backup_check.status == expected_status
    assert backup_check.details["freshness"] == (
        "stale" if expected_status == "warning" else "fresh"
    )
    assert backup_check.details["max_age_seconds"] == 7 * 86400
