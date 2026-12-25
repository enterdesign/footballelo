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

    def test_web_api_day_rows(self):
        payload = {"games": [
            {"id": 2026020500, "season": 20262027, "gameType": 2, "gameState": "OFF", "homeTeam": {"id": 1, "score": 3}, "awayTeam": {"id": 2, "score": 2},
             "periodDescriptor": {"number": 4}},
            {"id": 2026020501, "season": 20262027, "gameType": 2, "gameState": "FUT", "homeTeam": {"id": 1}, "awayTeam": {"id": 2}},
            {"id": 2026010001, "season": 20262027, "gameType": 1, "gameState": "OFF", "homeTeam": {"id": 1, "score": 1}, "awayTeam": {"id": 2, "score": 0}}]}
        rows = nhl.parse_score_day("2026-12-20", payload)
        self.assertEqual(len(rows), 1)
        out = nhl.parse(rows, TEAMS, running_season=2026)
        self.assertEqual((out[0]["date"], out[0]["season"], out[0]["goalsA"], out[0]["et"]), ("2026-12-20", "2026/27", 3, True))

    def test_fallback_adds_the_missing_days_and_keeps_stored_ones(self):
        from datetime import date, timedelta
        today = date.today()
        old = [{"season": nhl.season_label(int(f"{nhl.current_start_year()}{nhl.current_start_year() + 1}")), "date": (today - timedelta(days=6)).isoformat(),
                "phase": "league", "teamA": "A Team", "teamB": "B Team", "goalsA": 1, "goalsB": 0}]
        calls = []

        def fake_get(url, tries=5):
            calls.append(url)
            day = url.rsplit("/", 1)[1]
            if day == (today - timedelta(days=6)).isoformat():
                return {"games": []}                                   # fewer than stored: the stored game stays
            y = nhl.current_start_year()
            return {"games": [{"id": 1, "season": int(f"{y}{y + 1}"), "gameType": 2, "gameState": "FINAL", "homeTeam": {"id": 1, "score": 4}, "awayTeam": {"id": 2, "score": 1}}]}
        real, nhl.get = nhl.get, fake_get
        try:
            out = nhl.refresh_days(old, TEAMS)
        finally:
            nhl.get = real
        self.assertIn(old[0], out)
        self.assertGreater(len(out), 3)
        self.assertEqual(max(m["date"] for m in out), today.isoformat())

    def test_stats_api_failure_falls_back_to_the_web_api(self):
        real = (nhl.fetch_season, nhl.refresh_days)
        nhl.fetch_season = lambda y: (_ for _ in ()).throw(RuntimeError("HTTP 400"))
        nhl.refresh_days = lambda old, teams, back=4: old + [{"marker": True}]
        try:
            out = nhl.refresh([{"season": "2000/01", "date": "2000-10-01"}], TEAMS)
        finally:
            nhl.fetch_season, nhl.refresh_days = real
        self.assertEqual(out[-1], {"marker": True})

    def test_k_values(self):
        import json
        ph = json.loads((Path(__file__).resolve().parent.parent / "data" / "phases.json").read_text())["nhl"]
        self.assertEqual([ph[k]["k"] for k in ("league", "r16", "qf", "sf", "final")], [8, 12, 16, 24, 32])


if __name__ == "__main__":
    unittest.main()
