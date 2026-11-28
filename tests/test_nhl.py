import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import nhl  # noqa: E402

TEAMS = [{"id": 1, "fullName": "A Team", "triCode": "AAA", "franchiseId": 1}, {"id": 2, "fullName": "B Team", "triCode": "BBB", "franchiseId": 2},
         {"id": 33, "fullName": "Old Jets", "triCode": "WIN", "franchiseId": 35}, {"id": 99, "fullName": "New Jets", "triCode": "WPG", "franchiseId": 35}]


def game(gid, date, a, b, ga, gb, typ=2, period=3, season=20232024, state=7):
    return {"id": gid, "gameDate": date, "season": season, "gameType": typ, "homeTeamId": a, "homeScore": ga, "visitingTeamId": b,
            "visitingScore": gb, "period": period, "gameStateId": state}


class Nhl(unittest.TestCase):
    def test_only_finished_games_of_nhl_teams(self):
        rows = [game(2023020001, "2023-10-10", 1, 2, 3, 2), game(2023020002, "2023-10-11", 1, 2, 0, 0, state=1),
                game(2023020003, "2023-10-12", 1, 777, 5, 1), game(2023020004, "2023-10-13", 1, 2, 2, 3, typ=1)]
        out = nhl.parse(rows, TEAMS)
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["teamA"], out[0]["goalsA"], out[0]["phase"]), ("A Team", 3, "league"))

    def test_overtime_flag_and_no_extra_penalty_fields(self):
        out = nhl.parse([game(2023020001, "2023-10-10", 1, 2, 3, 2, period=4), game(2023020002, "2023-10-11", 1, 2, 3, 2, period=5)], TEAMS)
        self.assertTrue(all(m.get("et") for m in out))
        self.assertNotIn("penA", out[0])

    def test_playoff_rounds_count_back_from_the_final(self):
        rows = [game(2023030000 + r * 100 + 11, f"2024-05-0{r}", 1, 2, 2, 1, typ=3) for r in (1, 2, 3, 4)]
        self.assertEqual([m["phase"] for m in nhl.parse(rows, TEAMS)], ["r16", "qf", "sf", "final"])

    def test_running_season_assumes_four_rounds(self):
        out = nhl.parse([game(2025030111, "2026-04-20", 1, 2, 2, 1, typ=3, season=20252026)], TEAMS, running_season=2025)
        self.assertEqual(out[0]["phase"], "r16")

    def test_winnipeg_1979_belongs_to_the_phoenix_franchise(self):
        self.assertEqual(nhl.franchise_of({"id": 33, "franchiseId": 35}), 28)
        self.assertEqual(nhl.franchise_of({"id": 1, "franchiseId": 1}), 1)

    def test_season_label(self):
        self.assertEqual(nhl.season_label(20232024), "2023/24")

    def test_k_values(self):
        import json
        ph = json.loads((Path(__file__).resolve().parent.parent / "data" / "phases.json").read_text())["nhl"]
        self.assertEqual([ph[k]["k"] for k in ("league", "r16", "qf", "sf", "final")], [8, 12, 16, 24, 32])


if __name__ == "__main__":
    unittest.main()
