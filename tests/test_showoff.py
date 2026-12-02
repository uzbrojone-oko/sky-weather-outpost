from io import StringIO
from pathlib import Path

from app.config.loader import load_config
from app.showoff import _warn_api_config_mismatch


def test_showoff_warns_when_api_has_devices_missing_from_selected_config():
    config = load_config(Path("config/examples/city-lab.yaml"))
    payload = {
        "site": {"id": config.site.id},
        "node": {"id": config.node.id},
        "devices": [
            {
                "key": "rtl433:other:1:999",
                "type": "weather_sensor",
            }
        ],
    }
    output = StringIO()

    _warn_api_config_mismatch(payload, config, output)

    assert "różnych konfiguracji" in output.getvalue()
    assert "rtl433:other:1:999" in output.getvalue()
    assert "showoff --config" in output.getvalue()


def test_showoff_does_not_warn_when_api_devices_match_selected_config():
    config = load_config(Path("config/examples/city-lab.yaml"))
    payload = {
        "site": {"id": config.site.id},
        "node": {"id": config.node.id},
        "devices": [
            {
                "key": config.devices[0].key,
                "type": "weather_sensor",
            }
        ],
    }
    output = StringIO()

    _warn_api_config_mismatch(payload, config, output)

    assert output.getvalue() == ""
