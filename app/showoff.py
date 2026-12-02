from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import TextIO, TypeVar
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from app.config.loader import load_config
from app.config.models import OutpostConfig
from app.doctor import DoctorReport, build_doctor_report

_Result = TypeVar("_Result")
_SPINNER = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")


def run_showoff(
    config_path: str | Path,
    *,
    include_all: bool = False,
    stream: TextIO | None = None,
) -> int:
    output = stream or sys.stdout
    total_steps = 4 if include_all else 3
    _play_intro(output)

    config = _run_step(
        1,
        total_steps,
        "Ładowanie konfiguracji node'a",
        lambda: load_config(config_path),
        output,
    )
    report = _run_step(
        2,
        total_steps,
        "Self-check: baza, czujniki, usługi i API",
        lambda: build_doctor_report(config, config_path=config_path),
        output,
    )
    _print_report(report, output, detailed=include_all)

    base_url = _api_base_url(config)
    current = _run_step(
        3,
        total_steps,
        "Pobieranie bieżących pomiarów z API",
        lambda: _fetch_json(f"{base_url}/api/v1/public/current"),
        output,
    )
    _print_current(current, config, output)
    _warn_api_config_mismatch(current, config, output)

    if include_all:
        history = _run_step(
            4,
            total_steps,
            "Pobieranie historii z ostatnich 24 godzin",
            lambda: _fetch_json(f"{base_url}/api/v1/public/history?period=day"),
            output,
        )
        _print_history(history, output)

    output.write("\n")
    final_message = (
        "OUTPOST READY"
        if report.exit_code == 0
        else "OUTPOST NEEDS ATTENTION"
    )
    output.write(f"{final_message}\n")
    output.flush()
    return 1 if report.exit_code else 0


# FIGlet Small Slant (SmSlant by Glenn Chappell, 1993), pre-rendered for no runtime dependency.
_SMALL_SLANT_SKY_WEATHER = (
    "   ____  __ ____  __    _      _________ ________ _________",
    "  / __/ / //_/\\\\ \\\\/ / | | /| / / __/ _ /_  __/ // / __/ _ \\\\",
    " _\\\\ \\\\/ ,<    \\\\  /   | |/ |/ / _// __ |/ / / _  / _// , _/",
    "/___/ /_/|_|   /_/     |__/|__/___/_/ |_/_/ /_//_/___/_/|_|",
)
_SMALL_SLANT_OUTPOST = (
    "  ____   __  ___________   ____   __________",
    " / __ \\\\/ / / /_  __/ _ \\\\/ __ \\\\/ __/_  __/",
    "/ /_/ // /_/ / / / / ___// /_/ /_\\\\ \\\\/ /",
    "\\\\____/\\\\____//_/ /_/    \\\\____/___/ /_/",
)
_SCENE_WIDTH = 96
_SCENE_HEIGHT = 21
_STARS = (
    (4, 1, "*"), (14, 3, "."), (24, 0, "+"), (31, 4, "*"),
    (42, 2, "."), (51, 5, "*"), (60, 1, "."), (69, 4, "+"),
    (78, 0, "*"), (7, 7, "+"), (36, 7, "*"), (55, 8, "."),
    (91, 3, "*"), (20, 6, "."), (73, 7, "+"),
)


def _play_intro(stream: TextIO) -> None:
    if not stream.isatty():
        stream.write("\n" + _render_banner() + "\n")
        stream.flush()
        return

    frames = [
        _scene_frame("~", "oo"),
        _scene_frame("\\", "oo"),
        _scene_frame("/", "oo"),
        _scene_frame("~", "oo"),
        _scene_frame("\\", "^o^"),
        _scene_frame("/", "O_O", meteor=(16, 2)),
        _scene_frame("~", "O_O", meteor=(26, 3)),
        _scene_frame("\\", "O_O", meteor=(36, 4)),
        _scene_frame("/", "O_O", meteor=(46, 5)),
        _scene_frame("~", "O_O", meteor=(56, 6)),
    ]
    stream.write("\x1b[?25l")
    try:
        for frame in frames:
            stream.write("\x1b[2J\x1b[H" + frame + "\n")
            stream.flush()
            time.sleep(0.16)
        time.sleep(0.25)
        banner = _render_banner(color=True)
        stream.write("\x1b[2J\x1b[H" + banner + "\n")
        stream.flush()
        time.sleep(0.6)
    finally:
        stream.write("\x1b[?25h")
        stream.flush()


def _scene_frame(
    tail: str,
    eyes: str,
    *,
    meteor: tuple[int, int] | None = None,
) -> str:
    canvas = [[" "] * _SCENE_WIDTH for _ in range(_SCENE_HEIGHT)]

    def put(x: int, y: int, text: str) -> None:
        if not 0 <= y < _SCENE_HEIGHT:
            return
        for offset, char in enumerate(text):
            column = x + offset
            if 0 <= column < _SCENE_WIDTH:
                canvas[y][column] = char

    for x, y, star in _STARS:
        put(x, y, star)

    moon = (
        "  _..._  ",
        ".'     '.",
        "/  . .   \\",
        "|    )    |",
        "\\        /",
        " '.___.' ",
    )
    for row, text in enumerate(moon):
        put(83, row, text)

    cow = (
        "             (__)",
        f"             ({eyes})",
        f"{tail}  /----------\\/",
        "    / |      ||",
        "   *  /\\-----/\\",
        "      ^^     ^^",
    )
    for row, text in enumerate(cow):
        put(30, 9 + row, text)

    put(0, 15, (r"        /\                        " * 3)[:_SCENE_WIDTH])
    put(0, 16, (r"_______/  \________________________" * 3)[:_SCENE_WIDTH])
    put(0, 17, (r"  ^   ^    /\   |   ^    ^    |      " * 3)[:_SCENE_WIDTH])
    put(0, 18, (r"     |  /\     ^    |  /\             " * 3)[:_SCENE_WIDTH])
    put(0, 19, (r"___/\______/\/\____/\_______/\/\_______" * 3)[:_SCENE_WIDTH])
    put(0, 20, (" .   .   '   .     .   '   .   .   " * 3)[:_SCENE_WIDTH])

    if meteor is not None:
        x, y = meteor
        put(x - 5, y - 2, "..")
        put(x - 3, y - 1, r"\\")
        put(x, y, "*")
    return "\n".join("".join(row).rstrip() for row in canvas)


def _render_banner(*, color: bool = False) -> str:
    art_lines = [
        *_SMALL_SLANT_SKY_WEATHER,
        "",
        *_SMALL_SLANT_OUTPOST,
    ]
    left_padding = max(
        0,
        (_SCENE_WIDTH - max(map(len, art_lines))) // 2,
    )
    art_lines = [" " * left_padding + line for line in art_lines]
    caption = "SKY WEATHER OUTPOST".center(_SCENE_WIDTH).rstrip()
    if color:
        art_lines = [
            f"\x1b[96m{line}\x1b[0m" if line else ""
            for line in art_lines
        ]
        caption = f"\x1b[97m{caption}\x1b[0m"
    return "\n".join([*art_lines, caption])


def _run_step(
    index: int,
    total: int,
    label: str,
    operation: Callable[[], _Result],
    stream: TextIO,
) -> _Result:
    if not stream.isatty():
        stream.write(f"[{index}/{total}] {label} ...\n")
        stream.flush()
        try:
            result = operation()
        except Exception:
            stream.write(f"✗ {label}\n")
            stream.flush()
            raise
        stream.write(f"✓ {label}\n")
        return result

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(operation)
        frame = 0
        while not future.done():
            spinner = _SPINNER[frame % len(_SPINNER)]
            bar = "━" * (index - 1) + "●" + "─" * (total - index)
            stream.write(f"\r[{bar}] {spinner} [{index}/{total}] {label}")
            stream.flush()
            frame += 1
            time.sleep(0.08)
        try:
            result = future.result()
        except Exception:
            stream.write(f"\r\x1b[2K✗ [{index}/{total}] {label}\n")
            stream.flush()
            raise
    stream.write(f"\r\x1b[2K✓ [{index}/{total}] {label}\n")
    stream.flush()
    return result


def _print_report(report: DoctorReport, stream: TextIO, *, detailed: bool) -> None:
    checks = report.checks
    ok_count = sum(check.status == "ok" for check in checks)
    warning_count = sum(check.status == "warning" for check in checks)
    error_count = sum(check.status == "error" for check in checks)
    warning_label = (
        "ostrzeżenie"
        if warning_count == 1
        else "ostrzeżenia"
        if 2 <= warning_count <= 4
        else "ostrzeżeń"
    )
    error_label = (
        "błąd"
        if error_count == 1
        else "błędy"
        if 2 <= error_count <= 4
        else "błędów"
    )
    stream.write(
        f"Self-check: {ok_count} OK · {warning_count} {warning_label} · "
        f"{error_count} {error_label}\n"
    )
    if detailed:
        symbols = {"ok": "✓", "warning": "!", "error": "✗", "skipped": "–"}
        stream.writelines(
            f"  {symbols.get(check.status, '?')} {check.message}\n"
            for check in checks
        )
    stream.flush()


def _api_base_url(config: OutpostConfig) -> str:
    host = config.api.host
    if host in {"0.0.0.0", "::"}:
        host = "127.0.0.1"
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    return f"http://{host}:{config.api.port}"


def _fetch_json(url: str) -> dict[str, object]:
    request = Request(url, headers={"Accept": "application/json"})
    with urlopen(request, timeout=4) as response:
        payload = json.load(response)
    if not isinstance(payload, dict):
        raise TypeError(f"API zwróciło nieprawidłowy JSON: {url}")
    return payload


def _print_current(
    payload: dict[str, object],
    config: OutpostConfig,
    stream: TextIO,
) -> None:
    site = payload.get("site")
    devices = payload.get("devices")
    if not isinstance(site, dict) or not isinstance(devices, list):
        raise TypeError("API current zwróciło nieprawidłowy format danych")

    stream.write(f"\n{site.get('name', config.site.name)}\n")
    weather_devices = [
        device
        for device in devices
        if isinstance(device, dict) and device.get("type") == "weather_sensor"
    ]
    if not weather_devices:
        stream.write("  Brak bieżących pomiarów czujników pogodowych.\n")
    for device in weather_devices:
        measurements = device.get("measurements")
        if not isinstance(measurements, dict):
            continue
        name = device.get("name", "Czujnik")
        fields = []
        for metric, label, unit in (
            ("temperature", "temp", "°C"),
            ("humidity", "wilg.", "%"),
        ):
            value = measurements.get(metric)
            if isinstance(value, dict) and isinstance(value.get("value"), (int, float)):
                fields.append(f"{label} {_localized_number(value['value'])}{unit}")
        derived = device.get("derived")
        if isinstance(derived, dict):
            dew_point = derived.get("dew_point")
            dew_value = dew_point.get("value") if isinstance(dew_point, dict) else None
            if isinstance(dew_value, (int, float)):
                fields.append(f"punkt rosy {_localized_number(dew_value)}°C")
        timestamp = device.get("measured_at") or device.get("received_at")
        if isinstance(timestamp, str):
            local_time = datetime.fromisoformat(timestamp).astimezone(
                ZoneInfo(config.site.timezone)
            )
            fields.append(local_time.strftime("%d.%m %H:%M"))
        stream.write(f"  {name}: {' · '.join(fields) if fields else 'brak danych'}\n")
    stream.flush()


def _warn_api_config_mismatch(
    payload: dict[str, object],
    config: OutpostConfig,
    stream: TextIO,
) -> None:
    site = payload.get("site")
    node = payload.get("node")
    devices = payload.get("devices")
    identity_mismatch = (
        isinstance(site, dict)
        and site.get("id") != config.site.id
    ) or (
        isinstance(node, dict)
        and node.get("id") != config.node.id
    )

    configured_keys = {
        device.key
        for device in config.devices
        if device.public and device.type == "weather_sensor"
    }
    api_keys = (
        {
            device["key"]
            for device in devices
            if isinstance(device, dict)
            and device.get("type") == "weather_sensor"
            and isinstance(device.get("key"), str)
        }
        if isinstance(devices, list)
        else set()
    )
    unexpected_keys = sorted(api_keys - configured_keys)

    if not identity_mismatch and not unexpected_keys:
        return

    stream.write(
        "! API i lokalny self-check mogą korzystać z różnych konfiguracji. "
        "Sprawdź, czy `showoff --config` wskazuje ten sam plik co usługa API.\n"
    )
    if unexpected_keys:
        stream.write(
            "  Czujniki z API nieobecne w wybranej konfiguracji: "
            f"{', '.join(unexpected_keys)}\n"
        )
    stream.flush()


def _print_history(payload: dict[str, object], stream: TextIO) -> None:
    devices = payload.get("devices")
    if not isinstance(devices, list):
        raise TypeError("API history zwróciło nieprawidłowy format danych")
    point_count = 0
    device_count = 0
    for device in devices:
        if not isinstance(device, dict):
            continue
        points = device.get("points")
        if isinstance(points, list) and points:
            device_count += 1
            point_count += len(points)
            stream.write(f"  {device.get('name', 'Czujnik')}: {len(points)} punktów\n")
    stream.write(
        f"Historia 24 h: {point_count} punktów · {device_count} czujników z danymi\n"
    )
    stream.flush()


def _localized_number(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")
