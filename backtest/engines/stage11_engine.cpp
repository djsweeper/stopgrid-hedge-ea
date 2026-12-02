#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <vector>
#include <omp.h>

struct alignas(64) CompactBar {
    float bo, bh, bl, bc;
    float ao, ah, al, ac;
    float atr_d1, atr_h1;
    float h4_range_ratio;   // Causal completed 4-hour High-Low range / D1 ATR(14) (Squeeze indicator)
    float er_12h;           // Causal completed 12-hour Kaufman Efficiency Ratio [0..1]
    int32_t day_idx;
    int32_t ts_rel;
    uint8_t is_rollover;
    uint8_t is_day_end;
    uint8_t utc_hour;
    uint8_t utc_wd;
};

struct MarketData {
    int64_t n_bars = 0;
    int64_t n_days = 0;
    int64_t oos_start_idx = 0;
    int64_t ts0 = 0;
    double median_spread = 0.0;
    std::vector<CompactBar> bars;
};

static MarketData G_DATA;

extern "C" {

int load_data_s11(const char* path, int mirror_bear, double spread_mult) {
    FILE* f = std::fopen(path, "rb");
    if (!f) return -1;
    int64_t hdr[3];
    if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    G_DATA.n_bars = hdr[0];
    G_DATA.n_days = hdr[1];
    G_DATA.oos_start_idx = hdr[2];
    size_t n = static_cast<size_t>(G_DATA.n_bars);

    std::vector<int64_t> ts_sec(n);
    std::vector<int32_t> day_idx(n), is_rollover(n);
    std::vector<double> bo(n), bh(n), bl(n), bc(n), ao(n), ah(n), al(n), ac(n), atr_d1(n), atr_h1_in(n);
    bool ok = true;
    ok &= (std::fread(ts_sec.data(), sizeof(int64_t), n, f) == n);
    ok &= (std::fread(day_idx.data(), sizeof(int32_t), n, f) == n);
    ok &= (std::fread(is_rollover.data(), sizeof(int32_t), n, f) == n);
    ok &= (std::fread(bo.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(bh.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(bl.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(bc.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(ao.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(ah.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(al.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(ac.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(atr_d1.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(atr_h1_in.data(), sizeof(double), n, f) == n);
    std::fclose(f);
    if (!ok) return -3;

    if (mirror_bear) {
        double p0 = 0.5 * (bo[0] + ao[0]);
        double K = 4300.0 * p0;
        for (size_t i = 0; i < n; ++i) {
            double mo = 0.5 * (bo[i] + ao[i]), ho = 0.5 * (ao[i] - bo[i]);
            double mh = 0.5 * (bh[i] + ah[i]), hh = 0.5 * (ah[i] - bh[i]);
            double ml = 0.5 * (bl[i] + al[i]), hl = 0.5 * (al[i] - bl[i]);
            double mc = 0.5 * (bc[i] + ac[i]), hc = 0.5 * (ac[i] - bc[i]);

            double nmo = K / mo, nho = ho * (nmo / mo);
            double nmh = K / ml, nhh = hl * (nmh / ml);
            double nml = K / mh, nhl = hh * (nml / mh);
            double nmc = K / mc, nhc = hc * (nmc / mc);

            bo[i] = nmo - nho; ao[i] = nmo + nho;
            bh[i] = nmh - nhh; ah[i] = nmh + nhh;
            bl[i] = nml - nhl; al[i] = nml + nhl;
            bc[i] = nmc - nhc; ac[i] = nmc + nhc;
        }
        int32_t cur_d = day_idx[0];
        double d_hi = 0.5 * (bh[0] + ah[0]), d_lo = 0.5 * (bl[0] + al[0]), d_cl = 0.5 * (bc[0] + ac[0]);
        double prev_d_cl = 0.5 * (bo[0] + ao[0]), d_atr = 50.0;
        int d_cnt = 0;
        for (size_t i = 0; i < n; ++i) {
            if (day_idx[i] != cur_d) {
                double tr = std::max(d_hi - d_lo, std::max(std::abs(d_hi - prev_d_cl), std::abs(d_lo - prev_d_cl)));
                d_cnt++;
                if (d_cnt <= 14) d_atr = ((d_cnt - 1) * d_atr + tr) / d_cnt;
                else d_atr = d_atr * (13.0 / 14.0) + tr * (1.0 / 14.0);
                prev_d_cl = d_cl;
                cur_d = day_idx[i];
                d_hi = 0.5 * (bh[i] + ah[i]);
                d_lo = 0.5 * (bl[i] + al[i]);
                d_cl = 0.5 * (bc[i] + ac[i]);
            } else {
                double mh = 0.5 * (bh[i] + ah[i]), ml = 0.5 * (bl[i] + al[i]);
                if (mh > d_hi) d_hi = mh;
                if (ml < d_lo) d_lo = ml;
                d_cl = 0.5 * (bc[i] + ac[i]);
            }
            atr_d1[i] = d_atr;
        }
    }

    if (spread_mult > 1.0001) {
        for (size_t i = 0; i < n; ++i) {
            auto widen = [&](double& b, double& a) {
                double m = 0.5 * (b + a);
                double h = 0.5 * (a - b) * spread_mult;
                b = m - h; a = m + h;
            };
            widen(bo[i], ao[i]); widen(bh[i], ah[i]);
            widen(bl[i], al[i]); widen(bc[i], ac[i]);
        }
    }

    // Strictly causal H1 ATR(14), 4-hour Range Ratio (Squeeze), and 12-hour Kaufman ER
    std::vector<float> causal_h1_atr(n, 0.0f);
    std::vector<float> causal_h4_ratio(n, 0.5f);
    std::vector<float> causal_er12(n, 0.5f);

    int64_t cur_hb = ts_sec[0] / 3600;
    double h_hi = 0.5 * (bh[0] + ah[0]), h_lo = 0.5 * (bl[0] + al[0]), h_cl = 0.5 * (bc[0] + ac[0]);
    double prev_h_cl = 0.5 * (bo[0] + ao[0]), h_atr = h_hi - h_lo;
    int h_cnt = 0;

    // Ring buffers of completed H1 bars (size 16)
    double ring_hi[16], ring_lo[16], ring_cl[16];
    int ring_len = 0, ring_pos = 0;
    double cur_h4_ratio = 0.5, cur_er12 = 0.5;

    std::vector<double> sp_sample;
    sp_sample.reserve(n / 60 + 10);

    for (size_t i = 0; i < n; ++i) {
        if (i % 60 == 0) sp_sample.push_back(ao[i] - bo[i]);
        int64_t hb = ts_sec[i] / 3600;
        if (hb != cur_hb) {
            double tr = std::max(h_hi - h_lo, std::max(std::abs(h_hi - prev_h_cl), std::abs(h_lo - prev_h_cl)));
            h_cnt++;
            if (h_cnt <= 14) h_atr = ((h_cnt - 1) * h_atr + tr) / h_cnt;
            else h_atr = h_atr * (13.0 / 14.0) + tr * (1.0 / 14.0);

            ring_hi[ring_pos] = h_hi;
            ring_lo[ring_pos] = h_lo;
            ring_cl[ring_pos] = h_cl;
            ring_pos = (ring_pos + 1) & 15;
            if (ring_len < 16) ring_len++;

            // 4-hour rolling range / D1 ATR
            if (ring_len >= 4 && atr_d1[i] > 1e-8) {
                double mx = -1e18, mn = 1e18;
                for (int k = 1; k <= 4; ++k) {
                    int idx = (ring_pos - k) & 15;
                    if (ring_hi[idx] > mx) mx = ring_hi[idx];
                    if (ring_lo[idx] < mn) mn = ring_lo[idx];
                }
                cur_h4_ratio = (mx - mn) / atr_d1[i];
            }
            // 12-hour Kaufman Efficiency Ratio
            if (ring_len >= 13) {
                int idx_now = (ring_pos - 1) & 15;
                int idx_old = (ring_pos - 13) & 15;
                double net_move = std::abs(ring_cl[idx_now] - ring_cl[idx_old]);
                double path_sum = 0.0;
                for (int k = 1; k <= 12; ++k) {
                    int a = (ring_pos - k) & 15;
                    int b_i = (ring_pos - k - 1) & 15;
                    path_sum += std::abs(ring_cl[a] - ring_cl[b_i]);
                }
                cur_er12 = (path_sum > 1e-9) ? (net_move / path_sum) : 0.0;
            }

            prev_h_cl = h_cl;
            cur_hb = hb;
            h_hi = 0.5 * (bh[i] + ah[i]);
            h_lo = 0.5 * (bl[i] + al[i]);
            h_cl = 0.5 * (bc[i] + ac[i]);
        } else {
            double mh = 0.5 * (bh[i] + ah[i]), ml = 0.5 * (bl[i] + al[i]);
            if (mh > h_hi) h_hi = mh;
            if (ml < h_lo) h_lo = ml;
            h_cl = 0.5 * (bc[i] + ac[i]);
        }
        causal_h1_atr[i] = static_cast<float>(h_atr > 0.0 ? h_atr : atr_d1[i] * 0.2);
        causal_h4_ratio[i] = static_cast<float>(cur_h4_ratio);
        causal_er12[i] = static_cast<float>(cur_er12);
    }

    std::nth_element(sp_sample.begin(), sp_sample.begin() + sp_sample.size() / 2, sp_sample.end());
    G_DATA.median_spread = std::max(1e-7, sp_sample[sp_sample.size() / 2]);

    G_DATA.ts0 = ts_sec[0];
    G_DATA.bars.resize(n);
    for (size_t i = 0; i < n; ++i) {
        CompactBar& b = G_DATA.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]);
        b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]);
        b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(atr_d1[i]);
        b.atr_h1 = causal_h1_atr[i];
        b.h4_range_ratio = causal_h4_ratio[i];
        b.er_12h = causal_er12[i];
        b.day_idx = day_idx[i];
        b.ts_rel = static_cast<int32_t>(ts_sec[i] - G_DATA.ts0);
        b.is_rollover = static_cast<uint8_t>(is_rollover[i]);
        b.is_day_end = (i + 1 == n || day_idx[i + 1] != day_idx[i]) ? 1 : 0;
        b.utc_hour = static_cast<uint8_t>((ts_sec[i] % 86400) / 3600);
        b.utc_wd = static_cast<uint8_t>(((ts_sec[i] / 86400) + 3) % 7);
    }
    return 0;
}

double get_median_spread_s11() { return G_DATA.median_spread; }

struct S11Config {
    int32_t start_idx;
    int32_t end_idx;
    int32_t first_half;
    int32_t target_mode;        // 0 = Fixed USD, 1 = DynATR
    int32_t vol_target_mode;    // 0 = Fixed base_lot, 1 = Compounding Equity*vol_risk_pct/ATR, 2 = Static InitialBal*vol_risk_pct/ATR
    int32_t n_slots;            // 1..8 independent staggered slots sharing the SAME account & margin!
    int32_t stagger_mode;       // 0 = none, 1 = min time (hours), 2 = min price (atr mult), 3 = both time & price
    int32_t lot_ladder_mode;    // 0 = geometric (lot_mult^k), 1 = Fib (1,2,3,5,8,13..), 2 = SoftFib (1,1,2,3,5,8..), 3 = Exact BE Solver (all lvls), 4 = Hedge-L1 + Exact BE Solver (lvl>=2)
    int32_t session_start_h;
    int32_t session_end_h;
    int32_t friday_cutoff_h;
    int32_t is_jpy_quote;

    double initial_balance;
    double base_lot;
    double base_lot_min;
    double base_lot_max;
    double vol_risk_pct;        // e.g. 0.0020 (0.20% equity per 1 D1 ATR)
    double step_val;
    double step_mult;
    double lot_mult;
    double target_val;
    double be_dist_mult;        // For lot_ladder_mode 3/4: desired breakout distance in multiples of h_step (e.g. 0.8..1.5)
    double stagger_hours;       // For stagger_mode 1/3
    double stagger_price_atr;   // For stagger_mode 2/3 (min distance from any active slot center in D1 ATR)
    double slippage_entry;
    double slippage_close;
    double max_spread_mult;
    double max_h1_d1_ratio;
    double max_squeeze_ratio;   // 0 = off, else h4_range_ratio <= max_squeeze_ratio
    double min_er_12h;          // 0 = off, else er_12h >= min_er_12h
    double max_er_12h;          // 0 = off, else er_12h <= max_er_12h

    double contract_size;
    double min_step_floor;
    double leverage;
    double stopout_level;
    double comm_per_lot;
    double swap_long_annual;
    double swap_short_annual;
};

struct S11Result {
    int32_t blown;
    int64_t blown_ts;
    double final_equity;
    double total_return_pct;
    double cagr_pct;
    double max_dd_pct;
    double max_dd_usd;
    double calmar;
    double daily_sharpe;
    double avg_round_pnl;
    double avg_base_lot;
    int32_t rounds_closed;
    int32_t max_orders_round;
    double max_open_lots;
    double max_round_days;
    double total_swap;
    double total_comm;
};

struct SlotState {
    bool act = false;
    double ctr = 0.0, step = 0.0, tgt = 0.0, r_base_lot = 0.01;
    int32_t open_ts = 0, b_lvl = 0, s_lvl = 0;
    double b_lots = 0.0, s_lots = 0.0, b_not = 0.0, s_not = 0.0, r_swap = 0.0, r_comm = 0.0;
    double nb_trig = 1e18, ns_trig = -1e18, b_off = 0.0, s_off = 0.0;
};

static inline double rlot(double x, double mn = 0.01, double mx = 100.0) {
    double r = std::floor(x * 100.0 + 0.5) * 0.01;
    return std::max(mn, std::min(mx, r));
}
static inline double pnl_u(double dl, double px, double cs, int jpy) { return jpy ? (dl * cs / px) : (dl * cs); }
static inline double mrg_u(double l, double px, double cs, double lev, int jpy) { return jpy ? (l * cs / lev) : (l * cs * px / lev); }

static double fib_mult(int lvl, bool soft) {
    // soft=false: 1, 2, 3, 5, 8, 13, 21, 34, 55...
    // soft=true:  1, 1, 2, 3, 5, 8, 13, 21, 34...
    static const double F1[16] = {1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 610, 987, 1597};
    static const double F2[16] = {1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 610, 987};
    int idx = std::max(0, std::min(15, lvl - 1));
    return soft ? F2[idx] : F1[idx];
}

static S11Result sim_s11(const S11Config& cfg, double* out_eq, int32_t* out_n) {
    S11Result res;
    std::memset(&res, 0, sizeof(res));
    const int32_t start = std::max(0, cfg.start_idx);
    const int32_t end = std::min(static_cast<int32_t>(G_DATA.n_bars), cfg.end_idx);
    if (start >= end) return res;

    const CompactBar* bars = G_DATA.bars.data();
    const double half_comm = 0.5 * cfg.comm_per_lot;
    const double sw_l = cfg.swap_long_annual / 365.0;
    const double sw_s = cfg.swap_short_annual / 365.0;
    const double sp_lim = (cfg.max_spread_mult > 0.0) ? (cfg.max_spread_mult * G_DATA.median_spread) : 1e18;
    const int n_slots = std::max(1, std::min(8, cfg.n_slots));
    const double stag_sec = cfg.stagger_hours * 3600.0;

    double balance = cfg.initial_balance;
    double cur_eq = cfg.initial_balance;
    double peak_eq = cfg.initial_balance;
    double max_dd_u = 0.0, max_dd_p = 0.0;
    double tot_comm = 0.0, tot_swap = 0.0, sum_rpnl = 0.0, sum_blot = 0.0;
    int32_t rounds_started = 0;
    int32_t last_open_ts = -1000000000;

    const int32_t first_day = bars[start].day_idx;
    const int32_t last_day = bars[end - 1].day_idx;
    const int32_t n_days = last_day - first_day + 1;
    std::vector<double> daily_eq(n_days, cfg.initial_balance);
    std::vector<uint8_t> day_seen(n_days, 0);

    SlotState slots[8];

    auto can_open_env = [&](const CompactBar& b) -> bool {
        if (cfg.friday_cutoff_h >= 0 && b.utc_wd == 4 && b.utc_hour >= cfg.friday_cutoff_h) return false;
        if (cfg.friday_cutoff_h >= 0 && (b.utc_wd == 5 || b.utc_wd == 6)) return false;
        if (cfg.session_start_h >= 0 && cfg.session_end_h >= 0) {
            int h = b.utc_hour;
            if (cfg.session_start_h < cfg.session_end_h) {
                if (h < cfg.session_start_h || h >= cfg.session_end_h) return false;
            } else {
                if (h < cfg.session_start_h && h >= cfg.session_end_h) return false;
            }
        }
        if (cfg.max_spread_mult > 0.0 && (b.ao - b.bo) > sp_lim) return false;
        if (cfg.max_h1_d1_ratio > 0.0 && b.atr_d1 > 0.0f && (b.atr_h1 / b.atr_d1) > cfg.max_h1_d1_ratio) return false;
        if (cfg.max_squeeze_ratio > 0.0 && b.h4_range_ratio > cfg.max_squeeze_ratio) return false;
        if (cfg.min_er_12h > 0.0 && b.er_12h < cfg.min_er_12h) return false;
        if (cfg.max_er_12h > 0.0 && b.er_12h > cfg.max_er_12h) return false;
        return true;
    };

    auto can_stagger = [&](const CompactBar& b, double mid) -> bool {
        if (n_slots <= 1 || cfg.stagger_mode == 0) return true;
        if (cfg.stagger_mode == 1 || cfg.stagger_mode == 3) {
            if ((b.ts_rel - last_open_ts) < stag_sec) return false;
        }
        if (cfg.stagger_mode == 2 || cfg.stagger_mode == 3) {
            double min_dist = cfg.stagger_price_atr * b.atr_d1;
            for (int k = 0; k < n_slots; ++k) {
                if (slots[k].act && std::abs(mid - slots[k].ctr) < min_dist) return false;
            }
        }
        return true;
    };

    auto start_slot = [&](SlotState& st, const CompactBar& b) {
        double mid = 0.5 * (b.bo + b.ao);
        double blot = cfg.base_lot;
        if (cfg.vol_target_mode == 1 || cfg.vol_target_mode == 2) {
            double ref_eq = (cfg.vol_target_mode == 1) ? std::min(balance, cur_eq) : cfg.initial_balance;
            double atr_1lot = pnl_u(b.atr_d1, mid, cfg.contract_size, cfg.is_jpy_quote);
            if (atr_1lot > 1e-6 && ref_eq > 0.0) {
                double raw = (ref_eq * cfg.vol_risk_pct) / atr_1lot;
                blot = rlot(raw, cfg.base_lot_min, cfg.base_lot_max);
            } else {
                blot = cfg.base_lot_min;
            }
        }
        st.r_base_lot = blot;
        sum_blot += blot;
        rounds_started++;
        st.ctr = mid;
        st.step = std::max(cfg.min_step_floor, b.atr_d1 * cfg.step_val);
        if (cfg.target_mode == 1) {
            double atr_u = pnl_u(b.atr_d1 * blot, mid, cfg.contract_size, cfg.is_jpy_quote);
            st.tgt = std::max(5.0 * (blot / std::max(0.01, cfg.base_lot)), cfg.target_val * atr_u);
        } else {
            st.tgt = cfg.target_val * (blot / std::max(0.01, cfg.base_lot));
        }
        st.open_ts = b.ts_rel;
        st.act = true;
        st.b_lvl = 0; st.s_lvl = 0;
        st.b_lots = 0.0; st.s_lots = 0.0; st.b_not = 0.0; st.s_not = 0.0;
        st.r_swap = 0.0; st.r_comm = 0.0;
        double foff = cfg.first_half ? (0.5 * st.step) : st.step;
        st.b_off = foff; st.s_off = foff;
        st.nb_trig = st.ctr + foff; st.ns_trig = st.ctr - foff;
        last_open_ts = b.ts_rel;
    };

    auto calc_next_lot = [&](const SlotState& st, bool is_buy, int next_lvl, double fill, double cur_sp) -> double {
        if (cfg.lot_ladder_mode == 0) {
            return rlot(st.r_base_lot * std::pow(cfg.lot_mult, next_lvl - 1), 0.01, 50.0);
        }
        if (cfg.lot_ladder_mode == 1) {
            return rlot(st.r_base_lot * fib_mult(next_lvl, false), 0.01, 50.0);
        }
        if (cfg.lot_ladder_mode == 2) {
            return rlot(st.r_base_lot * fib_mult(next_lvl, true), 0.01, 50.0);
        }
        // Mode 3: Exact BE Solver (all levels after 1st order)
        // Mode 4: Hedge-First (keep lvl 1 symmetric = r_base_lot), Exact BE Solver from lvl >= 2
        if ((st.b_lvl == 0 && st.s_lvl == 0) || (cfg.lot_ladder_mode == 4 && next_lvl == 1)) {
            return st.r_base_lot;
        }
        double D = std::max(cfg.min_step_floor, cfg.be_dist_mult * st.step);
        double p_exit_b = is_buy ? (fill + D) : (fill - D);
        double p_exit_a = p_exit_b + cur_sp;
        if (p_exit_b <= 1e-6) p_exit_b = 1e-6;
        if (p_exit_a <= 1e-6) p_exit_a = 1e-6;
        double eb = (st.b_lots > 0.0) ? (pnl_u(p_exit_b * st.b_lots - st.b_not, p_exit_b, cfg.contract_size, cfg.is_jpy_quote) - st.b_lots * half_comm) : 0.0;
        double es = (st.s_lots > 0.0) ? (pnl_u(st.s_not - p_exit_a * st.s_lots, p_exit_a, cfg.contract_size, cfg.is_jpy_quote) - st.s_lots * half_comm) : 0.0;
        double e_net = eb + es - st.r_comm + st.r_swap;
        double need = st.tgt - e_net;
        if (need <= 0.0) return st.r_base_lot;
        double per_lot = pnl_u(D, is_buy ? p_exit_b : p_exit_a, cfg.contract_size, cfg.is_jpy_quote) - cfg.comm_per_lot;
        if (per_lot <= 1e-6) return rlot(st.r_base_lot * std::pow(2.0, next_lvl - 1), 0.01, 50.0);
        return rlot(std::max(st.r_base_lot, need / per_lot), 0.01, 50.0);
    };

    auto close_slot = [&](SlotState& st, double cb, double ca, int32_t bar_idx) {
        double ecb = cb - cfg.slippage_close, eca = ca + cfg.slippage_close;
        double bp = (st.b_lots > 0.0) ? pnl_u(ecb * st.b_lots - st.b_not, ecb, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double sp = (st.s_lots > 0.0) ? pnl_u(st.s_not - eca * st.s_lots, eca, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double cc = (st.b_lots + st.s_lots) * half_comm;
        double realized = bp + sp - cc;
        double rnet = realized - st.r_comm + st.r_swap;
        double slip_d = pnl_u(cfg.slippage_close * (st.b_lots + st.s_lots), 0.5*(cb+ca), cfg.contract_size, cfg.is_jpy_quote);
        double cap = st.tgt - slip_d;
        if (rnet > cap) {
            realized -= (rnet - cap);
            rnet = cap;
        }
        balance += realized;
        tot_comm += cc;
        sum_rpnl += rnet;
        double ddays = static_cast<double>(bars[bar_idx].ts_rel - st.open_ts) / 86400.0;
        if (ddays > res.max_round_days) res.max_round_days = ddays;
        res.rounds_closed++;
        st.act = false;
        st.b_lvl = 0; st.s_lvl = 0;
        st.b_lots = 0.0; st.s_lots = 0.0; st.b_not = 0.0; st.s_not = 0.0;
        st.r_swap = 0.0; st.r_comm = 0.0;
    };

    for (int32_t i = start; i < end; ++i) {
        const CompactBar& b = bars[i];

        if (__builtin_expect(b.is_rollover > 0, 0)) {
            double mo = 0.5 * (b.bo + b.ao);
            for (int k = 0; k < n_slots; ++k) {
                SlotState& st = slots[k];
                if (st.act && (st.b_lots > 0.0 || st.s_lots > 0.0)) {
                    double sw = 0.0;
                    if (st.b_lots > 0.0 && sw_l != 0.0) sw -= (cfg.is_jpy_quote ? st.b_lots*cfg.contract_size : st.b_lots*cfg.contract_size*mo) * sw_l * b.is_rollover;
                    if (st.s_lots > 0.0 && sw_s != 0.0) sw -= (cfg.is_jpy_quote ? st.s_lots*cfg.contract_size : st.s_lots*cfg.contract_size*mo) * sw_s * b.is_rollover;
                    balance += sw; tot_swap += sw; st.r_swap += sw;
                }
            }
        }

        // Open inactive slots if env & staggering allow (at most 1 new slot per bar when staggered)
        bool has_inactive = false;
        for (int k = 0; k < n_slots; ++k) if (!slots[k].act) { has_inactive = true; break; }
        if (has_inactive && can_open_env(b)) {
            double mid = 0.5 * (b.bo + b.ao);
            for (int k = 0; k < n_slots; ++k) {
                if (!slots[k].act) {
                    if (can_stagger(b, mid)) {
                        start_slot(slots[k], b);
                        if (cfg.stagger_mode != 0) break;
                    }
                }
            }
        }

        // Fast skip if no active slot has open positions AND no pending trigger can be hit on this bar
        bool need_sim = false;
        for (int k = 0; k < n_slots; ++k) {
            const SlotState& st = slots[k];
            if (!st.act) continue;
            if (st.b_lots > 0.0 || st.s_lots > 0.0 || b.ah >= st.nb_trig || b.bl <= st.ns_trig) {
                need_sim = true;
                break;
            }
        }
        if (!need_sim) {
            cur_eq = balance;
            if (b.is_day_end || i + 1 == end) {
                int32_t d = b.day_idx - first_day;
                daily_eq[d] = balance; day_seen[d] = 1;
            }
            continue;
        }

        bool bull = (b.bc >= b.bo);
        double sb[4] = {b.bo, bull ? b.bl : b.bh, bull ? b.bh : b.bl, b.bc};
        double sa[4] = {b.ao, bull ? b.al : b.ah, bull ? b.ah : b.al, b.ac};

        for (int s = 0; s < 4; ++s) {
            double cb = sb[s], ca = sa[s];
            double cur_sp = std::max(0.0, ca - cb);
            double float_pnl = 0.0, tot_b = 0.0, tot_s = 0.0;

            for (int k = 0; k < n_slots; ++k) {
                const SlotState& st = slots[k];
                if (!st.act) continue;
                if (st.b_lots > 0.0) float_pnl += pnl_u(cb * st.b_lots - st.b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - st.b_lots * half_comm;
                if (st.s_lots > 0.0) float_pnl += pnl_u(st.s_not - ca * st.s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - st.s_lots * half_comm;
                tot_b += st.b_lots; tot_s += st.s_lots;
            }
            cur_eq = balance + float_pnl;
            if (tot_b + tot_s > res.max_open_lots) res.max_open_lots = tot_b + tot_s;

            if (cur_eq > peak_eq) peak_eq = cur_eq;
            double ddu = peak_eq - cur_eq;
            if (ddu > max_dd_u) max_dd_u = ddu;
            if (peak_eq > 0.0 && ddu > max_dd_p * peak_eq) max_dd_p = ddu / peak_eq;

            double um = mrg_u(std::max(tot_b, tot_s), 0.5*(cb+ca), cfg.contract_size, cfg.leverage, cfg.is_jpy_quote);
            if (cur_eq <= 0.0 || (um > 0.0 && cur_eq <= cfg.stopout_level * um)) {
                res.blown = 1; res.blown_ts = G_DATA.ts0 + b.ts_rel;
                balance = 0.0; cur_eq = 0.0;
                break;
            }

            // Process each active slot
            for (int k = 0; k < n_slots; ++k) {
                SlotState& st = slots[k];
                if (!st.act) continue;

                if (st.b_lots > 0.0 || st.s_lots > 0.0) {
                    double hb = (st.b_lots > 0.0) ? (pnl_u(cb * st.b_lots - st.b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - st.b_lots * half_comm) : 0.0;
                    double hs = (st.s_lots > 0.0) ? (pnl_u(st.s_not - ca * st.s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - st.s_lots * half_comm) : 0.0;
                    if (hb + hs - st.r_comm + st.r_swap >= st.tgt) {
                        close_slot(st, cb, ca, i);
                        continue;
                    }
                }

                int g1 = 0;
                while (st.act && ca >= st.nb_trig && st.b_lvl < 40 && ++g1 < 20) {
                    double fill = ((s == 0 && ca > st.nb_trig) ? ca : st.nb_trig) + cfg.slippage_entry;
                    int nl = st.b_lvl + 1;
                    double lot = calc_next_lot(st, true, nl, fill, cur_sp);
                    st.b_lvl = nl;
                    double c = lot * half_comm;
                    balance -= c; tot_comm += c; st.r_comm += c;
                    st.b_lots += lot; st.b_not += fill * lot;
                    st.b_off += st.step * std::pow(cfg.step_mult, st.b_lvl - 1);
                    st.nb_trig = st.ctr + st.b_off;
                    if (st.b_lvl + st.s_lvl > res.max_orders_round) res.max_orders_round = st.b_lvl + st.s_lvl;
                    double bp2 = pnl_u(cb*st.b_lots - st.b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - st.b_lots*half_comm;
                    double sp2 = (st.s_lots > 0.0) ? (pnl_u(st.s_not - ca*st.s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - st.s_lots*half_comm) : 0.0;
                    if (bp2 + sp2 - st.r_comm + st.r_swap >= st.tgt) { close_slot(st, cb, ca, i); break; }
                }
                int g2 = 0;
                while (st.act && cb <= st.ns_trig && st.s_lvl < 40 && ++g2 < 20) {
                    double fill = ((s == 0 && cb < st.ns_trig) ? cb : st.ns_trig) - cfg.slippage_entry;
                    int nl = st.s_lvl + 1;
                    double lot = calc_next_lot(st, false, nl, fill, cur_sp);
                    st.s_lvl = nl;
                    double c = lot * half_comm;
                    balance -= c; tot_comm += c; st.r_comm += c;
                    st.s_lots += lot; st.s_not += fill * lot;
                    st.s_off += st.step * std::pow(cfg.step_mult, st.s_lvl - 1);
                    st.ns_trig = st.ctr - st.s_off;
                    if (st.b_lvl + st.s_lvl > res.max_orders_round) res.max_orders_round = st.b_lvl + st.s_lvl;
                    double bp2 = (st.b_lots > 0.0) ? (pnl_u(cb*st.b_lots - st.b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - st.b_lots*half_comm) : 0.0;
                    double sp2 = pnl_u(st.s_not - ca*st.s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - st.s_lots*half_comm;
                    if (bp2 + sp2 - st.r_comm + st.r_swap >= st.tgt) { close_slot(st, cb, ca, i); break; }
                }
            }
        }

        if (b.is_day_end || i + 1 == end || res.blown) {
            int32_t d = b.day_idx - first_day;
            daily_eq[d] = cur_eq; day_seen[d] = 1;
        }
        if (res.blown) {
            int32_t d = b.day_idx - first_day;
            for (int32_t dd = d + 1; dd < n_days; ++dd) daily_eq[dd] = balance;
            break;
        }
    }

    double final_eq = balance;
    if (!res.blown) {
        const CompactBar& lb = bars[end - 1];
        for (int k = 0; k < n_slots; ++k) {
            const SlotState& st = slots[k];
            if (!st.act) continue;
            if (st.b_lots > 0.0) final_eq += pnl_u(lb.bc*st.b_lots - st.b_not, lb.bc, cfg.contract_size, cfg.is_jpy_quote) - st.b_lots*half_comm;
            if (st.s_lots > 0.0) final_eq += pnl_u(st.s_not - lb.ac*st.s_lots, lb.ac, cfg.contract_size, cfg.is_jpy_quote) - st.s_lots*half_comm;
        }
        if (final_eq < 0.0) final_eq = 0.0;
    }

    double prev_e = cfg.initial_balance;
    std::vector<double> dret;
    dret.reserve(n_days);
    for (int32_t d = 0; d < n_days; ++d) {
        if (!day_seen[d]) daily_eq[d] = prev_e;
        else {
            if (prev_e > 1e-6) dret.push_back((daily_eq[d] - prev_e) / prev_e);
            prev_e = daily_eq[d];
        }
    }
    double sharpe = 0.0;
    if (!res.blown && dret.size() > 30) {
        double mean = 0.0;
        for (double r : dret) mean += r;
        mean /= static_cast<double>(dret.size());
        double var = 0.0;
        for (double r : dret) { double df = r - mean; var += df * df; }
        double sd = std::sqrt(var / static_cast<double>(dret.size()));
        if (sd > 1e-12) sharpe = (mean / sd) * std::sqrt(252.0);
    }

    double years = static_cast<double>(bars[end - 1].ts_rel - bars[start].ts_rel) / (365.25 * 86400.0);
    double tot_ret = (final_eq / cfg.initial_balance - 1.0) * 100.0;
    double cagr = (!res.blown && final_eq > 0.0 && years > 0.05) ? ((std::pow(final_eq / cfg.initial_balance, 1.0 / years) - 1.0) * 100.0) : -100.0;
    if (res.blown) { tot_ret = -100.0; max_dd_p = 1.0; }

    res.final_equity = final_eq;
    res.total_return_pct = tot_ret;
    res.cagr_pct = cagr;
    res.max_dd_pct = max_dd_p * 100.0;
    res.max_dd_usd = max_dd_u;
    res.calmar = (!res.blown && res.max_dd_pct > 0.01) ? (cagr / res.max_dd_pct) : -99.0;
    res.daily_sharpe = sharpe;
    res.avg_round_pnl = (res.rounds_closed > 0) ? (sum_rpnl / res.rounds_closed) : 0.0;
    res.avg_base_lot = (rounds_started > 0) ? (sum_blot / rounds_started) : cfg.base_lot;
    res.total_swap = tot_swap;
    res.total_comm = tot_comm;

    if (out_eq && out_n) {
        *out_n = n_days;
        std::memcpy(out_eq, daily_eq.data(), sizeof(double) * n_days);
    }
    return res;
}

void run_s11_batch(const S11Config* cfgs, S11Result* res, int32_t n) {
    #pragma omp parallel for schedule(dynamic, 4)
    for (int32_t k = 0; k < n; ++k) res[k] = sim_s11(cfgs[k], nullptr, nullptr);
}

void run_s11_detailed(const S11Config* cfg, S11Result* res, double* out_eq, int32_t* out_n) {
    *res = sim_s11(*cfg, out_eq, out_n);
}

} // extern "C"
