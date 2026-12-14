#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <numeric>
#include <random>
#include <stdexcept>
#include <vector>

namespace {
constexpr int teams = 32;
using PerTeam = std::array<int, teams>;
using Matchups = std::array<PerTeam, teams>;
using Group = std::vector<int>;

struct Game {
    int home, away, fixed;  // 2 = future, 1 = home, 0 = tie, -1 = away
    double home_probability;
};

struct Fraction {
    int points = 0, games = 0;
    int compare(const Fraction &other) const {
        return points * std::max(other.games, 1) - other.points * std::max(games, 1);
    }
};

struct Schedule {
    std::vector<Game> games;
    Matchups meetings{};
    PerTeam played{};

    void add(Game game) {
        games.push_back(game);
        ++meetings[game.home][game.away];
        ++meetings[game.away][game.home];
        ++played[game.home];
        ++played[game.away];
    }
};

struct Standings {
    const Schedule &schedule;
    const PerTeam &lottery;
    Matchups points{}, victories{};
    PerTeam total{}, seeds{};
    int unresolved = 0;

    Standings(const Schedule &s, const PerTeam &order) : schedule(s), lottery(order) {}

    void load(const std::vector<int> &results) {
        for (size_t i = 0; i < results.size(); ++i) {
            const auto &g = schedule.games[i];
            const int result = results[i];
            points[g.home][g.away] += 1 + result;
            points[g.away][g.home] += 1 - result;
            total[g.home] += 1 + result;
            total[g.away] += 1 - result;
            victories[g.home][g.away] += (result == 1);
            victories[g.away][g.home] += (result == -1);
        }
    }

    Fraction record(int team, const Group &opponents) const {
        Fraction value;
        for (int opponent : opponents) {
            value.points += points[team][opponent];
            value.games += schedule.meetings[team][opponent];
        }
        return value;
    }

    Fraction strength(int team, bool victory_only) const {
        Fraction value;
        for (int opponent = 0; opponent < teams; ++opponent) {
            const int count = victory_only ? victories[team][opponent] :
                                             schedule.meetings[team][opponent];
            value.points += count * total[opponent];
            value.games += count * schedule.played[opponent];
        }
        return value;
    }

    Group common(const Group &clubs) const {
        Group opponents;
        for (int t = 0; t < teams; ++t) {
            if (std::all_of(clubs.begin(), clubs.end(), [&](int club) {
                return schedule.meetings[club][t] > 0;
            })) opponents.push_back(t);
        }
        return opponents;
    }

    Group sweep(const Group &clubs) const {
        Group survivors = clubs;
        for (int team : clubs) {
            bool beat_all = true, lost_all = true;
            for (int opponent : clubs) {
                if (team == opponent) continue;
                beat_all &= victories[team][opponent] > 0;
                lost_all &= victories[opponent][team] > 0;
            }
            if (beat_all) return {team};
            if (lost_all) {
                survivors.erase(std::remove(survivors.begin(), survivors.end(), team),
                                survivors.end());
            }
        }
        return survivors.empty() ? clubs : survivors;
    }

    template<class Metric>
    static Group best(const Group &clubs, Metric metric, int minimum_games = 1) {
        Group leaders;
        Fraction top;
        for (int club : clubs) {
            const Fraction value = metric(club);
            if (value.games < minimum_games) return clubs;
            const int comparison = leaders.empty() ? 1 : value.compare(top);
            if (comparison > 0) {
                leaders.clear();
                top = value;
            }
            if (comparison >= 0) leaders.push_back(club);
        }
        return leaders;
    }

    int pick(Group clubs, bool division) {
        clubs = best(clubs, [&](int t) { return Fraction{total[t], schedule.played[t]}; });
        while (clubs.size() > 1) {
            Group reduced;
            for (int step = 0; step < 6; ++step) {
                const int start = clubs.front();
                switch (step) {
                    case 0:
                        reduced = !division && clubs.size() > 2 ? sweep(clubs) :
                            best(clubs, [&](int t) { return record(t, clubs); });
                        break;
                    case 1: {
                        const int count = division ? 4 : 16;
                        Group opponents(count);
                        std::iota(opponents.begin(), opponents.end(), start / count * count);
                        reduced = best(clubs, [&](int t) { return record(t, opponents); });
                        break;
                    }
                    case 2: {
                        const auto opponents = common(clubs);
                        reduced = best(clubs, [&](int t) { return record(t, opponents); },
                                       division ? 1 : 4);
                        break;
                    }
                    case 3:
                        if (!division) continue;
                        {
                            Group opponents(16);
                            std::iota(opponents.begin(), opponents.end(), start / 16 * 16);
                            reduced = best(clubs, [&](int t) { return record(t, opponents); });
                        }
                        break;
                    case 4:
                        reduced = best(clubs, [&](int t) { return strength(t, true); }, 0);
                        break;
                    case 5:
                        reduced = best(clubs, [&](int t) { return strength(t, false); });
                        break;
                }
                if (reduced.size() < clubs.size()) break;
            }
            if (reduced.size() == clubs.size()) {
                ++unresolved;
                return *std::min_element(clubs.begin(), clubs.end(), [&](int a, int b) {
                    return lottery[a] < lottery[b];
                });
            }
            clubs = reduced;  // Restart with the surviving clubs.
        }
        return clubs.front();
    }

    int advance(Group &clubs, bool division) {
        const int club = pick(clubs, division);
        clubs.erase(std::find(clubs.begin(), clubs.end(), club));
        return club;
    }

    void rank() {
        for (int conf = 0; conf < 2; ++conf) {
            std::array<Group, 4> divisions;
            Group champions;
            for (int div = 0; div < 4; ++div) {
                Group clubs(4);
                std::iota(clubs.begin(), clubs.end(), conf * 16 + div * 4);
                champions.push_back(advance(clubs, true));
                while (!clubs.empty()) divisions[div].push_back(advance(clubs, true));
            }
            for (int seed = 1; seed <= 4; ++seed) seeds[advance(champions, false)] = seed;
            for (int seed = 5; seed <= 7; ++seed) {
                Group candidates;
                for (const auto &division : divisions) {
                    if (!division.empty()) candidates.push_back(division.front());
                }
                const int club = pick(candidates, false);
                seeds[club] = seed;
                auto &division = divisions[club / 4 % 4];
                division.erase(division.begin());
            }
        }
    }
};
#ifndef SEEDING_TEST
using SeedCounts = std::array<int, 8>;
using LeagueCounts = std::array<SeedCounts, teams>;

struct PairedCounts {
    std::array<LeagueCounts, 3> outcomes{};
    PerTeam switches{};

    void add(const std::array<PerTeam, 3> &seeds) {
        for (int t = 0; t < teams; ++t) {
            for (int outcome = 0; outcome < 3; ++outcome) {
                ++outcomes[outcome][t][seeds[outcome][t]];
            }
            switches[t] += (seeds[0][t] > 0) != (seeds[2][t] > 0);
        }
    }
};

void print_counts(const SeedCounts &counts) {
    for (int value : counts) std::cout << value << ' ';
}
#endif

}

#ifndef SEEDING_TEST
int main() {
    std::ios::sync_with_stdio(false);
    int count, target, scenarios, trials;
    uint64_t seed;
    if (!(std::cin >> count >> target >> scenarios >> trials >> seed)) return 1;
    const bool league_report = target == -1;
    if (count < 1 || scenarios < 0 || trials < 1 || target < -1 || target >= teams) return 1;
    Schedule schedule;
    for (int i = 0; i < count; ++i) {
        Game game{};
        if (!(std::cin >> game.home >> game.away >> game.fixed >> game.home_probability))
            return 1;
        schedule.add(game);
    }
    Group forced(scenarios);
    for (int &index : forced) {
        if (!(std::cin >> index) || index < 0 || index >= count ||
            schedule.games[index].fixed != 2) return 1;
    }

    std::mt19937_64 rng(seed);
    std::vector<int> results(count);
    std::vector<unsigned char> row(36 + scenarios * 4);
    PerTeam lottery;
    LeagueCounts all_baseline{};
    std::vector<PairedCounts> all_paired(league_report ? scenarios : 0);
    int baseline_fallback = 0, paired_fallback = 0;
    for (int trial = 0; trial < trials; ++trial) {
        std::iota(lottery.begin(), lottery.end(), 0);
        std::shuffle(lottery.begin(), lottery.end(), rng);
        int target_wins = 0, target_ties = 0;
        for (int i = 0; i < count; ++i) {
            const auto &g = schedule.games[i];
            int result = g.fixed;
            if (result == 2) {
                const double u = std::generate_canonical<double, 53>(rng);
                result = u < .003 ? 0 : (u < .003 + .997 * g.home_probability ? 1 : -1);
            }
            results[i] = result;
            if (g.home == target || g.away == target) {
                target_wins += (g.home == target ? result : -result) == 1;
                target_ties += result == 0;
            }
        }

        Standings baseline(schedule, lottery);
        baseline.load(results);
        baseline.rank();
        std::copy(baseline.seeds.begin(), baseline.seeds.end(), row.begin());
        row[32] = target_wins;
        row[33] = target_ties;
        row[34] = baseline.unresolved > 0;
        row[35] = 0;
        if (league_report) {
            for (int t = 0; t < teams; ++t) ++all_baseline[t][baseline.seeds[t]];
            baseline_fallback += row[34];
        }
        for (int j = 0; j < scenarios; ++j) {
            const int index = forced[j], actual = results[index];
            std::array<PerTeam, 3> scenario_seeds{};
            for (int result = -1; result <= 1; ++result) {
                const int outcome = result + 1;
                PerTeam &chosen = scenario_seeds[outcome];
                chosen = baseline.seeds;
                if (actual != result) {
                    results[index] = result;
                    Standings counterfactual(schedule, lottery);
                    counterfactual.load(results);
                    counterfactual.rank();
                    chosen = counterfactual.seeds;
                    row[35] |= counterfactual.unresolved > 0;
                    results[index] = actual;
                }
                if (!league_report) row[36 + j * 4 + outcome] = chosen[target];
            }
            if (league_report) all_paired[j].add(scenario_seeds);
            row[39 + j * 4] = actual + 1;
        }
        if (league_report) {
            paired_fallback += row[35];
        } else {
            std::cout.write(reinterpret_cast<const char *>(row.data()), row.size());
        }
    }
    if (league_report) {
        std::cout << baseline_fallback << ' ' << paired_fallback << '\n';
        for (const auto &counts : all_baseline) {
            print_counts(counts);
            std::cout << '\n';
        }
        for (const auto &game : all_paired) {
            for (int t = 0; t < teams; ++t) {
                for (const auto &outcome : game.outcomes) print_counts(outcome[t]);
                std::cout << game.switches[t] << '\n';
            }
        }
    }
    return std::cout ? 0 : 1;
}
#endif
