# Changelog

## Unreleased

- Add local air-quality history charts for CO₂, VOC and formaldehyde.
- Extend metric aggregation queries for private sensor history.

- Add local Zigbee2MQTT home dashboard readings and conservative guidance for
  air quality and plant sensors, with a dedicated ingestion systemd service.
- Add a SQLite index for fast latest-per-metric reads from partial MQTT updates.

## Unreleased

### Added
- Add a configurable City Lab favorite-departures board for Kraków line 128, using GPS position estimates with GTFS-Realtime and timetable fallbacks in the dashboard and CLI.
- Add `outpost zigbee2mqtt preview` to normalize sample payloads without a broker or database write, and flag likely config mismatches in the `showoff` API summary.
- Add a Zigbee2MQTT MQTT ingester with configured-device filtering, deduplication and private-by-default example settings.
- Add `outpost showoff` with an animated ASCII night meadow, cow-and-meteor intro, Small Slant title and self-check/history demo.
- Add JSON output to `outpost weather current` for local readings and the public current API.
- Expose stale, suspect and invalid current-reading quality flags in the API, CLI and dashboard; suppress dew-point output for invalid measurements.
- Reject non-finite numeric values from RTL-433 frames instead of storing them.
- Add a dashboard light/dark theme toggle with system preference and remembered selection.
- Switch the dashboard to the lighter Flaticon radio-station icon variant.
- Calculate dew point from normalized temperature and relative humidity for the current-weather API, CLI and dashboard.
- Add `outpost doctor` checks for configuration, local status, API health and RTL-433 runtime requirements.
- Allow `outpost status` to fetch the authenticated internal status endpoint using a private token file or environment variable.
- Add a Bearer-protected internal status endpoint backed by the shared status report.
- Report whether the API and RTL-433 ingestion systemd services are active in `outpost status`.
- Check free space on the database filesystem in `outpost status`, with a configurable minimum.
- Warn when the newest SQLite backup exceeds the configurable `storage.backup_max_age_days` threshold.
- Add structured JSON output to `outpost status` for local monitoring and automation.
- Add an internal API health endpoint and `outpost health` CLI check for API and SQLite availability.
- Add a read-only `outpost status` command for database, sensor freshness, battery and backup status.
- Add a verified SQLite restore command that restores to a new file and refuses to overwrite existing data.
- Query weather history over a custom ISO-8601 time range with selectable aggregation buckets.
- Add a verified SQLite backup command that refuses to overwrite existing files.
- Reduce dashboard chart marker clutter while keeping full-resolution lines and adding hover details for each bucket.
- Export weather history as CSV with UTC bucket times and temperature and humidity aggregates.
- Save weather history command output directly to a path with `--output`.
- Add a dashboard selector for multiple configured weather sensors; keep it hidden for a single sensor.
- Show the configured weather sensor battery status in the dashboard footer.
- Format daily chart time labels in 24-hour `HH.MM` notation.
- Show hourly time labels on the daily weather charts, with spacing adapted to the available width.
- Improved dashboard chart axes with adaptive time labels, denser value ticks and a centered 0 °C reference line.
- Separated site, node and sensor labels in the example config, API payloads and dashboard.
- Added a local web dashboard with current readings and selectable temperature and humidity history charts.
- Configuration-based device registry keyed by normalized device keys.
- Five-second deduplication of normalized sensor readings.
- Collection of `battery_ok` for the City Lab weather sensor.
- Added an RTL-433 JSONL processor that filters configured devices and removes duplicate normalized readings.
- Added file-based JSONL replay for RTL-433 frames.
- Added an RTL-433 JSONL replay command to the CLI with reading and metric counts.
- Added an initial versioned SQLite schema for nodes, devices, raw events, measurements and system events.
- Added SQLite storage for raw RTL-433 frames and normalized measurements.
- Connected CLI JSONL replay to SQLite persistence using the configured database path.
- Added live RTL-433 JSONL ingestion from stdin to SQLite through the CLI.
- Added a public current readings API and CLI command to serve it.
- Added a human-readable CLI command for the latest weather reading, selected by measurement time with a received-time fallback.
- Added a remote CLI mode that fetches and formats current weather from the public API.
- Added shared CLI configuration discovery via `--config`, `OUTPOST_CONFIG` and the default user config path.
- Added systemd units for continuous RTL-433 ingestion and API serving, with live ingest progress in logs.
- Made RTL-433 ingestion skip malformed frames without stopping the stream.
- Updated the City Lab example sensor and replay fixture to Bresser-3CH (ID 241).
- Added a public weather history API with temperature and humidity aggregates for day, week, month and year ranges.
- Added a terminal history command with local-time bucket summaries for day, week, month and year.

### Fixed
- Fix Ruff import and exception types in `outpost showoff` and annotate formatted readings as floats.
- Give `outpost health` actionable diagnostics when its endpoint is missing, disabled or cannot read SQLite.
- Show the bucket duration beside the dashboard count of empty history intervals.
- Show the latest measurement age and count missing history buckets in the dashboard footer.
- Align daily chart labels with full clock hours and show the sensor name with a "Czujnik:" label.
- Mark midnight on daily weather charts to separate calendar days.
- Restored readable time labels on daily weather charts.
- Corrected the JSONL replay command examples in the README and Runbook to match the current CLI.
- Space chart time labels evenly across the requested period, including when measurements are sparse.
- Mark Mondays, month starts and year starts on weather charts; show monthly labels in the year view.
- Break chart lines and min–max ranges where one or more history buckets are missing.
