# Project status

## December 21, 2026 · Collapsible game picker

- The grid starts closed. Show game picks and Hide game picks preserve the current selections, count and summary odds until reload.
- Repeated the combined-picks test command below. All 18 tests passed. Headless Chrome verified keyboard opening, desktop and mobile toggling, retained results and resetting the count. Check the deployed toggle after GitHub Pages updates.

## December 21, 2026 · Combined game picks

- Added an offline conference grid and embedded simulation worker. Picks cover every unsettled game and stay in memory across team changes. The weekly guide and shared links remain snapshot-based.
- Built `outputs/playoff_scenarios.html` using the README dashboard command with `snapshot=data/raw/dashboard/2026/20261221T215053418921Z` and the alternate output path. The capture has 223 finals and 49 unsettled games.
- Ran `NFL_TEST_SCHEDULE="$snapshot/games.csv" .venv/bin/python -m unittest discover -s tests` with Node installed. All 18 tests passed, including browser engine parity for 70 historical seeds. Headless Chrome checked both teams, win/loss/tie/reset, cross-conference picks, undo, clear and mobile overflow.
- The browser uses 20,000 paired trials and random fallback after strength of schedule. Its odds can differ slightly from the native snapshot due to sampling. Check both engines whenever changing tiebreakers. Refresh the capture before using these numbers for later games.

## December 15, 2026 · Model 1.1.0: starting-QB adjustment

- Projections now account for who is starting at QB. A team starting a non-primary QB plays 75 Elo points weaker, in both rating updates and forecasts. Primary QBs default to each team's Week 1 starter, with permanent changes kept in `qb_starters.csv` (2026: ATL Penix, NYG McCarthy from Week 7, MIN Cousins from Week 10, LV Mendoza from Week 10). The ATL row matters because Rush and Tagovailoa started Weeks 1–2 before Penix started ten straight.
- Evidence: the penalty was chosen on 2016–2020 and scored on 2021–2025. Next-week log loss improved from .6512 to .6448 and Brier from .2290 to .2260, using last-known starters only, with no hindsight. The production `prepare()` reproduces those numbers exactly. Details in [the second-opinion review](validation/claude_review/SECOND_OPINION.md).
- On the December 14 post-Sunday capture (207 finals, seed 2026, 100,000 trials), Seattle moves from 60.53% to **63.89%**. Seattle at Philadelphia goes from 55.2% to 65.4% because PHI is projected to start Joe Milton III. `--qb-penalty 0` still reproduces 60.53% exactly. The Giants rise from 61.4% to 67.1% because McCarthy is now treated as their primary QB, not a backup.
- Ten teams are currently projected to start a non-primary QB: ARI, ATL, BAL, CLE, IND, MIA, NE, NO, PHI, PIT. CLE (Sanders), IND (Richardson) and ARI (Slovis) are unconfirmed and should be checked against injury reports before relying on them.
- 17 Python tests (5 new QB tests, including a leakage check), the 70-of-70 seeding backtest, and both native test suites pass. The workflow now republishes when `qb_starters.csv` changes. The Codex and Claude validation scripts pin `qb_penalty=0` so their published 1.0.0 figures still reproduce.
- Not yet published. The hosted dashboard picks this up on the next push to `main` or the Tuesday refresh.

## Shareable rooting guides

- Added **Share** to copy a public dashboard link carrying only the selected team and week. The receiver opens the same selection if that week still has unsettled games. A completed week opens the earliest available week with an explanatory notice.
- Tested link loading, team and week changes, clipboard success and rejection, invalid team fallback, and layout at 390 pixels in Chrome. A local HTML copy also generates the public URL, so share links stay usable outside this Mac.

## Public dashboard and hosted refresh

- Published the neutral dashboard to [GitHub Pages](https://highspeedhomer.github.io/nfl-playoff-simulator/) and pushed the source to the [public GitHub repository](https://github.com/Highspeedhomer/nfl-playoff-simulator). The palette uses charcoal, ivory, and stone, with color reserved for outcome changes and status cues.
- GitHub Actions runs the refresh at 8:07 a.m. Pacific every Tuesday and on changes to the dashboard or model. It publishes only the validated HTML and retains the last successful deployment when a run fails or the season is paused. The workflow runs on GitHub-hosted workers with the Mac off. The earlier local Codex schedule is paused.
- The first [hosted deployment](https://github.com/Highspeedhomer/nfl-playoff-simulator/actions/runs/49211049897) passed for 32 teams and 66 unsettled games with 100,000 simulations at the December 13, 2026, 8:16 p.m. Pacific cutoff. The public HTTPS page returned the expected output and neutral CSS. GitHub can disable public scheduled workflows after 60 days of inactivity, so an offseason restart may be required. [GitHub scheduling behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## Weekly dashboard refresh

- Initially activated the local Codex automation **Weekly NFL playoff dashboard refresh** for Tuesdays at 8:00 a.m. Pacific. Its first scheduled run is December 15, 2026. It continues for future seasons and leaves the final dashboard in place during the offseason.
- `.venv/bin/python refresh_dashboard.py` captures the public feeds, verifies the snapshot, and reruns 100,000 seasons for all 32 teams. It serializes refreshes, preserves the last valid HTML on a validation failure, and records source and output checksums. The automation runs on this Mac and needs internet access.
- The first on-demand refresh succeeded on December 13 at 8:10:37 p.m. PST with 206 confirmed finals and 66 unsettled games. Verified the published HTML checksum, embedded cutoff, 32 teams, and all 18 compressed source pages against the capture manifest. All 12 Python tests passed, including preserving the prior HTML when simulation validation fails and pausing after the regular season.

## Interactive dashboard

- Added `outputs/playoff_dashboard.html`, a standalone offline dashboard with team and week selectors, a seed distribution, conditional playoff and division odds, and a rooting-picks filter. The initial artifact uses the validated December 13, 7:54 p.m. PST snapshot and covers all 32 teams and all 66 unsettled games in Weeks 14–18.
- The engine now aggregates all-team paired scenario counts in one pass. With 100,000 trials and seed 2026, it took 52.31 seconds wall time to generate the league-wide counts. The new baseline matched the previous 32-team CSV exactly, and all 18 previously published Seahawks scenarios matched on conditional playoff and division odds, gaps, margins, and picks.
- Nine Python tests and the native seeding tests passed. Chrome verified the team selector, week selector, game filter, outcome metric switch, and the 390-pixel mobile layout. Dashboard generation is documented in [README.md](README.md).
- Weeks are selectable when the archived snapshot includes unsettled games. Completed games contribute to the baseline standings. A new verified capture and HTML export update the dashboard.

## December 13, 2026

V1 now captures an NFL-verified schedule, validates it, replays archived cutoffs, and generates a team-selectable rooting guide. The import arrived as an extracted archive, so local Git tracking was initialized in this directory.

- **Environment.** Verified macOS arm64 with Python 3.9.6 in `.venv` and Apple Clang 21.0.0. The current implementation has zero third-party Python dependencies. The sandbox initially blocked DNS for public feed downloads. The authorized network calls completed the capture.
- **Integration.** Replaced the provisional R bridge with a C++17 seeding engine and kept data ingestion, Elo, orchestration, and reporting in Python. Reviewed the upstream `nfl_standings()` contract and official NFL procedures. The shipped bridge’s call matches upstream source, but R and an installed `nflseedR` were absent, so no installed-package API check was performed. The production path uses the verified native engine. [nflseedR upstream source](https://github.com/nflverse/nflseedR/blob/master/R/standings.R) · [Official NFL tiebreaking procedures](https://www.nfl.com/standings/tie-breaking-procedures)
- **Validation.** Eight Python tests and the native seeding unit tests passed. The historical backtest matched all 70 playoff seeds from 2021–2025 with no random fallback in those five historical standings. The 2022 Buffalo–Cincinnati cancellation leaves both teams with 16 games and is handled by exact percentage comparisons. Historical fixtures came from the independent postseason seed tables. [2021 seeds](https://en.wikipedia.org/wiki/2021%E2%80%9322_NFL_playoffs#Participants) · [2022 seeds](https://en.wikipedia.org/wiki/2022%E2%80%9323_NFL_playoffs#Participants) · [2023 seeds](https://en.wikipedia.org/wiki/2023%E2%80%9324_NFL_playoffs#Participants) · [2024 seeds](https://en.wikipedia.org/wiki/2024%E2%80%9325_NFL_playoffs#Participants) · [2025 seeds](https://en.wikipedia.org/wiki/2025%E2%80%9326_NFL_playoffs#Participants)
- **First real run.** A 1,000-season smoke test passed in 0.23 seconds. The 100,000-season run used seed 2026 and took 16.51 seconds inside the simulator, or 16.58 seconds wall time. The last refresh captured December 13 at 7:54:48 p.m. PST and fixed 206 league finals. Seattle was 8–5 after its 38–10 win over the Giants. Buffalo at Green Bay was still in progress. The model simulated it using pregame probabilities, including it alongside the 65 other unsettled games. [NFL Week 14 scoreboard](https://www.nfl.com/schedules/2026/by-week/week-14)
- **Projection.** Seattle reached the playoffs in 55.00% of baseline trials and won the division in 0 of 100,000 trials. Seed probabilities were 2.05% at No. 5, 12.23% at No. 6, and 40.72% at No. 7. The expected final record was 10.19 wins, 6.80 losses, and 0.01 ties. All per-trial conference and division invariants passed. Verified league and seed totals across all 32 teams, plus all 18 guide rows and their three outcome distributions. The random fallback appeared in 0 baseline trials and 72 trials with at least one forced outcome.
- **Artifacts.** The guide and four CSVs are in `outputs/2026-12-13-SEA/`. The run manifest is `outputs/2026-12-13-SEA/run.json`. The source CSV, raw NFL pages, and verified snapshot are in `data/raw/2026-12-13-final-check/`. Generated data, artifacts, and the environment are ignored by Git.

## Reproduce the run

```sh
.venv/bin/python simulator.py --season 2026 \
  --schedule-csv data/raw/2026-12-13-final-check/games.csv \
  --snapshot data/raw/2026-12-13-final-check/snapshot.json \
  --team SEA --seed 2026 --sims 100000 --out outputs/2026-12-13-SEA
```

Setup and validation commands are in [README.md](README.md). A separate 50-trial Dallas replay verified the non-SEA CLI path and the historical pre-week cutoff.

## Known limits and next work

- Elo parameters still need out-of-sample calibration. Historical bracket agreement validates seeding on those actual outcomes. Forecast accuracy needs a separate backtest.
- The game-result model applies tiebreaks through strength of schedule. Point and touchdown rules require additional inputs and validation. Seeded fallback prevents exact clinching claims.
- A captured cutoff preserves the game states observed during the short fetch window. For past midweek cutoffs, an archived capture is required. Historical pre-week reconstruction uses the schedule supplied and cannot recover earlier flex decisions or reconstruct pre-cancellation 2022 scenarios.
- Next is the rolling 2021–2025 Brier score, log loss, and reliability evaluation against a simple baseline. Compare results from a fresh capture after the remaining official Week 14 finals arrive.

## December 14, 2026 model validation

- Reproduced the archived Seattle estimate of 55.00% and ran an independently verified capture with all 14 Sunday-or-earlier Week 14 games final. Seattle reached 60.53% in that capture. Adding Buffalo's final to the archived schedule gave 60.52%, and substituting the four earlier PFN Seattle matchup odds gave 67.54%. [Validation report](MODEL_VALIDATION.md)
- Validated all 70 historical playoff seeds for 2021–2025 and added tiebreaker fixtures under the validation directory. The pre-week forecast backtest showed stronger game scores for faster and margin-weighted Elo and weaker playoff scores for both. The review driver, provenance, calibration data and reproduction commands accompany the report. Production code and published outputs were left in place. [Source and results](validation/)
