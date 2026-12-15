#define SEEDING_TEST
#include "../seeding.cpp"
#include <cassert>
#include <iostream>

namespace {
struct Fixture {
    Schedule schedule;
    std::vector<int> results;

    void game(int home, int away, int result) {
        schedule.add({home, away, 2, .5});
        results.push_back(result);
    }

    Standings standings(const PerTeam &lottery) const {
        Standings state(schedule, lottery);
        state.load(results);
        return state;
    }
};
}

int main() {
    PerTeam lottery;
    std::iota(lottery.begin(), lottery.end(), 0);

    // A and B tie on their mini-league record. Once C is removed,
    // restarting gives B the tie on their direct match over A.
    Fixture division;
    division.game(1, 0, 1);
    division.game(0, 2, 1);
    division.game(0, 2, 1);
    division.game(1, 2, 0);
    division.game(1, 2, 0);
    division.game(0, 1, 0);
    auto same = division.standings(lottery);
    // Isolate a tie in overall percentage with equal records.
    for (int team : {0, 1, 2}) {
        same.total[team] = 6;
        division.schedule.played[team] = 6;
    }
    assert(same.record(0, {0, 1, 2}).compare(same.record(1, {0, 1, 2})) == 0);
    assert(same.pick({0, 1, 2}, true) == 1);

    // B sweeps both groups even though A has a superior conference record.
    Fixture wild;
    for (int t : {0, 4, 8}) wild.game(t, 12, 1);
    wild.game(4, 0, 1);
    wild.game(4, 8, 1);
    wild.game(0, 1, 1);
    wild.game(4, 5, -1);
    wild.game(4, 6, -1);
    auto cross = wild.standings(lottery);
    for (int t : {0, 4, 8, 12}) {
        cross.total[t] = 12;
        wild.schedule.played[t] = 12;
    }
    assert(cross.record(0, {1, 4, 5, 8, 12}).compare(
           cross.record(4, {0, 1, 5, 6, 8, 12})) > 0);
    assert(cross.pick({0, 4, 8}, false) == 4);
    assert(cross.pick({0, 4, 8, 12}, false) == 4);
    assert(cross.pick({0, 4}, false) == 4);

    // No sweep. Conference percentage removes C and leaves A and B
    // level, so direct head-to-head must be applied again.
    Fixture restart;
    restart.game(4, 0, 1);
    restart.game(0, 1, 1);
    restart.game(4, 5, -1);
    restart.game(8, 9, -1);
    auto reduced = restart.standings(lottery);
    restart.schedule.played.fill(17);
    for (int t : {0, 4, 8}) reduced.total[t] = 20;
    assert(reduced.sweep({0, 4, 8}) == (Group{0, 4, 8}));
    assert(reduced.pick({0, 4, 8}, false) == 4);

    // Two tied AFC East candidates. A's division rank excludes B from
    // the first comparison, even though B beats both outside contenders.
    Fixture filter;
    filter.game(0, 1, 1);
    filter.game(4, 0, 1);
    filter.game(8, 0, 1);
    filter.game(1, 4, 1);
    filter.game(1, 8, 1);
    filter.game(4, 8, 1);
    auto seeds = filter.standings(lottery);
    filter.schedule.played.fill(17);
    for (int t : {0, 1, 4, 8}) seeds.total[t] = 20;
    for (int t : {2, 5, 9, 13}) seeds.total[t] = 24;
    seeds.rank();
    assert(seeds.seeds[4] == 5);
    assert(seeds.seeds[8] == 6);
    assert(seeds.seeds[0] == 7);
    assert(seeds.seeds[1] == 0);

    // A tie counts for percentage but its opponent is excluded from SOV.
    Fixture strength;
    strength.game(0, 16, 1);
    strength.game(0, 17, 0);
    strength.game(4, 18, 1);
    strength.game(4, 19, 0);
    strength.game(16, 20, 1);
    strength.game(19, 21, 1);
    auto s = strength.standings(lottery);
    assert(s.strength(0, true).compare(s.strength(4, true)) > 0);
    assert(s.pick({4, 0}, false) == 0);

    std::cout << "Passed division restart, wild-card sweep, division filtering, SOV and ties\n";
}
