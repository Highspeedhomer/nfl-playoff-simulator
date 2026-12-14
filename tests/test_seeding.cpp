#define SEEDING_TEST
#include "../seeding.cpp"
#include <cassert>

int main() {
    PerTeam lottery{};
    std::iota(lottery.begin(), lottery.end(), 0);

    // A tie contributes half a win. H2H beats the division and conference record.
    Schedule schedule;
    schedule.add({0, 1, 2, .5});
    schedule.add({1, 0, 2, .5});
    schedule.add({2, 0, 2, .5});
    schedule.add({2, 1, 2, .5});
    Standings head_to_head(schedule, lottery);
    head_to_head.load({1, 0, 1, -1});
    assert(head_to_head.total[0] == head_to_head.total[1]);
    assert(head_to_head.pick({0, 1}, true) == 0);
    assert(head_to_head.record(0, {1}).compare(Fraction{3, 2}) == 0);

    // BUF beats both outsiders even though it has a worse conference record.
    Schedule cross_division;
    for (const Game game : {Game{0, 4, 2, .5}, {0, 8, 2, .5}, {4, 8, 2, .5},
                            {0, 1, 2, .5}, {0, 2, 2, .5}, {4, 5, 2, .5},
                            {8, 9, 2, .5}, {0, 16, 2, .5}, {0, 17, 2, .5},
                            {4, 18, 2, .5}, {4, 19, 2, .5}, {8, 20, 2, .5},
                            {8, 21, 2, .5}, {4, 6, 2, .5}, {8, 10, 2, .5}}) cross_division.add(game);
    Standings sweep(cross_division, lottery);
    sweep.load({1, 1, 0, -1, -1, 1, 1, 1, 0, 1, -1, 1, -1, 1, 1});
    assert(sweep.record(0, {1, 2, 4, 8}).compare(sweep.record(4, {0, 5, 6, 8})) < 0);
    assert(sweep.pick({0, 4, 8}, false) == 0);
    assert(sweep.unresolved == 0);

    // Common-opponent minimum counts games for each contender.
    const Group pair{0, 4};
    auto common_metric = [](int t) { return t == 0 ? Fraction{6, 3} : Fraction{2, 4}; };
    assert(Standings::best(pair, common_metric, 4) == pair);
    assert(Standings::best(pair, common_metric, 1) == Group{0});
    assert((Fraction{26, 16}.compare(Fraction{26, 17}) > 0));

    // Strength of victory counts defeated opponents; schedule includes ties and losses.
    Standings strengths(schedule, lottery);
    strengths.load({1, 0, 1, -1});
    assert(strengths.strength(0, true).games == 3);
    assert(strengths.strength(0, false).games == 8);
    assert(strengths.strength(0, true).points == strengths.total[1]);

    // Reuse the trial's lottery order if an outcome-only tiebreak is exhausted.
    Standings tied(schedule, lottery);
    tied.load({0, 0, 0, 0});
    assert(tied.pick({1, 0}, true) == 0);
    assert(tied.unresolved == 1);
}
