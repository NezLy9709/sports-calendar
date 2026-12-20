import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import build
from sportcal import f1, ics, khl, nhl
from sportcal.http import NotFound
from sportcal.model import Event

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
CFG = {
    "timezone": "Europe/Brussels",
    "days_ahead": 60,
    "nhl": {"always_teams": ["WSH", "MIN"], "earliest_start": "08:00", "latest_start": "21:30"},
    "f1": {"sessions": ["race", "qualifying", "sprint", "sprint_qualifying"]},
}


def game(gid, away, home, start, gtype=2, state="OK"):
    return {
        "id": gid,
        "gameType": gtype,
        "gameScheduleState": state,
        "startTimeUTC": start,
        "venue": {"default": "Arena"},
        "awayTeam": {"abbrev": away, "placeName": {"default": away}, "commonName": {"default": "A"}},
        "homeTeam": {"abbrev": home, "placeName": {"default": home}, "commonName": {"default": "H"}},
    }


def nhl_fetch(url):
    if "club-schedule-season/WSH" in url:
        return {"games": [game(3, "WSH", "BUF", "2026-12-21T00:30:00Z")]}
    if "club-schedule-season/MIN" in url:
        return {"games": [game(6, "DAL", "MIN", "2026-12-22T01:00:00Z")]}
    if "/schedule/" in url:
        return {
            "nextStartDate": "2099-01-01",
            "gameWeek": [
                {
                    "date": "2026-12-20",
                    "games": [
                        game(1, "BOS", "NYR", "2026-12-20T18:00:00Z"),  # 19:00 — подходит
                        game(2, "TOR", "CHI", "2026-12-21T01:00:00Z"),  # 02:00 — ночью
                        game(3, "WSH", "BUF", "2026-12-21T00:30:00Z"),  # дубликат избранной
                        game(4, "SEA", "VAN", "2026-12-20T18:00:00Z", gtype=1),  # предсезонка
                        game(5, "LAK", "ANA", "2026-12-20T18:00:00Z", state="PPD"),  # перенесён
                        game(7, "NJD", "PHI", "2026-12-20T20:30:00Z"),  # ровно 21:30 — не берём
                    ],
                }
            ],
        }
    raise AssertionError(url)


RACE = {
    "season": "2027",
    "round": "2",
    "raceName": "Chinese Grand Prix",
    "Circuit": {"circuitName": "Shanghai", "Location": {"locality": "Shanghai", "country": "China"}},
    "date": "2027-03-15",
    "time": "07:00:00Z",
    "FirstPractice": {"date": "2027-03-13", "time": "03:30:00Z"},
    "SprintQualifying": {"date": "2027-03-13", "time": "07:30:00Z"},
    "Sprint": {"date": "2027-03-14", "time": "03:00:00Z"},
    "Qualifying": {"date": "2027-03-14", "time": "07:00:00Z"},
}


def f1_fetch(url):
    if url.endswith("/2026.json"):
        raise NotFound(url)
    if url.endswith("/2027.json"):
        return {"MRData": {"RaceTable": {"Races": [RACE]}}}
    raise AssertionError(url)


class NhlTests(unittest.TestCase):
    def test_filters(self):
        events = nhl.collect(CFG, NOW, fetch=nhl_fetch)
        self.assertEqual(
            sorted(e.uid for e in events),
            ["nhl-1@sports-calendar", "nhl-3@sports-calendar", "nhl-6@sports-calendar"],
        )

    def test_reason_in_description(self):
        events = {e.uid: e for e in nhl.collect(CFG, NOW, fetch=nhl_fetch)}
        self.assertIn("избранной", events["nhl-6@sports-calendar"].description)
        self.assertIn("19:00", events["nhl-1@sports-calendar"].description)


class F1Tests(unittest.TestCase):
    def test_sessions(self):
        events = f1.collect(CFG, NOW, fetch=f1_fetch)
        self.assertEqual(len(events), 4)  # без тренировки
        titles = " | ".join(e.title for e in events)
        for label in ("Гонка", "Квалификация", "Спринт", "Спринт-квалификация"):
            self.assertIn(label, titles)

    def test_only_race(self):
        cfg = dict(CFG, f1={"sessions": ["race"]})
        self.assertEqual(len(f1.collect(cfg, NOW, fetch=f1_fetch)), 1)


class KhlTests(unittest.TestCase):
    cfg = {"ratings": {"A": 5, "B": 5, "C": 1}, "default_rating": 2}

    def test_levels(self):
        self.assertEqual(khl.interest("A", "B", self.cfg), (10, "very"))
        self.assertEqual(khl.interest("A", "C", self.cfg), (6, "notable"))
        self.assertEqual(khl.interest("C", "X", self.cfg), (3, "regular"))

    def test_validate(self):
        with self.assertRaises(ValueError):
            khl.validate({"ratings": {"A": 7}})


class IcsTests(unittest.TestCase):
    def test_fold_and_escape(self):
        ev = Event("x@y", NOW, timedelta(hours=1), "A; B, C", "t", description="длинная строка " * 20)
        text = ics.build_ics([ev], "Тест", NOW, alarm_minutes=15)
        self.assertIn("SUMMARY:A\\; B\\, C", text)
        for line in text.split("\r\n"):
            self.assertLessEqual(len(line.encode("utf-8")), 75)
        self.assertEqual(text.count("BEGIN:VEVENT"), 1)
        self.assertIn("TRIGGER:-PT15M", text)
        self.assertTrue(text.endswith("\r\n"))


class BuildTests(unittest.TestCase):
    def test_run_writes_files(self):
        sources = {
            "nhl": ("НХЛ", lambda c, n: nhl.collect(c, n, fetch=nhl_fetch)),
            "f1": ("Формула 1", lambda c, n: f1.collect(c, n, fetch=f1_fetch)),
        }
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(build.run(CFG, NOW, tmp, sources))
            for name in ("nhl.ics", "f1.ics", "sports.ics", "index.html"):
                self.assertTrue((Path(tmp) / name).exists(), name)
            self.assertEqual((Path(tmp) / "sports.ics").read_text(encoding="utf-8").count("BEGIN:VEVENT"), 7)

    def test_failed_source_blocks_publish(self):
        def boom(c, n):
            raise RuntimeError("нет сети")

        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(build.run(CFG, NOW, tmp, {"nhl": ("НХЛ", boom)}))
            self.assertFalse((Path(tmp) / "index.html").exists())


if __name__ == "__main__":
    unittest.main()
