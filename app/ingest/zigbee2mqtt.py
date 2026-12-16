"""Zigbee2MQTT payload normalization and MQTT ingestion."""

from __future__ import annotations

import json
import math
import os
import sqlite3
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config.models import DeviceConfig, OutpostConfig, Zigbee2MqttConfig
from app.core.dedupe import Deduplicator
from app.core.devices import DeviceRegistry
from app.normalizers.rtl433 import (
    FrameError,
    MeasurementDraft,
    NormalizedFrame,
)
from app.storage.database import initialize_database
from app.storage.repository import store_frame

SOURCE = "zigbee2mqtt"


def normalize_message(
    topic: str,
    payload: str | bytes,
    *,
    topic_prefix: str,
    site_timezone: str,
    received_at: datetime,
) -> NormalizedFrame | None:
    """Normalize a Zigbee2MQTT device state message.

    Bridge status and availability topics are ignored. Device identity comes
    from the friendly name in the topic, not from sensor-provided JSON fields.
    """
    if received_at.tzinfo is None:
        raise ValueError("received_at must be timezone-aware")

    friendly_name = _friendly_name_from_topic(topic, topic_prefix)
    if friendly_name is None:
        return None
    try:
        text = payload.decode("utf-8") if isinstance(payload, bytes) else payload
    except UnicodeDecodeError as exc:
        raise FrameError("Payload is not valid UTF-8") from exc
    try:
        raw = json.loads(text)
    except (json.JSONDecodeError, TypeError) as exc:
        raise FrameError(f"Invalid JSON payload: {exc}") from exc
    if not isinstance(raw, dict):
        raise FrameError("Payload must be a JSON object")

    measurements = _extract_measurements(raw)
    if not measurements:
        raise FrameError("Payload contains no supported numeric measurements")

    return NormalizedFrame(
        device_key=f"{SOURCE}:{friendly_name}",
        measured_at=_parse_last_seen(raw.get("last_seen"), site_timezone),
        received_at=received_at.astimezone(UTC),
        measurements=measurements,
        raw=raw,
        source=SOURCE,
    )


def _extract_measurements(payload: dict[str, Any]) -> tuple[MeasurementDraft, ...]:
    drafts: list[MeasurementDraft] = []
    for field, metric, unit in (
        ("temperature", "temperature", "C"),
        ("humidity", "humidity", "%"),
        ("battery", "battery", "%"),
        ("linkquality", "linkquality", "lqi"),
        ("soil_moisture", "soil_moisture", "%"),
        ("illuminance", "illuminance", "lx"),
        ("co2", "co2", "ppm"),
        ("voc", "voc", "ppb"),
        ("nitrogen", "nitrogen", "mg/kg"),
        ("phosphorus", "phosphorus", "mg/kg"),
        ("potassium", "potassium", "mg/kg"),
    ):
        value = payload.get(field)
        if value is not None:
            drafts.append(MeasurementDraft(metric, _number(field, value), unit))

    for field in ("formaldehyde", "formaldehyd"):
        value = payload.get(field)
        if value is not None:
            drafts.append(
                MeasurementDraft("formaldehyde", _number(field, value), "µg/m³")
            )
            break

    fertility = payload.get("soil_fertility", payload.get("fertility"))
    if fertility is not None:
        drafts.append(
            MeasurementDraft(
                "soil_fertility", _number("soil_fertility", fertility), "index"
            )
        )

    dry = payload.get("dry")
    if dry is not None:
        if not isinstance(dry, bool):
            raise FrameError("Field 'dry' must be a boolean")
        drafts.append(MeasurementDraft("soil_dry", 1.0 if dry else 0.0, "bool"))

    battery_low = payload.get("battery_low")
    if battery_low is not None:
        if not isinstance(battery_low, bool):
            raise FrameError("Field 'battery_low' must be a boolean")
        drafts.append(MeasurementDraft("battery_ok", 0.0 if battery_low else 1.0, "bool"))

    return tuple(drafts)


def _number(field: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise FrameError(f"Field {field!r} is not a number: {value!r}")
    try:
        number = float(value)
    except OverflowError as exc:
        raise FrameError(f"Field {field!r} is outside the numeric range") from exc
    if not math.isfinite(number):
        raise FrameError(f"Field {field!r} is not finite: {value!r}")
    return number


def _parse_last_seen(value: Any, site_timezone: str) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise FrameError("last_seen must be an ISO-8601 timestamp or Unix timestamp")
    if isinstance(value, int | float):
        try:
            return datetime.fromtimestamp(_number("last_seen", value), UTC)
        except (OverflowError, OSError, ValueError) as exc:
            raise FrameError(f"Invalid last_seen timestamp: {value!r}") from exc
    if not isinstance(value, str):
        raise FrameError("last_seen must be an ISO-8601 timestamp or Unix timestamp")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise FrameError(f"Unrecognized last_seen timestamp: {value!r}") from exc
    if parsed.tzinfo is None:
        try:
            parsed = parsed.replace(tzinfo=ZoneInfo(site_timezone))
        except ZoneInfoNotFoundError as exc:
            raise FrameError(f"Unknown timezone: {site_timezone}") from exc
    return parsed.astimezone(UTC)


def _friendly_name_from_topic(topic: str, topic_prefix: str) -> str | None:
    prefix = topic_prefix.strip("/")
    topic_parts = topic.strip("/").split("/")
    prefix_parts = prefix.split("/") if prefix else []
    if topic_parts[: len(prefix_parts)] != prefix_parts:
        return None
    remainder = topic_parts[len(prefix_parts) :]
    if len(remainder) != 1 or not remainder[0] or remainder[0] in {
        "bridge",
        "availability",
    }:
        return None
    return remainder[0]


class Zigbee2MqttFrameProcessor:
    def __init__(
        self,
        devices: list[DeviceConfig],
        *,
        topic_prefix: str,
        site_timezone: str,
        dedupe_window_seconds: float = 5,
    ) -> None:
        self._registry = DeviceRegistry(devices)
        self._topic_prefix = topic_prefix
        self._site_timezone = site_timezone
        self._deduplicator = Deduplicator(window_seconds=dedupe_window_seconds)

    def process_message(
        self,
        topic: str,
        payload: str | bytes,
        received_at: datetime,
    ) -> NormalizedFrame | None:
        friendly_name = _friendly_name_from_topic(topic, self._topic_prefix)
        if friendly_name is None:
            return None
        device_key = f"{SOURCE}:{friendly_name}"
        if self._registry.get(device_key) is None:
            return None
        frame = normalize_message(
            topic,
            payload,
            topic_prefix=self._topic_prefix,
            site_timezone=self._site_timezone,
            received_at=received_at,
        )
        if frame is None or self._registry.get(frame.device_key) is None:
            return None
        if self._deduplicator.is_duplicate(frame):
            return None
        return frame


def preview_message(
    config: OutpostConfig,
    topic: str,
    payload: str | bytes,
    *,
    received_at: datetime | None = None,
) -> tuple[NormalizedFrame, DeviceConfig | None]:
    """Normalize one payload against configured devices without MQTT or storage."""
    frame = normalize_message(
        topic,
        payload,
        topic_prefix=config.modules.zigbee2mqtt.normalized_topic_prefix,
        site_timezone=config.site.timezone,
        received_at=received_at or datetime.now(UTC),
    )
    if frame is None:
        raise ValueError(f"Topic is not a Zigbee2MQTT device topic: {topic}")
    device = next(
        (
            item
            for item in config.devices
            if item.match.source == SOURCE and item.key == frame.device_key
        ),
        None,
    )
    return frame, device


def create_mqtt_client(config: Zigbee2MqttConfig, node_id: str):
    """Create a Paho MQTT v2 client without exposing passwords in config files."""
    try:
        import paho.mqtt.client as mqtt
    except ImportError as exc:
        raise RuntimeError(
            "MQTT support requires paho-mqtt; reinstall Sky Weather Outpost"
        ) from exc

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"outpost-{node_id}",
    )
    if config.username:
        password = None
        if config.password_env:
            password = os.environ.get(config.password_env)
            if not password:
                raise ValueError(
                    f"MQTT password environment variable is empty: {config.password_env}"
                )
        client.username_pw_set(config.username, password)
    return client


def run_mqtt_ingest(
    config: OutpostConfig,
    client,
    *,
    report: Callable[[str], None] | None = None,
) -> tuple[int, int]:
    """Subscribe to configured Zigbee2MQTT topics and persist mapped devices."""
    module = config.modules.zigbee2mqtt
    if not module.enabled:
        raise ValueError("modules.zigbee2mqtt.enabled must be true")

    devices = {
        device.key: device
        for device in config.devices
        if device.match.source == SOURCE
    }
    if not devices:
        raise ValueError("No Zigbee2MQTT devices are configured")

    emit = report or (lambda message: print(message, file=sys.stderr, flush=True))

    database_path = Path(config.storage.sqlite_path)
    initialize_database(database_path)
    processor = Zigbee2MqttFrameProcessor(
        list(devices.values()),
        topic_prefix=module.normalized_topic_prefix,
        site_timezone=config.site.timezone,
    )
    counts = {"readings": 0, "metrics": 0}
    failures: list[str] = []
    topic_filter = f"{module.normalized_topic_prefix}/+"

    def on_connect(_client, _userdata, _flags, reason_code, _properties) -> None:
        if reason_code.is_failure:
            emit(f"MQTT connection rejected: {reason_code}")
            return
        _client.subscribe(topic_filter, qos=module.qos)
        emit(
            f"Connected to MQTT broker {module.host}:{module.port}; "
            f"subscribed to {topic_filter}"
        )

    def on_message(_client, _userdata, message) -> None:
        try:
            frame = processor.process_message(
                message.topic,
                message.payload,
                datetime.now(UTC),
            )
        except (FrameError, ValueError) as exc:
            print(
                f"discarded invalid Zigbee2MQTT message: {exc}",
                file=sys.stderr,
                flush=True,
            )
            return
        if frame is None:
            return

        friendly_name = frame.device_key.removeprefix(f"{SOURCE}:")
        device = devices[frame.device_key]
        try:
            store_frame(
                database_path,
                frame,
                site_id=config.site.id,
                node=config.node,
                device=device,
            )
            counts["readings"] += 1
            counts["metrics"] += len(frame.measurements)
            emit(
                f"stored reading: device={friendly_name} "
                f"metrics={len(frame.measurements)} "
                f"received_at={frame.received_at.isoformat()}"
            )
        except (OSError, sqlite3.Error, ValueError) as exc:
            failures.append(str(exc))
            emit(f"Zigbee2MQTT ingestion failed: {exc}")
            _client.disconnect()

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(module.host, module.port, module.keepalive_seconds)
    try:
        result = client.loop_forever()
    except KeyboardInterrupt:
        client.disconnect()
    else:
        if isinstance(result, int) and result != 0:
            raise OSError(f"MQTT client stopped with error code {result}")
    if failures:
        raise RuntimeError(f"Could not persist Zigbee2MQTT message: {failures[0]}")
    return counts["readings"], counts["metrics"]
