# Seahawks playoff simulator validation

December 14, 2026 · 2026 Week 14 through Sunday night · Model 1.0.0 · Source revision `8a41ca9`

## 1. Executive summary

The simulator estimates Seattle's playoff chance at **60.53%** on a fresh, NFL-verified capture at **2:25 p.m. Pacific on December 14**. The capture contains 207 finals and 65 unsettled games, with Monday's Pittsburgh–Jacksonville game still scheduled. An auditable reconstruction using the original schedule order gives **60.52%**. The league results, historical training rows, and same-model forecast agree across those comparisons within simulation precision. The archived Sunday run reproduces **55.00%** exactly. Buffalo's 40–37 win over Green Bay explains the **5.52-point** increase in the reconstruction, about **4.78 points** from fixing the outcome and **0.74 points** from the Elo update. [NFL Week 14 scoreboard](https://www.nfl.com/schedules/2026/by-week/week-14) · [Run metadata](validation/results/snapshot.json) · [Sensitivity results](validation/results/sensitivity.csv)

On the reconstructed post-Sunday state, the four verified Seattle matchup inputs from PFN's **earlier** run lift our estimate to **67.54%**. The Philadelphia matchup alone moves it by **5.58 points**. Two additional PFN Rams inputs reduce that hybrid to **67.31%**. PFN's separately timestamped post-Sunday page shows **74%**, leaving **6.69 points** unexplained by the six substitutions. PFN's complete contemporaneous input set is unavailable, so the residual also includes the difference between PFN's early and late runs. [PFN early Seattle inputs](https://www.profootballnetwork.com/seahawks-playoff-scenarios-week-14-2026/) · [PFN early Rams inputs](https://www.profootballnetwork.com/nfc-wild-card-playoff-scenarios-week-14-2026/) · [PFN post-Sunday page](https://www.profootballnetwork.com/nfl-hq/playoff-scenarios/seattle-seahawks)

Historical seeding matched **70 of 70** actual seeds. Forecast quality is mixed. Elo beat simple game baselines and trailed the no-vig moneyline benchmark. Equal game odds applied to the same standings and seeding engine slightly beat Elo on pooled playoff Brier and log loss. Both candidate Elo changes improved game scores and worsened playoff scores. Keep the production model for this review. Use the verified post-Sunday capture for this comparison and prioritize better forecast validation before approving a model change. [Historical metrics](validation/results/historical_metrics.csv)

## 2. Existing model and data lineage

| Stage | Implementation and assumptions |
|---|---|
| Ingestion | Fetches the mutable nflverse schedule and 18 official NFL weekly pages, archives source timestamps and hashes, and bounds elapsed capture time to five minutes. nflverse supplies schedules, venue type and historical regular-season scores. NFL game cards confirm current final status and score. Overlapping nflverse scores must agree. [Capture](schedule.py#L203) · [Card checks](schedule.py#L134) |
| Validation and remaining schedule | Verifies IDs, team game counts, divisional home/away round-robin, venue types and franchise aliases. The 2022 BUF–CIN cancellation is explicitly excluded. The manifest must match the CSV hash, season and exact game ID set. Every unconfirmed regular-season game remains in the simulation, including an in-progress game, which uses pregame odds. [Schedule checks](schedule.py#L65) · [Snapshot reader](simulator.py#L84) |
| Ratings | All teams start at 1500 five seasons back. Chronological W/L/T outcomes update both teams by equal and opposite K=20 times result minus expectation. A tie is 0.5. Each offseason carries 67% of the deviation from average forward. Opponent strength enters the expected outcome and hence the surprise from a result. Older games exert less influence through accumulated updates and offseason shrinkage. [Elo implementation](simulator.py#L32) |
| Game probabilities | Venue-adjusted Elo difference enters a base-10 logistic with scale 400 and a fixed 48 Elo home bonus, zero at neutral sites. Game forecasts use frozen ratings. A tie gets 0.3%, with the remaining 99.7% split according to Elo. Features are result, opponent, venue and chronology. Score margin, EPA, QB, injuries, rest, travel, market lines and resting starters have no dedicated input. [Probability function](simulator.py#L32) · [Outcome sampling](seeding.cpp#L257) |
| Simulation and reporting | Default 100,000 seasons and seed 2026. Native C++ uses `mt19937_64` and one shuffled ordering per trial for unresolved ties. Independent future outcomes share a common schedule and fixed pre-simulation strengths. The rooting analysis forces each of three outcomes on the same other draws and reports paired uncertainty. CLI validates every seed vector and writes provenance plus CSVs. The dashboard uses an all-team aggregate of the same engine. [Engine request](simulator.py#L118) · [Rooting guide](simulator.py#L220) · [Dashboard entry](dashboard.py#L106) |
| Refresh | GitHub Pages is scheduled Tuesday at 8:07 a.m. Pacific and supports manual runs. Local refresh validates before replacing the HTML and records checksums. The output displays its cutoff. A refresh cadence can leave a valid published snapshot behind the latest standings. [Workflow](.github/workflows/dashboard.yml#L3) · [Local refresh](refresh_dashboard.py#L48) |

Repository review covered the Python and C++ entry points, dashboard template, workflow, dependency file, tests, ignored snapshot archives and generated outputs, README and project status. The checkout uses the standard library and C++17. Modeling notebooks are absent. The old R bridge is described in project history and has no current production entry point. [README](README.md) · [Project status](PROJECT_STATUS.md)

## 3. External methodology and source verification

The probabilities below were checked December 14, 2026. A displayed publication or update time is recorded where available. Stable timestamps for individual underlying inputs were often unavailable. For provider-specific parameters absent from the linked documentation, the review leaves them unverified. No equivalent multi-season timestamped archive of the proprietary matchup and postseason forecasts was verified.

| Model | Documented method, inputs and cadence | Verified Seattle figure and comparability |
|---|---|---|
| The Athletic | The launch describes Austin Mock's NFL Projection Model and 100,000 simulations. Formula, inputs, home advantage, opponent/recency weights, injury and market treatment, and detailed ties and seeding were unavailable for the 2026 interactive in this review. | **72%** reported by Seattle Sports after all three results, in its Dec. 13 article posted 9:29 p.m. and updated 10:21 p.m. as displayed. The primary interactive was inaccessible, so this is contemporaneous secondary evidence. [Interactive](https://www.nytimes.com/athletic/interactive/nfl-playoff-picture-simulator-2026/team-forecast-projections/) · [Launch coverage](https://sports.yahoo.com/articles/eagles-playoff-chances-nfl-simulation-151149081.html) · [Seattle Sports](https://sports.mynorthwest.com/nfl/seattle-seahawks/where-seattle-seahawks-playoff-chances-stand-after-rout-help-elsewhere) |
| PFN Football Playoff Meter | PFN links its preseason power rankings to FPM forecasts and documents 100,000 simulations in one preseason product and 10,000 in another. The Week 14 run count, feature weights, home field, injuries, markets, game ties, and tiebreaker implementation could not be verified. Published impact grades are useful context, with no verified conversion to the four game probabilities. | **74%** on the primary team page, Dec. 14 at **12:17 a.m. ET**, through Sunday night. **50.6%** before Seattle's game and **59.0%** conditional on a Seattle win are from Dec. 13 at **4:38 p.m. ET**, before the late-window finals. The four matchup inputs are from that earlier run. [Week 14 team page](https://www.profootballnetwork.com/nfl-hq/playoff-scenarios/seattle-seahawks) · [Early run](https://www.profootballnetwork.com/seahawks-playoff-scenarios-week-14-2026/) · [Power rankings](https://www.profootballnetwork.com/2026-nfl-power-rankings-schedule-release/) · [100k publication](https://www.profootballnetwork.com/2026-nfl-playoff-predictions-june/) · [10k publication](https://www.profootballnetwork.com/nfl-season-predictions-team-2026/) |
| NFL Next Gen Stats | AWS-hosted model simulates the remaining season 10,000 times and refreshes after games. Public sources used here establish scenario and seed outputs. The odds page does not specify how tracking, opponent or recency adjustments, venue, QBs, injuries, markets, ties or tiebreaker branches enter the calculation. | **70%** on the league playoff picture showing Seattle 8–5, LA and GB 7–6, and Pittsburgh–Jacksonville unplayed. The team trends page separately displays **68%** with Seattle's final. No exact publication times for those displays were present. [NFL playoff picture](https://www.nfl.com/standings/playoff-picture?mm-view=app) · [Team trends](https://www.nfl.com/stats/ngs/trends/teams/seattle-seahawks) · [Update policy](https://www.nfl.com/stats/ngs/trends) |
| In The Playoffs | Opponent- and venue-adjusted scoring strength with a prior-season rating shrunk toward average. Strength is sampled per season to reflect rating uncertainty. Venue and neutral sites enter game odds, NFL ties are modeled, and the site lists seeding criteria through SOS. It reports no direct QB/injury or market input. 100,000 trials daily at 9 a.m. ET. Exact coefficients and later tie rules are unavailable. | Week 14 value unavailable. The accessible NFL table showed earlier-season records despite its 2026 title, so it could not be matched to the verified cutoff. [Methodology](https://intheplayoffs.com/methodology) · [NFL table](https://intheplayoffs.com/nfl) |
| A to Z Sports | 10,000 simulations, nflverse schedule, results and betting lines credited, and official rules claimed. The precise line usage, strength model, home/recency weights, roster adjustments, tie rates and rules implementation are unverified. | **68%** on the Dec. 14 team page and article widget, with Seattle 8–5. The article text separately says **63%**, and the team-page generic footer says through Week 13. Treat 68% as the verified display with incomplete provenance. The widget reported **79%** Seattle at Philadelphia. Outputs listed nonzero rounded chances under 1% for Seattle's already-eliminated division route, suggesting generic rounding or a snapshot mismatch. [Team page](https://atozsports.com/nfl-playoff-predictor/teams/seahawks/) · [Article and widget](https://atozsports.com/nfl/seattle-seahawks-news/seahawks-playoff-picture-odds-week-14/) |
| Silver Bulletin ELWAY | Weekly rolling opponent-adjusted offense and defense; adjusted yards and QBERT, roster value, documented injuries, rest, travel, weather and variable home field. Home advantage is typically 1–3.5 scoreboard points. Future scores and ratings evolve together, with probabilistic lineup changes and injury risk. Discrete scores with overtime rules support ties. Silver Bulletin reports 20,000 season simulations and approximates some late NFL tiebreakers. No verified direct market blend or equivalent historical calibration score. | Week 14 numerical odds unavailable in the accessible release. The methodology is useful for identifying specific model differences. [ELWAY methodology](https://www.natesilver.net/p/how-our-elway-forecasts-work-methodology) · [Forecast and trial count](https://www.natesilver.net/p/2026-elway-nfl-ratings-projections-playoff-odds) |
| KOOGA | ESPN scores and schedule; no-vig moneylines where posted, otherwise shrunk season scoring margin with 1.6 points at home and zero at neutral sites. Rating noise is added per trial. 10,000 simulations. Detailed injury handling, tie logic and calibration unavailable. | **73%** in the opened Dec. 14 page with 207 finals and 65 games left. The indexed snippet showed **74%**. Use 73% with the page's exact coverage statement. [Forecast and methodology](https://www.koogaprops.com/nfl-playoff-picture) |

## 4. Probability reconciliation and snapshot alignment

The CLI archive at **Dec. 13 7:54:48 p.m. PST** and the local dashboard manifest at **8:28:18 p.m. PST** each contain 206 finals, including Seattle 38–10 over the Giants and San Francisco 27–12 over the Rams. Buffalo–Green Bay was in progress at the CLI cutoff and remained unconfirmed in the local dashboard capture. The independently captured Dec. 14 snapshot agrees with the archive on every other status and score. It confirms 14 of 15 Week 14 games, including Chicago, Detroit, Minnesota, Carolina, Washington and Tampa Bay wins and Philadelphia's loss. All finals and Monday's remaining game are listed in [the score audit](validation/results/week14_finals.csv). The fresh schedule changed game order for eight 2026 rows, so simulation draws were remapped. The archived schedule replay isolates the final without introducing other source revisions. [NFL schedule](https://www.nfl.com/schedules/2026/by-week/week-14) · [Archived run](outputs/2026-12-13-SEA/run.json) · [Dashboard manifest](outputs/dashboard_refresh.json)

Relative to the 60.52% reconstruction, the primary figures are **+7.48 points** for A to Z's 68% display, **+9.48** for NFL.com's 70%, **+12.48** for KOOGA's 73%, and **+13.48** for PFN's 74%. The Athletic's secondary 72% quote is **+11.48 points**. Differences in matchup inputs explain a material share of these gaps in a controlled swap, while complete vendor-specific attribution requires inputs from the same timestamp and a reproducible vendor seeding engine.

The rival picture differs as well. Team-level odds integrate strength, all remaining games, and tiebreaks, so their gaps cannot be substituted as game inputs.

| NFC team | Our playoffs | NFL.com | The Athletic, via Seattle Sports |
|---|---:|---:|---:|
| Seattle | 60.52% | 70% | 72% |
| Rams | 21.32% | 16% | 13% |
| Green Bay | 20.60% | 19% | 24% |
| Detroit | 96.27% | 94% | 91% |
| Minnesota | 99.81% | >99% | >99% |
| Washington | 36.54% | 33% | 21% |
| NY Giants | 61.56% | 64% | 75% |
| Carolina | 93.08% | 90% | 91% |

[Our league odds](validation/results/team_odds.csv) · [NFL.com](https://www.nfl.com/standings/playoff-picture?mm-view=app) · [Seattle Sports](https://sports.mynorthwest.com/nfl/seattle-seahawks/where-seattle-seahawks-playoff-chances-stand-after-rout-help-elsewhere)

At 10–7 our Seattle playoff rate is **58.84%** versus A to Z's displayed **48%**. At 11–6 both are near **96%**. A to Z's higher overall estimate coexists with a lower 10–7 conversion rate because the model projects about **10.5** wins versus our **10.18**, among other differences. [Our record distribution](validation/results/seattle_records.csv) · [A to Z record splits](https://atozsports.com/nfl-playoff-predictor/teams/seahawks/)

## 5. Matchup comparison

All rows show the named team's win probability, with our tie mass included in the denominator. PFN's two sides sum to 100% where reported, so the experiment preserves our 0.3% tie probability and assigns the residual to the opposite side. PFN's four Seattle numbers and two other Rams numbers are from **Dec. 13 at 4:38 p.m. ET**. A to Z's Seattle–Philadelphia figure is from its Dec. 14 widget.

| Week and matchup | Team | Our win | PFN | PFN minus ours | Documented or measurable contributing factor |
|---|---|---:|---:|---:|---|
| 15 SEA at PHI | SEA | 55.23% | 78.4% | +23.17 pp | Our Seattle lead is 85.6 Elo before Philadelphia's 48 home points. A to Z shows 79%, +23.77 pp. PFN's exact rating inputs are unavailable. |
| 16 LA at SEA | SEA | 60.85% | 58.4% | −2.45 pp | Our 29.9-point Seattle rating lead is augmented by 48 at home. |
| 17 SEA at CAR | SEA | 55.51% | 60.2% | +4.69 pp | Our 87.6-point rating lead is partly offset by Carolina's home field. |
| 18 SEA at LA | SEA | 47.26% | 50.9% | +3.64 pp | The same 29.9-point pre-venue lead is offset by the Rams' home field. |
| 15 DAL at LA | LA | 67.39% | 72.5% | +5.11 pp | Both favor LA, with a larger PFN edge at home. |
| 17 LA at TB | LA | 52.84% | 57.6% | +4.76 pp | Our Rams–Tampa rating gap is 68.9 Elo before venue. |

The CSV covers 35 remaining games involving Seattle, relevant NFC rivals, Philadelphia or San Francisco. Green Bay's win odds in chronological order are **73.24%, 35.13%, 60.16%, 48.49%** against Miami, at Chicago, against Houston and against Detroit. Comparable timestamped PFN probabilities for all four Green Bay games were unavailable. Both Rams–Seattle fixtures appear once in the simulation. [Matchup CSV](validation/results/matchups.csv) · [PFN Seattle](https://www.profootballnetwork.com/seahawks-playoff-scenarios-week-14-2026/) · [PFN Rams](https://www.profootballnetwork.com/nfc-wild-card-playoff-scenarios-week-14-2026/) · [A to Z Philadelphia matchup](https://atozsports.com/nfl/seattle-seahawks-news/seahawks-playoff-picture-odds-week-14/)

## 6. Data quality and code audit

- **Freshness.** Download timestamps verify when data arrived, while a cached scoreboard can reflect an earlier state. A five-hour tolerance for unconfirmed games is intentional. The current archived example shows the practical impact of replaying a legitimate but earlier cutoff. The CLI reader verifies the CSV hash and manifest consistency and does not reparse the archived NFL source pages during replay. [Snapshot reader](simulator.py#L84) · [Capture freshness](schedule.py#L155)
- **Schedule-time inconsistency.** NFL future kickoff corrections are recorded in the manifest for display. Validation of elapsed time and Elo ordering follow nflverse's kickoff in several places. An upstream disagreement around a flex or postponement can reject the capture or change ordering. Eight row order changes between these captures shifted Seattle's probability by only 0.009 points, with the same confirmed training results. [Sort](schedule.py#L77) · [Official time reconciliation](schedule.py#L168) · [Replay status check](simulator.py#L98)
- **Historical integrity.** Same-week results were withheld, and current finals entered training once. Opponent ratings and SOV/SOS legitimately use different information, with playoff tiebreaks operating on each simulated completed season. The historical schedule is a later archive. It can carry flexes or corrections unavailable in real time. Closing or quote timestamps are missing for nflverse moneylines, which were used only for benchmark scoring and the explicitly separate current experiment. [Preweek cutoff](simulator.py#L65) · [nflverse data dictionary](https://nflreadr.nflverse.com/articles/dictionary_schedules.html)
- **Hardcoded assumptions and rare ties.** Elo initialization, K, home adjustment, shrinkage, tie rate and postseason structure are literals. Tie mass appears in both Python display arithmetic and C++ sampling, creating drift risk if only one is edited. Cross-platform standard library shuffling can change exact draws at the same seed. No evidence of double-counted games, future score leakage in the pre-week ratings, or standards-based seeding failure within the verified scope. [Elo](simulator.py#L32) · [Displayed outcomes](simulator.py#L220) · [Native sampling](seeding.cpp#L257)
- **Publication provenance.** Run metadata captures input and engine hashes, but the public dashboard embeds summary metadata rather than full input hashes. Publication replaces the HTML and JSON individually, so an interruption between those replacements can leave their pair inconsistent. The tested pre-publication failure path keeps the prior dashboard. [Dashboard payload](dashboard.py#L91) · [Refresh replacement](refresh_dashboard.py#L74)

## 7. Tiebreaker validation

Official rules grant four division berths and three wild cards per conference. Ties count for half a win. Division comparison uses head-to-head, division, common games, conference, SOV and SOS in that order. Cross-division wild-card comparison uses head-to-head or a sweep, conference percentage, common games with a four-game minimum, SOV and SOS. Before a cross-division selection the implementation presents the highest remaining team per division and preserves original division order as teams advance. The engine restarts comparisons on the reduced group and applies wild-card criteria for seeding division winners. The late scoring and touchdown steps are missing. The fallback is the trial lottery. [Official NFL procedures](https://www.nfl.com/standings/tie-breaking-procedures) · [Metrics and restart](seeding.cpp#L64) · [Qualification](seeding.cpp#L187)

- **Historical checks:** 70 of 70 actual seeds matched across 2021–2025, including the 2022 cancellation. All 12 Python tests, the original native test, and the added native fixtures passed. Fixtures cover a division tie restarting at direct head-to-head, cross-division sweep and a restart at two-team head-to-head, division-team filtering across successive selections, and SOV with a tied game. Existing fixtures cover the four-common-game threshold, unequal games played and reproducible fallback. [Additional fixtures](validation/test_tiebreakers.cpp) · [Original fixtures](tests/test_seeding.cpp) · [Historical seeds](validation/results/historical_seeds.csv)
- **Current effect:** The reconstructed baseline reached the post-SOS fallback in four of 100,000 trials league-wide. That bounds the sample impact on Seattle qualification to **0.004 percentage points** if the only change resolves those four trials differently. It does not bound an undiscovered earlier logic error. Production reports fallback as a count of affected trials, with no team-level breakdown. [Fallback branches](seeding.cpp#L168) · [Sensitivity output](validation/results/sensitivity.csv)
- **Clinching and elimination:** SF had 12 wins and swept Seattle, which could reach at most 12. LA and Arizona could reach at most 11 and 8 wins, respectively. That clinches the division independently of simulation. Seattle finished 11–6 in 29,354 trials and missed in 1,171 of those, so the modeled path has counterexamples to a three-more-wins guarantee. Exact league-wide clinching requires separate exhaustive validation using all official tie criteria. [NFL clinch scenarios](https://media.nfl.com/content/dam/communications/football-communications/2026/playoff-scenarios/12%2009%2026%20-%20Week%2014%20Playoff%20Scenarios.pdf) · [Seattle record outcomes](validation/results/seattle_records.csv)

## 8. Controlled sensitivity

The base for each row is the reconstructed **60.517%**, except the archive/freshness comparisons shown explicitly. The trial schedule and seed are fixed across paired experiments. Rows involving a new fixed result consume a different number of random draws and are reported without paired intervals. Overall Monte Carlo 95% half-width is **0.303 pp** at 100,000 trials and **0.135 pp** at 500,000. The larger run shares its first 100,000 trials with the base. The observed 0.23-point difference is consistent with sampling. Paired margins for the forecast substitutions appear in the CSV.

| Change | Baseline | SEA playoffs | Δ pp | Expected wins | Seeds 5 / 6 / 7 |
|---|---:|---:|---:|---:|---:|
| Archived reference | — | 55.00% | — | 10.19 | 2.05 / 12.23 / 40.72% |
| Buffalo final, frozen Elo | 55.00% | 59.78% | +4.78 | 10.18 | 2.00 / 12.78 / 45.00% |
| Update Elo after fixing Buffalo final | 59.78% | 60.52% | +0.74 | 10.18 | 1.97 / 12.68 / 45.86% |
| PFN Week 15 only | 60.52% | 66.09% | +5.58 | 10.42 | 2.74 / 15.99 / 47.36% |
| PFN Week 16 only | 60.52% | 59.43% | −1.09 | 10.16 | 1.90 / 12.36 / 45.18% |
| PFN Week 17 only | 60.52% | 61.80% | +1.28 | 10.23 | 2.10 / 13.36 / 46.34% |
| PFN Week 18 only | 60.52% | 61.98% | +1.47 | 10.22 | 2.11 / 13.28 / 46.59% |
| PFN all four Seattle games | 60.52% | 67.54% | +7.03 | 10.48 | 3.05 / 17.11 / 47.38% |
| PFN two other Rams games | 60.52% | 60.31% | −0.21 | 10.18 | 1.97 / 12.69 / 45.66% |
| PFN all six games | 60.52% | 67.31% | +6.79 | 10.48 | 3.05 / 17.11 / 47.15% |
| Week 15 market, Seattle only | 60.52% | 67.23% | +6.72 | 10.46 | 2.89 / 16.66 / 47.69% |
| Week 15 market, rivals only | 60.52% | 58.92% | −1.60 | 10.18 | 1.84 / 13.20 / 43.87% |
| Seattle +40 Elo | 60.52% | 67.89% | +7.37 | 10.41 | 2.81 / 16.35 / 48.73% |
| Seattle −40 Elo | 60.52% | 52.47% | −8.04 | 9.96 | 1.34 / 9.57 / 41.57% |
| NFC rivals +40 Elo | 60.52% | 52.36% | −8.15 | 10.02 | 1.35 / 10.09 / 40.93% |
| SEA opponents +40 Elo | 60.52% | 52.23% | −8.29 | 9.96 | 1.34 / 9.58 / 41.31% |
| Home-field bonus 24 Elo | 60.52% | 62.78% | +2.26 | 10.26 | 2.26 / 12.99 / 47.53% |
| Home-field bonus 0 Elo | 60.52% | 64.74% | +4.22 | 10.32 | 2.53 / 13.34 / 48.87% |
| Faster Elo, K=30 | 60.52% | 64.19% | +3.67 | 10.30 | 2.06 / 14.39 / 47.74% |
| Margin-weighted Elo | 60.52% | 64.28% | +3.76 | 10.33 | 2.38 / 13.74 / 48.16% |
| Illustrative SEA −60 Elo vs PHI only | 60.52% | 58.48% | −2.04 | 10.10 | 1.69 / 11.48 / 45.31% |
| Tie rate 0% | 60.52% | 60.44% | −0.08 | 10.19 | 2.02 / 12.75 / 45.66% |
| Tie rate 1% | 60.52% | 60.68% | +0.17 | 10.17 | 1.87 / 12.51 / 46.30% |
| 500,000 trials | 60.52% | 60.74% | +0.23 | 10.19 | 2.01 / 12.81 / 45.92% |

The largest tested vendor input is Seattle at Philadelphia. The Dec. 14 nflverse moneyline for that game implies about 83.3% for Seattle after proportional vig removal, conditional on a decisive result. A Seattle-only Week 15 substitution lifts playoff odds to 67.23%. Substituting available Week 15 market inputs for games involving the defined NFC rivals reduces Seattle odds to 58.92%. Those are timing-specific sensitivity checks on the newly captured lines. More than one strength assumption moves odds by a comparable amount, so a team-wide rating shift cannot be identified from a single matchup. Three of four Seattle games are away, which helps explain sensitivity to the home-field bonus. The hypothetical one-game availability change conveys scale only. A real player adjustment requires historical starter status, injury timelines and performance estimates matched to each cutoff. The tie-rate change and fallback incidence are too small to account for the observed vendor gaps. [Full sensitivity results](validation/results/sensitivity.csv)

## 9. Historical backtesting and calibration

Replayed each pre-week cutoff from Weeks 1–18 in five seasons (2021–2025), with five prior regular seasons for rating initialization and only prior-week finals in each test season. Compared games in the immediately upcoming week and forecast final team wins, playoff qualification and division winners at every cutoff. Each model/cutoff uses 4,000 season trials and the same standings rules and seed. Historical matchup scoring uses Elo's pre-tie probability against W/L/T fractional outcomes, with the four actual ties scored as 0.5. Log loss is clipped at one in a million for finite reporting when trial counts yield 0 or 1. Accuracy gives 0.5 for a tie or exactly even prediction. The game benchmark converts both archived American moneylines to implied probabilities and normalizes by their sum. They cover the same 1,359 games. The quote timestamps are unavailable, so the market evaluation compares a potentially later information set with the pre-week model.

| Forecast | Model | n | Brier ↓ | Log loss ↓ | Accuracy |
|---|---|---:|---:|---:|---:|
| Game | Elo | 1,359 | .2290 | .6512 | 61.1% |
| Game | Home field only | 1,359 | .2486 | .6918 | 53.9% |
| Game | 50/50 | 1,359 | .2493 | .6931 | 50.0% |
| Game | K=30 | 1,359 | .2268 | .6466 | 62.5% |
| Game | Margin weighting | 1,359 | .2269 | .6467 | 62.5% |
| Game | No-vig moneyline | 1,359 | .2112 | .6114 | 66.6% |
| Playoff | Elo | 2,880 | .1434 | .4316 | 78.9% |
| Playoff | 50/50 schedule | 2,880 | .1415 | .4223 | 78.6% |
| Playoff | K=30 | 2,880 | .1459 | .4424 | 78.9% |
| Playoff | Margin weighting | 2,880 | .1445 | .4357 | 79.0% |
| Division | Elo | 2,880 | .1272 | .3969 | 82.1% |
| Division | 50/50 schedule | 2,880 | .1278 | .3847 | 81.1% |
| Division | K=30 | 2,880 | .1276 | .4046 | 82.2% |
| Division | Margin weighting | 2,880 | .1255 | .3952 | 82.3% |

The binary-style scoring convention does not evaluate calibration of the separate tie probability. Game Elo Brier varied from .2337 in Week 1 to .2197 in Week 14 and .2494 in Week 18. Forecasted final wins had mean absolute errors of **2.38** at Week 1, **1.64** at Week 9, **1.04** at Week 14 and **0.47** at Week 18, with absolute average bias under 0.01 wins at those cutoffs. The 60–70% home-game bucket averaged a **64.5%** forecast and **68.3%** observed outcome across 379 games. The 50–60% bucket averaged **55.0%** forecast and **48.0%** observed across 465 games. The plot shows pooled deciles. Sparse extremes and repeated forecasts of the same team's final outcome limit precision. Elo beat the 50/50 playoff model by Brier in two of five test seasons. Testing on five seasons supports a shortlist for further research, with a separate holdout needed before promotion. [By week](validation/results/historical_weeks.csv) · [By season](validation/results/historical_seasons.csv) · [Win errors](validation/results/historical_wins.csv) · [Deciles](validation/results/calibration.csv)

![Reliability diagrams for game, playoff, and division probabilities](validation/results/reliability.svg)

## 10. Improvement roadmap

| Priority and classification | Evidence and expected impact | Complexity, trade-off and validation |
|---|---|---|
| P0 · Data quality issue · compare and publish against explicit finals | The 206- versus 207-final comparison moved SEA 5.52 points. A post-Sunday refresh would have corrected snapshot comparability. | Low. Agree on an as-of release window, expose final count with time, and detect elapsed scheduled games. Test a Sunday night in-progress-to-final transition and failure recovery before changing cadence. |
| P1 · High-value improvement · benchmark schedule odds and blend markets where available | No-vig quotes beat Elo by .0178 game Brier. Their source timestamps prevent a clean causal comparison. Quotes for distant games can be unavailable. | Medium. Archive paired quotes and their timestamps and test pure Elo, pure market on its covered subset, and a prespecified blend on rolling holdouts. Test aggregate playoff calibration and late-season performance. |
| P1 · High-value improvement · validate team-season probabilities directly | Faster updates and margin weighting improve game Brier, with worse playoff Brier. Equal-game odds expose a postseason calibration weakness. | Medium. Evaluate probability shrinkage and inputs on held-out seasons, preserving fixtures and conditional rooting consistency. Use season or team-season blocks to quantify model comparison uncertainty. |
| P2 · Data quality issue · reconcile game-time and release provenance | Eight positions moved between schedule captures despite equal finals. Archived feed timestamps, schedule kickoffs and the display source can differ. | Medium. Test flexes, feed races, confirmed finals around cutoff, and interruption between publication replacements. Pin or archive every model input used for review. |
| P2 · Research opportunity · QB/injuries, dynamic team strength, venue and rest | A single hypothetical availability shift moves SEA about two points. ELWAY and In The Playoffs document richer treatments. Equivalent historical postseason evidence is unavailable. | Medium to high. Collect timestamped QB/roster and game-context data. Backtest one component at a time with rolling cutoffs and test dependence induced by shared strength uncertainty. Check whether a market input already captures an effect before adding it again. |
| P3 · Acceptable methodological difference · deep tiebreaks and fixed tie rate for probabilistic forecasts | Four reconstructed trials reached the fallback. Tie sensitivity is under 0.17 pp. Scoring rules remain important for exact standings and clinching. | High for full score/TD modeling. Use known playoff cases and official scoring-based tie fixtures before exact-status claims. Keep the fallback count visible. |
| P3 · No change recommended · baseline simulation volume | A 100k run has about ±0.30 points of sampling error. Raising the count fivefold moved the point estimate by +0.23 points. | Low implementation effort but higher runtime. Use paired comparisons and increase counts for narrow decision thresholds. |

No critical production defect was established for the current 60.5% estimate. The window between valid snapshot capture and publication is a measurable data freshness issue. The bigger aligned comparison concerns forecast inputs. A fully exact clinching engine would require the omitted scoring rules.

## 11. Final recommendation and responses

1. **Why a different probability?** The archived run omitted a final that was not yet confirmed, lowering the odds by about **5.52 points** relative to the post-Sunday reconstruction. Differences in Seattle's matchup forecasts, especially Philadelphia, explain about **7.03 additional points** in the controlled PFN swap. Rival assumptions can move odds substantially, though the two verified Rams substitutions moved them only 0.21 points by themselves.
2. **Defect, stale data, or methodology?** The original comparison mixes cutoffs. Once aligned, verified matchup inputs explain a material gap. Tests and fallback bounds provide evidence against a material seeding problem within the rules tested.
3. **Where is ours stronger?** It provides inspectable inputs, reproducible simulation and paired rooting effects, plus explicit tie mass and fallback diagnostics. These are auditability advantages over approaches with unpublished mechanics. The comparison cannot establish superior external forecast accuracy.
4. **Where is ours weaker?** Result-only ratings miss score margin and situational effects. Frozen strength omits uncertainty shared across games. Pooled postseason calibration was weaker than a simple internal benchmark, and game forecasts lagged the moneyline benchmark.
5. **What should change immediately?** Use the fresh verified snapshot for Week 14 decisions and comparisons. Approve any cadence or publication change separately. Keep production models, output and deployment as they were for this review.
6. **What needs research?** Timestamped market and roster inputs, probability shrinkage, dynamic strength, margin, recency, home field, and long-run postseason calibration. Exact clinching requires remaining official tie criteria and independent fixtures.
7. **Is there enough evidence to change the model?** No. Market results justify a controlled trial. The tested alternatives' divergence between better games and worse playoff scores weighs against promoting them now.
8. **How confident should we be?** **About 60.5% under the current Elo and verified post-Sunday standings.** The ±0.30 pp Monte Carlo interval is conditional on those assumptions. The larger changes under plausible input substitutions and the uneven historical playoff calibration warrant treating the estimate as a moderate edge with meaningful model uncertainty.

## 12. Reproduction and limits

From the repository root, use the archived input paths shown below. Replays require the local archived schedule and manifest. Source data and fresh validation input are stored in the ignored `data/raw` directory, and the compact result files in this review record hashes. A new capture can verify the pipeline independently, but changing inputs can change the result. Production assets were not republished or overwritten.

```sh
.venv/bin/python validation/review.py \
  --fresh-csv data/raw/validation-post-sunday-2026-12-14/games.csv \
  --fresh-snapshot data/raw/validation-post-sunday-2026-12-14/snapshot.json

NFL_TEST_SCHEDULE=data/raw/2026-12-13-final-check/games.csv \
  .venv/bin/python -m unittest discover -s tests -v
c++ -std=c++17 -O2 -Wall -Wextra -Werror validation/test_tiebreakers.cpp -o /tmp/nfl-audit-tiebreakers
/tmp/nfl-audit-tiebreakers
```

The independent review driver recompiles production seeding into a temporary directory. It generates temporary variants for simulated tie rates and compares the independent Elo reproduction against production. Historical cutoffs reconstructed from the schedule cannot prove the visibility of each archived kickoff or market price. External figures on dynamic pages can change, and inaccessible or inconsistent displays are attributed as shown above. [Driver](validation/review.py) · [Historical run metadata](validation/results/historical_run.json) · [External evidence ledger](validation/external_sources.csv)
