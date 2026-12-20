"""НХЛ: открытый (неофициальный) API api-web.nhle.com, ключ не нужен."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .http import get_json
from .model import Event

BASE = "https://api-web.nhle.com/v1"
GAME_DURATION = timedelta(hours=3)
PRESEASON, PLAYOFFS = 1, 3


def _hhmm(text):
    hours, minutes = text.split(":")
    return time(int(hours), int(minutes))


def _name(team):
    place = (team.get("placeName") or {}).get("default")
    common = (team.get("commonName") or {}).get("default")
    return f"{place} {common}" if place and common else team.get("abbrev", "?")


def _start(game):
    raw = game.get("startTimeUTC")
    if not raw:
        return None
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)


def collect(cfg, now, fetch=get_json):
    n = cfg.get("nhl", {})
    tz = ZoneInfo(cfg.get("timezone", "Europe/Brussels"))
    earliest = _hhmm(n.get("earliest_start", "08:00"))
    latest = _hhmm(n.get("latest_start", "21:30"))
    favorites = set(n.get("always_teams", []))
    include_pre = n.get("include_preseason", False)
    window_start = now - timedelta(hours=6)
    horizon = now + timedelta(days=cfg.get("days_ahead", 60))

    games = {}
    # 1) Избранные команды: весь остаток сезона одним запросом на команду.
    for team in sorted(favorites):
        data = fetch(f"{BASE}/club-schedule-season/{team}/now")
        for g in data.get("games", []):
            games[g["id"]] = g

    # 2) Вся лига: идём по неделям до горизонта.
    day = window_start.astimezone(tz).date()
    for _ in range(20):
        data = fetch(f"{BASE}/schedule/{day.isoformat()}")
        for d in data.get("gameWeek", []):
            for g in d.get("games", []):
                games.setdefault(g["id"], g)
        nxt = data.get("nextStartDate")
        if not nxt:
            break
        day = date.fromisoformat(nxt)
        if datetime.combine(day, time.min, tzinfo=tz) > horizon:
            break

    events = []
    for g in games.values():
        start = _start(g)
        if start is None or start < window_start:
            continue
        if g.get("gameScheduleState", "OK") != "OK":  # перенесён/отменён/время не назначено
            continue
        if g.get("gameType") == PRESEASON and not include_pre:
            continue
        home, away = g.get("homeTeam", {}), g.get("awayTeam", {})
        fav = home.get("abbrev") in favorites or away.get("abbrev") in favorites
        local = start.astimezone(tz)
        in_window = earliest <= local.time() < latest
        if not (fav or in_window):
            continue
        if not fav and start > horizon:
            continue

        reasons = []
        if fav:
            reasons.append("матч избранной команды")
        if in_window:
            reasons.append(f"начало в {local:%H:%M} ({tz.key})")
        stage = "плей-офф" if g.get("gameType") == PLAYOFFS else "НХЛ"
        events.append(
            Event(
                uid=f"nhl-{g['id']}@sports-calendar",
                start=start,
                duration=GAME_DURATION,
                title=f"🏒 {_name(away)} @ {_name(home)}",
                sport="nhl",
                description=f"{stage}\nПочему в календаре: {', '.join(reasons)}",
                location=(g.get("venue") or {}).get("default", ""),
            )
        )
    return events
