"""Second-opinion experiments for the Seattle playoff model (read-only; production untouched).

Run from the repository root with the system or venv Python (standard library only):

  c++ -std=c++17 -O3 -Wall -Wextra -Werror validation/claude_review/rating_engine.cpp -o <engine>
  python3 validation/claude_review/review2.py --engine <engine> gamelevel
  python3 validation/claude_review/review2.py --engine <engine> backtest
  python3 validation/claude_review/review2.py --engine <engine> current

Tuning uses 2016-2020 only. 2021-2025 is the held-out test. 2016-2019 playoff outcomes are
scored as "would have been a top-7 seed under the current format" using actual results.
"""
import argparse
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import schedule as S  # noqa: E402

S.ALIASES["STL"] = "LA"  # pre-2016 Rams, needed only for 2011-2015 training seasons here
from schedule import TEAMS, load_schedule, scores  # noqa: E402
from simulator import final_result, preweek, prepare, read_snapshot  # noqa: E402

OUT = Path(__file__).resolve().parent / "results"
TUNE = range(2016, 2021)
TEST = range(2021, 2026)
TI = {t: i for i, t in enumerate(TEAMS)}
DEFAULT_CSV = ROOT / "data/raw/validation-post-sunday-2026-12-14/games.csv"
DEFAULT_SNAPSHOT = ROOT / "data/raw/validation-post-sunday-2026-12-14/snapshot.json"


# ---------------------------------------------------------------- ratings

def logistic(diff):
    return 1 / (1 + 10 ** (-diff / 400))


def elo_ratings(league, season, states, k=20, hfa=48, carry=.67, mov=False):
    """Production Elo when called with defaults (asserted against simulator.prepare)."""
    ratings = dict.fromkeys(TEAMS, 1500.)
    first = min(league)
    for year in sorted(league):
        if year != first:
            ratings = {t: 1500 + carry * (r - 1500) for t, r in ratings.items()}
        for g in league[year]:
            sc = scores(g) if year < season else states[g["game_id"]]["scores"]
            if sc is None:
                continue
            h, a = g["home_team"], g["away_team"]
            diff = ratings[h] - ratings[a] + (0 if g["location"] == "Neutral" else hfa)
            p = logistic(diff)
            result = (final_result(sc) + 1) / 2
            weight = 1.
            if mov:  # FiveThirtyEight NFL Elo margin multiplier with autocorrelation correction
                margin = abs(sc[1] - sc[0])
                winner_diff = diff if result > .5 else -diff
                weight = math.log(margin + 1) * 2.2 / (winner_diff * .001 + 2.2) if margin else 1.
            shift = k * weight * (result - p)
            ratings[h] += shift
            ratings[a] -= shift
    return ratings


def solve(matrix, vector):
    n = len(vector)
    m = [row[:] + [vector[i]] for i, row in enumerate(matrix)]
    for c in range(n):
        pivot = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[pivot] = m[pivot], m[c]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c] / m[c][c]
                for j in range(c, n + 1):
                    m[r][j] -= f * m[c][j]
    return [m[i][n] / m[i][i] for i in range(n)]


def market_ratings(league, season, states, week, decay=.9, prior=.5, ridge=4.):
    """Ridge least-squares team ratings (points) fit to closing spreads of games already played.

    Uses only games before the cutoff (prior season down-weighted, in-season decayed by week),
    so it is leakage-free for a pre-week forecast. Returns (ratings_points, home_field_points).
    """
    rows = []
    for g in league[season - 1]:
        if g["spread_line"]:
            rows.append((g, prior))
    for g in league[season]:
        if g["week"] < week and g["spread_line"] and states[g["game_id"]]["scores"] is not None:
            rows.append((g, decay ** (week - 1 - g["week"])))
    n = len(TEAMS) + 1
    xtx = [[0.] * n for _ in range(n)]
    xty = [0.] * n
    for g, w in rows:
        x = {TI[g["home_team"]]: 1., TI[g["away_team"]]: -1.}
        if g["location"] != "Neutral":
            x[n - 1] = 1.
        y = float(g["spread_line"])
        for i, xi in x.items():
            xty[i] += w * xi * y
            for j, xj in x.items():
                xtx[i][j] += w * xi * xj
    for i in range(n - 1):
        xtx[i][i] += ridge
    beta = solve(xtx, xty)
    return dict(zip(TEAMS, beta[:-1])), beta[-1]


def spread_scale(league, seasons):
    """Elo points per spread point, fit by maximum likelihood on closing lines (grid search)."""
    data = []
    for s in seasons:
        for g in league[s]:
            sc = scores(g)
            if g["spread_line"] and sc is not None:
                data.append((float(g["spread_line"]), (final_result(sc) + 1) / 2))
    best = None
    for m10 in range(150, 400):
        m = m10 / 10
        ll = -sum(y * math.log(logistic(m * x)) + (1 - y) * math.log(1 - logistic(m * x)) for x, y in data)
        if best is None or ll < best[1]:
            best = (m, ll)
    return best[0]


# ---------------------------------------------------------------- simulation

def simulate(engine, games, states, ratings, hfa, sigma=0., k_hot=0., trials=2000, seed=1,
             overrides=None, tie=.003):
    lines = [f"{len(games)} {trials} {seed} {hfa!r} {sigma!r} {k_hot!r} {tie!r}",
             " ".join(repr(float(ratings[t])) for t in TEAMS)]
    for i, g in enumerate(games):
        fixed = final_result(states[g["game_id"]]["scores"])
        o = -1 if overrides is None or overrides.get(i) is None else overrides[i]
        lines.append(f"{TI[g['home_team']]} {TI[g['away_team']]} {fixed} "
                     f"{int(g['location'] == 'Neutral')} {o!r}")
    data = subprocess.run([str(engine)], input="\n".join(lines).encode(),
                          stdout=subprocess.PIPE, check=True).stdout
    if len(data) != 65 * trials:
        raise RuntimeError("engine output length")
    playoff = [0] * 32
    division = [0] * 32
    seed_counts = [[0] * 8 for _ in range(32)]
    wins = [0] * 32
    fallback = 0
    sea_playoff_flags = bytearray()
    for r in range(trials):
        row = data[65 * r: 65 * r + 65]
        for t in range(32):
            s = row[t]
            seed_counts[t][s] += 1
            playoff[t] += s > 0
            division[t] += 0 < s <= 4
            wins[t] += row[32 + t]
        fallback += row[64]
        sea_playoff_flags.append(row[TI["SEA"]] > 0)
    return dict(playoff=[x / trials for x in playoff], division=[x / trials for x in division],
                wins=[x / trials for x in wins], seeds=seed_counts, fallback=fallback,
                trials=trials, sea_flags=sea_playoff_flags)


def elo_scale_market(points, hfa_points, scale):
    return {t: 1500 + scale * r for t, r in points.items()}, scale * hfa_points


# ---------------------------------------------------------------- metrics

def metric(rows):
    n = len(rows)
    eps = 1e-6
    b = ll = 0.
    for p, y in rows:
        q = min(1 - eps, max(eps, p))
        b += (p - y) ** 2
        ll -= y * math.log(q) + (1 - y) * math.log(1 - q)
    return dict(n=n, brier=b / n, log_loss=ll / n)


def calibration(rows):
    bins = defaultdict(list)
    for p, y in rows:
        bins[min(9, int(p * 10))].append((p, y))
    return [dict(decile=k, n=len(v), forecast=sum(p for p, _ in v) / len(v),
                 observed=sum(y for _, y in v) / len(v)) for k, v in sorted(bins.items())]


def save(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- experiments

ELO_GRID = [dict(k=k, hfa=h, carry=c, mov=m) for k in (20, 30) for h in (48, 32)
            for c in (.67, .5) for m in (False, True)]
MARKET_GRID = [dict(decay=d, prior=p, ridge=r) for d in (1., .95, .9) for p in (.1, .25, .5)
               for r in (.5, 1., 2.)]


def cutoffs(league, seasons):
    for season in seasons:
        games = league[season]
        for week in range(1, max(g["week"] for g in games) + 1):
            _, states = preweek(games, week)
            yield season, week, games, states


def gamelevel(args):
    league = load_schedule(args.csv, range(2011, 2026))
    scale = spread_scale(league, range(2011, 2016))
    results = defaultdict(lambda: defaultdict(list))
    for season, week, games, states in cutoffs(league, list(TUNE) + list(TEST)):
        training = {y: league[y] for y in range(season - 5, season + 1)}
        split = "tune" if season in TUNE else "test"
        upcoming = [g for g in games if g["week"] == week]
        if season == min(TUNE) and week == 1:
            assert prepare(training, season, states, qb_penalty=0) == [
                logistic(elo_ratings(training, season, states)[g["home_team"]]
                         - elo_ratings(training, season, states)[g["away_team"]]
                         + (0 if g["location"] == "Neutral" else 48)) for g in games]
        for cfg in ELO_GRID:
            r = elo_ratings(training, season, states, **cfg)
            name = "elo k{k} h{hfa} c{carry} mov{mov}".format(**cfg)
            for g in upcoming:
                p = logistic(r[g["home_team"]] - r[g["away_team"]] + (0 if g["location"] == "Neutral" else cfg["hfa"]))
                results[split][name].append((p, (final_result(scores(g)) + 1) / 2))
        for cfg in MARKET_GRID:
            pts, h = market_ratings(league, season, states, week, **cfg)
            r, hfa = elo_scale_market(pts, h, scale)
            name = "market d{decay} p{prior} r{ridge}".format(**cfg)
            for g in upcoming:
                p = logistic(r[g["home_team"]] - r[g["away_team"]] + (0 if g["location"] == "Neutral" else hfa))
                results[split][name].append((p, (final_result(scores(g)) + 1) / 2))
        for g in upcoming:
            y = (final_result(scores(g)) + 1) / 2
            results[split]["coin"].append((.5, y))
            if g["spread_line"]:
                results[split]["closing line (same-week, not available pre-week)"].append(
                    (logistic(scale * float(g["spread_line"])), y))
    rows = []
    for name in results["tune"]:
        rows.append(dict(model=name, scale=scale,
                         **{f"tune_{k}": v for k, v in metric(results["tune"][name]).items()},
                         **{f"test_{k}": v for k, v in metric(results["test"][name]).items()}))
    rows.sort(key=lambda r: r["tune_log_loss"])
    save(OUT / "gamelevel.csv", rows)
    for r in rows[:6] + [r for r in rows if r["model"].startswith(("elo k20 h48 c0.67 movFalse", "coin", "closing"))]:
        print(f"{r['model']:55s} tune LL {r['tune_log_loss']:.4f} B {r['tune_brier']:.4f} | "
              f"test LL {r['test_log_loss']:.4f} B {r['test_brier']:.4f}")
    best_elo = next(r for r in rows if r["model"].startswith("elo"))
    best_market = next(r for r in rows if r["model"].startswith("market"))
    (OUT / "selected.json").write_text(json.dumps(dict(
        spread_scale=scale, best_elo=best_elo["model"], best_market=best_market["model"]), indent=2) + "\n")


def parse_selected():
    sel = json.loads((OUT / "selected.json").read_text())
    e = sel["best_elo"].split()
    elo_cfg = dict(k=float(e[1][1:]), hfa=float(e[2][1:]), carry=float(e[3][1:]), mov=e[4] == "movTrue")
    m = sel["best_market"].split()
    market_cfg = dict(decay=float(m[1][1:]), prior=float(m[2][1:]), ridge=float(m[3][1:]))
    return sel["spread_scale"], elo_cfg, market_cfg


SIM_GRID = [(0, 0), (0, 20), (35, 0), (60, 0), (85, 0), (35, 20)]


def ratings_for(model, league, season, week, states, scale, elo_cfg, market_cfg):
    training = {y: league[y] for y in range(season - 5, season + 1)}
    if model == "elo_prod":
        return elo_ratings(training, season, states), 48.
    if model == "elo_tuned":
        return elo_ratings(training, season, states, **elo_cfg), elo_cfg["hfa"]
    if model == "market":
        return elo_scale_market(*market_ratings(league, season, states, week, **market_cfg), scale)
    if model == "coin":
        return dict.fromkeys(TEAMS, 1500.), 0.
    raise ValueError(model)


def backtest(args):
    league = load_schedule(args.csv, range(2011, 2026))
    scale, elo_cfg, market_cfg = parse_selected()
    configs = [("coin", 0, 0)] + [(m, s, k) for m in ("elo_prod", "elo_tuned", "market") for s, k in SIM_GRID]
    samples = defaultdict(list)
    for season, week, games, states in cutoffs(league, list(TUNE) + list(TEST)):
        everything = {g["game_id"]: {"scores": scores(g)} for g in games}
        reality = simulate(args.engine, games, everything, dict.fromkeys(TEAMS, 1500.), 0, trials=1)
        made = reality["playoff"]
        won_div = reality["division"]
        actual_wins = reality["wins"]
        split = "tune" if season in TUNE else "test"
        cache = {}
        for model, sigma, k_hot in configs:
            if model not in cache:
                cache[model] = ratings_for(model, league, season, week, states, scale, elo_cfg, market_cfg)
            ratings, hfa = cache[model]
            out = simulate(args.engine, games, states, ratings, hfa, sigma, k_hot,
                           trials=args.trials, seed=season * 100 + week)
            name = f"{model} sigma{sigma} hot{k_hot}"
            for t in range(32):
                samples[split, name, "playoff"].append((out["playoff"][t], made[t]))
                samples[split, name, "division"].append((out["division"][t], won_div[t]))
                samples[split, name, "wins_sq_err"].append((out["wins"][t], actual_wins[t]))
                samples[split, name, "playoff_late"].append((out["playoff"][t], made[t])) if week >= 10 else None
        print(season, week, flush=True)
    rows = []
    for (split, name, endpoint), data in samples.items():
        if endpoint == "wins_sq_err":
            continue
        rows.append(dict(split=split, config=name, endpoint=endpoint, **metric(data)))
    save(OUT / "season_backtest.csv", sorted(rows, key=lambda r: (r["split"], r["endpoint"], r["brier"])))
    cal = []
    for (split, name, endpoint), data in samples.items():
        if endpoint == "playoff" and split == "test":
            for row in calibration(data):
                cal.append(dict(config=name, **row))
    save(OUT / "season_calibration_test.csv", cal)
    for split in ("tune", "test"):
        print(f"\n== {split}: playoff Brier / log loss (all weeks; weeks 10+)")
        for name in sorted({n for s, n, e in samples if s == split},
                           key=lambda n: metric(samples[split, n, "playoff"])["brier"]):
            a = metric(samples[split, name, "playoff"])
            b = metric(samples[split, name, "playoff_late"])
            print(f"{name:30s} {a['brier']:.4f} {a['log_loss']:.4f} | {b['brier']:.4f} {b['log_loss']:.4f}")


def current(args):
    league = load_schedule(args.csv, range(2021, 2027))
    games = league[2026]
    _, states, _ = read_snapshot(args.snapshot, args.csv, games, 2026)
    scale, elo_cfg, market_cfg = parse_selected()
    # First week in which no game is final (Week 15 here; Monday's Week 14 game is still open).
    week = min(w for w in {g["week"] for g in games}
               if all(states[g["game_id"]]["scores"] is None for g in games if g["week"] == w))
    full = load_schedule(args.csv, range(2025, 2027))
    rows = []
    prod_probs = prepare(league, 2026, states, qb_penalty=0)
    prod_r = elo_ratings(league, 2026, states)
    assert all(abs(a - logistic(prod_r[g["home_team"]] - prod_r[g["away_team"]] + (0 if g["location"] == "Neutral" else 48))) < 1e-12
               for a, g in zip(prod_probs, games))
    sea = [i for i, g in enumerate(games) if "SEA" in (g["home_team"], g["away_team"]) and states[g["game_id"]]["scores"] is None]
    upcoming = [i for i, g in enumerate(games) if g["week"] <= week and states[g["game_id"]]["scores"] is None
                and g["spread_line"]]

    def market_line(g):
        return logistic(scale * float(g["spread_line"])) if g["spread_line"] else None

    def run(label, ratings, hfa, sigma=0, k_hot=0, overrides=None):
        out = simulate(args.engine, games, states, ratings, hfa, sigma, k_hot,
                       trials=args.trials, seed=2026, overrides=overrides)
        p = out["playoff"][TI["SEA"]]
        game_p = []
        for i in sea:
            g = games[i]
            if overrides and overrides.get(i) is not None:
                ph = overrides[i]
            else:
                ph = logistic(ratings[g["home_team"]] - ratings[g["away_team"]] + (0 if g["location"] == "Neutral" else hfa))
            game_p.append(.997 * (ph if g["home_team"] == "SEA" else 1 - ph))
        rows.append(dict(experiment=label, sea_playoff=p, mc95_pp=196 * math.sqrt(p * (1 - p) / args.trials),
                         sea_expected_wins=out["wins"][TI["SEA"]],
                         **{f"w{games[i]['week']}_{games[i]['away_team']}@{games[i]['home_team']}": gp for i, gp in zip(sea, game_p)},
                         LA=out["playoff"][TI["LA"]], GB=out["playoff"][TI["GB"]], WAS=out["playoff"][TI["WAS"]],
                         NYG=out["playoff"][TI["NYG"]], DET=out["playoff"][TI["DET"]], CAR=out["playoff"][TI["CAR"]],
                         fallback_trials=out["fallback"]))
        print(f"{label:62s} SEA {p:.2%}  E[W] {out['wins'][TI['SEA']]:.2f}", flush=True)
        return out

    elo_t = elo_ratings(league, 2026, states, **elo_cfg)
    mk_pts, mk_h = market_ratings(full, 2026, states, week, **market_cfg)
    mk, mk_hfa = elo_scale_market(mk_pts, mk_h, scale)
    line_overrides = {i: market_line(games[i]) for i in upcoming}
    run("A. production Elo (reproduces published model)", prod_r, 48)
    run("B. production Elo + rating uncertainty sigma 60", prod_r, 48, sigma=60)
    run("C. production Elo + in-sim updates k 20", prod_r, 48, k_hot=20)
    run(f"D. tuned Elo ({', '.join(f'{k}={v}' for k, v in elo_cfg.items())})", elo_t, elo_cfg["hfa"])
    run("E. market ratings from past closing spreads", mk, mk_hfa)
    run("F. E + current lines for open Week 14-15 games", mk, mk_hfa, overrides=line_overrides)
    run("G. production Elo + current lines for open Week 14-15 games", prod_r, 48, overrides=line_overrides)
    for sigma, k_hot in ((35, 0), (60, 0), (0, 20), (35, 20)):
        run(f"H. F + sigma {sigma} hot {k_hot}", mk, mk_hfa, sigma, k_hot, overrides=line_overrides)
    save(OUT / "current_sea.csv", rows)
    teams = [dict(team=t, prod_elo=prod_r[t], tuned_elo=elo_t[t], market_rating_pts=mk_pts[t]) for t in TEAMS]
    save(OUT / "current_ratings.csv", sorted(teams, key=lambda r: -r["market_rating_pts"]))
    print("market HFA points", round(mk_h, 2), "scale", scale)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=["gamelevel", "backtest", "current"])
    p.add_argument("--engine", type=Path, required=True)
    p.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    p.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    p.add_argument("--trials", type=int, default=2000)
    args = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    {"gamelevel": gamelevel, "backtest": backtest, "current": current}[args.mode](args)


if __name__ == "__main__":
    main()
