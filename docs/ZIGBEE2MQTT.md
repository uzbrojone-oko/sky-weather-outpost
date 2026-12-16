# Zigbee2MQTT home dashboard

Sky Weather Outpost can ingest selected Zigbee2MQTT sensor states over the
local MQTT broker and display them in a separate **Dom** dashboard tab. The
generic working example is `config/examples/home-zigbee.yaml`; replace its
friendly names with the names shown in your Zigbee2MQTT device list.

Only configured friendly names are ingested. Keep home devices at
`public: false` and set `dashboard.home_enabled: true`. Their current values
are served by `/api/v1/local/home/current`, separate from the public weather
API. This local endpoint has no authentication. Leave the API on a trusted
network and do not forward it directly to the internet.

Supported measurements include temperature, humidity, battery, link quality,
illuminance, CO₂, VOC, formaldehyde, soil moisture, dry-state and
N/P/K/fertility sensor fields. Formaldehyde field names `formaldehyde` and
`formaldehyd`, and soil fertility names `soil_fertility` and `fertility`, are
normalized to one internal metric each.

The home tab polls every 30 seconds. It labels air quality and soil readings
with conservative, practical guidance; the text is informational, not a
diagnosis or an automatic watering recommendation. Formaldehyde readings are
especially indicative: WHO's 100 µg/m³ reference applies to a 30-minute
average, while a consumer sensor may display an instantaneous value ([WHO
indoor air quality guidelines](https://www.who.int/europe/publications/i/item/9789289002134)).

Air-quality devices of type `air_quality_sensor` also get history charts for
CO₂, VOC and formaldehyde, with day, week, month and year ranges. The history
starts when Outpost begins ingesting the sensor's messages; earlier Zigbee2MQTT
readings are not backfilled.

To validate the example and run the test suite:

```bash
outpost config validate config/examples/home-zigbee.yaml
python -m pytest -q
ruff check .
```

See [RUNBOOK.md](RUNBOOK.md#ingest-zigbee2mqtt-measurements) for installing
and managing the MQTT ingestion service.
