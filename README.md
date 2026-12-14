# NFL Playoff Simulator

Simulate the end of an NFL regular season, seed qualifiers in both conferences, and estimate which individual game outcomes help your team. The weekly guide defaults to Seattle. The seeding backtest covers the seven-seed format from 2021 onward.

## Setup

The tested environment is macOS arm64, Python 3.9.6, and Apple Clang 21.0.0. Python uses the standard library. The standings engine builds with a C++17 compiler. On macOS the Xcode command-line tools provide `c++`. The system needs the IANA timezone rules for New York and Los Angeles.

```sh
python3 -m venv .venv
c++ -std=c++17 -O3 -Wall -Wextra -Werror seeding.cpp -o .venv/bin/nfl-seeding
```

## Capture and simulate

```sh
snapshot=data/raw/2026-example-capture
.venv/bin/python schedule.py --season 2026 --out "$snapshot"
.venv/bin/python simulator.py --season 2026 --schedule-csv "$snapshot/games.csv" \
  --snapshot "$snapshot/snapshot.json" --team SEA --seed 2026 --sims 100000 \
  --out outputs/2026-12-13-SEA
```

Use a new capture directory for each refresh. A capture archives the nflverse schedule and the NFL’s weekly game cards. The manifest records the capture cutoff, source timestamps and hashes, and per-game status. NFL.com confirms finals, and overlapping nflverse scores must agree. Use the archived CSV and manifest together to reproduce a run. Network access is needed for captures. Replays use local files.

A game in progress retains its full-game pregame probability. Its partial score stays out of training and fixed results. When an official kickoff is still to be determined, the guide displays TBD. The guide defaults to the next two weeks with unsettled games. Use `--guide-weeks 1` for just the first week. Pass `--team` with an nflverse franchise abbreviation for another team, including `LA` for the Rams.

For a historical pre-week reconstruction, replace `--snapshot ...` with `--preweek 14` (the older option spelling `--week 14` also works). The cutoff is one second before that week’s first kickoff in the supplied schedule. The replay admits only prior-week finals and models every game in the selected week and thereafter. A reconstructed snapshot reflects the archived schedule you supply, which may include later flexing or schedule revisions. Use a contemporaneous capture for an exact midweek replay.

## Interactive dashboard

Generate a standalone HTML file from a verified snapshot.

```sh
.venv/bin/python dashboard.py --season 2026 --schedule-csv "$snapshot/games.csv" \
  --snapshot "$snapshot/snapshot.json" --seed 2026 --sims 100000 \
  --out outputs/playoff_dashboard.html
open outputs/playoff_dashboard.html
```

The dashboard opens directly in a browser and works offline. Select any of the 32 teams and any week with unsettled games in the snapshot. It shows baseline playoff, division, and seed odds, plus each game's rooting pick and the selected team's playoff or division odds after an away win, tie, or home win. Game odds are modeled at the displayed cutoff. Capture a fresh snapshot and rerun the command to update them.

## Weekly refresh

The local Codex automation **Weekly NFL playoff dashboard refresh** runs Tuesdays at 8:00 a.m. Pacific, after the usual Monday night games. The same command also runs on demand.

```sh
.venv/bin/python refresh_dashboard.py
```

The job requires this Mac, the local Codex scheduler, and internet access to NFL.com and nflverse. It keeps using the same `outputs/playoff_dashboard.html` path. Reload an already-open browser tab to read the current file. Each successful refresh archives the source snapshot and records its cutoff and dashboard checksum in `outputs/dashboard_refresh.json`. The HTML changes only after the new scores and simulation outputs pass validation.

After all regular-season games are confirmed, the job keeps the final dashboard through the offseason. It switches to the new season in September. Successful runs and offseason pauses are silent. Failed refreshes are surfaced by the local schedule.

## Outputs

- `rooting_guide.md` gives Pacific kickoff times, the target’s baseline odds and final-record distribution, and the playoff impact of each game outcome.
- `rooting.csv` adds the target’s conditional division and seed odds, changes versus baseline, paired sample sizes, and Monte Carlo margins. Probabilities are proportions and changes are percentage points.
- `all_team_odds.csv`, `seeds.csv` and `final_records.csv` give baseline distributions. Seed 0 indicates missing the playoffs.
- `run.json` records the model version, seed, cutoff, source timestamps, checksums, runtime, and how frequently the engine used its random fallback.

## Validate

```sh
.venv/bin/python simulator.py --season 2026 --schedule-csv "$snapshot/games.csv" --backtest
NFL_TEST_SCHEDULE="$snapshot/games.csv" .venv/bin/python -m unittest discover -s tests -v
c++ -std=c++17 -O2 -Wall -Wextra -Werror tests/test_seeding.cpp -o .venv/bin/test-nfl-seeding
.venv/bin/test-nfl-seeding
```

The completed-season backtest uses regular-season outcomes and independently recorded playoff brackets. It expects all 14 seeds each year and fails if even one differs. The canceled Buffalo–Cincinnati game reduced both teams’ 2022 schedule to 16 games. The engine compares win percentages accordingly. The 2022 exceptional postseason hosting rules are outside the regular-season seeding model. [NFL cancellation and resolution](https://www.nfl.com/news/nfl-owners-approve-resolution-to-adjust-afc-postseason-including-potential-neutr)

## Model

Elo trains on the five prior regular seasons and confirmed games in the target season. It uses K=20, 48 Elo points for home field at non-neutral venues, and 33% offseason regression toward 1500. Ratings are fixed within a run. A future game has a 0.3% tie rate and Elo supplies the win split among the remaining 99.7%. League-wide outcomes are independent conditional on the current ratings.

The seeding engine applies the division and wild-card procedures through strength of schedule. It uses a repeatable random ordering on unresolved ties. Tiebreakers based on points and touchdowns, injuries, and in-game probabilities are future work. The backtest validates historical seeding. Elo calibration and exact clinching are separate work. [Official NFL tiebreaking rules](https://www.nfl.com/standings/tie-breaking-procedures)

For each guide game, the model forces an away win, tie, and home win on the same draws for every other game. The two wins define the playoff leverage gap. The report gives a rooting pick when the approximate 95% lower bound on that gap reaches 0.50 percentage points. The margin measures simulation sampling error. The model has additional uncertainty from its input probabilities and tiebreak assumptions.
