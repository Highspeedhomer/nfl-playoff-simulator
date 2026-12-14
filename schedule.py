"""Validate nflverse schedules and capture auditable NFL.com result snapshots."""

import argparse
import csv
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import html
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

DIVISIONS = ("BUF MIA NE NYJ", "BAL CIN CLE PIT", "HOU IND JAX TEN", "DEN KC LAC LV",
             "DAL NYG PHI WAS", "CHI DET GB MIN", "ATL CAR NO TB", "ARI LA SEA SF")
TEAMS = " ".join(DIVISIONS).split()
TEAM_NAMES = (
    "bills dolphins patriots jets ravens bengals browns steelers texans colts jaguars titans "
    "broncos chiefs chargers raiders cowboys giants eagles commanders bears lions packers vikings "
    "falcons panthers saints buccaneers cardinals rams seahawks 49ers"
).split()
SLUG = dict(zip(TEAMS, TEAM_NAMES))
ALIASES = {"OAK": "LV", "SD": "LAC"}
ET = ZoneInfo("America/New_York")
PT = ZoneInfo("America/Los_Angeles")
NFLVERSE = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
NFL = "https://www.nfl.com/schedules/{season}/by-week/week-{week}"
GAME_CARD = re.compile(r'<a\b[^>]*?data-analytics="([^"]*)"[^>]*?href="(/games/[^"]+)"')
FINAL = re.compile(r"[^,]+ (\d+), [^,]+ (\d+), FINAL\b")
KICK_TIME = re.compile(r", (\d{1,2}:\d\d [AP]M)(?:,|$)")
GAME_DATE = re.compile(
    r", (?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday), "
    r"([A-Za-z]+) (\d{1,2})(?:st|nd|rd|th)"
)
REQUIRED = {"game_id", "season", "game_type", "week", "gameday", "gametime",
            "away_team", "home_team", "away_score", "home_score", "location"}


def utc_now():
    return datetime.now(timezone.utc)


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("Snapshot timestamps must include a timezone offset")
    return parsed


def kickoff(game):
    return datetime.fromisoformat(f"{game['gameday']}T{game['gametime']}").replace(tzinfo=ET)


def scores(game):
    away, home = game["away_score"], game["home_score"]
    if away == home == "":
        return None
    if not (away.isascii() and away.isdecimal() and home.isascii() and home.isdecimal()):
        raise ValueError(f"Invalid score pair in {game['game_id']}")
    return int(away), int(home)


def load_schedule(path, seasons):
    seasons = set(seasons)
    with Path(path).open(newline="") as file:
        reader = csv.DictReader(file)
        if not REQUIRED <= set(reader.fieldnames or ()):
            raise ValueError("Schedule CSV is missing required columns")
        games = {season: [] for season in seasons}
        for game in reader:
            year = int(game["season"])
            if year in seasons and game["game_type"] == "REG":
                game["week"] = int(game["week"])
                games[year].append(game)
    for year, schedule in games.items():
        validate_season(schedule, year)
        for game in schedule:
            for side in ("away_team", "home_team"):
                game[side] = ALIASES.get(game[side], game[side])
        schedule.sort(key=lambda g: (kickoff(g), g["game_id"]))
    return games


def validate_season(games, year):
    expected = Counter({team: 16 if year < 2021 else 17 for team in TEAMS})
    if year == 2022:  # BUF at CIN was canceled after Damar Hamlin's cardiac arrest.
        expected.update({"BUF": -1, "CIN": -1})
    counts = Counter()
    by_week = set()
    division_games = Counter()
    keys = set()
    last_week = 17 if year < 2021 else 18
    for game in games:
        away, home, week = game["away_team"], game["home_team"], game["week"]
        key = f"{year}_{week:02d}_{away}_{home}"
        if key != game["game_id"] or key in keys or not 1 <= week <= last_week:
            raise ValueError(f"Invalid or duplicate game ID {game['game_id']}")
        away, home = ALIASES.get(away, away), ALIASES.get(home, home)
        if away == home or away not in TEAMS or home not in TEAMS:
            raise ValueError(f"Invalid matchup in {key}")
        if year == 2022 and (week, away, home) == (17, "BUF", "CIN"):
            raise ValueError("Canceled BUF at CIN matchup must be excluded")
        for team in (away, home):
            if (week, team) in by_week:
                raise ValueError(f"{team} plays twice in Week {week}")
            by_week.add((week, team))
        if TEAMS.index(away) // 4 == TEAMS.index(home) // 4:
            division_games[away, home] += 1
        keys.add(key)
        counts.update((away, home))
        scores(game)
        kickoff(game)
        if game["location"] not in ("Home", "Neutral"):
            raise ValueError(f"Unknown venue type in {key}")
    expected_derbies = {(a, b): 1 for division in DIVISIONS
                        for a in division.split() for b in division.split() if a != b}
    if counts != expected or division_games != expected_derbies:
        raise ValueError(f"Incomplete or inconsistent {year} schedule")


def nfl_cards(page):
    cards = {}
    for data, href in GAME_CARD.findall(page):
        card = json.loads(html.unescape(data))
        if card.get("linkModule") == "Game Card":
            if href in cards:
                raise ValueError(f"Duplicate NFL game card {href}")
            cards[href] = card
    return cards


def verify_week(games, page, season, week, cutoff):
    cards = nfl_cards(page)
    if len(cards) != len(games):
        raise ValueError(f"Week {week} NFL game-card count disagrees with nflverse")
    verified = {}
    for game in games:
        href = f"/games/{SLUG[game['away_team']]}-at-{SLUG[game['home_team']]}-{season}-reg-{week}"
        if href not in cards:
            raise ValueError(f"Week {week} NFL game card missing for {game['game_id']}")
        card = cards[href]
        state, name = card.get("gameState"), card["linkName"]
        scheduled = kickoff(game)
        age = cutoff - scheduled
        if state == "FINAL":
            match = FINAL.match(name)
            if not match or age < timedelta(hours=1):
                raise ValueError(f"Inconsistent final card for {game['game_id']}")
            confirmed = tuple(map(int, match.groups()))
            if scores(game) not in (None, confirmed):
                raise ValueError(f"Sources disagree on final score for {game['game_id']}")
            status = "final"
        elif state in (None, "PREGAME", "INGAME", "HALFTIME"):
            if scores(game) is not None:
                raise ValueError(f"Sources disagree on final status for {game['game_id']}")
            if age > timedelta(hours=5):
                raise ValueError(f"Stale or missing final result for {game['game_id']}")
            if state in ("INGAME", "HALFTIME") and age < timedelta(minutes=-5):
                raise ValueError(f"In-progress game precedes kickoff for {game['game_id']}")
            if state in (None, "PREGAME") and age > timedelta(minutes=20):
                raise ValueError(f"Stale pregame status for {game['game_id']}")
            status = "in progress" if state in ("INGAME", "HALFTIME") else "scheduled"
            confirmed = None
        else:
            raise ValueError(f"Unknown NFL state {state!r} for {game['game_id']}")
        date = GAME_DATE.search(name)
        time = KICK_TIME.search(name) if status == "scheduled" else None
        if date and (scheduled.strftime("%B"), scheduled.day) != (date[1], int(date[2])):
            if not time:
                raise ValueError(f"Sources disagree on date for {game['game_id']}")
        official_kickoff = scheduled.isoformat() if status != "scheduled" else None
        if date and time:
            month = datetime.strptime(date[1], "%B").month
            year = season + (month < 3)
            clock = datetime.strptime(time[1], "%I:%M %p").time()
            official_kickoff = datetime(year, month, int(date[2]), clock.hour, clock.minute,
                                        tzinfo=ET).isoformat()
            if timestamp(official_kickoff) < cutoff - timedelta(minutes=20):
                raise ValueError(f"NFL kickoff passed without live status for {game['game_id']}")
        verified[game["game_id"]] = {
            "status": status, "scores": confirmed, "kickoff": official_kickoff,
            "nfl_game": "https://www.nfl.com" + href,
        }
    return verified


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fetch_text(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 NFL schedule validation"})
    with urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


def capture(season, directory):
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / "snapshot.json").exists():
        raise ValueError("Use a new directory for each capture to preserve replay inputs")
    csv_path = directory / "games.csv"
    started = utc_now()
    csv_path.write_text(fetch_text(NFLVERSE))
    sources = {"nflverse": {"url": NFLVERSE, "fetched": utc_now().isoformat()}}

    def fetch_week(week):
        url = NFL.format(season=season, week=week)
        path = directory / f"week-{week}.html"
        path.write_text(fetch_text(url))
        return str(week), {"url": url, "fetched": utc_now().isoformat(), "sha256": digest(path)}

    with ThreadPoolExecutor(max_workers=6) as pool:
        sources["nfl_weeks"] = dict(pool.map(fetch_week, range(1, 19)))
    cutoff = utc_now()
    if cutoff - started > timedelta(minutes=5):
        raise ValueError("Capture duration exceeded five minutes. Retry for a consistent cutoff.")
    league = load_schedule(csv_path, range(season - 5, season + 1))
    results = {}
    for week in range(1, 19):
        games = [game for game in league[season] if game["week"] == week]
        page = (directory / f"week-{week}.html").read_text()
        results.update(verify_week(games, page, season, week, cutoff))
    write_json(directory / "snapshot.json", {
        "season": season, "cutoff": cutoff.isoformat(), "sources": sources,
        "schedule_sha256": digest(csv_path), "games": results,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", required=True, type=int)
    parser.add_argument("--out", required=True, type=Path)
    options = parser.parse_args()
    capture(options.season, options.out)
