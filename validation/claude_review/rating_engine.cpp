// Experimental engine for the December 2026 second-opinion review. Not used in production.
// Reuses the production Standings/tiebreak code unchanged and adds two options that the
// production engine lacks: per-trial team-strength uncertainty (sigma, Elo points) and
// in-simulation rating updates after each simulated game (k_hot, 538 style).
//
// stdin:  count trials seed hfa sigma k_hot tie_rate
//         32 base ratings (Elo scale, TEAMS order)
//         count lines: home away fixed neutral override
//            fixed: 2 future, 1 home win, 0 tie, -1 away win
//            override: home win probability before ties, or -1 to use ratings
// stdout: per trial 65 bytes: 32 seeds, 32 win counts, 1 fallback flag
#define SEEDING_TEST
#include "../../seeding.cpp"
#include <cmath>

int main() {
    std::ios::sync_with_stdio(false);
    int count, trials;
    uint64_t seed;
    double hfa, sigma, k_hot, tie;
    if (!(std::cin >> count >> trials >> seed >> hfa >> sigma >> k_hot >> tie)) return 1;
    std::array<double, teams> base{};
    for (double &r : base) if (!(std::cin >> r)) return 1;
    Schedule schedule;
    std::vector<int> neutral(count);
    std::vector<double> override_p(count);
    for (int i = 0; i < count; ++i) {
        Game g{};
        if (!(std::cin >> g.home >> g.away >> g.fixed >> neutral[i] >> override_p[i])) return 1;
        schedule.add(g);
    }
    std::mt19937_64 rng(seed);
    std::normal_distribution<double> noise(0.0, sigma > 0 ? sigma : 1.0);
    std::vector<int> results(count);
    std::vector<unsigned char> row(65);
    PerTeam lottery;
    const double ln10_400 = std::log(10.0) / 400.0;
    for (int trial = 0; trial < trials; ++trial) {
        std::iota(lottery.begin(), lottery.end(), 0);
        std::shuffle(lottery.begin(), lottery.end(), rng);
        std::array<double, teams> rating = base;
        std::array<double, teams> offset{};
        if (sigma > 0) for (int t = 0; t < teams; ++t) offset[t] = noise(rng);
        for (int t = 0; t < teams; ++t) rating[t] += offset[t];
        PerTeam wins{};
        for (int i = 0; i < count; ++i) {
            const auto &g = schedule.games[i];
            int result = g.fixed;
            if (result == 2) {
                double p;
                if (override_p[i] >= 0) {
                    // Shift a fixed probability by this trial's strength draw and hot updates.
                    const double drift = (rating[g.home] - base[g.home]) - (rating[g.away] - base[g.away]);
                    const double logit = std::log(override_p[i] / (1 - override_p[i])) + drift * ln10_400;
                    p = 1 / (1 + std::exp(-logit));
                } else {
                    const double diff = rating[g.home] - rating[g.away] + (neutral[i] ? 0 : hfa);
                    p = 1 / (1 + std::pow(10.0, -diff / 400));
                }
                const double u = std::generate_canonical<double, 53>(rng);
                result = u < tie ? 0 : (u < tie + (1 - tie) * p ? 1 : -1);
                if (k_hot > 0) {
                    const double shift = k_hot * ((result + 1) / 2.0 - p);
                    rating[g.home] += shift;
                    rating[g.away] -= shift;
                }
            }
            results[i] = result;
            if (result == 1) ++wins[g.home];
            if (result == -1) ++wins[g.away];
        }
        Standings st(schedule, lottery);
        st.load(results);
        st.rank();
        for (int t = 0; t < teams; ++t) { row[t] = st.seeds[t]; row[32 + t] = wins[t]; }
        row[64] = st.unresolved > 0;
        std::cout.write(reinterpret_cast<const char *>(row.data()), row.size());
    }
    return std::cout ? 0 : 1;
}
