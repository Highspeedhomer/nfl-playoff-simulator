"""Generate a standalone, offline rooting dashboard for every NFL team."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from schedule import TEAMS, load_schedule
from simulator import ENGINE, MIN_ROOTING_GAP_PP, OUTCOMES, QB_PENALTY, VERSION
from simulator import engine_request, final_result, make_guide, marginals, prepare, read_snapshot

TEMPLATE = Path(__file__).with_name("dashboard_template.html")


def validate_league_counts(counts, trials):
    if any(len(row) != 8 or min(row) < 0 or sum(row) != trials for row in counts):
        raise RuntimeError("Dashboard seed counts do not sum to the number of trials")
    for start in (0, 16):
        conference = counts[start:start + 16]
        if any(sum(row[seed] for row in conference) != trials for seed in range(1, 8)):
            raise RuntimeError("Dashboard conference seed totals are invalid")
    for start in range(0, len(TEAMS), 4):
        if sum(sum(row[1:5]) for row in counts[start:start + 4]) != trials:
            raise RuntimeError("Dashboard division winner totals are invalid")


def parse_counts(output, game_count, trials):
    width = len(TEAMS)
    rows = [tuple(map(int, line.split())) for line in output.splitlines()]
    if len(rows) != 1 + width * (1 + game_count):
        raise RuntimeError("Unexpected number of dashboard count rows")
    fallback = rows[0]
    if len(fallback) != 2 or any(not 0 <= count <= trials for count in fallback):
        raise RuntimeError("Invalid dashboard tiebreak fallback counts")
    baseline = rows[1:1 + width]
    validate_league_counts(baseline, trials)
    paired = []
    for game in range(game_count):
        offset = 1 + width * (1 + game)
        game_rows = rows[offset:offset + width]
        if any(len(row) != 25 for row in game_rows):
            raise RuntimeError("Invalid paired dashboard count width")
        outcomes = [[row[start:start + 8] for start in (0, 8, 16)] for row in game_rows]
        for result in zip(*outcomes):
            validate_league_counts(result, trials)
        gaps = []
        for (away, _, home), row in zip(outcomes, game_rows):
            net, switched = away[0] - home[0], row[-1]
            limit = min(away[0] + home[0], 2 * trials - away[0] - home[0])
            if not abs(net) <= switched <= limit or (net - switched) % 2:
                raise RuntimeError("Paired dashboard counts disagree with win outcomes")
            gaps.append((net, switched))
        paired.append((outcomes, gaps))
    return baseline, paired, fallback


def generate_data(season, cutoff, games, states, probabilities, guide, output, trials, seed):
    baseline, paired, fallback = parse_counts(output, len(guide), trials)
    records = {team: Counter() for team in TEAMS}
    for game in games:
        score = states[game["game_id"]]["scores"]
        if score is not None:
            result = final_result(score)
            records[game["home_team"]][result] += 1
            records[game["away_team"]][-result] += 1

    teams = {}
    matchups = {}
    for index, team in enumerate(TEAMS):
        odds = marginals(baseline[index], trials)
        target_counts = [outcomes[index]
                         for outcomes, _ in paired]
        target_gaps = [gaps[index] for _, gaps in paired]
        entries = make_guide(games, states, probabilities, guide,
                             target_counts, target_gaps, trials, odds, team)
        impacts = {}
        for row in entries:
            game_id = row["game_id"]
            matchups[game_id] = {key: row[key] for key in
                                 ("week", "away", "home", "status", "kickoff_pacific")}
            impacts[game_id] = {
                "root": None if row["root_for"] == "—" else row["root_for"],
                "gap": row["impact_pp"], "margin": row["paired_mc_95_halfwidth_pp"],
                "reason": row["reason"],
                "playoff": [row[f"playoff_if_{outcome}"] for outcome in OUTCOMES],
                "division": [row[f"division_if_{outcome}"] for outcome in OUTCOMES],
            }
        teams[team] = {"odds": odds, "record": [records[team][result] for result in (1, -1, 0)],
                       "impacts": impacts}
    return {"season": season, "cutoff": cutoff.isoformat(), "trials": trials, "seed": seed,
            "model": VERSION, "rooting_threshold": MIN_ROOTING_GAP_PP,
            "scenario": {"clubs": TEAMS, "seed": seed & 0xffffffff, "schedule": [
                {"id": g["game_id"], "week": int(g["week"]), "home": TEAMS.index(g["home_team"]),
                 "away": TEAMS.index(g["away_team"]), "scores": states[g["game_id"]]["scores"],
                 "probability": probability} for g, probability in zip(games, probabilities)
            ]},
            "fallback": fallback, "teams": teams, "games": matchups}


def write_dashboard(path, data):
    template = TEMPLATE.read_text(encoding="utf-8")
    template = template.replace("<!-- SCENARIO_ENGINE -->", TEMPLATE.with_name("scenario.js").read_text())
    marker = "<!-- DASHBOARD_DATA -->"
    if template.count(marker) != 1:
        raise RuntimeError("Dashboard template must contain one data marker")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(template.replace(marker, payload), encoding="utf-8")


def build_dashboard(season, schedule_csv, snapshot, engine, trials, seed, qb_penalty=QB_PENALTY):
    league = load_schedule(schedule_csv, range(season - 5, season + 1))
    games = league[season]
    cutoff, states, _ = read_snapshot(snapshot, schedule_csv, games, season)
    quarterbacks = {}
    probabilities = prepare(league, season, states, qb_penalty, report=quarterbacks)
    guide = [i for i, game in enumerate(games) if states[game["game_id"]]["status"] != "final"]
    request = engine_request(games, states, probabilities, -1, guide, trials, seed)
    output = subprocess.run([str(engine.resolve())], input=request,
                            stdout=subprocess.PIPE, check=True).stdout
    data = generate_data(season, cutoff, games, states, probabilities,
                         guide, output, trials, seed)
    data.update(qb_penalty=qb_penalty, quarterbacks=quarterbacks)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--schedule-csv", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("outputs/playoff_dashboard.html"))
    parser.add_argument("--engine", type=Path, default=ENGINE)
    parser.add_argument("--sims", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--qb-penalty", type=float, default=QB_PENALTY)
    args = parser.parse_args()
    if not 1 <= args.sims <= 2**31 - 1 or not 0 <= args.seed < 2**64 or args.qb_penalty < 0:
        parser.error("Use a positive int32 trial count, a uint64 seed and a nonnegative QB penalty")
    if not args.engine.is_file():
        parser.error("Build the seeding engine first. See README.md.")
    data = build_dashboard(args.season, args.schedule_csv, args.snapshot,
                           args.engine, args.sims, args.seed, args.qb_penalty)
    write_dashboard(args.out, data)
    print(f"Wrote {args.out} ({len(data['teams'])} teams, {len(data['games'])} games, "
          f"{args.sims:,} trials, cutoff {data['cutoff']})")


if __name__ == "__main__":
    main()
