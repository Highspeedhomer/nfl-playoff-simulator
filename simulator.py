"""Run a reproducible NFL regular-season simulation and write a rooting guide."""

import argparse
from collections import Counter
import csv
from datetime import timedelta
import json
import math
from pathlib import Path
import subprocess
import time

from schedule import NFL, NFLVERSE, PT, TEAMS, digest, kickoff, load_schedule, scores
from schedule import timestamp, write_json

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / ".venv/bin/nfl-seeding"
VERSION = "1.0.0"
OUTCOMES = ("away", "tie", "home")
MIN_ROOTING_GAP_PP = 0.5
SEEDS = tuple(range(8))
SEED_FIELDS = tuple(f"seed_{seed}" for seed in SEEDS)
EXPECTED = {
    2021: ("TEN KC BUF CIN LV NE PIT", "GB TB DAL LA ARI SF PHI"),
    2022: ("KC BUF CIN JAX LAC BAL MIA", "PHI SF MIN TB DAL NYG SEA"),
    2023: ("BAL BUF KC HOU CLE MIA PIT", "SF DAL DET TB PHI LA GB"),
    2024: ("KC BUF BAL HOU LAC PIT DEN", "DET PHI TB LA MIN WAS GB"),
    2025: ("DEN NE JAX PIT HOU BUF LAC", "SEA CHI PHI CAR LA SF GB"),
}


def rating_probability(away, home, location, ratings):
    advantage = 0 if location == "Neutral" else 48
    diff = ratings[home] - ratings[away] + advantage
    return 1 / (1 + 10 ** (-diff / 400))


def final_result(score):
    if score is None:
        return 2
    away, home = score
    return (home > away) - (away > home)


def prepare(league, season, states):
    ratings = dict.fromkeys(TEAMS, 1500.0)
    for year, games in sorted(league.items()):
        if year != min(league):
            ratings = {team: 1500 + .67 * (rating - 1500) for team, rating in ratings.items()}
        for game in games:
            result = scores(game) if year < season else states[game["game_id"]]["scores"]
            if result is None:
                if year < season:
                    raise ValueError(f"Training season has missing final score: {game['game_id']}")
                continue
            away, home = game["away_team"], game["home_team"]
            probability = rating_probability(away, home, game["location"], ratings)
            shift = 20 * ((final_result(result) + 1) / 2 - probability)
            ratings[home] += shift
            ratings[away] -= shift
    return [rating_probability(g["away_team"], g["home_team"], g["location"], ratings)
            for g in league[season]]


def preweek(games, week):
    cutoff = min(kickoff(g) for g in games if g["week"] == week) - timedelta(seconds=1)
    states = {}
    for game in games:
        if game["week"] < week:
            score = scores(game)
            if score is None or kickoff(game) > cutoff - timedelta(hours=5):
                raise ValueError(f"Unverified prior-week final in {game['game_id']}")
        else:
            score = None
            if kickoff(game) <= cutoff:
                raise ValueError(f"Game starts before historical cutoff: {game['game_id']}")
        states[game["game_id"]] = {
            "scores": score, "status": "final" if score is not None else "scheduled",
            "kickoff": kickoff(game).isoformat(),
        }
    return cutoff, states


def read_snapshot(path, schedule_csv, games, season):
    manifest = json.loads(path.read_text())
    if manifest["schedule_sha256"] != digest(schedule_csv) or manifest["season"] != season:
        raise ValueError("Snapshot does not match the schedule CSV or season")
    cutoff = timestamp(manifest["cutoff"])
    sources = [manifest["sources"]["nflverse"], *manifest["sources"]["nfl_weeks"].values()]
    if set(manifest["sources"]["nfl_weeks"]) != {str(week) for week in range(1, 19)}:
        raise ValueError("Snapshot lacks one or more NFL source pages")
    if any(not timedelta(0) <= cutoff - timestamp(s["fetched"]) <= timedelta(minutes=5)
           for s in sources):
        raise ValueError("Stale source relative to snapshot cutoff")
    states = manifest["games"]
    if set(states) != {g["game_id"] for g in games}:
        raise ValueError("Snapshot lacks exact schedule coverage")
    for game in games:
        state = states[game["game_id"]]
        score = state["scores"]
        status = state["status"]
        age = cutoff - kickoff(game)
        if status not in ("final", "scheduled", "in progress"):
            raise ValueError(f"Unexpected status for {game['game_id']}")
        if (score is not None) != (status == "final"):
            raise ValueError(f"Inconsistent result in {game['game_id']}")
        if status == "final" and (
            not isinstance(score, list) or len(score) != 2 or
            any(type(value) is not int or value < 0 for value in score) or
            age < timedelta(hours=1) or scores(game) not in (None, tuple(score))
        ):
            raise ValueError(f"Invalid final in {game['game_id']}")
        if status != "final" and (scores(game) is not None or age > timedelta(hours=5)):
            raise ValueError(f"Unverified result in {game['game_id']}")
    return cutoff, states, manifest


def engine_request(games, states, probabilities, target_index, guide, n, seed):
    starts = [f"{len(games)} {target_index} {len(guide)} {n} {seed}"]
    for g, p in zip(games, probabilities):
        home, away = TEAMS.index(g["home_team"]), TEAMS.index(g["away_team"])
        outcome = final_result(states[g["game_id"]]["scores"])
        starts.append(f"{home} {away} {outcome} {p:.17g}")
    starts.append(" ".join(map(str, guide)))
    return "\n".join(starts).encode()


def run_engine(engine, games, states, probabilities, target, guide, n, seed):
    request = engine_request(games, states, probabilities, TEAMS.index(target), guide, n, seed)
    data = subprocess.run([str(engine)], input=request, stdout=subprocess.PIPE, check=True).stdout
    width = 36 + 4 * len(guide)
    if len(data) != width * n:
        raise RuntimeError("Engine returned an unexpected result length")
    return (data[i:i + width] for i in range(0, len(data), width))


def check_seeds(seeds):
    for start in (0, 16):
        conference = seeds[start:start + 16]
        if sorted(seed for seed in conference if seed) != list(range(1, 8)):
            raise RuntimeError("Each conference must contain all seven playoff seeds")
        for index in range(start, start + 16, 4):
            if sum(0 < seed <= 4 for seed in seeds[index:index + 4]) != 1:
                raise RuntimeError("Each division must contribute exactly one champion")


def backtest(engine, schedule_csv):
    league = load_schedule(schedule_csv, EXPECTED)
    for season, games in league.items():
        states = {g["game_id"]: {"scores": scores(g)} for g in games}
        if any(state["scores"] is None for state in states.values()):
            raise ValueError(f"Historical season {season} has missing finals")
        row = next(run_engine(engine, games, states, [.5] * len(games), "SEA", [], 1, 0))
        seeds = row[:32]
        check_seeds(seeds)
        actual = [" ".join(TEAMS[start + seeds[start:start+16].index(seed)] for seed in range(1, 8))
                  for start in (0, 16)]
        print(f"{season}  AFC {actual[0]}  |  NFC {actual[1]}  |  fallback {bool(row[34])}")
        if tuple(actual) != EXPECTED[season] or row[34]:
            raise RuntimeError(f"{season} seeding validation failed")
    print("Validated 70 of 70 playoff seeds for 2021–2025")


def marginals(counts, n):
    result = {name: counts[seed] / n for seed, name in enumerate(SEED_FIELDS)}
    result["playoff"] = sum(counts[seed] for seed in range(1, 8)) / n
    result["division"] = sum(counts[seed] for seed in range(1, 5)) / n
    return result


def pct(value):
    return f"{value:.1%}"


def interval_halfwidth(net, switched, n):
    if n < 2:
        return None
    return 100 * 1.96 * math.sqrt(max(0, switched - net * net / n) / (n * (n - 1)))


def collect(rows, guide, n, target):
    leagues = [Counter() for _ in TEAMS]
    records = Counter()
    conditionals = [[Counter() for _ in OUTCOMES] for _ in guide]
    playoffs = [[0, 0] for _ in guide]
    fallback, forced_fallback = 0, 0
    target_index = TEAMS.index(target)
    for row in rows:
        seed_row = row[:32]
        check_seeds(seed_row)
        for index, seed in enumerate(seed_row):
            leagues[index][seed] += 1
        records[row[32], row[33]] += 1
        fallback += row[34]
        forced_fallback += row[35]
        for j in range(len(guide)):
            start = 36 + 4 * j
            away, tie, home, drawn = row[start:start + 4]
            if row[start + drawn] != seed_row[target_index]:
                raise RuntimeError("Forced result disagrees with identical baseline outcome")
            for counts, seed in zip(conditionals[j], (away, tie, home)):
                counts[seed] += 1
            difference = int(home > 0) - int(away > 0)
            playoffs[j][0] += difference
            playoffs[j][1] += abs(difference)
    if sum(records.values()) != n:
        raise RuntimeError("Missing simulation trials")
    return leagues, records, conditionals, playoffs, fallback, forced_fallback


def save_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def make_guide(games, states, probabilities, guide, conditionals, playoffs, n, baseline, target):
    rows = []
    for j, index in enumerate(guide):
        game = games[index]
        state = states[game["game_id"]]
        home_p = probabilities[index] * .997
        kick = state["kickoff"]
        row = {
            "game_id": game["game_id"], "week": game["week"], "away": game["away_team"],
            "home": game["home_team"], "status": state["status"],
            "kickoff_pacific": timestamp(kick).astimezone(PT).isoformat() if kick else "",
            "source_game": state.get("nfl_game", ""),
            "paired_samples": n, "baseline_playoff": baseline["playoff"],
            "baseline_division": baseline["division"],
        }
        for outcome, p, counts in zip(OUTCOMES, (.997 - home_p, .003, home_p), conditionals[j]):
            row[f"{outcome}_outcome_probability"] = p
            for metric, value in marginals(counts, n).items():
                row[f"{metric}_if_{outcome}"] = value
                row[f"{metric}_change_pp_if_{outcome}"] = 100 * (value - baseline[metric])
        net, switched = playoffs[j]
        gap = 100 * abs(net) / n
        halfwidth = interval_halfwidth(net, switched, n)
        root = game["home_team"] if net > 0 else game["away_team"]
        actionable = halfwidth is not None and gap - halfwidth >= MIN_ROOTING_GAP_PP
        reason = "No clear playoff rooting edge at this resolution."
        if actionable:
            if root == target:
                reason = f"A {target} win improves its regular-season record."
            else:
                opponent = game["away_team"] if root == game["home_team"] else game["home_team"]
                if TEAMS.index(opponent) // 4 == TEAMS.index(target) // 4:
                    reason = f"A {root} win hands division rival {opponent} a loss."
                elif TEAMS.index(opponent) // 16 == TEAMS.index(target) // 16:
                    reason = f"A {root} win hands conference opponent {opponent} a loss."
                else:
                    reason = f"Trials with a {root} win produced more {target} playoff berths."
        row.update(root_for=root if actionable else "—", impact_pp=gap,
                   paired_mc_95_halfwidth_pp=halfwidth, playoff_status_switches=switched,
                   reason=reason)
        rows.append(row)
    return sorted(rows, key=lambda row: (row["week"], -row["impact_pp"], row["game_id"]))


def write_guide(path, args, cutoff, games, states, baseline, records, guide, metadata):
    current = Counter(final_result(states[g["game_id"]]["scores"]) *
                      (1 if g["home_team"] == args.team else -1)
                      for g in games if args.team in (g["away_team"], g["home_team"])
                      and states[g["game_id"]]["scores"] is not None)
    n = args.sims
    season_games = sum(args.team in (g["home_team"], g["away_team"]) for g in games)
    expected_wins = sum(wins * count for (wins, ties), count in records.items()) / n
    expected_ties = sum(ties * count for (wins, ties), count in records.items()) / n
    expected_losses = season_games - expected_wins - expected_ties
    in_progress = [f"{g['away_team']} at {g['home_team']}" for g in games
                   if states[g["game_id"]]["status"] == "in progress"]
    p = baseline["playoff"]
    baseline_mc = 100 * 1.96 * math.sqrt(p * (1 - p) / n)
    title = "Seahawks" if args.team == "SEA" else args.team
    lines = [
        f"# {title} playoff rooting guide",
        "",
        f"**{args.season} season model projection · {cutoff.astimezone(PT):%B %d, %Y at %I:%M %p %Z}**",
        "",
        f"Confirmed record **{current[1]}–{current[-1]}–{current[0]}**. "
        f"Projected playoff odds **{p:.2%}** and division odds **{baseline['division']:.2%}**.",
        f"Expected final record **{expected_wins:.2f} wins, {expected_losses:.2f} losses, "
        f"{expected_ties:.2f} ties** across {n:,} simulated seasons. "
        f"Baseline playoff Monte Carlo margin is approximately ±{baseline_mc:.2f} percentage points.",
        "",
        f"{metadata['fixed_games']} confirmed league finals were fixed. "
        f"The model simulated the remaining {len(games) - metadata['fixed_games']} games.",
    ]
    if metadata["mode"] == "reconstructed preweek":
        lines.append("Historical pre-week replay using an archived schedule and prior-week results.")
    if in_progress:
        lines.append("At capture, " + ", ".join(in_progress) +
                     " was in progress. Its full-game result uses pregame Elo probabilities.")
    lines += ["", "## Playoff seed distribution", "",
              "| Miss | 1 | 2 | 3 | 4 | 5 | 6 | 7 |",
              "|---:|---:|---:|---:|---:|---:|---:|---:|",
              "| " + " | ".join(f"{baseline[name]:.2%}" for name in SEED_FIELDS) + " |",
              "", "## Projected final record", "", "| W–L–T | Probability |",
              "|:---|---:|"]
    for (wins, ties), count in sorted(records.items(), key=lambda pair: (-pair[1], pair[0])):
        lines.append(f"| {wins}–{season_games - wins - ties}–{ties} | {count / n:.2%} |")
    for week in sorted({row["week"] for row in guide}):
        lines += ["", f"## Week {week}", "",
                  f"Each outcome shows {title} playoff odds and the change from baseline in "
                  "percentage points. The gap compares the two winning outcomes.", "",
                  "| Kickoff Pacific | Matchup | Root for | Away win | Tie | Home win | Gap ± MC margin (pp) |",
                  "|:---|:---|:---|---:|---:|---:|---:|"]
        for row in (row for row in guide if row["week"] == week):
            game_time = row["kickoff_pacific"]
            clock = timestamp(game_time).strftime("%a %m/%d %I:%M %p").replace(" 0", " ") if game_time else "TBD"
            if row["status"] == "in progress":
                clock += " (in progress at cutoff)"
            odds = " | ".join(f"{pct(row[f'playoff_if_{o}'])} "
                              f"({row[f'playoff_change_pp_if_{o}']:+.1f})" for o in OUTCOMES)
            margin = row["paired_mc_95_halfwidth_pp"]
            mc = "unavailable" if margin is None else f"{margin:.2f}"
            lines.append(f"| {clock} | {row['away']} at {row['home']} | {row['root_for']} | "
                         f"{odds} | {row['impact_pp']:.2f} ± {mc} |")
    clear = sorted((row for row in guide if row["root_for"] != "—"),
                   key=lambda row: -row["impact_pp"])
    if clear:
        lines += ["", "## Why these outcomes help", ""]
        for row in clear[:5]:
            lines.append(f"- **{row['away']} at {row['home']}** ({row['impact_pp']:.2f} pp). "
                         f"{row['reason']}")
    lines += ["", "## Model and sources", "",
              f"Fixed Elo ratings with home-field advantage and a 0.3% chance of a tie per "
              f"unsettled game. Each conditional result uses {n:,} paired trials. "
              "The paired Monte Carlo margin estimates simulation noise. Model uncertainty is separate. "
              f"A rooting pick requires the approximate 95% lower bound on the gap to reach "
              f"{MIN_ROOTING_GAP_PP:.2f} pp.",
              "",
              f"Seeding applies NFL rules through strength of schedule, then uses a seeded random "
              f"order. {metadata['baseline_trials_with_fallback']:,} baseline trials invoked that "
              "fallback in at least one ranking decision, including lower division ranks. "
              "Exact clinching and elimination require further rules and validation.", "",
              f"Model {VERSION}, seed {args.seed}. The run manifest records source fetch times, "
              "cutoff and input hashes. Full conditional division and seed odds are in the rooting CSV.", "",
              f"[nflverse schedule]({NFLVERSE}) · "
              + " · ".join(f"[NFL Week {week}]({NFL.format(season=args.season, week=week)})"
                           for week in sorted({row['week'] for row in guide}))]
    path.write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--schedule-csv", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--snapshot", type=Path)
    mode.add_argument("--preweek", "--week", type=int, choices=range(1, 19))
    mode.add_argument("--backtest", action="store_true")
    parser.add_argument("--engine", type=Path, default=ENGINE)
    parser.add_argument("--team", default="SEA", type=str.upper, choices=TEAMS)
    parser.add_argument("--sims", default=100_000, type=int)
    parser.add_argument("--seed", default=2026, type=int)
    parser.add_argument("--guide-weeks", default=2, type=int)
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    args = parser.parse_args()
    if args.sims < 1 or not 0 <= args.seed < 2**64 or args.guide_weeks < 1:
        parser.error("Use positive sims and guide weeks, and a uint64 seed.")
    if not args.engine.is_file():
        parser.error(f"Build the seeding engine first ({args.engine}). See README.md.")
    if args.backtest:
        backtest(args.engine.resolve(), args.schedule_csv)
        return

    started = time.perf_counter()
    league = load_schedule(args.schedule_csv, range(args.season - 5, args.season + 1))
    games = league[args.season]
    if args.snapshot:
        cutoff, states, provenance = read_snapshot(args.snapshot, args.schedule_csv, games, args.season)
    else:
        cutoff, states = preweek(games, args.preweek)
        provenance = {"mode": "reconstructed preweek", "sources": {"schedule": str(args.schedule_csv)}}
    remaining = sorted({g["week"] for g in games if states[g["game_id"]]["status"] != "final"})
    weeks = remaining[:args.guide_weeks]
    guide = [i for i, g in enumerate(games) if g["week"] in weeks
             and states[g["game_id"]]["status"] != "final"]
    probs = prepare(league, args.season, states)
    rows = run_engine(args.engine.resolve(), games, states, probs, args.team, guide, args.sims, args.seed)
    odds, records, conditionals, playoffs, fallback, forced_fallback = collect(
        rows, guide, args.sims, args.team)
    all_teams = [{"team": team, **marginals(counts, args.sims)} for team, counts in zip(TEAMS, odds)]
    baseline = all_teams[TEAMS.index(args.team)]
    leverage = make_guide(games, states, probs, guide, conditionals, playoffs, args.sims, baseline, args.team)
    season_games = sum(args.team in (g["home_team"], g["away_team"]) for g in games)
    args.out.mkdir(parents=True, exist_ok=True)
    metadata = {
        "cutoff": cutoff.isoformat(), "model_version": VERSION, "trials": args.sims,
        "seed": args.seed, "team": args.team, "runtime_seconds": round(time.perf_counter() - started, 3),
        "fixed_games": sum(s["status"] == "final" for s in states.values()),
        "baseline_trials_with_fallback": fallback, "paired_trials_with_fallback": forced_fallback,
        "schedule_sha256": digest(args.schedule_csv), "engine_sha256": digest(args.engine),
        "snapshot_sha256": digest(args.snapshot) if args.snapshot else None,
        "sources": provenance["sources"],
        "mode": "captured NFL status" if args.snapshot else provenance["mode"],
    }
    save_csv(args.out / "all_team_odds.csv", all_teams)
    save_csv(args.out / "seeds.csv", [{"seed": seed, "probability": baseline[f"seed_{seed}"]}
                                      for seed in SEEDS])
    save_csv(args.out / "final_records.csv", [
        {"wins": w, "losses": season_games - w - t, "ties": t, "probability": count / args.sims}
        for (w, t), count in sorted(records.items())])
    save_csv(args.out / "rooting.csv", leverage)
    write_guide(args.out / "rooting_guide.md", args, cutoff, games, states, baseline, records, leverage, metadata)
    write_json(args.out / "run.json", metadata)
    print(f"{args.team} projected playoff {baseline['playoff']:.2%}, division {baseline['division']:.2%} "
          f"({args.sims:,} trials, {metadata['runtime_seconds']:.2f}s, cutoff {cutoff.isoformat()})")


if __name__ == "__main__":
    main()
