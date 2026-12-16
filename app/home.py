"""Conservative, human-readable guidance for local home measurements."""

from __future__ import annotations

from collections.abc import Mapping

FORMALDEHYDE_REFERENCE_UG_M3 = 100.0


def interpret_measurement(
    metric: str,
    value: object,
    measurements: Mapping[str, Mapping[str, object]],
) -> dict[str, str] | None:
    """Return a short interpretation without treating consumer sensors as lab gear."""
    number = _number(value)
    if number is None:
        return None

    if metric == "humidity":
        if number < 30:
            return {"label": "Niska", "level": "warning"}
        if number > 60:
            return {"label": "Wysoka", "level": "warning"}
        return {"label": "W typowym zakresie", "level": "ok"}

    if metric == "co2":
        if number > 1200:
            return {
                "label": "Przewietrz",
                "level": "warning",
                "note": (
                    "Wskazanie sugeruje potrzebę przewietrzenia pomieszczenia."
                ),
            }
        if number > 800:
            return {"label": "Warto przewietrzyć", "level": "notice"}
        return {"label": "Dobra wentylacja", "level": "ok"}

    if metric == "formaldehyde":
        if number > FORMALDEHYDE_REFERENCE_UG_M3:
            return {
                "label": "Podwyższony odczyt · przewietrz i obserwuj",
                "level": "warning",
                "note": (
                    "Chwilowy odczyt czujnika konsumenckiego jest orientacyjny. "
                    "WHO podaje 100 µg/m³ jako średnią z 30 minut."
                ),
            }
        return {
            "label": "Poniżej poziomu odniesienia · orientacyjnie",
            "level": "ok",
            "note": "Czujnik konsumencki nie zastępuje pomiaru referencyjnego.",
        }

    if metric == "voc":
        return {
            "label": "Obserwuj trend",
            "level": "neutral",
            "note": "Odczyt VOC jest orientacyjny i nie identyfikuje konkretnego związku.",
        }

    if metric == "soil_moisture":
        dry = _number(measurements.get("soil_dry", {}).get("value"))
        if dry is not None and dry >= 1:
            return {
                "label": "Czujnik zgłasza sucho · sprawdź podłoże",
                "level": "notice",
            }
        if dry is not None:
            return {
                "label": "Czujnik nie zgłasza suchości · wynik orientacyjny",
                "level": "ok",
            }
        return {"label": "Sprawdź podłoże · odczyt orientacyjny", "level": "neutral"}

    if metric == "soil_fertility":
        return {
            "label": "Wskaźnik orientacyjny · obserwuj trend",
            "level": "neutral",
        }

    if metric == "battery":
        if number < 20:
            return {"label": "Niska bateria", "level": "warning"}
        return {"label": "Bateria OK", "level": "ok"}

    return None


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)
