import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import nba  # noqa: E402


def event(a, b, sa, sb, typ=2, code="STD", period=4, done=True, year=2026):
    return {"id": "1", "date": "x", "st": {"type": typ, "year": year}, "c": {"abbreviation": code},
            "stat": {"period": period, "type": {"completed": done}}, "comp": [("home", a, "X", str(sa)), ("away", b, "Y", str(sb))]}


class Nba(unittest.TestCase):
    def test_regular_playoff_and_play_in_games(self):
        out = nba.parse_day("20260110", [event("Boston Celtics", "LA Clippers", 110, 100), event("Boston Celtics", "Miami Heat", 99, 90, typ=3, code="QTR"),
                                         event("Boston Celtics", "Miami Heat", 99, 90, typ=5)])
        self.assertEqual([m["phase"] for m in out], ["league", "qf", "league"])
        self.assertEqual((out[0]["season"], out[0]["date"], out[0]["goalsA"]), ("2025/26", "2026-01-10", 110))

    def test_skips_unfinished_preseason_all_star_and_cup_final(self):
        ev = [event("Boston Celtics", "Miami Heat", 1, 0, done=False), event("Boston Celtics", "Miami Heat", 1, 0, typ=1),
              event("Boston Celtics", "Miami Heat", 1, 0, code="ALLSTAR"), event("Boston Celtics", "Miami Heat", 1, 0, code="CC"),
              event("Team LeBron", "Team Giannis", 1, 0)]
        self.assertEqual(nba.parse_day("20260110", ev), [])

    def test_overtime_flag(self):
        self.assertTrue(nba.parse_day("20260110", [event("Boston Celtics", "Miami Heat", 99, 90, period=5)])[0]["et"])
        self.assertNotIn("et", nba.parse_day("20260110", [event("Boston Celtics", "Miami Heat", 99, 90)])[0])

    def test_playoff_rounds_are_rebuilt_from_the_series(self):
        # A-B and C-D in the semi-finals, then the final; E-A earlier (a quarter-final)
        games = [("E", "A"), ("A", "E"), ("A", "B"), ("C", "D"), ("A", "B"), ("C", "D"), ("A", "C"), ("C", "A")]
        dep, _ = nba.series_depths(games)
        self.assertEqual(dep[frozenset("AC")], 0)
        self.assertEqual(dep[frozenset("AB")], 1)
        self.assertEqual(dep[frozenset("EA")], 2)

    def test_franchises(self):
        self.assertEqual(nba.fran({"team_id": "CHH", "fran_id": "Pelicans"}), "Hornets")
        self.assertEqual(nba.fran({"opp_id": "SEA", "opp_fran": "Thunder"}, "o"), "Thunder")
        self.assertTrue(all(name in nba.NAME_TO_FR for name, *_ in nba.FRANCHISES.values()))

    def test_k_values(self):
        ph = json.loads((Path(__file__).resolve().parent.parent / "data" / "phases.json").read_text())["nba"]
        self.assertEqual([ph[k]["k"] for k in ("league", "r16", "qf", "sf", "final")], [8, 12, 16, 24, 32])


if __name__ == "__main__":
    unittest.main()
