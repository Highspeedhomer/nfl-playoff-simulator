"use strict";

// Browser counterpart of seeding.cpp. Teams are contiguous by division and conference.
function simulate({clubs, schedule, seed}, picks, trials) {
  const teams = clubs.map((_, i) => i);
  const group = (team, size) => teams.slice(team - team % size, team - team % size + size);
  const divisions = teams.map(t => group(t, 4));
  const conferences = teams.map(t => group(t, 16));
  const matrix = () => teams.map(() => new Uint8Array(32));
  const meetings = matrix(), points = matrix(), wins = matrix();
  const total = new Uint8Array(32), played = new Uint8Array(32);
  const lottery = new Float64Array(32);
  const counts = teams.map(() => Array(8).fill(0));
  for (const {home, away} of schedule) {
    meetings[home][away]++;
    meetings[away][home]++;
    played[home]++;
    played[away]++;
  }
  const opponents = teams.map(t => teams.filter(o => meetings[t][o]));
  // Mulberry32. Draw once per unsettled game even when picked, keeping other results paired.
  function random() {
    seed = (seed + 0x6D2B79F5) | 0;
    let x = Math.imul(seed ^ seed >>> 15, seed | 1);
    x ^= x + Math.imul(x ^ x >>> 7, x | 61);
    return ((x ^ x >>> 14) >>> 0) / 4294967296;
  }
  function best(pool, metric) {
    let top = -1, leaders = [];
    for (const t of pool) {
      const value = metric(t);
      if (Number.isNaN(value)) return pool;
      if (value > top) {
        top = value;
        leaders = [];
      }
      if (value === top) leaders.push(t);
    }
    return leaders;
  }
  function record(t, against, minimum = 1) {
    let sum = 0, games = 0;
    for (const o of against) {
      sum += points[t][o];
      games += meetings[t][o];
    }
    return games < minimum ? NaN : sum / games;
  }
  function strength(t, weights) {
    let sum = 0, games = 0;
    for (const o of opponents[t]) {
      sum += weights[o] * total[o];
      games += weights[o] * played[o];
    }
    return sum / games;
  }
  function sweep(pool) {
    const winner = pool.find(t => pool.every(o => o === t || wins[t][o]));
    if (winner !== undefined) return [winner];
    const remaining = pool.filter(t => pool.some(o => o !== t && !wins[o][t]));
    return remaining.length ? remaining : pool;
  }
  function choose(pool, division) {
    if (pool.length === 1) return pool[0];
    const tied = best(pool, t => total[t] / played[t]);
    if (tied.length === 1) return tied[0];
    const steps = [
      () => !division && tied.length > 2 ? sweep(tied) : best(tied, t => record(t, tied)),
      () => best(tied, t => record(t, division ? divisions[t] : conferences[t])),
      () => {
        const common = opponents[tied[0]].filter(o => tied.every(t => meetings[t][o]));
        return best(tied, t => record(t, common, division ? 1 : 4));
      },
      () => division ? best(tied, t => record(t, conferences[t])) : tied,
      () => best(tied, t => strength(t, wins[t])),
      () => best(tied, t => strength(t, meetings[t]))
    ];
    for (const step of steps) {
      const reduced = step();
      if (reduced.length < tied.length) return choose(reduced, division);
    }
    return best(tied, t => lottery[t])[0];
  }
  function advance(pool, division) {
    const winner = choose(pool, division);
    pool.splice(pool.indexOf(winner), 1);
    return winner;
  }
  for (let trial = 0; trial < trials; trial++) {
    for (const t of teams) {
      points[t].fill(0);
      wins[t].fill(0);
      total[t] = 0;
      lottery[t] = random();
    }
    for (const {id, home, away, scores, probability} of schedule) {
      let result;
      if (scores) result = Math.sign(scores[1] - scores[0]);
      else {
        const u = random();
        result = picks[id] ?? (u < .003 ? 0 : u < .003 + .997 * probability ? 1 : -1);
      }
      points[home][away] += 1 + result;
      points[away][home] += 1 - result;
      total[home] += 1 + result;
      total[away] += 1 - result;
      if (result === 1) wins[home][away]++;
      if (result === -1) wins[away][home]++;
    }
    for (const start of [0, 16]) {
      const pools = [0, 4, 8, 12].map(i => divisions[start + i].slice());
      const champions = pools.map(pool => advance(pool, true));
      for (let i = 1; i <= 4; i++) counts[advance(champions, false)][i]++;
      for (let i = 5; i <= 7; i++) {
        const winner = choose(pools.filter(p => p.length).map(p => choose(p, true)), false);
        const pool = pools[Math.floor(winner / 4) % 4];
        pool.splice(pool.indexOf(winner), 1);
        counts[winner][i]++;
      }
    }
  }
  return Object.fromEntries(clubs.map((club, t) => {
    const odds = {playoff: 0, division: 0};
    for (let i = 1; i <= 7; i++) {
      odds['seed_' + i] = counts[t][i] / trials;
      odds.playoff += counts[t][i];
      if (i <= 4) odds.division += counts[t][i];
    }
    odds.seed_0 = (trials - odds.playoff) / trials;
    odds.playoff /= trials;
    odds.division /= trials;
    return [club, odds];
  }));
}

if (typeof module !== 'undefined') module.exports = simulate;
else self.onmessage = ({data}) => self.postMessage(simulate(data.model, data.picks, data.trials));
