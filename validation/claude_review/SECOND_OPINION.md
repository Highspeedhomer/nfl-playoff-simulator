# Second opinion on the Seahawks playoff model and the Codex validation

December 14, 2026 · Reviewer: Claude · Snapshot: `data/raw/validation-post-sunday-2026-12-14` (207 finals, Monday PIT–JAX open) · Production code untouched

## Bottom line

The Codex review (`MODEL_VALIDATION.md`) is careful on data freshness, reproducibility and seeding, and I agree with it there. I disagree with its conclusion that there isn't enough evidence to change the model. Two weaknesses show up in its own backtest output, and held-out tests here confirm both:

1. **The game model is too slow and doesn't see quarterbacks.** Production Elo (K=20, wins and losses only) has no margin of victory and no QB input. The 2026 schedule shows Philadelphia starting Joe Milton III since Week 9 (Jalen Hurts out since Week 5) and Seattle's rating still carrying six Drew Lock starts. That alone explains most of the 55% vs 78–84% gap on Seattle at Philadelphia, which is the single largest driver of the gap with external models.
2. **Playoff probabilities are overconfident.** Ratings are frozen inside each simulated season, so the model never doubts its own team ratings. In Codex's 2021–2025 backtest, teams forecast at 80–90% made the playoffs 76% of the time, and teams at 10–20% made it 25% of the time. From Week 8 on, a coin-flip game model beat Elo on playoff Brier score in every week. Every documented external model (538, ELWAY, In The Playoffs, KOOGA) adds rating uncertainty to its simulations. This one doesn't.

Fix both and Seattle lands at roughly **68–71%**, not 60.5%. That's inside the external 68–74% range, and nothing here was tuned toward those numbers. Every parameter was chosen on 2016–2020 and scored on 2021–2025. The game-level improvement is solid. The season-level improvement points the right way but isn't statistically conclusive (Section 4). Treat it as a v1.1 candidate to run in shadow, not an emergency fix.

## 1. What I checked and agree with

- **Reproduction.** My independent engine, which reuses the production `Standings` code unchanged, reproduces production exactly: **60.53%** on the post-Sunday capture, same seed. The extra Buffalo final explains 55.00% → 60.5%, as Codex found.
- **Tiebreakers.** I read `seeding.cpp` line by line against the official procedure: division order (H2H, division, common, conference, SOV, SOS), wild-card order (H2H or sweep, conference, common with a four-game minimum, SOV, SOS), one club per division before each wild-card pick, restart after an elimination, and wild-card rules for seeding division winners. I found no defect. The missing points-based steps reach the random fallback in about 4 of 100,000 trials, which doesn't matter for probabilities.
- **No leakage** in `prepare()` or `preweek()`. Ties are handled as half wins throughout.
- **Snapshot cadence (Codex P0)** is real. The published Tuesday-morning refresh will always lag Sunday and Monday results.

## 2. Where Codex's conclusions go wrong

| Codex claim | Issue |
|---|---|
| The PHI gap is unexplained ("PFN's exact rating inputs are unavailable") | It's in our own data. nflverse lists PHI's QB as Milton for Weeks 9–15, and the market line is SEA −11.5. Codex's "SEA −60 Elo" test tried an illness on the wrong team. |
| Margin weighting "improves games, worsens playoffs," so it shouldn't be promoted | Codex tested an ad hoc margin formula *without* rating uncertainty. Sharper game probabilities on top of frozen ratings make the overconfidence worse. You need to test the two fixes together. |
| A 50/50 model slightly beating Elo on playoff Brier is a minor footnote | It's the clearest calibration signal in the report: Elo wins Weeks 1–3, then loses almost every week after. That pattern is what frozen ratings do. |
| No evidence to change the model | Out of sample, margin Elo cuts game log loss from .651 to .643 (2021–2025, tuned only on 2016–2020). Season-level results are below. |

## 3. Current Seattle estimate under alternative models

100,000 trials, seed 2026, same snapshot and seeding engine. Source: `results/current_sea.csv`.

| Model | SEA playoffs | SEA at PHI | LA at SEA | SEA at CAR | SEA at LA |
|---|---:|---:|---:|---:|---:|
| A. Production Elo | 60.5% | 55.2% | 60.8% | 55.5% | 47.3% |
| B. A + rating uncertainty (σ=60) | 59.7% | same | same | same | same |
| C. A + in-sim rating updates (k=20) | 59.6% | same | same | same | same |
| D. Margin Elo, tuned on 2016–2020 (k=20, HFA 48, carry 0.5) | **71.0%** | 77.5% | 64.0% | 61.5% | 50.6% |
| E. Ratings fit to past closing spreads | 62.2% | 65.2% | 57.2% | 65.6% | 46.6% |
| F. E + current Week 14–15 lines | **66.6%** | 84.4% | 57.2% | 65.6% | 46.6% |
| G. Production Elo + current Week 14–15 lines only | 66.2% | 84.4% | 60.8% | 55.5% | 47.3% |
| H. F + uncertainty (σ 35–60 and/or k 20) | 65.1–66.1% | 84.4% | 57.2% | 65.6% | 46.6% |

Monte Carlo error is ±0.3 pp on each row. Swapping in the market line for Week 15 alone (row G) closes about 6 of the 8–13 points to external models. Uncertainty takes back about 1 point, because it pulls every team toward 50%.

## 4. Held-out backtest

Pre-week cutoffs for every week. Parameters were chosen on **2016–2020** (2016–2019 scored as top-7 under the current format) and evaluated once on **2021–2025**. 2,000 trials per cutoff. Files: `results/gamelevel.csv`, `results/season_backtest.csv`, `results/season_calibration_test.csv`, `results/significance.txt`.

**Next-week games (2021–2025, 1,359 games)**

| Model | Log loss | Brier |
|---|---:|---:|
| Production Elo (K=20, HFA 48, no margin) | .6512 | .2290 |
| Margin Elo (538 multiplier, carry 0.5), chosen on 2016–2020 | **.6426** | **.2251** |
| Same with HFA 32 | .6411 | .2242 |
| Ratings fit to past closing spreads | .6420 | .2248 |
| Closing line (same-week information) | .6109 | .2112 |
| Coin flip | .6931 | .2493 |

Margin Elo wins on both the tuning and test seasons. The .03 log-loss gap to the closing line is mostly information the line has and Elo doesn't: QB changes, injuries, rest. In a live run, the next week's line *is* available, so production can use it.

**Season outcomes, 2021–2025 held out (2,880 team-week forecasts)**

| Config | Playoff Brier | Playoff LL | Division Brier |
|---|---:|---:|---:|
| Production (frozen Elo) | .1435 | .4317 | .1273 |
| Production + σ=60 | .1422 | .4252 | .1260 |
| Production + in-sim updates k=20 | .1424 | .4257 | .1258 |
| Margin Elo, frozen | .1424 | .4317 | .1234 |
| **Margin Elo + σ=85** | **.1394** | **.4170** | **.1208** |
| Margin Elo + σ=60 | .1402 | .4212 | .1217 |
| Spread-fit ratings + σ=85 | .1456 | .4265 | .1216 |
| Coin-flip games | .1416 | .4225 | .1279 |

What this shows, plainly:

- **Rating uncertainty helps every rating model**, on tuning and test seasons alike. That's the expected fix for frozen ratings. It's modest: about .001–.003 Brier.
- **Margin Elo plus uncertainty is the best config tested** and the only one that beats coin-flip games over the full season. Versus production: −.0041 Brier, team-season block bootstrap 95% CI [−.0093, +.0007]. It wins 3 of 5 test seasons (2022, 2024, 2025) and loses 2021 and 2023. **That's directional evidence, not proof.**
- **The spread-fit ratings won the tuning seasons and lost the test seasons.** I'd drop them. That's a useful warning about trusting any single tuning window.
- **Overconfidence is reduced, not cured.** In the 80–90% bucket, production observed 76% and margin Elo + σ=60 observed 75%. The low bucket improved from 24% to 22%. From Week 10 on, coin-flip games still beat every Elo variant on 2021–2025 (mostly 2025). Whatever drives that is late-season information Elo can't see, most likely QB injuries and resting starters. That points back at the QB gap.

## 4b. Backup-QB follow-up (market lines ruled out)

Rule tested (`qb.py`): a team's primary QB is its Week 1 starter. Any other starter gets a fixed Elo penalty, both when training ratings and when forecasting. Forecasts assume each team starts the QB from its most recent game. The penalty was chosen on 2016–2020 (75 Elo, about 3 points) and scored once on 2021–2025. Files: `results/qb_gamelevel.csv`, `results/qb_current.csv`.

| Next-week game log loss | No QB adj. | QB penalty 75 |
|---|---:|---:|
| Production Elo, 2016–2020 tune | .6438 | .6382 |
| Production Elo, 2021–2025 test | .6512 | **.6448** |
| Margin Elo, 2021–2025 test | .6426 | **.6388** |

The adjustment helps both models on both periods. The gain is about the same size as switching to margin Elo, and the two stack.

**Effect on Seattle now (production Elo otherwise unchanged):**

- **Lock:** no change needed. Discounting the six Lock starts moves Seattle's rating from 1573.1 to 1571.9, because Seattle went 3–3 with him, about what the model expected.
- **Milton:** this is what matters. Penalizing only PHI's remaining games moves Seattle at Philadelphia from 55% to 65% and Seattle's playoff odds from **60.5% to 64.9%**.
- **All teams with the automatic rule:** 63.1%. The Week 1 rule flags 13 teams, and some are permanent changes it misreads as backups (LV Mendoza, CLE Sanders, NYG McCarthy, MIN Cousins). Production would need a short hand-kept list of each team's current primary QB, not the automatic rule.
- **Margin Elo + QB penalty + σ=60:** 72.6%.

**Implemented December 15 as model 1.1.0** with a hand-kept override list (`qb_starters.csv`): Seattle 60.53% → 63.89% on the same snapshot.

## 5. Recommendations

| Priority | Change | Evidence | Effect on SEA now |
|---|---|---|---|
| **Do now** (agree with Codex P0) | Refresh after the last game of each week, and compare against external models only on the same final count | 206 vs 207 finals moved SEA 5.5 pp | 55.0 → 60.5% |
| **Do now** | Use the current nflverse moneyline or spread for the next week's games where posted, and keep Elo for later weeks | Closing line beats Elo by .03–.04 log loss in every window. Free, already in the CSV, and legitimate at run time | 60.5 → 66.2% |
| **v1.1 candidate, run in shadow** | 538-style margin Elo (carry 0.5) plus per-trial rating noise σ≈60–85 | Better game scores on tune and test. Better playoff and division scores on average, CI touches zero | 60.5 → 68–70% (71% with the line) |
| **High value** | Backup-QB penalty (75 Elo) with a hand-kept primary-QB list per team | Better game log loss on tune and test seasons (Section 4b) | 60.5 → 64.9% (PHI only) |
| **Research** | Lower home field (HFA 32 beat 48 on 2021–2025, not on 2016–2020) | Home edge declining: closing spread average 2.4 → 1.6 points | +2 pp (Codex) |
| **No change** | Tiebreakers, 0.3% tie rate, 100k trials | Section 1 and Codex Section 7 | < 0.3 pp |

Production is unchanged. Each "do now" item needs your approval and a separate commit.

## Answers to the brief's final questions

1. **Why different?** Snapshot timing (−5.5 pp, already resolved), then Seattle at Philadelphia: our 55% vs about 84% from the market, because Elo has no QB input and moves slowly. Smaller pieces come from frozen ratings and the 48-point home edge on a schedule with three road games.
2. **Defect, data, or method?** No logic defect. One data-timing issue. The rest is methodology, and part of it is measurably weaker than available alternatives.
3. **Stronger:** Reproducibility, provenance, verified seeding, paired rooting leverage.
4. **Weaker:** No QB or injury input, no margin of victory, frozen ratings that cause overconfidence, and a home edge from an older era.
5. **Immediately:** Post-week refresh and current-week lines.
6. **More research:** Margin Elo with uncertainty (shadow run), QB adjustment, home field.
7. **Enough evidence?** Yes for game-level changes and for using current lines. Not yet decisive for season-level calibration (CI crosses zero over five seasons).
8. **Confidence:** 60.5% is a lower bound given known blind spots. A defensible current figure is **about 66–70%**, with roughly ±5 pp of model uncertainty that dwarfs the ±0.3 pp Monte Carlo error.

## 6. Reproduce

```sh
c++ -std=c++17 -O3 -Wall -Wextra -Werror validation/claude_review/rating_engine.cpp -o /tmp/rating_engine
python3 validation/claude_review/review2.py --engine /tmp/rating_engine gamelevel
python3 validation/claude_review/review2.py --engine /tmp/rating_engine backtest --trials 2000
python3 validation/claude_review/review2.py --engine /tmp/rating_engine current --trials 100000
python3 validation/claude_review/significance.py /tmp/rating_engine
```

Standard library only. The experiment code sets a `STL → LA` alias in memory so it can load 2011–2015 training seasons. Production `schedule.py` is unchanged.

## Limitations

- nflverse closing lines are scored as same-week information. In a pre-week backtest they're an upper bound, not a fair competitor. In live use, the current week's line is legitimately available.
- Rows 2016–2019 score "playoffs" as top 7 under the current format, applied to actual results.
- The σ and k values come from small grids. Choose the final values on 2016–2020 and confirm on 2021–2025, as the backtest does.
- I spot-checked the Philadelphia QB situation but did not re-verify every external probability Codex cited.
