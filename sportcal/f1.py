"""Формула 1: Jolpica (преемник Ergast), ключ не нужен."""
from datetime import datetime, timedelta, timezone

from .http import NotFound, get_json
from .model import Event

BASE = "https://api.jolpi.ca/ergast/f1"

# ключ в config.toml -> (поля в ответе API, название по-русски, длительность)
SESSIONS = {
    "race": (None, "Гонка", timedelta(hours=2)),
    "qualifying": (("Qualifying",), "Квалификация", timedelta(hours=1)),
    "sprint": (("Sprint",), "Спринт", timedelta(hours=1)),
    "sprint_qualifying": (
        ("SprintQualifying", "SprintShootout"),
        "Спринт-квалификация",
        timedelta(hours=1),
    ),
}


def _parse(day, clock):
    if not day or not clock:
        return None
    return datetime.fromisoformat(f"{day}T{clock}".replace("Z", "+00:00")).astimezone(timezone.utc)


def _session_time(race, keys):
    if keys is None:
        return _parse(race.get("date"), race.get("time"))
    for key in keys:
        block = race.get(key)
        if block:
            return _parse(block.get("date"), block.get("time"))
    return None


def collect(cfg, now, fetch=get_json):
    wanted = cfg.get("f1", {}).get("sessions", list(SESSIONS))
    window_start = now - timedelta(hours=6)
    events = []
    for season in (now.year, now.year + 1):
        try:
            data = fetch(f"{BASE}/{season}.json")
        except NotFound:
            continue  # расписание следующего сезона ещё не опубликовано
        for race in data["MRData"]["RaceTable"]["Races"]:
            circuit = race.get("Circuit", {})
            place = circuit.get("Location", {})
            location = ", ".join(
                x for x in (circuit.get("circuitName"), place.get("locality"), place.get("country")) if x
            )
            for key in wanted:
                api_keys, label, duration = SESSIONS[key]
                start = _session_time(race, api_keys)
                if start is None or start < window_start:
                    continue
                events.append(
                    Event(
                        uid=f"f1-{race['season']}-{race['round']}-{key}@sports-calendar",
                        start=start,
                        duration=duration,
                        title=f"🏎️ Ф1 · {label} — {race['raceName']}",
                        sport="f1",
                        description=f"Сезон {race['season']}, этап {race['round']}",
                        location=location,
                    )
                )
    return events
