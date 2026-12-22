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

Choose **Show game picks** to open the grid. **Hide game picks** collapses it while keeping your selections and their effect on the summary. Click a matchup for a win by the row team, then a loss, a tie, or a reset. Results follow both teams across conferences. Records include confirmed results and picks. Undo reverses the last edit, including Clear picks. The selected team's summary and the conference grid update together. Weekly rooting cards and shared links retain the original snapshot. Picks last until reload.

The embedded worker runs 20,000 seasons using the snapshot probabilities and the seeding rules in `scenario.js`. The playoff change column compares against a matching 20,000-season run without picks, so it can differ slightly from subtracting the original dashboard projection. The browser and native engines use independent random streams. Keep the browser rules aligned with `seeding.cpp` and run the historical tests with Node.js installed when changing them.

## Hosted dashboard

The [GitHub Pages dashboard](https://highspeedhomer.github.io/nfl-playoff-simulator/) updates Tuesdays at 8:07 a.m. Pacific on GitHub-hosted runners. It also rebuilds when the dashboard or simulation code changes on `main`. Run **Publish playoff dashboard** from the repository’s Actions tab for an on-demand update. Choose a team and week and select **Share** to copy a direct link. Completed weeks fall back to the first week with unsettled games.

The workflow captures public NFL results, validates the schedule and seeds, and publishes the static HTML only after verification. Offseason runs leave the last regular-season dashboard online. After 60 days without repository activity, GitHub may disable scheduled workflows on public repositories. If that happens during the offseason, enable the workflow from the Actions tab before the next season. [GitHub schedule behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## Local refresh

```sh
.venv/bin/python refresh_dashboard.py
```

The local command replaces `outputs/playoff_dashboard.html` only after validation and records the source snapshot and dashboard checksum in `outputs/dashboard_refresh.json`. Reload an already-open local tab to see the result. The hosted site updates independently.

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

Elo trains on the five prior regular seasons and confirmed games in the target season. It uses K=20, 48 Elo points for home field at non-neutral venues, and 33% offseason regression toward 1500. Ratings are fixed within a run.

### Starting quarterbacks

A team starting a QB other than its primary starter plays 75 Elo points (about 3 points on the spread) weaker. The penalty applies when ratings are trained, so a backup's results don't drag down the team's underlying rating, and when games are forecast. The value was chosen on 2016–2020 and checked once on 2021–2025, where it improved next-week log loss from .6512 to .6448 ([validation](validation/claude_review/SECOND_OPINION.md)).

A team's primary QB is whoever started its first game of the season, unless [qb_starters.csv](qb_starters.csv) says otherwise. For an unplayed game the projected starter is, in order: `expected_starter` from that file, the starter nflverse lists for the game (live snapshots only), then the team's most recent starter. Historical `--preweek` replays skip the nflverse listing to avoid hindsight. The guide, `run.json` and the dashboard list every team projected to start a non-primary QB.

Update `qb_starters.csv` when a team changes its starter for good (a trade, a benching, a fill-in who becomes the starter). Add a row with the season, team, first week of the change and the new primary QB's name exactly as nflverse spells it. Use `expected_starter` to force a projected starter that nflverse hasn't listed yet, such as a QB ruled out midweek. A misspelled primary QB fails the run. Pass `--qb-penalty 0` to `simulator.py` or `dashboard.py` to reproduce model 1.0.0. A future game has a 0.3% tie rate and Elo supplies the win split among the remaining 99.7%. League-wide outcomes are independent conditional on the current ratings.

The seeding engine applies the division and wild-card procedures through strength of schedule. It uses a repeatable random ordering on unresolved ties. Tiebreakers based on points and touchdowns, injuries, and in-game probabilities are future work. The backtest validates historical seeding. Elo calibration and exact clinching are separate work. [Official NFL tiebreaking rules](https://www.nfl.com/standings/tie-breaking-procedures)

For each guide game, the model forces an away win, tie, and home win on the same draws for every other game. The two wins define the playoff leverage gap. The report gives a rooting pick when the approximate 95% lower bound on that gap reaches 0.50 percentage points. The margin measures simulation sampling error. The model has additional uncertainty from its input probabilities and tiebreak assumptions.
