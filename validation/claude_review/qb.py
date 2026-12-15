"""Backup-QB adjustment experiment (read-only; production untouched).

Rule, deliberately simple and free of hindsight:
  - A team's "primary" QB for a season is whoever started its first game that season.
  - A game started by anyone else is a "backup" start.
  - Elo training: the expected result subtracts `penalty` Elo from a side starting a backup,
    so a backup's losses don't drag down the team's underlying rating as much.
  - Forecasts: a team is assumed to start the same QB as in its most recent game
    (known at the cutoff), so a long-term injury like PHI's carries forward and a
    returning starter like SEA's Darnold carries no penalty.
Penalty is chosen on 2016-2020 and scored once on 2021-2025.

  python3 validation/claude_review/qb.py <engine>
"""
import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review2 as R  # noqa: E402

PENALTIES = (0, 25, 50, 75, 100, 125, 150)


def qb_elo(league, season, states, k=20, hfa=48, carry=.67, mov=False, penalty=0.):
    ratings = dict.fromkeys(R.TEAMS, 1500.)
    primary, last = {}, {}
    first = min(league)
    for year in sorted(league):
        if year != first:
            ratings = {t: 1500 + carry * (r - 1500) for t, r in ratings.items()}
        primary, last = {}, {}
        for g in league[year]:
            sc = R.scores(g) if year < season else states[g["game_id"]]["scores"]
            if sc is None:
                continue
            h, a = g["home_team"], g["away_team"]
            for team, qb in ((h, g["home_qb_id"]), (a, g["away_qb_id"])):
                primary.setdefault(team, qb)
                last[team] = qb
            hb, ab = g["home_qb_id"] != primary[h], g["away_qb_id"] != primary[a]
            diff = ratings[h] - ratings[a] + (0 if g["location"] == "Neutral" else hfa) - penalty * (hb - ab)
            p = R.logistic(diff)
            result = (R.final_result(sc) + 1) / 2
            weight = 1.
            if mov:
                margin = abs(sc[1] - sc[0])
                winner_diff = diff if result > .5 else -diff
                weight = math.log(margin + 1) * 2.2 / (winner_diff * .001 + 2.2) if margin else 1.
            shift = k * weight * (result - p)
            ratings[h] += shift
            ratings[a] -= shift
    backup = {t: last.get(t) is not None and last[t] != primary.get(t) for t in R.TEAMS}
    return ratings, backup


def probs(games, ratings, backup, hfa, penalty):
    return [R.logistic(ratings[g["home_team"]] - ratings[g["away_team"]]
                       + (0 if g["location"] == "Neutral" else hfa)
                       - penalty * (backup[g["home_team"]] - backup[g["away_team"]])) for g in games]


def main():
    engine = Path(sys.argv[1])
    league = R.load_schedule(R.DEFAULT_CSV, range(2011, 2026))
    _, elo_cfg, _ = R.parse_selected()
    bases = {"production Elo": dict(), "margin Elo": elo_cfg}
    samples = defaultdict(list)
    for season, week, games, states in R.cutoffs(league, list(R.TUNE) + list(R.TEST)):
        training = {y: league[y] for y in range(season - 5, season + 1)}
        split = "tune" if season in R.TUNE else "test"
        upcoming = [g for g in games if g["week"] == week]
        for base, cfg in bases.items():
            for pen in PENALTIES:
                ratings, backup = qb_elo(training, season, states, penalty=pen, **cfg)
                for g, p in zip(upcoming, probs(upcoming, ratings, backup, cfg.get("hfa", 48), pen)):
                    samples[split, base, pen].append((p, (R.final_result(R.scores(g)) + 1) / 2))
    rows = []
    for base in bases:
        for pen in PENALTIES:
            t, s = R.metric(samples["tune", base, pen]), R.metric(samples["test", base, pen])
            rows.append(dict(base=base, penalty=pen, tune_log_loss=t["log_loss"], tune_brier=t["brier"],
                             test_log_loss=s["log_loss"], test_brier=s["brier"]))
            print(f"{base:15s} penalty {pen:3d}  tune LL {t['log_loss']:.4f}  test LL {s['log_loss']:.4f}  "
                  f"test Brier {s['brier']:.4f}")
    R.save(R.OUT / "qb_gamelevel.csv", rows)
    chosen = {b: min((r for r in rows if r["base"] == b), key=lambda r: r["tune_log_loss"])["penalty"]
              for b in bases}
    print("chosen on 2016-2020:", chosen)

    # Current 2026 Seattle estimate
    cur = R.load_schedule(R.DEFAULT_CSV, range(2021, 2027))
    games = cur[2026]
    _, states, _ = R.read_snapshot(R.DEFAULT_SNAPSHOT, R.DEFAULT_CSV, games, 2026)
    out_rows = []
    sea = [i for i, g in enumerate(games) if "SEA" in (g["home_team"], g["away_team"])
           and states[g["game_id"]]["scores"] is None]
    for base, cfg in bases.items():
        for pen, sigma in ((0, 0), (chosen[base], 0), (chosen[base], 60)):
            ratings, backup = qb_elo(cur, 2026, states, penalty=pen, **cfg)
            hfa = cfg.get("hfa", 48)
            ps = probs(games, ratings, backup, hfa, pen)
            o = R.simulate(engine, games, states, ratings, hfa, sigma, 0, trials=100000, seed=2026,
                           overrides={i: p for i, p in enumerate(ps)})
            p = o["playoff"][R.TI["SEA"]]
            gp = [.997 * (ps[i] if games[i]["home_team"] == "SEA" else 1 - ps[i]) for i in sea]
            label = f"{base}, QB penalty {pen}, sigma {sigma}"
            out_rows.append(dict(model=label, sea_playoff=p, sea_expected_wins=o["wins"][R.TI["SEA"]],
                                 sea_elo=ratings["SEA"], phi_elo=ratings["PHI"],
                                 backups=" ".join(t for t in R.TEAMS if backup[t]),
                                 **{f"w{games[i]['week']}_{games[i]['away_team']}@{games[i]['home_team']}": x
                                    for i, x in zip(sea, gp)}))
            print(f"{label:42s} SEA {p:.2%}  games " + " ".join(f"{x:.3f}" for x in gp)
                  + f"  backups now: {out_rows[-1]['backups']}")
    R.save(R.OUT / "qb_current.csv", out_rows)


if __name__ == "__main__":
    main()
