import json
import os
from pathlib import Path
import tempfile
import subprocess
import unittest

from dashboard import parse_counts
from schedule import TEAMS, digest, load_schedule, timestamp, verify_week
from simulator import ENGINE, backtest, check_seeds, final_result, interval_halfwidth
from simulator import collect, engine_request, prepare, preweek, rating_probability, read_snapshot
from simulator import run_engine


def fixture(week=14, away_score="", home_score=""):
    dates = {13: "2026-12-06", 14: "2026-12-13", 15: "2026-12-20"}
    return {"game_id": f"2026_{week}_NYG_SEA", "week": week, "away_team": "NYG", "home_team": "SEA",
            "away_score": away_score, "home_score": home_score, "location": "Home",
            "gameday": dates[week], "gametime": "16:25"}


def card(state, name, week=14):
    source = {"linkModule": "Game Card", "linkName": name}
    if state:
        source["gameState"] = state
    return (f'<a data-analytics="{json.dumps(source).replace(chr(34), "&quot;")}" '
            f'href="/games/giants-at-seahawks-2026-reg-{week}">link</a>')


class SimulatorTests(unittest.TestCase):
    def test_preweek_blocks_future_score_leakage(self):
        previous = fixture(13, "10", "38")
        future = fixture(14, "10", "38")
        league = {2026: [previous, future]}
        _, snapshot = preweek(league[2026], 14)
        self.assertEqual(snapshot[previous["game_id"]]["scores"], (10, 38))
        self.assertIsNone(snapshot[future["game_id"]]["scores"])
        odds = prepare(league, 2026, snapshot)
        future["home_score"] = "0"
        self.assertEqual(prepare(league, 2026, preweek(league[2026], 14)[1]), odds)

    def test_preweek_requires_prior_finals(self):
        with self.assertRaisesRegex(ValueError, "Unverified prior-week final"):
            preweek([fixture(13), fixture()], 14)

    def test_confirmed_final_and_live_game(self):
        game = fixture()
        key = game["game_id"]
        cutoff = timestamp("2026-12-13T17:30:00-08:00")
        live = card("INGAME", "Giants 10, Seahawks 38, Q4")
        self.assertIsNone(verify_week([game], live, 2026, 14, cutoff)[key]["scores"])
        final = card("FINAL", "Giants 10, Seahawks 38, FINAL, Sunday, December 13th")
        self.assertEqual(verify_week([game], final, 2026, 14, cutoff)[key]["scores"], (10, 38))
        game["away_score"], game["home_score"] = "10", "35"
        with self.assertRaisesRegex(ValueError, "disagree on final score"):
            verify_week([game], final, 2026, 14, cutoff)

    def test_unplayed_current_week(self):
        game = fixture()
        kickoff = card(None, "Giants at Seahawks, Sunday, December 13th, 4:25 PM, FOX")
        cutoff = timestamp("2026-12-13T10:00:00-08:00")
        state = verify_week([game], kickoff, 2026, 14, cutoff)[game["game_id"]]
        self.assertEqual(state["status"], "scheduled")
        self.assertEqual(state["kickoff"], "2026-12-13T16:25:00-05:00")
        with self.assertRaisesRegex(ValueError, "Stale"):
            verify_week([game], kickoff, 2026, 14, timestamp("2026-12-13T20:00:00-08:00"))
        with self.assertRaisesRegex(ValueError, "count disagrees"):
            verify_week([game], "", 2026, 14, cutoff)

    def test_snapshot_rejects_future_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            schedule = Path(tmp) / "games.csv"
            schedule.write_text("hash this")
            snapshot = Path(tmp) / "snapshot.json"
            source = {"fetched": "2026-12-14T00:01:00Z"}
            snapshot.write_text(json.dumps({
                "schedule_sha256": digest(schedule), "season": 2026,
                "cutoff": "2026-12-14T00:00:00Z",
                "sources": {"nflverse": source, "nfl_weeks": dict.fromkeys(map(str, range(1,19)), source)},
            }))
            with self.assertRaisesRegex(ValueError, "Stale source"):
                read_snapshot(snapshot, schedule, [fixture()], 2026)

    def test_elo_probabilities_and_ties(self):
        ratings = dict.fromkeys(TEAMS, 1500)
        self.assertEqual(rating_probability("NYG", "SEA", "Neutral", ratings), .5)
        self.assertGreater(rating_probability("NYG", "SEA", "Home", ratings), .5)
        self.assertLess(rating_probability("NYG", "SEA", "Home", ratings), 1)
        self.assertEqual([final_result(s) for s in ((10, 10), (10, 38), (38, 10), None)],
                         [0, 1, -1, 2])
        self.assertEqual(interval_halfwidth(0, 0, 100), 0)
        self.assertGreater(interval_halfwidth(20, 40, 100), 0)

    def test_duplicate_or_missing_seeds(self):
        with self.assertRaisesRegex(RuntimeError, "all seven"):
            check_seeds(bytes(32))
        with self.assertRaisesRegex(RuntimeError, "division"):
            check_seeds(bytes([1, 2, 3, 4, 5, 6, 7] + [0] * 9) * 2)

    @unittest.skipUnless(os.environ.get("NFL_TEST_SCHEDULE"), "set NFL_TEST_SCHEDULE to run real-data tests")
    def test_dashboard_matches_single_team_paired_run(self):
        path = Path(os.environ["NFL_TEST_SCHEDULE"])
        games = load_schedule(path, [2025])[2025]
        _, states = preweek(games, 17)
        guide = [i for i, game in enumerate(games)
                 if game["week"] == 17 and game["away_team"] == "SEA"]
        self.assertEqual(len(guide), 1)
        probabilities = [.5] * len(games)
        request = engine_request(games, states, probabilities, -1, guide, 100, 2026)
        output = subprocess.run([str(ENGINE)], input=request, stdout=subprocess.PIPE, check=True).stdout
        baseline, paired, _ = parse_counts(output, len(guide), 100)
        single = run_engine(ENGINE, games, states, probabilities, "SEA", guide, 100, 2026)
        odds, _, outcomes, gaps, _, _ = collect(single, guide, 100, "SEA")
        for aggregate, counts in zip(baseline, odds):
            self.assertEqual(aggregate, tuple(counts[seed] for seed in range(8)))
        team = TEAMS.index("SEA")
        self.assertEqual(paired[0][1][team], tuple(gaps[0]))
        for aggregate, counts in zip(paired[0][0][team], outcomes[0]):
            self.assertEqual(aggregate, tuple(counts[seed] for seed in range(8)))

    @unittest.skipUnless(os.environ.get("NFL_TEST_SCHEDULE"), "set NFL_TEST_SCHEDULE to run real-data tests")
    def test_historical_seeds_and_schedule(self):
        path = Path(os.environ["NFL_TEST_SCHEDULE"])
        sizes = {year: len(games) for year, games in load_schedule(path, range(2021, 2027)).items()}
        self.assertEqual(sizes, {year: 271 if year == 2022 else 272 for year in range(2021, 2027)})
        backtest(ENGINE, path)
