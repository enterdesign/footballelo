"""NHL (1917/18 -): every regular-season and playoff game from the official NHL stats API (api.nhle.com), one rating per franchise.

Rules, the same as for football (see elo.py): everybody starts at 1600, no home advantage, no goal-difference bonus. A win is a win whether it came in
regulation, overtime or a shoot-out (the score of the winner is one goal higher); a tie (until 2004/05) is a draw; a loss in overtime counts as a loss.
K-factor: 8 in the regular season, then it grows with every playoff round up to the final (12, 16, 24, 32; the qualifying round of 2020 is 8).

Teams are franchises: the API's team ids are grouped by franchise (Quebec Nordiques and Colorado Avalanche are one team). The API files the first
Winnipeg Jets (1979-96, now the Coyotes/Mammoth franchise) under the 2011 Jets, which FRANCHISE_FIX corrects.
Playoff games against teams of other leagues (Stanley Cup challenges 1918-26) are not rated.

usage: nhl.py --raw nhl_games.json nhl_teams.json nhl_franchises.json   (first import from files collected earlier)
"""
import argparse
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, timedelta

from common import DATA

API = "https://api.nhle.com/stats/rest/en/"
WEB = "https://api-web.nhle.com/v1/"
FIRST_SEASON = 1917
FRANCHISE_FIX = {33: 28}                      # team id (Winnipeg Jets 1979) -> franchise id (Phoenix/Arizona/Utah)
CANADIAN = {"MTL", "TOR", "OTT", "VAN", "CGY", "EDM", "WPG", "MWN", "MMR", "QBD", "HAM", "SEN", "TSP", "TAN", "WIN"}
LOGO = "https://assets.nhle.com/logos/nhl/svg/{}_light.svg"
STATE_FINAL = 7
# playoff phase counted from the final backwards: final, semi-final (conference final), quarter-final (second round), round of 16 (first round), qualifying round
PHASES_BACK = ["final", "sf", "qf", "r16", "qr"]


def season_label(s):
    s = str(s)
    return f"{s[:4]}/{s[6:8]}"


def get(url, tries=5):
    err = None
    for a in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            return json.loads(urllib.request.urlopen(req, timeout=60).read())
        except urllib.error.HTTPError as e:
            body = e.read()[:200].decode("utf-8", "replace") if hasattr(e, "read") else ""
            err = RuntimeError(f"HTTP {e.code} for {url}: {body}")       # the API's own message says what it did not like
            time.sleep(1.5 * (a + 1))
        except Exception as e:                          # network hiccup: retry
            err = e
            time.sleep(1.5 * (a + 1))
    raise err


def fetch_teams():
    return get(API + "team?limit=-1")["data"], get(API + "franchise?limit=-1")["data"]


def fetch_season(start_year):
    """All games of a season from the stats API: one request, or, when the API refuses limit=-1, pages of 100."""
    s = int(f"{start_year}{start_year + 1}")
    try:
        return get(API + f"game?limit=-1&cayenneExp=season={s}", tries=2)["data"]
    except Exception as e:
        print(f"NHL {s}: one-request download failed ({e}); trying pages")
    rows, start = [], 0
    sort = urllib.parse.quote('[{"property":"id","direction":"ASC"}]')
    while True:
        page = get(API + f"game?limit=100&start={start}&sort={sort}&cayenneExp=season={s}")["data"]
        rows += page
        if len(page) < 100:
            return rows
        start += 100


def parse_score_day(day, payload):
    """One day of the official web API (api-web.nhle.com/v1/score/<date>) -> rows shaped like the stats API's game rows."""
    rows = []
    for g in payload.get("games") or []:
        home, away = g.get("homeTeam") or {}, g.get("awayTeam") or {}
        if g.get("gameType") not in (2, 3) or g.get("gameState") not in ("FINAL", "OFF") or home.get("score") is None or away.get("score") is None:
            continue
        rows.append({"id": g["id"], "gameDate": day, "season": g["season"], "gameType": g["gameType"], "homeTeamId": home["id"], "homeScore": home["score"],
                     "visitingTeamId": away["id"], "visitingScore": away["score"], "period": (g.get("periodDescriptor") or {}).get("number") or 3,
                     "gameStateId": STATE_FINAL})
    return rows


def refresh_days(old, teams, back=4):
    """Fallback when the stats API fails: the games of the last days from the web API, day by day; a day is only replaced when the fresh copy has at
    least as many games as the stored one."""
    last = max((m["date"] for m in old), default=date.today().isoformat())
    d = min(date.fromisoformat(last) - timedelta(days=back), date.today())
    matches, start = list(old), current_start_year()
    while d <= date.today():
        iso = d.isoformat()
        try:
            fresh = parse(parse_score_day(iso, get(WEB + f"score/{iso}")), teams, running_season=start)
        except Exception as e:
            print(f"NHL {iso}: {e}; keeping stored data")
            d += timedelta(days=1)
            continue
        stored = [m for m in old if m["date"] == iso]
        if len(fresh) >= len(stored):
            matches = [m for m in matches if m["date"] != iso] + fresh
        else:
            print(f"NHL {iso}: fresh copy has fewer games ({len(fresh)} < {len(stored)}); kept stored")
        d += timedelta(days=1)
    matches.sort(key=lambda m: (m["season"], m["date"]))
    return matches


def franchise_of(team):
    return FRANCHISE_FIX.get(team["id"], team["franchiseId"])


def current_start_year(today=None):
    today = today or date.today()
    return today.year if today.month >= 9 else today.year - 1


def phase_of(game, last_round, current_season=False):
    """league / qr / r16 / qf / sf / final. The round is encoded in the game id (SSSS TT 0 R M G)."""
    if game["gameType"] == 2:
        return "league"
    rnd = int(str(game["id"])[7])
    back = last_round - rnd
    return PHASES_BACK[min(back, len(PHASES_BACK) - 1)]


def parse(rows, teams, running_season=None):
    """API game rows (any seasons) -> chronological match dicts. Only finished regular-season and playoff games of NHL teams."""
    tid = {t["id"]: t for t in teams}
    by_season = defaultdict(list)
    for g in rows:
        if g["gameType"] in (2, 3) and g.get("gameStateId") == STATE_FINAL and g.get("homeScore") is not None and g.get("visitingScore") is not None:
            if g["homeTeamId"] in tid and g["visitingTeamId"] in tid:       # teams of other leagues (1918-26 challenges) are not rated
                by_season[g["season"]].append(g)
    out = []
    for s in sorted(by_season):
        games = sorted(by_season[s], key=lambda g: (g["gameDate"], g["id"]))
        start = int(str(s)[:4])
        rounds = [int(str(g["id"])[7]) for g in games if g["gameType"] == 3]
        last_round = 4 if (running_season and start >= running_season) else (max(rounds) if rounds else 1)
        for g in games:
            m = {"season": season_label(s), "date": g["gameDate"], "phase": phase_of(g, last_round),
                 "teamA": tid[g["homeTeamId"]]["fullName"], "teamB": tid[g["visitingTeamId"]]["fullName"],
                 "goalsA": g["homeScore"], "goalsB": g["visitingScore"]}
            if (g.get("period") or 3) > 3:
                m["et"] = True                                   # decided in overtime or a shoot-out (shown as "aet")
            out.append(m)
    return out


def make_teams(rows, teams):
    """data/teams_nhl.json: one entry per franchise, named after its latest team; the earlier names are aliases."""
    tid = {t["id"]: t for t in teams}
    seasons = defaultdict(set)
    for g in rows:
        if g["gameType"] in (2, 3) and g["homeTeamId"] in tid and g["visitingTeamId"] in tid:
            seasons[g["homeTeamId"]].add(int(str(g["season"])[:4]))
            seasons[g["visitingTeamId"]].add(int(str(g["season"])[:4]))
    by_fr = defaultdict(list)
    for t in teams:
        if t["id"] in seasons:
            by_fr[franchise_of(t)].append(t)
    latest = max(max(v) for v in seasons.values())
    out = {}
    for fid, members in sorted(by_fr.items()):
        members.sort(key=lambda t: (max(seasons[t["id"]]), t["id"]))
        active = max(seasons[members[-1]["id"]]) == latest
        # named after its latest team; a defunct franchise whose last name lasted only one or two seasons after the name it carried longest
        last = members[-1]
        main = last if active or len(seasons[last["id"]]) > 2 else max(members, key=lambda t: (len(seasons[t["id"]]), max(seasons[t["id"]])))
        ca = sum(len(seasons[t["id"]]) for t in members if t["triCode"] in CANADIAN)
        us = sum(len(seasons[t["id"]]) for t in members if t["triCode"] not in CANADIAN)
        earlier = [t for t in members if t["fullName"] != main["fullName"]]
        info = {"aliases": [t["fullName"] for t in earlier], "country": "Canada" if ca > us else "United States", "code": main["triCode"]}
        if active:
            info["logo"] = LOGO.format(main["triCode"])
        if earlier:
            info["note"] = "Also " + ", ".join(f'{t["fullName"]} {min(seasons[t["id"]])}-{max(seasons[t["id"]]) + 1}' for t in earlier)
        out[main["fullName"]] = info
    return out


def refresh(old, teams, recent=2):
    """Re-reads the latest seasons from the API; a season is only replaced when the fresh copy has at least as many matches as the stored one."""
    start = current_start_year()
    matches = list(old)
    failed = False
    for y in range(start - recent + 1, start + 1):
        label = season_label(int(f"{y}{y + 1}"))
        try:
            fresh = parse(fetch_season(y), teams, running_season=start)
        except Exception as e:
            print(f"NHL {label}: {e}; keeping stored data")
            failed = True
            continue
        stored = [m for m in old if m["season"] == label]
        if len(fresh) >= len(stored):
            matches = [m for m in matches if m["season"] != label] + fresh
        else:
            print(f"NHL {label}: fresh copy has fewer matches ({len(fresh)} < {len(stored)}); kept stored")
    matches.sort(key=lambda m: (m["season"], m["date"]))
    if failed:                                                    # the stats API did not answer: the last days from the web API instead
        print("NHL: using the web API for the latest days")
        return refresh_days(matches, teams)
    return matches


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", nargs=3, metavar=("GAMES", "TEAMS", "FRANCHISES"))
    args = ap.parse_args()
    if not args.raw:
        raise SystemExit("usage: nhl.py --raw games.json teams.json franchises.json")
    games, teams = json.load(open(args.raw[0])), json.load(open(args.raw[1]))
    rows = [{"id": g[0], "gameDate": g[1], "season": g[2], "gameType": g[3], "homeTeamId": g[4], "homeScore": g[5], "visitingTeamId": g[6],
             "visitingScore": g[7], "period": g[8], "gameStateId": g[9]} for g in games]
    matches = parse(rows, teams, running_season=current_start_year())
    (DATA / "matches" / "nhl.json").write_text(json.dumps(matches, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    (DATA / "teams_nhl.json").write_text(json.dumps(make_teams(rows, teams), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(matches), "matches")


if __name__ == "__main__":
    main()
