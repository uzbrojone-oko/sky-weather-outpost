import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.config.loader import load_config
from app.config.models import DeviceConfig
from app.ingest.zigbee2mqtt import (
    FrameError,
    Zigbee2MqttFrameProcessor,
    normalize_message,
    preview_message,
    run_mqtt_ingest,
)

RECEIVED_AT = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
PAYLOAD = {
    "temperature": 21.5,
    "humidity": 48,
    "battery": 92,
    "linkquality": 145,
    "battery_low": False,
    "last_seen": "2026-12-02T10:00:00+00:00",
}


def test_normalize_zigbee2mqtt_message():
    frame = normalize_message(
        "zigbee2mqtt/living-room",
        json.dumps(PAYLOAD),
        topic_prefix="zigbee2mqtt",
        site_timezone="Europe/Warsaw",
        received_at=RECEIVED_AT,
    )

    assert frame is not None
    assert frame.source == "zigbee2mqtt"
    assert frame.device_key == "zigbee2mqtt:living-room"
    assert frame.measured_at == RECEIVED_AT
    assert [(item.metric, item.value, item.unit) for item in frame.measurements] == [
        ("temperature", 21.5, "C"),
        ("humidity", 48.0, "%"),
        ("battery", 92.0, "%"),
        ("linkquality", 145.0, "lqi"),
        ("battery_ok", 1.0, "bool"),
    ]


def test_normalize_air_quality_and_plant_measurements():
    frame = normalize_message(
        "zigbee2mqtt/air_quality",
        json.dumps(
            {
                "co2": 2037,
                "voc": 1603,
                "formaldehyd": 234,
                "temperature": 24.7,
                "humidity": 36,
            }
        ),
        topic_prefix="zigbee2mqtt",
        site_timezone="Europe/Warsaw",
        received_at=RECEIVED_AT,
    )
    assert frame is not None
    assert [(item.metric, item.value, item.unit) for item in frame.measurements] == [
        ("temperature", 24.7, "C"),
        ("humidity", 36.0, "%"),
        ("co2", 2037.0, "ppm"),
        ("voc", 1603.0, "ppb"),
        ("formaldehyde", 234.0, "µg/m³"),
    ]

    plant_frame = normalize_message(
        "zigbee2mqtt/plant_sensor",
        '{"soil_moisture": 14, "dry": true, "fertility": 42}',
        topic_prefix="zigbee2mqtt",
        site_timezone="Europe/Warsaw",
        received_at=RECEIVED_AT,
    )
    assert plant_frame is not None
    assert [(item.metric, item.value, item.unit) for item in plant_frame.measurements] == [
        ("soil_moisture", 14.0, "%"),
        ("soil_fertility", 42.0, "index"),
        ("soil_dry", 1.0, "bool"),
    ]


def test_normalize_zigbee2mqtt_ignores_bridge_topics():
    frame = normalize_message(
        "zigbee2mqtt/bridge/state",
        "{}",
        topic_prefix="zigbee2mqtt",
        site_timezone="Europe/Warsaw",
        received_at=RECEIVED_AT,
    )

    assert frame is None


def test_normalize_zigbee2mqtt_accepts_unix_last_seen():
    frame = normalize_message(
        "zigbee2mqtt/living-room",
        '{"temperature": 19, "last_seen": 1796205600}',
        topic_prefix="zigbee2mqtt",
        site_timezone="Europe/Warsaw",
        received_at=RECEIVED_AT,
    )

    assert frame is not None
    assert frame.measured_at == datetime.fromtimestamp(1796205600, UTC)


def test_preview_message_works_before_device_is_added_to_config():
    config = load_config(Path("config/examples/core-bunker.yaml"))

    frame, device = preview_message(
        config,
        "zigbee2mqtt/new-sensor",
        '{"temperature": 18.5}',
        received_at=RECEIVED_AT,
    )

    assert frame.device_key == "zigbee2mqtt:new-sensor"
    assert frame.measurements[0].value == 18.5
    assert device is None


@pytest.mark.parametrize(
    "payload",
    [
        "not-json",
        "[]",
        '{"temperature": NaN}',
        '{"temperature": "21.5"}',
    ],
)
def test_normalize_zigbee2mqtt_rejects_bad_payloads(payload):
    with pytest.raises(FrameError):
        normalize_message(
            "zigbee2mqtt/living-room",
            payload,
            topic_prefix="zigbee2mqtt",
            site_timezone="Europe/Warsaw",
            received_at=RECEIVED_AT,
        )


def test_frame_processor_filters_devices_and_deduplicates():
    device = DeviceConfig.model_validate(
        {
            "key": "zigbee2mqtt:living-room",
            "name": "Living room",
            "type": "weather_sensor",
            "public": False,
            "match": {
                "source": "zigbee2mqtt",
                "friendly_name": "living-room",
            },
            "metrics": ["temperature", "humidity", "battery"],
        }
    )
    processor = Zigbee2MqttFrameProcessor(
        [device],
        topic_prefix="zigbee2mqtt",
        site_timezone="Europe/Warsaw",
    )
    payload = json.dumps(PAYLOAD)

    first = processor.process_message(
        "zigbee2mqtt/living-room", payload, RECEIVED_AT
    )
    duplicate = processor.process_message(
        "zigbee2mqtt/living-room", payload, RECEIVED_AT
    )
    unknown_device = processor.process_message(
        "zigbee2mqtt/outdoor", "{}", RECEIVED_AT
    )

    assert first is not None
    assert duplicate is None
    assert unknown_device is None


def test_zigbee2mqtt_device_key_must_match_friendly_name():
    with pytest.raises(ValueError, match="device key must be"):
        DeviceConfig.model_validate(
            {
                "key": "zigbee2mqtt:wrong-name",
                "name": "Living room",
                "type": "weather_sensor",
                "public": False,
                "match": {
                    "source": "zigbee2mqtt",
                    "friendly_name": "living-room",
                },
                "metrics": ["temperature"],
            }
        )


def test_mqtt_ingest_stores_configured_device_and_raw_source(tmp_path: Path):
    config = load_config(Path("config/examples/core-bunker.yaml"))
    database_path = tmp_path / "outpost.sqlite"
    device = DeviceConfig.model_validate(
        {
            "key": "zigbee2mqtt:living-room",
            "name": "Living room",
            "type": "weather_sensor",
            "public": False,
            "match": {
                "source": "zigbee2mqtt",
                "friendly_name": "living-room",
            },
            "metrics": ["temperature", "humidity", "battery", "linkquality"],
        }
    )
    config = config.model_copy(
        update={
            "modules": config.modules.model_copy(
                update={
                    "zigbee2mqtt": config.modules.zigbee2mqtt.model_copy(
                        update={"enabled": True}
                    )
                }
            ),
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            ),
            "devices": [device],
        }
    )

    class FakeClient:
        on_connect = None
        on_message = None

        def connect(self, host, port, keepalive):
            assert (host, port, keepalive) == ("127.0.0.1", 1883, 60)

        def subscribe(self, topic, qos):
            assert topic == "zigbee2mqtt/+"
            assert qos == 0

        def loop_forever(self):
            self.on_connect(
                self,
                None,
                None,
                SimpleNamespace(is_failure=False),
                None,
            )
            self.on_message(
                self,
                None,
                SimpleNamespace(
                    topic="zigbee2mqtt/living-room",
                    payload=json.dumps(PAYLOAD).encode(),
                ),
            )
            return 0

        def disconnect(self):
            return None

    reported = []
    counts = run_mqtt_ingest(config, FakeClient(), report=reported.append)

    with sqlite3.connect(database_path) as connection:
        raw_event = connection.execute(
            "SELECT source, device_key FROM raw_events"
        ).fetchone()
        metrics = connection.execute(
            "SELECT metric, value FROM measurements ORDER BY measurement_id"
        ).fetchall()
        is_public = connection.execute(
            "SELECT public FROM devices WHERE device_key = ?",
            (device.key,),
        ).fetchone()[0]

    assert counts == (1, 5)
    assert raw_event == ("zigbee2mqtt", "zigbee2mqtt:living-room")
    assert metrics == [
        ("temperature", 21.5),
        ("humidity", 48.0),
        ("battery", 92.0),
        ("linkquality", 145.0),
        ("battery_ok", 1.0),
    ]
    assert is_public == 0
    assert any("subscribed to zigbee2mqtt/+" in message for message in reported)
