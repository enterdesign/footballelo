"""NBA (1946/47 -): every regular-season and playoff game, one rating per franchise.

Rules, the same as for the NHL and football (see elo.py): everybody starts at 1600, no home advantage, no point-margin bonus. There are no ties; a win
in overtime counts as a full win and a loss as a full loss. K-factor: 8 in the regular season (the play-in games too), then it grows with every playoff
round up to the final (12, 16, 24, 32), see data/phases.json.

Sources: 1946/47-2014/15 from the FiveThirtyEight file nbaallelo.csv (Basketball-Reference results; ABA games are left out - the ABA clubs enter at their
first NBA game), 2015/16 onwards from the ESPN scoreboard (one request per day). The historical playoff rounds are not in the file, so they are rebuilt
from the series: the final is the last series, the previous series of its two teams are the semi-finals, and so on.
Franchises: the file's franchise ids; the Charlotte Hornets of 1988-2002 are filed under the New Orleans franchise there, but belong to Charlotte
(the league gave the history back in 2014), which CHH_FIX corrects. NBA Cup finals and All-Star games are not rated.

usage: nba.py --raw nbaallelo.csv espn_days.json      (first import from files collected earlier)
"""
import argparse
import csv
import json
import time
import urllib.request
import gzip
from collections import defaultdict
from datetime import date, datetime, timedelta

from common import DATA

SCORE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={}&limit=100"
LOGO = "https://a.espncdn.com/i/teamlogos/nba/500/scoreboard/{}.png"
PHASES_BACK = ["final", "sf", "qf", "r16"]
ROUND = {"FINAL": "final", "SEMI": "sf", "QTR": "qf", "RD16": "r16"}       # ESPN's playoff round codes

# franchise id of the FiveThirtyEight file -> (name today or last name, country, ESPN abbreviation for the logo if active, former names)
FRANCHISES = {
    "Hawks": ("Atlanta Hawks", "United States", "atl", "Tri-Cities Blackhawks 1949-51, Milwaukee Hawks 1951-55, St. Louis Hawks 1955-68"),
    "Celtics": ("Boston Celtics", "United States", "bos", ""),
    "Nets": ("Brooklyn Nets", "United States", "bkn", "New Jersey Nets 1977-2012"),
    "Hornets": ("Charlotte Hornets", "United States", "cha", "Charlotte Hornets 1988-2002, Charlotte Bobcats 2004-14"),
    "Bulls": ("Chicago Bulls", "United States", "chi", ""),
    "Cavaliers": ("Cleveland Cavaliers", "United States", "cle", ""),
    "Mavericks": ("Dallas Mavericks", "United States", "dal", ""),
    "Nuggets": ("Denver Nuggets", "United States", "den", ""),
    "Pistons": ("Detroit Pistons", "United States", "det", "Fort Wayne Pistons 1948-57"),
    "Warriors": ("Golden State Warriors", "United States", "gs", "Philadelphia Warriors 1946-62, San Francisco Warriors 1962-71"),
    "Rockets": ("Houston Rockets", "United States", "hou", "San Diego Rockets 1967-71"),
    "Pacers": ("Indiana Pacers", "United States", "ind", ""),
    "Clippers": ("LA Clippers", "United States", "lac", "Buffalo Braves 1970-78, San Diego Clippers 1978-84, Los Angeles Clippers 1984-2024"),
    "Lakers": ("Los Angeles Lakers", "United States", "lal", "Minneapolis Lakers 1947-60"),
    "Grizzlies": ("Memphis Grizzlies", "United States", "mem", "Vancouver Grizzlies 1995-2001"),
    "Heat": ("Miami Heat", "United States", "mia", ""),
    "Bucks": ("Milwaukee Bucks", "United States", "mil", ""),
    "Timberwolves": ("Minnesota Timberwolves", "United States", "min", ""),
    "Pelicans": ("New Orleans Pelicans", "United States", "no", "New Orleans Hornets 2002-13, Oklahoma City Hornets 2005-07"),
    "Knicks": ("New York Knicks", "United States", "ny", ""),
    "Thunder": ("Oklahoma City Thunder", "United States", "okc", "Seattle SuperSonics 1967-2008"),
    "Magic": ("Orlando Magic", "United States", "orl", ""),
    "Sixers": ("Philadelphia 76ers", "United States", "phi", "Syracuse Nationals 1949-63"),
    "Suns": ("Phoenix Suns", "United States", "phx", ""),
    "Trailblazers": ("Portland Trail Blazers", "United States", "por", ""),
    "Kings": ("Sacramento Kings", "United States", "sac", "Rochester Royals 1948-57, Cincinnati Royals 1957-72, Kansas City-Omaha Kings 1972-85, Kansas City Kings 1975-85"),
    "Spurs": ("San Antonio Spurs", "United States", "sa", ""),
    "Raptors": ("Toronto Raptors", "Canada", "tor", ""),
    "Jazz": ("Utah Jazz", "United States", "utah", "New Orleans Jazz 1974-79"),
    "Wizards": ("Washington Wizards", "United States", "wsh", "Chicago Packers 1961-63, Chicago Zephyrs 1962-63, Baltimore Bullets 1963-73, Capital Bullets 1973-74, Washington Bullets 1974-97"),
    # defunct
    "Huskies": ("Toronto Huskies", "Canada", None, ""),
    "Stags": ("Chicago Stags", "United States", None, ""),
    "Falcons": ("Detroit Falcons", "United States", None, ""),
    "Capitols": ("Washington Capitols", "United States", None, ""),
    "Steamrollers": ("Providence Steamrollers", "United States", None, ""),
    "Bombers": ("St. Louis Bombers", "United States", None, ""),
    "Ironmen": ("Pittsburgh Ironmen", "United States", None, ""),
    "Rebels": ("Cleveland Rebels", "United States", None, ""),
    "Baltimore": ("Baltimore Bullets (1944-54)", "United States", None, ""),
    "Jets": ("Indianapolis Jets", "United States", None, ""),
    "Denver": ("Denver Nuggets (1949-50)", "United States", None, ""),
    "Olympians": ("Indianapolis Olympians", "United States", None, ""),
    "Redskins": ("Sheboygan Red Skins", "United States", None, ""),
    "Waterloo": ("Waterloo Hawks", "United States", None, ""),
    "Packers": ("Anderson Packers", "United States", None, ""),
}
CHH_FIX = {"CHH": "Hornets"}                  # team id -> franchise id
NAME_TO_FR = {v[0]: k for k, v in FRANCHISES.items()}
NAME_TO_FR["Los Angeles Clippers"] = "Clippers"


def season_label(end_year):
    return f"{end_year - 1}/{str(end_year)[2:]}"


def fran(r, side=""):
    tid = r["opp_id"] if side else r["team_id"]
    return CHH_FIX.get(tid) or (r["opp_fran"] if side else r["fran_id"])


def series_depths(games):
    """{series (frozenset of two franchises): rounds before the final} for the playoff games (in order) of one season."""
    ser = {}
    for i, (a, b) in enumerate(games):
        s = ser.setdefault(frozenset((a, b)), [i, i])
        s[1] = i
    team = defaultdict(list)
    for k, (f, _) in ser.items():
        for t in k:
            team[t].append((f, k))
    for t in team:
        team[t].sort(key=lambda x: x[0])
    final = max(ser, key=lambda k: ser[k][1])
    dep, queue = {final: 0}, [final]
    while queue:
        k = queue.pop(0)
        for t in k:
            prev = [x for f, x in team[t] if ser[x][0] < ser[k][0]]
            if prev and (prev[-1] not in dep or dep[prev[-1]] > dep[k] + 1):
                dep[prev[-1]] = dep[k] + 1
                queue.append(prev[-1])
    return dep, ser


def parse_538(path):
    """nbaallelo.csv -> chronological match dicts (NBA only, one row per game)."""
    rows = [r for r in csv.DictReader(open(path, encoding="utf-8")) if r["_iscopy"] == "0" and r["lg_id"] == "NBA"]
    rows.sort(key=lambda r: int(r["gameorder"]))
    by_season = defaultdict(list)
    for r in rows:
        by_season[int(r["year_id"])].append(r)
    out = []
    for y in sorted(by_season):
        games = by_season[y]
        po = [r for r in games if r["is_playoffs"] == "1"]
        depth = {}
        if po:
            dep, _ = series_depths([(fran(r), fran(r, "o")) for r in po])
            depth = dep
        for r in games:
            a, b = fran(r), fran(r, "o")
            if r["is_playoffs"] == "1":
                d = depth.get(frozenset((a, b)), 3)
                phase = PHASES_BACK[min(d, 3)]
            else:
                phase = "league"
            m, mo, yr = (int(x) for x in r["date_game"].split("/"))
            out.append({"season": season_label(y), "date": date(yr, m, mo).isoformat(), "phase": phase,
                        "teamA": FRANCHISES[a][0], "teamB": FRANCHISES[b][0], "goalsA": int(r["pts"]), "goalsB": int(r["opp_pts"])})
    return out


def parse_day(day, events):
    """One day of the ESPN scoreboard (day = YYYYMMDD) -> match dicts of finished regular-season, play-in and playoff games."""
    out = []
    for e in events or []:
        st = e["st"]["type"] if "st" in e else e["season"]["type"]
        comp = e["c"] if "c" in e else e["competitions"][0]["type"]
        stat = e["stat"] if "stat" in e else e["competitions"][0]["status"]
        cs = e["comp"] if "comp" in e else [(c["homeAway"], c["team"].get("displayName"), c["team"].get("abbreviation"), c.get("score")) for c in e["competitions"][0]["competitors"]]
        year = e["st"]["year"] if "st" in e else e["season"]["year"]
        if not stat["type"]["completed"]:
            continue
        code = comp.get("abbreviation")
        if st in (2, 5) and code == "STD":
            phase = "league"
        elif st == 3 and code in ROUND:
            phase = ROUND[code]
        else:
            continue                                                    # pre-season, All-Star, NBA Cup final
        home = next((c for c in cs if c[0] == "home"), None)
        away = next((c for c in cs if c[0] == "away"), None)
        if not home or not away or home[1] not in NAME_TO_FR or away[1] not in NAME_TO_FR or home[3] is None or away[3] is None:
            continue
        m = {"season": season_label(year), "date": f"{day[:4]}-{day[4:6]}-{day[6:]}", "phase": phase,
             "teamA": FRANCHISES[NAME_TO_FR[home[1]]][0], "teamB": FRANCHISES[NAME_TO_FR[away[1]]][0], "goalsA": int(home[3]), "goalsB": int(away[3])}
        if (stat.get("period") or 4) > 4:
            m["et"] = True                                              # decided in overtime
        out.append(m)
    return out


def get(url, tries=5):
    err = None
    for a in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"})
            r = urllib.request.urlopen(req, timeout=40)
            body = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            return json.loads(body)
        except Exception as e:                                          # network hiccup: retry
            err = e
            time.sleep(1.5 * (a + 1))
    raise err


def make_teams():
    out = {}
    for fid, (name, country, abbr, former) in FRANCHISES.items():
        info = {"aliases": [], "country": country, "code": (abbr or name[:3]).upper()}
        if abbr:
            info["logo"] = LOGO.format(abbr)
        if former:
            info["note"] = "Also " + former
        out[name] = info
    return out


def refresh(old, back=5):
    """Re-reads the ESPN scoreboard day by day from a few days before the last stored game up to today; a day is only replaced when the fresh copy
    has at least as many games as the stored one."""
    last = max((m["date"] for m in old), default="2015-10-01")
    start = min(date.fromisoformat(last) - timedelta(days=back), date.today())
    matches = list(old)
    d = start
    while d <= date.today() + timedelta(days=1):
        key = d.strftime("%Y%m%d")
        try:
            fresh = parse_day(key, get(SCORE.format(key)).get("events", []))
        except Exception as e:
            print(f"NBA {d}: {e}; keeping stored data")
            d += timedelta(days=1)
            continue
        iso = d.isoformat()
        stored = [m for m in old if m["date"] == iso]
        if len(fresh) >= len(stored):
            matches = [m for m in matches if m["date"] != iso] + fresh
        else:
            print(f"NBA {iso}: fresh copy has fewer games ({len(fresh)} < {len(stored)}); kept stored")
        d += timedelta(days=1)
    matches.sort(key=lambda m: (m["date"], m["teamA"]))
    return matches


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", nargs=2, metavar=("NBAALLELO", "ESPN_DAYS"))
    args = ap.parse_args()
    if not args.raw:
        raise SystemExit("usage: nba.py --raw nbaallelo.csv espn_days.json")
    hist = parse_538(args.raw[0])
    days = json.load(open(args.raw[1]))
    recent = [m for k in sorted(days) for m in parse_day(k, days[k])]
    matches = hist + recent
    matches.sort(key=lambda m: m["date"])
    (DATA / "matches" / "nba.json").write_text(json.dumps(matches, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    (DATA / "teams_nba.json").write_text(json.dumps(make_teams(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(hist), "historical +", len(recent), "recent =", len(matches), "matches")


if __name__ == "__main__":
    main()
