"""Check the embedded simulator against native historical seeding."""

from datetime import date
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from dashboard import generate_data
from schedule import load_schedule, scores
from simulator import ENGINE, EXPECTED, engine_request


class ScenarioTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("NFL_TEST_SCHEDULE") and shutil.which("node"),
                         "requires NFL_TEST_SCHEDULE and Node.js")
    def test_combined_picks_reproduce_historical_seeds(self):
        league = load_schedule(Path(os.environ["NFL_TEST_SCHEDULE"]), EXPECTED)
        for season, games in league.items():
            states = {g["game_id"]: {"scores": scores(g)} for g in games}
            probabilities = [.5] * len(games)
            request = engine_request(games, states, probabilities, -1, [], 1, 0)
            output = subprocess.check_output([str(ENGINE)], input=request)
            data = generate_data(season, date(season + 1, 2, 1), games,
                                 states, probabilities, [], output, 1, 0)
            subprocess.run(["node", "-e", """
                const simulate = require('./scenario.js');
                const assert = require('node:assert/strict');
                const {scenario, teams} = JSON.parse(require('fs').readFileSync(0, 'utf8'));
                const picks = {};
                for (const game of scenario.schedule) {
                  const [away, home] = game.scores;
                  if (game.week >= 16 || away === home) {
                    picks[game.id] = Math.sign(home - away);
                    game.scores = null;
                  } else picks[game.id] = -Math.sign(home - away); // Finals must stay locked.
                }
                const fixed = simulate(scenario, picks, 10);
                for (const club of scenario.clubs) assert.deepEqual(fixed[club], teams[club].odds);
                const open = simulate(scenario, {}, 100);
                assert.deepEqual(open, simulate(scenario, {}, 100));
                for (const start of [0,16]) {
                  for (let i=1; i<=7; i++) {
                    const total = scenario.clubs.slice(start,start+16)
                      .reduce((n,t) => n + open[t]['seed_'+i], 0);
                    assert.ok(Math.abs(total - 1) < 1e-10);
                  }
                }
            """], cwd=Path(__file__).resolve().parents[1],
                input=json.dumps(data), text=True, check=True)
