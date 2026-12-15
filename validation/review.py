"""Read-only model validation. Run from the repository root with --help."""
import argparse
from collections import Counter, defaultdict
import csv
from html import escape
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from schedule import TEAMS, digest, load_schedule, scores
from simulator import (EXPECTED, check_seeds, final_result, interval_halfwidth,
                       marginals, prepare, preweek, read_snapshot, run_engine, save_csv)

SEASON = 2026
TARGET = "SEA"
INDEX = TEAMS.index(TARGET)
SEED = 2026
COMPETITORS = {"CHI", "DET", "MIN", "GB", "LA", "WAS", "NYG", "CAR", "TB", "DAL"}
PFN = {15: .784, 16: .584, 17: .602, 18: .509}
PFN_RAMS = {"2026_15_DAL_LA": .725, "2026_17_LA_TB": .576}
BILLS = "2026_14_BUF_GB"
RESULTS = Path(__file__).resolve().parent / "results"


def compile_engine(directory, name, replacements=()):
    source = (ROOT / "seeding.cpp").read_text()
    for original, replacement in replacements:
        if source.count(original) != 1:
            raise ValueError(f"Review the experimental patch for {name}")
        source = source.replace(original, replacement)
    cpp = directory / f"{name}.cpp"
    cpp.write_text(source)
    binary = directory / name
    subprocess.run(["c++", "-std=c++17", "-O3", "-Wall", "-Wextra", "-Werror",
                    str(cpp), "-o", str(binary)], check=True)
    return binary


def probabilities(games, ratings, home_field):
    return [1 / (1 + 10 ** (-(ratings[g["home_team"]] - ratings[g["away_team"]]
                              + (0 if g["location"] == "Neutral" else home_field)) / 400))
            for g in games]


def elo(league, season, states, k=20, margin=False):
    """Audit implementation checked against production for default settings."""
    ratings = dict.fromkeys(TEAMS, 1500.)
    for year, games in sorted(league.items()):
        ratings = {t: 1500 + .67 * (r - 1500) for t, r in ratings.items()}
        for game in games:
            score = scores(game) if year < season else states[game["game_id"]]["scores"]
            if score is None:
                continue
            p = probabilities([game], ratings, 48)[0]
            weight = min(2., math.sqrt((abs(score[1] - score[0]) + 3) / 10)) if margin else 1.
            shift = k * weight * ((final_result(score) + 1) / 2 - p)
            ratings[game["home_team"]] += shift
            ratings[game["away_team"]] -= shift
    return ratings


def audit_snapshot(args, engine, directory):
    league = load_schedule(args.schedule, range(2021, 2027))
    games = league[SEASON]
    cutoff, archived, _ = read_snapshot(args.snapshot, args.schedule, games, SEASON)
    aligned = {**archived, BILLS: {**archived[BILLS], "status": "final", "scores": [40, 37]}}
    remaining = [i for i, g in enumerate(games) if aligned[g["game_id"]]["scores"] is None]
    sea_games = [i for i in remaining if TARGET in (games[i]["home_team"], games[i]["away_team"])]
    live = prepare(league, SEASON, aligned, qb_penalty=0)
    original = prepare(league, SEASON, archived, qb_penalty=0)
    ratings = elo(league, SEASON, aligned)
    assert live == probabilities(games, ratings, 48)
    n = args.trials
    runs = []
    fresh_schedule = None
    if args.fresh_csv:
        fresh_schedule = load_schedule(args.fresh_csv, range(2021, 2027))
    market = {g["game_id"]: market_probability(g) for g in fresh_schedule[SEASON]
              if g["week"] == 15} if fresh_schedule else {}

    def simulate(label, states, probs, native=engine, trials=n, against=None, pairing=True):
        counts = [Counter() for _ in TEAMS]
        records = defaultdict(Counter)
        flags = bytearray()
        fallback = wins = ties = 0
        for row in run_engine(native, games, states, probs, TARGET, [], trials, SEED):
            for team, seed in zip(counts, row[:32]):
                team[seed] += 1
            seed = row[INDEX]
            flags.append(seed > 0)
            fallback += row[34]
            wins += row[32]
            ties += row[33]
            records[row[32], row[33]][seed] += 1
        result = dict(experiment=label, trials=trials, gross_wins=wins/trials,
                      ties=ties/trials, fallback_trials=fallback, **marginals(counts[INDEX], trials))
        p = result["playoff"]
        result["mc_95_pp"] = 196 * math.sqrt(p*(1-p)/trials)
        result["baseline"] = against[0]["experiment"] if against else ""
        result["baseline_playoff"] = against[0]["playoff"] if against else None
        result["delta_pp"] = (p-against[0]["playoff"])*100 if against else None
        result["paired_mc_95_pp"] = None
        if against and pairing:
            other = against[1]
            overlap = min(len(flags), len(other))
            differences = [a-b for a,b in zip(flags, other)]
            result["paired_mc_95_pp"] = interval_halfwidth(sum(differences),
                                                         sum(map(abs, differences)), overlap)
            if overlap != trials or overlap != len(other):
                result["paired_mc_95_pp"] = None
        runs.append(result)
        return result, flags, counts, records

    before = simulate("archived", archived, original)
    fixed = simulate("Buffalo final, frozen Elo", aligned, original, against=before, pairing=False)
    base = simulate("post-Sunday", aligned, live, against=before, pairing=False)
    simulate("Buffalo final, Elo update only", aligned, live, against=fixed)
    for indices in ([i] for i in sea_games):
        i = indices[0]
        game = games[i]
        swap = live.copy()
        p = PFN[game["week"]]
        swap[i] = (p if game["home_team"] == TARGET else .997-p) / .997
        simulate(f"PFN game input W{game['week']}", aligned, swap, against=base)
    all_pfn = live.copy()
    for i in sea_games:
        game = games[i]
        p = PFN[game["week"]]
        all_pfn[i] = (p if game["home_team"] == TARGET else .997-p) / .997
    simulate("PFN all Seattle inputs", aligned, all_pfn, against=base)
    rams_only = live.copy()
    for i, g in enumerate(games):
        p = PFN_RAMS.get(g["game_id"])
        if p is not None:
            assert i in remaining
            rams_only[i] = (p if g["home_team"] == "LA" else .997-p) / .997
    simulate("PFN Rams non-Seattle inputs", aligned, rams_only, against=base)
    simulate("PFN Seattle plus Rams inputs", aligned,
             [rams_only[i] if g["game_id"] in PFN_RAMS else all_pfn[i]
              for i,g in enumerate(games)], against=base)
    illness = live.copy()
    game = games[sea_games[0]]
    illness[sea_games[0]] = probabilities([game], {**ratings, "SEA": ratings["SEA"]-60}, 48)[0]
    simulate("Hypothetical SEA -60 Elo W15 only", aligned, illness, against=base)
    if market:
        for label, focus in [("W15 market Seattle only", {TARGET}),
                             ("W15 market rivals only", COMPETITORS)]:
            swapped = live.copy()
            for i in remaining:
                g = games[i]
                p = market.get(g["game_id"])
                if p is not None and {g["home_team"], g["away_team"]} & focus:
                    swapped[i] = p
            simulate(label, aligned, swapped, against=base)
    for title, updates, hfa in [
        ("Seattle +40 Elo", {"SEA": ratings["SEA"] + 40}, 48),
        ("Seattle -40 Elo", {"SEA": ratings["SEA"] - 40}, 48),
        ("NFC rivals +40 Elo", {t: ratings[t]+40 for t in COMPETITORS}, 48),
        ("Seattle opponents +40 Elo", {t: ratings[t]+40 for t in ("LA", "CAR", "PHI")}, 48),
        ("Home field 0 Elo", {}, 0),
        ("Home field 24 Elo", {}, 24),
    ]:
        simulate(title, aligned, probabilities(games, {**ratings, **updates}, hfa), against=base)
    for title, options in [("Elo K=30", {"k": 30}), ("Margin-weighted Elo", {"margin": True})]:
        variant = elo(league, SEASON, aligned, **options)
        simulate(title, aligned, probabilities(games, variant, 48), against=base)
    for tie in (0., .01):
        native = compile_engine(directory, f"tie_{tie}", [
            ("u < .003 ? 0 : (u < .003 + .997 * g.home_probability",
             f"u < {tie} ? 0 : (u < {tie} + {1-tie} * g.home_probability")])
        simulate(f"Tie rate {tie:.1%}", aligned, live, native=native, against=base)
    simulate("Trial count x5", aligned, live, trials=5*n, against=base)
    save_csv(args.out / "sensitivity.csv", runs)

    odds = [dict(team=t, elo=ratings[t], **marginals(c, n)) for t, c in zip(TEAMS, base[2])]
    save_csv(args.out / "team_odds.csv", odds)
    save_csv(args.out / "seattle_records.csv", [
        dict(wins=w, losses=17-w-t, ties=t, trials=sum(counts.values()),
             **marginals(counts, sum(counts.values())))
        for (w,t), counts in sorted(base[3].items())])
    matchup_rows = []
    for i in remaining:
        g = games[i]
        away, home = g["away_team"], g["home_team"]
        if not {away, home} & (COMPETITORS | {TARGET, "PHI", "SF"}):
            continue
        if TARGET in (away, home):
            focus = TARGET
        elif g["game_id"] in PFN_RAMS:
            focus = "LA"
        else:
            focus = away if away in COMPETITORS else home
        p = .997*(live[i] if focus == home else 1-live[i])
        external = PFN.get(g["week"]) if focus == TARGET else PFN_RAMS.get(g["game_id"])
        matchup_rows.append(dict(week=g["week"], away=away, home=home, focus=focus, win=p,
                                 home_win=.997*live[i], tie=.003, pfn=external,
                                 pfn_minus_ours_pp=100*(external-p) if external is not None else None,
                                 home_elo=ratings[home], away_elo=ratings[away],
                                 week15_market_home_conditional=market.get(g["game_id"])))
    save_csv(args.out / "matchups.csv", matchup_rows)
    save_csv(args.out / "week14_finals.csv", [
        {"game": g["game_id"], "archived_status": archived[g["game_id"]]["status"],
         "away_score": (aligned[g["game_id"]]["scores"] or [None, None])[0],
         "home_score": (aligned[g["game_id"]]["scores"] or [None, None])[1]}
        for g in games if g["week"] == 14])
    fresh = None
    if args.fresh_csv and args.fresh_snapshot:
        fresh_league = fresh_schedule
        fresh_games = fresh_league[SEASON]
        at, fresh_states, _ = read_snapshot(args.fresh_snapshot, args.fresh_csv, fresh_games, SEASON)
        changed = [key for key in fresh_states if fresh_states[key]["scores"] != aligned[key]["scores"]]
        if not changed and fresh_games == games:
            fresh = dict(cutoff=at.isoformat(), score_changes=changed, identical_schedule_rows=True)
        else:
            ps = prepare(fresh_league, SEASON, fresh_states, qb_penalty=0)
            rows = list(run_engine(engine, fresh_games, fresh_states, ps, TARGET, [], n, SEED))
            fresh = dict(cutoff=at.isoformat(), score_changes=changed,
                         csv_sha256=digest(args.fresh_csv), manifest_sha256=digest(args.fresh_snapshot),
                         playoff=sum(row[INDEX] > 0 for row in rows)/n,
                         final_count=sum(s["scores"] is not None for s in fresh_states.values()))
    metadata = dict(archive_cutoff=cutoff.isoformat(), archive_csv_sha256=digest(args.schedule),
                    archive_manifest_sha256=digest(args.snapshot), seeding_sha256=digest(ROOT/"seeding.cpp"),
                    reconstructed_score={BILLS: [40, 37]}, fresh=fresh, seed=SEED)
    (args.out / "snapshot.json").write_text(json.dumps(metadata, indent=2)+"\n")


def market_probability(game):
    def implied(value):
        odds = float(value)
        return -odds / (100-odds) if odds < 0 else 100 / (100+odds)
    if not (game["home_moneyline"] and game["away_moneyline"]):
        return None
    home, away = implied(game["home_moneyline"]), implied(game["away_moneyline"])
    return home/(home+away)


def metric(rows):
    n = len(rows)
    if not n:
        return {}
    eps = 1e-6
    brier = logloss = accuracy = 0.
    for probability, actual in rows:
        p = min(1-eps, max(eps, probability))
        brier += (probability-actual)**2
        logloss -= actual*math.log(p)+(1-actual)*math.log(1-p)
        accuracy += actual if probability > .5 else 1-actual if probability < .5 else .5
    return dict(n=n, brier=brier/n, log_loss=logloss/n, accuracy=accuracy/n)


def calibration(samples):
    bins = defaultdict(list)
    for p,y in samples:
        bins[min(9, int(p*10))].append((p,y))
    return [dict(decile=i, forecast=sum(p for p,y in rows)/len(rows),
                 observed=sum(y for p,y in rows)/len(rows), **metric(rows))
            for i, rows in sorted(bins.items())]


def plot_reliability(path, calibrations):
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1020" height="350" viewBox="0 0 1020 350">',
             '<title>2021–2025 pre-week reliability diagrams</title>',
             '<rect width="1020" height="350" fill="white"/>']
    for i, (title, rows) in enumerate(calibrations.items()):
        x, y, size = 60+340*i, 40, 230
        parts.append(f'<text x="{x}" y="22" font-family="sans-serif" font-size="16">{escape(title)}</text>')
        parts.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" fill="none" stroke="#999"/>')
        parts.append(f'<path d="M{x} {y+size} L{x+size} {y}" stroke="#999" stroke-dasharray="5 4"/>')
        for r in rows:
            cx, cy = x+size*r["forecast"], y+size*(1-r["observed"])
            parts.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="4" fill="#146a85"><title>n={r["n"]}</title></circle>')
        parts.append(f'<text x="{x}" y="298" font-family="sans-serif" font-size="13">0      Predicted probability                  1</text>')
        parts.append(f'<text x="{x}" y="325" font-family="sans-serif" font-size="12">Observed frequency from 0 (bottom) to 1 (top)</text>')
    path.write_text("\n".join(parts+["</svg>"])+"\n")


def historical(args, engine):
    seasons = load_schedule(args.schedule, range(2016, 2026))
    samples = defaultdict(list)
    season_metrics = defaultdict(list)
    weekly = defaultdict(list)
    wins = defaultdict(list)
    historical_seeds = []
    for season in sorted(EXPECTED):
        games = seasons[season]
        training = {y: seasons[y] for y in range(season-5, season+1)}
        actual_wins = Counter()
        states = {g["game_id"]: {"scores": scores(g)} for g in games}
        for g in games:
            result = final_result(scores(g))
            if result:
                actual_wins[g["home_team"] if result == 1 else g["away_team"]] += 1
        reality = next(run_engine(engine, games, states, [.5] * len(games), TARGET, [], 1, 0))
        check_seeds(reality[:32])
        fixtures = {t: s for group in EXPECTED[season] for s,t in enumerate(group.split(), 1)}
        assert [fixtures.get(t, 0) for t in TEAMS] == list(reality[:32])
        historical_seeds.append(dict(season=season, matched=14, fallback=reality[34]))
        for week in range(1, 19):
            _, states = preweek(games, week)
            p0 = prepare(training, season, states, qb_penalty=0)
            assert p0 == probabilities(games, elo(training, season, states), 48)
            alternatives = {name: probabilities(games, elo(training, season, states, **kw), 48)
                            for name, kw in [("K30", {"k": 30}), ("margin", {"margin": True})]}
            expected_wins = Counter()
            for i, g in enumerate(games):
                home, away = g["home_team"], g["away_team"]
                actual = (1+final_result(scores(g)))/2
                if g["week"] >= week:
                    expected_wins[home] += .997*p0[i]
                    expected_wins[away] += .997*(1-p0[i])
                elif actual != .5:
                    expected_wins[home if actual else away] += 1
                if g["week"] != week:
                    continue
                models = {"Elo": p0[i], "coin": .5,
                          "home_only": probabilities([g], dict.fromkeys(TEAMS, 1500), 48)[0],
                          **{name: ps[i] for name, ps in alternatives.items()}}
                market = market_probability(g)
                if market is not None:
                    models.update(market=market, Elo_market_subset=p0[i])
                for name,p in models.items():
                    samples[name].append((p, actual))
                    season_metrics[season, name].append((p, actual))
                    weekly[week, name].append((p, actual))
            for team in TEAMS:
                wins[week].append(expected_wins[team]-actual_wins[team])
            for model, ps in {"Elo": p0, "coin": [.5]*len(games), **alternatives}.items():
                counts = [Counter() for _ in TEAMS]
                for row in run_engine(engine, games, states, ps, TARGET, [], args.history_trials,
                                      season*100+week):
                    for count, s in zip(counts, row[:32]):
                        count[s] += 1
                for count, seed in zip(counts, reality[:32]):
                    for endpoint, upper in [("playoff", 7), ("division", 4)]:
                        p = sum(count[s] for s in range(1,upper+1))/args.history_trials
                        name = f"{model}_{endpoint}"
                        row = p, int(0 < seed <= upper)
                        samples[name].append(row)
                        season_metrics[season, name].append(row)
                        weekly[week, name].append(row)
    save_csv(args.out/"historical_metrics.csv", [
        dict(model=name, **metric(data)) for name, data in samples.items()])
    save_csv(args.out/"historical_seasons.csv", [
        dict(season=y, model=name, **metric(data)) for (y,name), data in sorted(season_metrics.items())])
    save_csv(args.out/"historical_weeks.csv", [
        dict(week=w, model=name, **metric(data)) for (w,name), data in sorted(weekly.items())])
    save_csv(args.out/"historical_wins.csv", [
        dict(week=w,n=len(errors),bias=sum(errors)/len(errors),
             mae=sum(map(abs,errors))/len(errors), rmse=math.sqrt(sum(e*e for e in errors)/len(errors)))
        for w,errors in sorted(wins.items())])
    save_csv(args.out/"historical_seeds.csv", historical_seeds)
    save_csv(args.out/"calibration.csv", [
        dict(model=name, **row) for name,data in samples.items() for row in calibration(data)])
    plot_reliability(args.out/"reliability.svg", {
        "Game · Elo": calibration(samples["Elo"]),
        "Playoff · Elo": calibration(samples["Elo_playoff"]),
        "Division · Elo": calibration(samples["Elo_division"])})
    (args.out/"historical_run.json").write_text(json.dumps(
        dict(seasons=list(EXPECTED), archive_csv_sha256=digest(args.schedule),
             history_trials=args.history_trials, seeding_sha256=digest(ROOT/"seeding.cpp")), indent=2)+"\n")


def main():
    archive = ROOT/"data/raw/2026-12-13-final-check"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schedule", type=Path, default=archive/"games.csv")
    parser.add_argument("--snapshot", type=Path, default=archive/"snapshot.json")
    parser.add_argument("--fresh-csv", type=Path)
    parser.add_argument("--fresh-snapshot", type=Path)
    parser.add_argument("--out", type=Path, default=RESULTS)
    parser.add_argument("--trials", type=int, default=100_000)
    parser.add_argument("--history-trials", type=int, default=4_000)
    parser.add_argument("--mode", choices=["current", "historical", "all"], default="all")
    args = parser.parse_args()
    if min(args.trials, args.history_trials) < 1:
        parser.error("trial counts must be positive")
    if bool(args.fresh_csv) != bool(args.fresh_snapshot):
        parser.error("supply both fresh snapshot files")
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="playoff-validation-") as temp:
        directory = Path(temp)
        engine = compile_engine(directory, "baseline")
        if args.mode != "historical":
            audit_snapshot(args, engine, directory)
        if args.mode != "current":
            historical(args, engine)


if __name__ == "__main__":
    main()
