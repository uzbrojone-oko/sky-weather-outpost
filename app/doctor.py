from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from app.config.models import OutpostConfig
from app.status import StatusCheck, build_status_report


@dataclass(frozen=True)
class DoctorCheck:
    component: str
    status: str
    message: str
    details: dict[str, object]


@dataclass(frozen=True)
class DoctorReport:
    checks: tuple[DoctorCheck, ...]
    exit_code: int

    def as_dict(self) -> dict[str, object]:
        status = (
            "error"
            if any(check.status == "error" for check in self.checks)
            else "warning"
            if self.exit_code
            else "ok"
        )
        return {
            "status": status,
            "checks": [
                {
                    "component": check.component,
                    "status": check.status,
                    "message": check.message,
                    **check.details,
                }
                for check in self.checks
            ],
        }

    def as_text(self) -> str:
        symbols = {"ok": "✓", "warning": "!", "error": "✗", "skipped": "-"}
        lines = ["Sky Weather Outpost — doctor"]
        lines.extend(
            f"{symbols.get(check.status, '?')} {check.message}"
            for check in self.checks
        )
        return "\n".join(lines)


def build_doctor_report(
    config: OutpostConfig,
    *,
    config_path: str | Path,
) -> DoctorReport:
    checks = [
        DoctorCheck(
            "config",
            "ok",
            f"Konfiguracja: OK · {config_path}",
            {"path": str(config_path)},
        )
    ]

    status_report = build_status_report(config)
    checks.extend(_from_status_check(check) for check in status_report.checks)
    checks.append(_check_api(config))
    checks.extend(_check_rtl433(config))

    has_problem = any(check.status in {"warning", "error"} for check in checks)
    return DoctorReport(tuple(checks), 1 if has_problem else 0)


def _from_status_check(check: StatusCheck) -> DoctorCheck:
    status = "warning" if check.status == "missing" else check.status
    return DoctorCheck(check.component, status, check.message, check.details)


def _check_api(config: OutpostConfig) -> DoctorCheck:
    if not config.api.internal_enabled:
        return DoctorCheck(
            "api",
            "skipped",
            "API health: pominięto · api.internal_enabled=false",
            {},
        )

    host = config.api.host
    if host in {"0.0.0.0", "::"}:
        host = "127.0.0.1"
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    url = f"http://{host}:{config.api.port}/api/v1/internal/health"

    try:
        with urlopen(url, timeout=3) as response:
            payload = json.load(response)
        if response.status == 200 and isinstance(payload, dict) and payload.get("status") == "ok":
            return DoctorCheck("api", "ok", f"API health: OK · {url}", {"url": url})
        return DoctorCheck(
            "api",
            "error",
            f"API health: nieoczekiwana odpowiedź · {url}",
            {"url": url},
        )
    except HTTPError as exc:
        if exc.code == 404:
            message = "API health: endpoint nie istnieje lub jest wyłączony"
        elif exc.code == 503:
            message = "API health: API nie może odczytać bazy SQLite"
        else:
            message = f"API health: HTTP {exc.code} {exc.reason}"
        return DoctorCheck("api", "error", message, {"url": url})
    except (OSError, ValueError, TypeError) as exc:
        return DoctorCheck(
            "api", "error", f"API health: brak połączenia · {exc}", {"url": url}
        )


def _check_rtl433(config: OutpostConfig) -> list[DoctorCheck]:
    module = config.modules.rtl433
    if not module.enabled:
        return [
            DoctorCheck("rtl433", "skipped", "RTL-433: moduł wyłączony", {})
        ]
    if module.mode == "jsonl_replay":
        if not module.replay_path:
            return [
                DoctorCheck(
                    "rtl433",
                    "error",
                    "RTL-433: tryb jsonl_replay wymaga replay_path",
                    {"mode": module.mode},
                )
            ]
        replay_path = Path(module.replay_path).expanduser()
        if not replay_path.is_file():
            return [
                DoctorCheck(
                    "rtl433",
                    "error",
                    f"RTL-433: nie znaleziono pliku replay · {replay_path}",
                    {"mode": module.mode, "replay_path": str(replay_path)},
                )
            ]
        return [
            DoctorCheck(
                "rtl433",
                "ok",
                f"RTL-433: plik replay dostępny · {replay_path}",
                {"mode": module.mode, "replay_path": str(replay_path)},
            )
        ]
    if module.mode == "mqtt":
        return [
            DoctorCheck(
                "rtl433",
                "skipped",
                f"RTL-433: tryb {module.mode} nie wymaga lokalnego odbiornika",
                {"mode": module.mode},
            )
        ]

    rtl433_path = shutil.which("rtl_433")
    if rtl433_path is None:
        return [
            DoctorCheck(
                "rtl433",
                "error",
                "RTL-433: nie znaleziono rtl_433 · zainstaluj pakiet rtl-433",
                {"mode": module.mode},
            )
        ]

    checks = [
        DoctorCheck(
            "rtl433",
            "ok",
            f"RTL-433: OK · {rtl433_path}",
            {"mode": module.mode, "executable": rtl433_path},
        )
    ]
    rtl_test_path = shutil.which("rtl_test")
    if rtl_test_path is None:
        checks.append(
            DoctorCheck(
                "sdr",
                "warning",
                "SDR: brak rtl_test · nie można wykonać diagnostyki odbiornika",
                {},
            )
        )
    else:
        checks.append(
            DoctorCheck(
                "sdr",
                "ok",
                f"SDR: narzędzie diagnostyczne dostępne · {rtl_test_path}",
                {"executable": rtl_test_path},
            )
        )
    return checks
