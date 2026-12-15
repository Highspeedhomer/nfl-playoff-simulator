"""Per-season and team-season block-bootstrap comparison of the leading config vs production (test 2021-2025),
plus the current SEA estimate under that config. Run after review2.py gamelevel."""
import random, sys, math
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import review2 as R

engine = Path(sys.argv[1])
league = R.load_schedule(R.DEFAULT_CSV, range(2015, 2026))
scale, elo_cfg, market_cfg = R.parse_selected()
configs = {"prod": ("elo_prod", 0, 0), "prod_s60": ("elo_prod", 60, 0), "tuned": ("elo_tuned", 0, 0),
           "tuned_s60": ("elo_tuned", 60, 0), "tuned_s85": ("elo_tuned", 85, 0), "coin": ("coin", 0, 0)}
err = defaultdict(lambda: defaultdict(float))  # (season, team) -> config -> summed squared error
for season, week, games, states in R.cutoffs(league, R.TEST):
    everything = {g["game_id"]: {"scores": R.scores(g)} for g in games}
    made = R.simulate(engine, games, everything, dict.fromkeys(R.TEAMS, 1500.), 0, trials=1)["playoff"]
    cache = {}
    for name, (model, s, k) in configs.items():
        if model not in cache:
            cache[model] = R.ratings_for(model, league, season, week, states, scale, elo_cfg, market_cfg)
        out = R.simulate(engine, games, states, *cache[model], s, k, trials=2000, seed=season * 100 + week)
        for t in range(32):
            err[season, t][name] += (out["playoff"][t] - made[t]) ** 2
keys = list(err)
n_obs = sum(1 for _ in R.cutoffs(league, R.TEST)) * 32
print("per-season playoff Brier")
for season in R.TEST:
    ks = [k for k in keys if k[0] == season]
    w = sum(1 for s, w_, g, st in R.cutoffs(league, [season]))
    print(season, "  ".join(f"{c} {sum(err[k][c] for k in ks) / (len(ks) * w):.4f}" for c in configs))
random.seed(7)
for a, b in [("tuned_s85", "prod"), ("tuned_s60", "prod"), ("prod_s60", "prod"), ("tuned_s60", "coin")]:
    diffs = [err[k][a] - err[k][b] for k in keys]
    point = sum(diffs) / n_obs
    boots = sorted(sum(random.choice(diffs) for _ in diffs) / n_obs for _ in range(4000))
    print(f"{a} - {b}: {point:+.4f}  95% CI [{boots[100]:+.4f}, {boots[3899]:+.4f}]  (team-season blocks, n={len(keys)})")
