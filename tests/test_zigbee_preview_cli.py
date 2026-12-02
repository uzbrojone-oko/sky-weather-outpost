from pathlib import Path

from app.cli import main
from app.config.loader import load_config
from app.config.models import DeviceConfig


def test_zigbee2mqtt_preview_normalizes_payload_without_storing(
    tmp_path: Path, monkeypatch, capsys
):
    config = load_config(Path("config/examples/core-bunker.yaml"))
    database_path = tmp_path / "must-not-be-created.sqlite"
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
            "storage": config.storage.model_copy(
                update={"sqlite_path": str(database_path)}
            ),
            "devices": [device],
        }
    )
    monkeypatch.setattr("app.cli.load_config", lambda _path: config)

    exit_code = main(
        [
            "zigbee2mqtt",
            "preview",
            "--topic",
            "zigbee2mqtt/living-room",
            "--payload",
            '{"temperature": 21.5, "humidity": 48, "battery": 92, "linkquality": 145}',
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Zigbee2MQTT preview: OK · bez połączenia i bez zapisu do bazy" in captured.out
    assert "Urządzenie: Living room · zigbee2mqtt:living-room" in captured.out
    assert "temperature: 21,5 °C" in captured.out
    assert "humidity: 48,0 %" in captured.out
    assert "battery: 92,0 %" in captured.out
    assert "linkquality: 145,0 lqi" in captured.out
    assert captured.err == ""
    assert not database_path.exists()
