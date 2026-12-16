import hmac
import json
import os
import sqlite3
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from app.config.models import OutpostConfig
from app.dashboard import DASHBOARD_HTML
from app.data_quality import assess_reading_quality
from app.derived import dew_point_from_measurements
from app.history import HISTORY_PERIODS, history_window
from app.home import interpret_measurement
from app.status import build_status_report
from app.storage.database import initialize_database
from app.storage.repository import (
    get_latest_measurements,
    get_latest_reading,
    get_reading_history,
)
from app.transit import get_cached_favorite_departures

RADIO_STATION_ICON_PATH = Path(__file__).resolve().parents[1] / "static" / "icons" / "radio-station.png"


def create_api_server(
    config: OutpostConfig,
    *,
    host: str | None = None,
    port: int | None = None,
) -> ThreadingHTTPServer:
    database_path = Path(config.storage.sqlite_path)
    initialize_database(database_path)

    class ApiHandler(BaseHTTPRequestHandler):
        def _send_json(
            self, status: int, payload: dict, *, no_store: bool = False
        ) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            if no_store:
                self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, status: int, html: str) -> None:
            body = html.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_png(self, status: int, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            request = urlsplit(self.path)
            if request.path == "/api/v1/internal/health":
                if not config.api.internal_enabled:
                    self._send_json(404, {"error": "not_found"})
                    return

                database_uri = f"{database_path.resolve().as_uri()}?mode=ro"
                try:
                    with sqlite3.connect(database_uri, uri=True) as connection:
                        connection.execute(
                            "SELECT 1 FROM schema_migrations LIMIT 1"
                        ).fetchone()
                except sqlite3.Error:
                    self._send_json(503, {"status": "error"})
                else:
                    self._send_json(200, {"status": "ok"})
                return

            if request.path == "/api/v1/internal/status":
                if not config.api.internal_enabled:
                    self._send_json(404, {"error": "not_found"}, no_store=True)
                    return

                expected_token = os.environ.get("OUTPOST_INTERNAL_TOKEN")
                if not expected_token:
                    self._send_json(
                        503,
                        {"error": "internal_auth_not_configured"},
                        no_store=True,
                    )
                    return

                authorization = self.headers.get("Authorization", "")
                scheme, _, supplied_token = authorization.partition(" ")
                if (
                    scheme.lower() != "bearer"
                    or not supplied_token
                    or not hmac.compare_digest(
                        supplied_token.encode("utf-8"),
                        expected_token.encode("utf-8"),
                    )
                ):
                    self._send_json(401, {"error": "unauthorized"}, no_store=True)
                    return

                report = build_status_report(config)
                self._send_json(200, report.as_dict(), no_store=True)
                return

            if request.path == "/api/v1/local/transit/departures":
                if not config.modules.transit.enabled:
                    self._send_json(404, {"error": "not_found"}, no_store=True)
                    return
                try:
                    payload = get_cached_favorite_departures(
                        config.modules.transit,
                        config.site.timezone,
                    )
                except (OSError, RuntimeError, ValueError) as exc:
                    self._send_json(
                        503,
                        {"error": "transit_unavailable", "message": str(exc)},
                        no_store=True,
                    )
                else:
                    self._send_json(200, payload, no_store=True)
                return

            if request.path == "/api/v1/local/home/current":
                if (
                    not config.dashboard.home_enabled
                    or not config.modules.zigbee2mqtt.enabled
                ):
                    self._send_json(404, {"error": "not_found"}, no_store=True)
                    return

                devices = []
                for device in config.devices:
                    if device.match.source != "zigbee2mqtt" or device.public:
                        continue

                    reading = get_latest_measurements(database_path, device.key)
                    measurements = (
                        reading["measurements"] if reading is not None else {}
                    )
                    quality = (
                        assess_reading_quality(
                            measurements,
                            reading["received_at"],
                            measured_at=reading["measured_at"],
                        )
                        if reading is not None
                        else None
                    )
                    guidance = {}
                    for metric, measurement in measurements.items():
                        interpretation = interpret_measurement(
                            metric,
                            measurement.get("value"),
                            measurements,
                        )
                        if interpretation is not None:
                            guidance[metric] = interpretation
                    devices.append(
                        {
                            "key": device.key,
                            "name": device.name,
                            "type": device.type,
                            "measured_at": reading["measured_at"]
                            if reading is not None
                            else None,
                            "received_at": reading["received_at"]
                            if reading is not None
                            else None,
                            "measurements": measurements,
                            "quality": quality,
                            "guidance": guidance,
                        }
                    )

                self._send_json(
                    200,
                    {
                        "site": {
                            "id": config.site.id,
                            "name": config.site.name,
                            "timezone": config.site.timezone,
                        },
                        "node": {
                            "id": config.node.id,
                            "name": config.node.name or config.site.name,
                        },
                        "updated_at": datetime.now(UTC).isoformat(),
                        "devices": devices,
                    },
                    no_store=True,
                )
                return

            if request.path == "/api/v1/local/home/history":
                if (
                    not config.dashboard.home_enabled
                    or not config.modules.zigbee2mqtt.enabled
                ):
                    self._send_json(404, {"error": "not_found"}, no_store=True)
                    return

                query = parse_qs(request.query)
                period = query.get("period", ["day"])[0]
                if period not in HISTORY_PERIODS:
                    self._send_json(
                        400,
                        {
                            "error": "invalid_period",
                            "allowed": list(HISTORY_PERIODS),
                        },
                        no_store=True,
                    )
                    return

                start_at, end_at, bucket_seconds = history_window(period)
                air_quality_devices = []
                for device in config.devices:
                    if (
                        device.match.source != "zigbee2mqtt"
                        or device.public
                        or device.type != "air_quality_sensor"
                    ):
                        continue
                    air_quality_devices.append(
                        {
                            "key": device.key,
                            "name": device.name,
                            "points": get_reading_history(
                                database_path,
                                device.key,
                                start_at=start_at,
                                end_at=end_at,
                                bucket_seconds=bucket_seconds,
                                metrics=("co2", "voc", "formaldehyde"),
                            ),
                        }
                    )

                self._send_json(
                    200,
                    {
                        "site": {
                            "id": config.site.id,
                            "name": config.site.name,
                            "timezone": config.site.timezone,
                        },
                        "node": {
                            "id": config.node.id,
                            "name": config.node.name or config.site.name,
                        },
                        "period": period,
                        "from": start_at.isoformat(),
                        "to": end_at.isoformat(),
                        "bucket_seconds": bucket_seconds,
                        "devices": air_quality_devices,
                    },
                    no_store=True,
                )
                return

            if request.path not in {
                "/",
                "/dashboard",
                "/api/v1/public/current",
                "/api/v1/public/history",
                "/static/icons/radio-station.png",
            }:
                self._send_json(404, {"error": "not_found"})
                return

            if not config.api.public_enabled:
                self._send_json(404, {"error": "not_found"})
                return

            if request.path == "/static/icons/radio-station.png":
                try:
                    icon = RADIO_STATION_ICON_PATH.read_bytes()
                except OSError:
                    self._send_json(404, {"error": "not_found"})
                else:
                    self._send_png(200, icon)
                return

            if request.path in {"/", "/dashboard"}:
                self._send_html(200, DASHBOARD_HTML)
                return

            if request.path == "/api/v1/public/history":
                query = parse_qs(request.query)
                period_values = query.get("period", ["day"])
                period = period_values[0]
                if period not in HISTORY_PERIODS:
                    self._send_json(
                        400,
                        {
                            "error": "invalid_period",
                            "allowed": list(HISTORY_PERIODS),
                        },
                    )
                    return

                start_at, end_at, bucket_seconds = history_window(period)
                devices = []
                for device in config.devices:
                    if not device.public:
                        continue
                    devices.append(
                        {
                            "key": device.key,
                            "name": device.name,
                            "type": device.type,
                            "points": get_reading_history(
                                database_path,
                                device.key,
                                start_at=start_at,
                                end_at=end_at,
                                bucket_seconds=bucket_seconds,
                            ),
                        }
                    )

                self._send_json(
                    200,
                    {
                        "site": {
                            "id": config.site.id,
                            "name": config.site.name,
                            "timezone": config.site.timezone,
                        },
                        "node": {
                            "id": config.node.id,
                            "name": config.node.name or config.site.name,
                        },
                        "period": period,
                        "from": start_at.isoformat(),
                        "to": end_at.isoformat(),
                        "bucket_seconds": bucket_seconds,
                        "devices": devices,
                    },
                )
                return

            devices = []
            for device in config.devices:
                if not device.public:
                    continue

                reading = get_latest_reading(database_path, device.key)
                if reading is None:
                    continue

                quality = assess_reading_quality(
                    reading["measurements"],
                    reading["received_at"],
                    measured_at=reading["measured_at"],
                )
                dew_point = (
                    None
                    if quality["status"] == "invalid"
                    else dew_point_from_measurements(reading["measurements"])
                )
                derived = {}
                if dew_point is not None:
                    derived["dew_point"] = {
                        "value": round(dew_point, 1),
                        "unit": "C",
                    }

                devices.append({
                    "key": device.key,
                    "name": device.name,
                    "type": device.type,
                    "measured_at": reading["measured_at"],
                    "received_at": reading["received_at"],
                    "measurements": reading["measurements"],
                    "quality": quality,
                    "derived": derived,
                })

            self._send_json(200, {
                "site": {
                    "id": config.site.id,
                    "name": config.site.name,
                    "timezone": config.site.timezone,
                },
                "node": {
                    "id": config.node.id,
                    "name": config.node.name or config.site.name,
                },
                "devices": devices,
            })

        def log_message(self, _format: str, *_args: object) -> None:
            pass

    bind_host = config.api.host if host is None else host
    bind_port = config.api.port if port is None else port
    return ThreadingHTTPServer((bind_host, bind_port), ApiHandler)
