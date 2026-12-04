"""Kraków public-transport departures for configured City Lab favorites."""

from __future__ import annotations

import csv
import io
import logging
import math
import threading
import time
import zipfile
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from urllib.request import urlopen
from zoneinfo import ZoneInfo

from app.config.models import TransitConfig, TransitFavoriteConfig

_FEED_ROOT = "https://gtfs.ztp.krakow.pl"
_STATIC_URL = f"{_FEED_ROOT}/GTFS_KRK_A.zip"
_TRIP_UPDATES_URL = f"{_FEED_ROOT}/TripUpdates_A.pb"
_VEHICLE_POSITIONS_URL = f"{_FEED_ROOT}/VehiclePositions_A.pb"
_STATIC_TTL_SECONDS = 6 * 60 * 60
_REALTIME_MAX_AGE_SECONDS = 120
_HTTP_TIMEOUT_SECONDS = 4
_EARTH_RADIUS_METERS = 6_371_000
_LOGGER = logging.getLogger(__name__)

_FavoriteKey = tuple[tuple[str, str, str, str, str, str | None, int, int, int, int], ...]
_DepartureCacheKey = tuple[str, int, _FavoriteKey]
_cache_lock = threading.Lock()
_static_cache: dict[
    _FavoriteKey, tuple[float, dict[str, list[dict[str, str]]]]
] = {}
_departures_cache_lock = threading.Lock()
_departures_cache: dict[_DepartureCacheKey, tuple[float, dict[str, object]]] = {}
_departures_refreshing: set[_DepartureCacheKey] = set()
_departures_failures: dict[_DepartureCacheKey, tuple[float, str]] = {}
_DEPARTURES_RETRY_SECONDS = 15


def get_cached_favorite_departures(
    config: TransitConfig,
    timezone: str,
) -> dict[str, object]:
    """Return cached data immediately; populate a cold cache in the background."""
    if not config.enabled or not config.favorites:
        return get_favorite_departures(config, timezone)

    favorites_key = _favorite_cache_key(config.favorites)
    cache_key = (timezone, config.refresh_seconds, favorites_key)
    cache_ttl = max(30, config.refresh_seconds)

    with _departures_cache_lock:
        cached = _departures_cache.get(cache_key)
        if cached is not None:
            cached_at, payload = cached
            if time.monotonic() - cached_at < cache_ttl:
                return payload
            if cache_key not in _departures_refreshing and not _retry_delayed(cache_key):
                _start_departures_refresh(cache_key, config, timezone)
            return payload

        failure = _departures_failures.get(cache_key)
        if failure and time.monotonic() - failure[0] < _DEPARTURES_RETRY_SECONDS:
            return _departures_unavailable_payload(config)
        if cache_key not in _departures_refreshing:
            _start_departures_refresh(cache_key, config, timezone)
        return _departures_loading_payload(config)


def _retry_delayed(cache_key: _DepartureCacheKey) -> bool:
    failure = _departures_failures.get(cache_key)
    return bool(
        failure and time.monotonic() - failure[0] < _DEPARTURES_RETRY_SECONDS
    )


def _start_departures_refresh(
    cache_key: _DepartureCacheKey,
    config: TransitConfig,
    timezone: str,
) -> None:
    _departures_refreshing.add(cache_key)
    threading.Thread(
        target=_refresh_departures_cache,
        args=(cache_key, config, timezone),
        daemon=True,
        name="outpost-transit-refresh",
    ).start()


def _departures_loading_payload(config: TransitConfig) -> dict[str, object]:
    return _departures_placeholder_payload(config, "loading", "Pobieranie odjazdów…")


def _departures_unavailable_payload(config: TransitConfig) -> dict[str, object]:
    return _departures_placeholder_payload(
        config,
        "error",
        "Dane o odjazdach są chwilowo niedostępne. Ponowię próbę za moment.",
    )


def _departures_placeholder_payload(
    config: TransitConfig,
    status: str,
    message: str,
) -> dict[str, object]:
    return {
        "enabled": True,
        "refresh_seconds": config.refresh_seconds,
        "refreshed_at": None,
        "realtime_updated_at": None,
        "favorites": [
            {
                "id": favorite.id,
                "name": favorite.name,
                "route_short_name": favorite.route_short_name,
                "stop_name": favorite.stop_name,
                "direction": favorite.direction,
                "leave_early_minutes": favorite.leave_early_minutes,
                "leave_reminder_window_minutes": favorite.leave_reminder_window_minutes,
                "leave_reminder_cutoff_minutes": favorite.leave_reminder_cutoff_minutes,
                "leave_luck_window_minutes": favorite.leave_luck_window_minutes,
                "status": status,
                "message": message,
                "departures": [],
            }
            for favorite in config.favorites
        ],
    }
def _favorite_cache_key(favorites: list[TransitFavoriteConfig]) -> _FavoriteKey:
    return tuple(
        (
            favorite.id,
            favorite.name,
            favorite.route_short_name,
            favorite.stop_name,
            favorite.direction,
            favorite.stop_code,
            favorite.leave_early_minutes,
            favorite.leave_reminder_window_minutes,
            favorite.leave_reminder_cutoff_minutes,
            favorite.leave_luck_window_minutes,
        )
        for favorite in favorites
    )


def _refresh_departures_cache(
    cache_key: _DepartureCacheKey,
    config: TransitConfig,
    timezone: str,
) -> None:
    try:
        payload = get_favorite_departures(config, timezone)
    except Exception:
        _LOGGER.exception("Could not refresh transit departures cache")
        with _departures_cache_lock:
            _departures_failures[cache_key] = (time.monotonic(), "unavailable")
        return
    else:
        with _departures_cache_lock:
            _departures_cache[cache_key] = (time.monotonic(), payload)
            _departures_failures.pop(cache_key, None)
    finally:
        with _departures_cache_lock:
            _departures_refreshing.discard(cache_key)


def get_favorite_departures(
    config: TransitConfig,
    timezone: str,
    *,
    now: datetime | None = None,
) -> dict[str, object]:
    """Return configured departures, preferring GPS-derived estimates and live updates."""
    if not config.enabled:
        return {"enabled": False, "favorites": [], "refreshed_at": None}
    if not config.favorites:
        return {
            "enabled": True,
            "refresh_seconds": config.refresh_seconds,
            "favorites": [],
            "refreshed_at": None,
        }

    current_time = now or datetime.now(UTC)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("Transit request time must include a timezone")
    local_now = current_time.astimezone(ZoneInfo(timezone))
    tables = _load_static_feed(config.favorites)
    trip_updates, trip_update_time = _load_realtime_feed(_TRIP_UPDATES_URL)
    vehicle_positions, vehicle_position_time = _load_realtime_feed(
        _VEHICLE_POSITIONS_URL
    )
    realtime_time = max(
        (value for value in (trip_update_time, vehicle_position_time) if value),
        default=None,
    )

    favorites = [
        _favorite_departures(
            favorite,
            tables,
            local_now,
            trip_updates,
            trip_update_time,
            vehicle_positions,
            vehicle_position_time,
        )
        for favorite in config.favorites
    ]
    for favorite_config, favorite_data in zip(config.favorites, favorites, strict=True):
        favorite_data["leave_early_minutes"] = favorite_config.leave_early_minutes
        favorite_data["leave_reminder_window_minutes"] = (
            favorite_config.leave_reminder_window_minutes
        )
        favorite_data["leave_reminder_cutoff_minutes"] = (
            favorite_config.leave_reminder_cutoff_minutes
        )
        favorite_data["leave_luck_window_minutes"] = (
            favorite_config.leave_luck_window_minutes
        )
    return {
        "enabled": True,
        "refresh_seconds": config.refresh_seconds,
        "refreshed_at": current_time.astimezone(UTC).isoformat(),
        "realtime_updated_at": (
            realtime_time.astimezone(UTC).isoformat() if realtime_time else None
        ),
        "favorites": favorites,
    }


def _load_static_feed(
    favorites: list[TransitFavoriteConfig],
) -> dict[str, list[dict[str, str]]]:
    favorite_key = _favorite_cache_key(favorites)
    with _cache_lock:
        now = time.monotonic()
        cached = _static_cache.get(favorite_key)
        if cached and now - cached[0] < _STATIC_TTL_SECONDS:
            return cached[1]

        try:
            with urlopen(_STATIC_URL, timeout=_HTTP_TIMEOUT_SECONDS) as response:
                archive_bytes = response.read()
        except OSError:
            if cached:
                return cached[1]
            raise

        requested_routes = {
            _normalize(favorite.route_short_name) for favorite in favorites
        }
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            filenames = set(archive.namelist())
            required = {"routes.txt", "trips.txt", "stops.txt", "stop_times.txt"}
            missing = sorted(required - filenames)
            if missing:
                raise ValueError(
                    "GTFS ZTP: brakuje wymaganych tabel: "
                    + ", ".join(name.removesuffix(".txt") for name in missing)
                )

            routes = _select_gtfs_rows(
                archive,
                "routes.txt",
                lambda row: _normalize(row.get("route_short_name", ""))
                in requested_routes,
            )
            route_names = {
                row["route_id"]: _normalize(row.get("route_short_name", ""))
                for row in routes
            }
            requested_directions = {
                (_normalize(favorite.route_short_name), favorite.direction)
                for favorite in favorites
            }
            trips = _select_gtfs_rows(
                archive,
                "trips.txt",
                lambda row: (
                    (route_name := route_names.get(row.get("route_id", "")))
                    is not None
                    and any(
                        route_name == _normalize(route_name_wanted)
                        and _contains_normalized(row.get("trip_headsign", ""), direction)
                        for route_name_wanted, direction in requested_directions
                    )
                ),
            )
            trip_ids = {row["trip_id"] for row in trips}
            stop_times = _select_gtfs_rows(
                archive,
                "stop_times.txt",
                lambda row: row.get("trip_id", "") in trip_ids,
            )
            stop_ids = {row["stop_id"] for row in stop_times}
            stops = _select_gtfs_rows(
                archive,
                "stops.txt",
                lambda row: row.get("stop_id", "") in stop_ids,
            )
            service_ids = {row.get("service_id", "") for row in trips}
            calendar = _select_gtfs_rows(
                archive,
                "calendar.txt",
                lambda row: row.get("service_id", "") in service_ids,
            )
            calendar_dates = _select_gtfs_rows(
                archive,
                "calendar_dates.txt",
                lambda row: row.get("service_id", "") in service_ids,
            )
            shape_ids = {row.get("shape_id", "") for row in trips}
            shapes = _select_gtfs_rows(
                archive,
                "shapes.txt",
                lambda row: row.get("shape_id", "") in shape_ids,
            )

        tables = {
            "routes": routes,
            "trips": trips,
            "stops": stops,
            "stop_times": stop_times,
            "calendar": calendar,
            "calendar_dates": calendar_dates,
            "shapes": shapes,
        }
        _static_cache[favorite_key] = (time.monotonic(), tables)
        while len(_static_cache) > 4:
            oldest_key = min(_static_cache, key=lambda key: _static_cache[key][0])
            del _static_cache[oldest_key]
        return tables


def _select_gtfs_rows(
    archive: zipfile.ZipFile,
    filename: str,
    predicate: Callable[[dict[str, str]], bool],
) -> list[dict[str, str]]:
    try:
        member = archive.open(filename)
    except KeyError:
        return []
    with io.TextIOWrapper(member, encoding="utf-8-sig", newline="") as text:
        return [row for row in csv.DictReader(text) if predicate(row)]


def _load_realtime_feed(url: str) -> tuple[dict[str, object], datetime | None]:
    try:
        from google.transit import gtfs_realtime_pb2
    except ImportError as exc:
        raise RuntimeError(
            "Brakuje gtfs-realtime-bindings; zainstaluj zależności projektu"
        ) from exc

    try:
        with urlopen(url, timeout=_HTTP_TIMEOUT_SECONDS) as response:
            body = response.read()
        feed = gtfs_realtime_pb2.FeedMessage()
        feed.ParseFromString(body)
    except (OSError, ValueError):
        return {}, None

    header_time = (
        datetime.fromtimestamp(feed.header.timestamp, UTC)
        if feed.header.HasField("timestamp")
        else None
    )
    if header_time and (datetime.now(UTC) - header_time).total_seconds() > _REALTIME_MAX_AGE_SECONDS:
        return {}, header_time

    entities: dict[str, object] = {}
    for entity in feed.entity:
        if entity.HasField("trip_update"):
            trip_id = entity.trip_update.trip.trip_id
            if trip_id:
                entities[trip_id] = entity.trip_update
        elif entity.HasField("vehicle"):
            trip_id = entity.vehicle.trip.trip_id
            if trip_id:
                entities[trip_id] = entity.vehicle
    return entities, header_time


def _favorite_departures(
    favorite: TransitFavoriteConfig,
    tables: dict[str, list[dict[str, str]]],
    local_now: datetime,
    trip_updates: dict[str, object],
    trip_update_time: datetime | None,
    vehicle_positions: dict[str, object],
    vehicle_position_time: datetime | None,
) -> dict[str, object]:
    routes = {
        row["route_id"]
        for row in tables["routes"]
        if _normalize(row.get("route_short_name", ""))
        == _normalize(favorite.route_short_name)
    }
    trip_rows = {
        row["trip_id"]: row
        for row in tables["trips"]
        if row.get("route_id") in routes
        and _contains_normalized(row.get("trip_headsign", ""), favorite.direction)
    }
    if not trip_rows:
        return _favorite_error(favorite, "Nie znaleziono kierunku w aktualnym GTFS")

    stop_rows = {
        row["stop_id"]: row
        for row in tables["stops"]
        if _normalize(row.get("stop_name", "")) == _normalize(favorite.stop_name)
        and (
            favorite.stop_code is None
            or row.get("stop_code", "").strip() == favorite.stop_code.strip()
        )
    }
    if not stop_rows:
        return _favorite_error(favorite, "Nie znaleziono przystanku w aktualnym GTFS")

    stop_times_by_trip: dict[str, list[dict[str, str]]] = {}
    for row in tables["stop_times"]:
        if row.get("trip_id") in trip_rows:
            stop_times_by_trip.setdefault(row["trip_id"], []).append(row)
    stop_coordinates = {
        row["stop_id"]: (
            float(row.get("stop_lat", "0")),
            float(row.get("stop_lon", "0")),
        )
        for row in tables["stops"]
    }
    for rows in stop_times_by_trip.values():
        for row in rows:
            coordinates = stop_coordinates.get(row.get("stop_id", ""))
            if coordinates is not None:
                row["_stop_lat_lon"] = coordinates
        rows.sort(key=lambda row: int(row.get("stop_sequence", "0")))

    candidates: list[dict[str, object]] = []
    for service_date in (local_now.date() - timedelta(days=1), local_now.date()):
        for trip_id, trip in trip_rows.items():
            if not _service_active(tables, trip.get("service_id", ""), service_date):
                continue
            rows = stop_times_by_trip.get(trip_id, [])
            for index, stop_time in enumerate(rows):
                stop = stop_rows.get(stop_time.get("stop_id", ""))
                if stop is None:
                    continue
                scheduled = _service_datetime(
                    service_date,
                    stop_time.get("departure_time") or stop_time.get("arrival_time"),
                    local_now.tzinfo,
                )
                if scheduled is None or scheduled < local_now - timedelta(minutes=2):
                    continue
                candidates.append(
                    {
                        "trip_id": trip_id,
                        "trip": trip,
                        "stop_time": stop_time,
                        "stop_times": rows,
                        "target_index": index,
                        "scheduled": scheduled,
                        "stop": stop,
                        "service_date": service_date,
                    }
                )

    candidates.sort(key=lambda item: item["scheduled"])
    if not candidates:
        return {
            "id": favorite.id,
            "name": favorite.name,
            "route_short_name": favorite.route_short_name,
            "stop_name": favorite.stop_name,
            "direction": favorite.direction,
            "status": "no_departures",
            "message": "Brak kolejnych kursów w rozkładzie",
            "departures": [],
        }

    # GTFS contains shapes for every route in the city. Preparing geometry for
    # all of them made the first CLI request take far too long. Only routes
    # with a matching live vehicle can use GPS-derived arrivals.
    shape_ids = {
        candidate["trip"].get("shape_id", "")
        for candidate in candidates
        if str(candidate["trip_id"]) in vehicle_positions
    }
    shapes = _shape_cache(tables, shape_ids)
    departures = []
    for candidate in candidates:
        trip_id = str(candidate["trip_id"])
        scheduled = candidate["scheduled"]
        realtime = trip_updates.get(trip_id)
        vehicle = vehicle_positions.get(trip_id)
        service_date = candidate["service_date"].strftime("%Y%m%d")
        if realtime is not None and _trip_start_date(realtime.trip) not in {
            None,
            service_date,
        }:
            realtime = None
        if vehicle is not None and _trip_start_date(vehicle.trip) not in {
            None,
            service_date,
        }:
            vehicle = None
        predicted = None
        source = "schedule"
        vehicle_data = None

        if vehicle is not None:
            position_time = (
                datetime.fromtimestamp(vehicle.timestamp, UTC)
                if vehicle.HasField("timestamp")
                else vehicle_position_time
            )
            shape = shapes.get(candidate["trip"].get("shape_id", ""), [])
            live_estimate = _gps_based_arrival(
                candidate,
                vehicle,
                shape,
                local_now,
                position_time,
            )
            if live_estimate is not None:
                predicted = live_estimate
                source = "vehicle_position"
            if vehicle.HasField("position"):
                vehicle_data = {
                    "latitude": vehicle.position.latitude,
                    "longitude": vehicle.position.longitude,
                    "vehicle_id": vehicle.vehicle.id or None,
                    "updated_at": position_time.isoformat() if position_time else None,
                }

        update_time = _trip_update_arrival(realtime, candidate)
        if source == "schedule" and update_time is not None:
            predicted = update_time
            source = "trip_update"

        delay_seconds = (
            round((predicted - scheduled).total_seconds())
            if predicted is not None
            else 0
        )
        arrival = predicted or scheduled
        if arrival < local_now - timedelta(seconds=30):
            continue
        departures.append(
            {
                "trip_id": trip_id,
                "scheduled_at": scheduled.isoformat(),
                "predicted_at": arrival.isoformat(),
                "minutes": max(0, math.ceil((arrival - local_now).total_seconds() / 60)),
                "delay_seconds": delay_seconds,
                "source": source,
                "vehicle": vehicle_data,
                "realtime_updated_at": (
                    (vehicle_position_time if source == "vehicle_position" else trip_update_time)
                    .astimezone(UTC)
                    .isoformat()
                    if (vehicle_position_time if source == "vehicle_position" else trip_update_time)
                    else None
                ),
            }
        )
        if len(departures) == 3:
            break

    if not departures:
        return {
            "id": favorite.id,
            "name": favorite.name,
            "route_short_name": favorite.route_short_name,
            "stop_name": favorite.stop_name,
            "direction": favorite.direction,
            "status": "no_departures",
            "message": "Brak kolejnych odjazdów",
            "departures": [],
        }

    return {
        "id": favorite.id,
        "name": favorite.name,
        "route_short_name": favorite.route_short_name,
        "stop_name": favorite.stop_name,
        "direction": favorite.direction,
        "status": "ok",
        "departures": departures,
    }


def _gps_based_arrival(
    candidate: dict[str, object],
    vehicle: object,
    shape: list[tuple[float, float, float]],
    local_now: datetime,
    position_time: datetime | None,
) -> datetime | None:
    if (
        not shape
        or position_time is None
        or not vehicle.HasField("position")
        or (local_now.astimezone(UTC) - position_time).total_seconds()
        > _REALTIME_MAX_AGE_SECONDS
    ):
        return None

    latitude = float(vehicle.position.latitude)
    longitude = float(vehicle.position.longitude)
    progress, distance_to_shape = _project_to_shape(shape, latitude, longitude)
    if distance_to_shape > 350:
        return None

    stop_times = candidate["stop_times"]
    target_index = int(candidate["target_index"])
    stop_shape_distances = []
    for row in stop_times:
        stop_lat_lon = row.get("_stop_lat_lon")
        if stop_lat_lon is None:
            stop_shape_distances.append(None)
            continue
        stop_progress, stop_distance = _project_to_shape(
            shape, stop_lat_lon[0], stop_lat_lon[1]
        )
        stop_shape_distances.append(stop_progress if stop_distance <= 350 else None)

    # Keep route order when a route doubles back near itself.
    target_progress = stop_shape_distances[target_index]
    if target_progress is None or progress >= target_progress:
        return None

    previous_index = None
    next_index = None
    for index, stop_progress in enumerate(stop_shape_distances):
        if stop_progress is None:
            continue
        if index < target_index and stop_progress <= progress:
            previous_index = index
        elif index <= target_index and stop_progress > progress:
            next_index = index
            break
    if previous_index is None or next_index is None:
        return None

    rows = stop_times
    previous_time = _service_datetime(
        candidate["service_date"],
        rows[previous_index].get("departure_time") or rows[previous_index].get("arrival_time"),
        local_now.tzinfo,
    )
    next_time = _service_datetime(
        candidate["service_date"],
        rows[next_index].get("arrival_time") or rows[next_index].get("departure_time"),
        local_now.tzinfo,
    )
    target_time = candidate["scheduled"]
    previous_progress = stop_shape_distances[previous_index]
    next_progress = stop_shape_distances[next_index]
    if (
        previous_time is None
        or next_time is None
        or previous_progress is None
        or next_progress is None
        or next_progress <= previous_progress
        or next_time <= previous_time
    ):
        return None

    fraction = min(1.0, max(0.0, (progress - previous_progress) / (next_progress - previous_progress)))
    expected_at_position = previous_time + (next_time - previous_time) * fraction
    delay = position_time.astimezone(local_now.tzinfo) - expected_at_position
    return target_time + delay


def _trip_update_arrival(
    trip_update: object | None,
    candidate: dict[str, object],
) -> datetime | None:
    if trip_update is None:
        return None
    target = candidate["stop_time"]
    sequence = int(target.get("stop_sequence", "0"))
    stop_id = target.get("stop_id", "")
    rows_by_sequence = {
        int(row.get("stop_sequence", "0")): row for row in candidate["stop_times"]
    }
    applicable_delay = None
    for update in sorted(trip_update.stop_time_update, key=lambda item: item.stop_sequence):
        if update.stop_sequence > sequence:
            break
        if update.stop_sequence == sequence and update.stop_id and update.stop_id != stop_id:
            continue
        row = rows_by_sequence.get(update.stop_sequence)
        if row is None:
            continue
        event = (
            update.arrival
            if update.HasField("arrival")
            else update.departure
            if update.HasField("departure")
            else None
        )
        if event is None:
            continue
        scheduled_update_time = _service_datetime(
            candidate["service_date"],
            row.get("arrival_time") or row.get("departure_time"),
            candidate["scheduled"].tzinfo,
        )
        if scheduled_update_time is None:
            continue
        if event.HasField("time"):
            predicted_update_time = datetime.fromtimestamp(event.time, UTC).astimezone(
                candidate["scheduled"].tzinfo
            )
        elif event.HasField("delay"):
            predicted_update_time = scheduled_update_time + timedelta(
                seconds=event.delay
            )
        else:
            continue
        if update.stop_sequence == sequence:
            return predicted_update_time
        applicable_delay = predicted_update_time - scheduled_update_time
    if applicable_delay is not None:
        return candidate["scheduled"] + applicable_delay
    return None


def _trip_start_date(trip_descriptor: object) -> str | None:
    value = getattr(trip_descriptor, "start_date", "")
    return value or None


def _service_active(
    tables: dict[str, list[dict[str, str]]], service_id: str, service_date: date
) -> bool:
    exceptions = tables.get("calendar_dates", [])
    exception = next(
        (
            row
            for row in exceptions
            if row.get("service_id") == service_id
            and row.get("date") == service_date.strftime("%Y%m%d")
        ),
        None,
    )
    if exception is not None:
        return exception.get("exception_type") == "1"

    weekday_field = (
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    )[service_date.weekday()]
    return any(
        row.get("service_id") == service_id
        and row.get("start_date", "99999999") <= service_date.strftime("%Y%m%d")
        and row.get("end_date", "00000000") >= service_date.strftime("%Y%m%d")
        and row.get(weekday_field) == "1"
        for row in tables.get("calendar", [])
    )


def _service_datetime(
    service_date: date,
    value: str | None,
    timezone: object,
) -> datetime | None:
    if not value:
        return None
    try:
        hours, minutes, seconds = (int(part) for part in value.split(":"))
    except (ValueError, TypeError):
        return None
    midnight = datetime.combine(service_date, datetime.min.time(), tzinfo=timezone)
    return midnight + timedelta(hours=hours, minutes=minutes, seconds=seconds)


def _shape_cache(
    tables: dict[str, list[dict[str, str]]], shape_ids: set[str]
) -> dict[str, list[tuple[float, float, float]]]:
    if not shape_ids:
        return {}
    grouped: dict[str, list[tuple[int, float, float]]] = {}
    for row in tables.get("shapes", []):
        shape_id = row.get("shape_id", "")
        if shape_id in shape_ids:
            grouped.setdefault(shape_id, []).append(
                (
                    int(row.get("shape_pt_sequence", "0")),
                    float(row.get("shape_pt_lat", "0")),
                    float(row.get("shape_pt_lon", "0")),
                )
            )
    result: dict[str, list[tuple[float, float, float]]] = {}
    for shape_id, points in grouped.items():
        points.sort(key=lambda point: point[0])
        cumulative = 0.0
        converted = []
        previous = None
        for _, latitude, longitude in points:
            if previous is not None:
                cumulative += _distance_m(previous[0], previous[1], latitude, longitude)
            converted.append((latitude, longitude, cumulative))
            previous = (latitude, longitude)
        result[shape_id] = converted
    return result


def _project_to_shape(
    shape: list[tuple[float, float, float]], latitude: float, longitude: float
) -> tuple[float, float]:
    nearest_distance = float("inf")
    nearest_progress = 0.0
    for index in range(1, len(shape)):
        start_lat, start_lon, start_progress = shape[index - 1]
        end_lat, end_lon, end_progress = shape[index]
        scale_x = math.cos(math.radians(latitude)) * math.pi / 180 * _EARTH_RADIUS_METERS
        scale_y = math.pi / 180 * _EARTH_RADIUS_METERS
        ax = (start_lon - longitude) * scale_x
        ay = (start_lat - latitude) * scale_y
        bx = (end_lon - longitude) * scale_x
        by = (end_lat - latitude) * scale_y
        dx = bx - ax
        dy = by - ay
        length_squared = dx * dx + dy * dy
        ratio = 0.0 if length_squared == 0 else min(1.0, max(0.0, -(ax * dx + ay * dy) / length_squared))
        projected_x = ax + ratio * dx
        projected_y = ay + ratio * dy
        distance = math.hypot(projected_x, projected_y)
        if distance < nearest_distance:
            nearest_distance = distance
            nearest_progress = start_progress + (end_progress - start_progress) * ratio
    return nearest_progress, nearest_distance


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1_rad, lat2_rad = math.radians(lat1), math.radians(lat2)
    delta_lat = lat2_rad - lat1_rad
    delta_lon = math.radians(lon2 - lon1)
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lon / 2) ** 2
    )
    return 2 * _EARTH_RADIUS_METERS * math.asin(math.sqrt(haversine))


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def _contains_normalized(value: str, part: str) -> bool:
    return _normalize(part) in _normalize(value)


def _favorite_error(favorite: TransitFavoriteConfig, message: str) -> dict[str, object]:
    return {
        "id": favorite.id,
        "name": favorite.name,
        "route_short_name": favorite.route_short_name,
        "stop_name": favorite.stop_name,
        "direction": favorite.direction,
        "status": "unavailable",
        "message": message,
        "departures": [],
    }
