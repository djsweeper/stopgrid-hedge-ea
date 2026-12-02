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
    int32_t day_idx;
    int32_t ts_rel;
    uint8_t is_rollover;
    uint8_t is_day_end;
    uint8_t utc_hour;
    uint8_t _pad;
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

int load_data(const char* path) {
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

    // Compute strictly causal H1 ATR(14) directly from M1 mid bars (works for ALL 11 assets!)
    std::vector<float> causal_h1_atr(n, 0.0f);
    int64_t cur_hb = ts_sec[0] / 3600;
    double h_hi = 0.5 * (bh[0] + ah[0]);
    double h_lo = 0.5 * (bl[0] + al[0]);
    double h_cl = 0.5 * (bc[0] + ac[0]);
    double prev_h_cl = 0.5 * (bo[0] + ao[0]);
    double h_atr = h_hi - h_lo;
    int h_cnt = 0;

    // Also sample spreads for median spread calculation
    std::vector<double> sp_sample;
    sp_sample.reserve(n / 60 + 10);

    for (size_t i = 0; i < n; ++i) {
        if (i % 60 == 0) sp_sample.push_back(ao[i] - bo[i]);
        int64_t hb = ts_sec[i] / 3600;
        if (hb != cur_hb) {
            // Complete previous hour bar -> update Wilder ATR(14)
            double tr = std::max(h_hi - h_lo, std::max(std::abs(h_hi - prev_h_cl), std::abs(h_lo - prev_h_cl)));
            h_cnt++;
            if (h_cnt <= 14) {
                h_atr = ((h_cnt - 1) * h_atr + tr) / h_cnt;
            } else {
                h_atr = h_atr * (13.0 / 14.0) + tr * (1.0 / 14.0);
            }
            prev_h_cl = h_cl;
            cur_hb = hb;
            h_hi = 0.5 * (bh[i] + ah[i]);
            h_lo = 0.5 * (bl[i] + al[i]);
            h_cl = 0.5 * (bc[i] + ac[i]);
        } else {
            double mh = 0.5 * (bh[i] + ah[i]);
            double ml = 0.5 * (bl[i] + al[i]);
            if (mh > h_hi) h_hi = mh;
            if (ml < h_lo) h_lo = ml;
            h_cl = 0.5 * (bc[i] + ac[i]);
        }
        // Assign strictly causal completed H1 ATR to bar i
        causal_h1_atr[i] = static_cast<float>(h_atr > 0.0 ? h_atr : atr_d1[i] * 0.2);
    }

    std::nth_element(sp_sample.begin(), sp_sample.begin() + sp_sample.size() / 2, sp_sample.end());
    G_DATA.median_spread = std::max(1e-7, sp_sample[sp_sample.size() / 2]);

    G_DATA.ts0 = ts_sec[0];
    G_DATA.bars.resize(n);
    for (size_t i = 0; i < n; ++i) {
        CompactBar& b = G_DATA.bars[i];
        b.bo = static_cast<float>(bo[i]);
        b.bh = static_cast<float>(bh[i]);
        b.bl = static_cast<float>(bl[i]);
        b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]);
        b.ah = static_cast<float>(ah[i]);
        b.al = static_cast<float>(al[i]);
        b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(atr_d1[i]);
        b.atr_h1 = causal_h1_atr[i];
        b.day_idx = day_idx[i];
        b.ts_rel = static_cast<int32_t>(ts_sec[i] - G_DATA.ts0);
        b.is_rollover = static_cast<uint8_t>(is_rollover[i]);
        b.is_day_end = (i + 1 == n || day_idx[i + 1] != day_idx[i]) ? 1 : 0;
        b.utc_hour = static_cast<uint8_t>((ts_sec[i] % 86400) / 3600);
        b._pad = 0;
    }
    return 0;
}

double get_median_spread() { return G_DATA.median_spread; }

struct FilterConfig {
    int32_t start_idx;
    int32_t end_idx;
    int32_t step_mode;          // 0=Fixed, 1=Pct%, 2=D1_ATR
    int32_t first_half;         // 1=+/-0.5S, 0=+/-1.0S
    int32_t target_mode;        // 0=Fixed USD, 1=DynATR
    int32_t decay_orders;       // 0=off, else breakeven at >= decay_orders
    int32_t session_start_h;    // -1=24h, else allow NEW rounds only if utc_hour in [start, end)
    int32_t session_end_h;
    int32_t is_jpy_quote;
    int32_t _pad;

    double initial_balance;
    double base_lot;
    double step_val;
    double step_mult;
    double lot_mult;
    double target_val;
    double decay_target_usd;
    double slippage_entry;
    double slippage_close;

    // Entry Guards (only gate opening NEW rounds — active rounds always manage 24/7!)
    double max_spread_mult;     // 0=off, else block new round if (ao - bo) > max_spread_mult * median_spread
    double max_h1_d1_ratio;     // 0=off, else block new round if (atr_h1 / atr_d1) > max_h1_d1_ratio (Volatility Spike Guard)
    double min_h1_d1_ratio;     // 0=off, else block new round if (atr_h1 / atr_d1) < min_h1_d1_ratio

    // Asset specs
    double contract_size;
    double min_step_floor;
    double leverage;
    double stopout_level;
    double comm_per_lot;
    double swap_long_annual;
    double swap_short_annual;
};

struct FilterResult {
    int32_t blown;
    int64_t blown_ts;
    double final_equity;
    double total_return_pct;
    double cagr_pct;
    double max_dd_pct;
    double max_dd_usd;
    double calmar;
    double daily_sharpe;
    double total_comm;
    double total_swap;
    double total_slip;
    int32_t rounds_closed;
    int32_t max_orders_round;
    double max_open_lots;
    double max_round_days;
    double avg_round_min;
};

static inline double rlot(double x) {
    double r = std::floor(x * 100.0 + 0.5) * 0.01;
    return std::max(0.01, std::min(100.0, r));
}

static inline double pnl_usd(double diff_lots, double px, double cs, int jpy) {
    return jpy ? (diff_lots * cs / px) : (diff_lots * cs);
}

static inline double marg_usd(double lots, double px, double cs, double lev, int jpy) {
    return jpy ? (lots * cs / lev) : (lots * cs * px / lev);
}

static FilterResult sim_one(const FilterConfig& cfg, double* out_eq, int32_t* out_n) {
    FilterResult res;
    std::memset(&res, 0, sizeof(res));
    const int32_t start = std::max(0, cfg.start_idx);
    const int32_t end = std::min(static_cast<int32_t>(G_DATA.n_bars), cfg.end_idx);
    if (start >= end) return res;

    const CompactBar* bars = G_DATA.bars.data();
    const double half_comm = 0.5 * cfg.comm_per_lot;
    const double swap_l_d = cfg.swap_long_annual / 365.0;
    const double swap_s_d = cfg.swap_short_annual / 365.0;
    const double spread_limit = (cfg.max_spread_mult > 0.0) ? (cfg.max_spread_mult * G_DATA.median_spread) : 1e18;

    double balance = cfg.initial_balance;
    double peak_eq = cfg.initial_balance;
    double max_dd_u = 0.0, max_dd_p = 0.0;
    double tot_comm = 0.0, tot_swap = 0.0, tot_slip = 0.0, sum_rmin = 0.0;

    const int32_t first_day = bars[start].day_idx;
    const int32_t last_day = bars[end - 1].day_idx;
    const int32_t n_days = last_day - first_day + 1;
    std::vector<double> daily_eq(n_days, cfg.initial_balance);
    std::vector<uint8_t> day_seen(n_days, 0);

    bool active = false;
    double center = 0.0, rstep = 0.0, rtgt = 0.0;
    int32_t open_ts_rel = 0;
    int32_t b_lvl = 0, s_lvl = 0;
    double b_lots = 0.0, s_lots = 0.0, b_not = 0.0, s_not = 0.0;
    double r_swap = 0.0, r_comm = 0.0;
    double nb_trig = 1e18, ns_trig = -1e18, b_off = 0.0, s_off = 0.0;

    auto can_open_new_round = [&](const CompactBar& b) -> bool {
        if (cfg.session_start_h >= 0 && cfg.session_end_h >= 0) {
            int h = b.utc_hour;
            if (cfg.session_start_h < cfg.session_end_h) {
                if (h < cfg.session_start_h || h >= cfg.session_end_h) return false;
            } else {
                // wraps midnight
                if (h < cfg.session_start_h && h >= cfg.session_end_h) return false;
            }
        }
        if (cfg.max_spread_mult > 0.0 && (b.ao - b.bo) > spread_limit) return false;
        if (cfg.max_h1_d1_ratio > 0.0 && b.atr_d1 > 0.0f) {
            if ((b.atr_h1 / b.atr_d1) > cfg.max_h1_d1_ratio) return false;
        }
        if (cfg.min_h1_d1_ratio > 0.0 && b.atr_d1 > 0.0f) {
            if ((b.atr_h1 / b.atr_d1) < cfg.min_h1_d1_ratio) return false;
        }
        return true;
    };

    auto start_round = [&](const CompactBar& b) {
        center = 0.5 * (b.bo + b.ao);
        double s = cfg.step_val;
        if (cfg.step_mode == 1) s = center * (cfg.step_val * 0.01);
        else if (cfg.step_mode == 2) s = b.atr_d1 * cfg.step_val;
        if (s < cfg.min_step_floor) s = cfg.min_step_floor;
        rstep = s;
        if (cfg.target_mode == 1) {
            double atr_u = pnl_usd(b.atr_d1 * cfg.base_lot, center, cfg.contract_size, cfg.is_jpy_quote);
            rtgt = std::max(5.0, cfg.target_val * atr_u);
        } else {
            rtgt = cfg.target_val;
        }
        open_ts_rel = b.ts_rel;
        active = true;
        b_lvl = 0; s_lvl = 0; b_lots = 0.0; s_lots = 0.0; b_not = 0.0; s_not = 0.0;
        r_swap = 0.0; r_comm = 0.0;
        double foff = cfg.first_half ? (0.5 * s) : s;
        b_off = foff; s_off = foff;
        nb_trig = center + foff; ns_trig = center - foff;
    };

    auto close_round = [&](double cb, double ca, int32_t bar_idx, bool is_tp, double act_tgt) {
        double ecb = cb - cfg.slippage_close, eca = ca + cfg.slippage_close;
        if (cfg.slippage_close > 0.0) tot_slip += pnl_usd(cfg.slippage_close * (b_lots + s_lots), 0.5*(cb+ca), cfg.contract_size, cfg.is_jpy_quote);
        double bp = (b_lots > 0.0) ? pnl_usd(ecb * b_lots - b_not, ecb, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double sp = (s_lots > 0.0) ? pnl_usd(s_not - eca * s_lots, eca, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double cc = (b_lots + s_lots) * half_comm;
        double realized = bp + sp - cc;
        if (is_tp) {
            double rnet = realized - r_comm + r_swap;
            double slip_d = pnl_usd(cfg.slippage_close * (b_lots + s_lots), 0.5*(cb+ca), cfg.contract_size, cfg.is_jpy_quote);
            double cap = act_tgt - slip_d;
            if (rnet > cap) realized -= (rnet - cap);
        }
        balance += realized;
        tot_comm += cc;
        double dmin = static_cast<double>(bars[bar_idx].ts_rel - open_ts_rel) / 60.0;
        sum_rmin += dmin;
        if (dmin / 1440.0 > res.max_round_days) res.max_round_days = dmin / 1440.0;
        res.rounds_closed++;
        active = false; b_lvl = 0; s_lvl = 0; b_lots = 0.0; s_lots = 0.0; b_not = 0.0; s_not = 0.0;
        r_swap = 0.0; r_comm = 0.0;
    };

    for (int32_t i = start; i < end; ++i) {
        const CompactBar& b = bars[i];

        if (__builtin_expect(b.is_rollover > 0, 0) && active && (b_lots > 0.0 || s_lots > 0.0)) {
            double mid_o = 0.5 * (b.bo + b.ao);
            double sw = 0.0;
            if (b_lots > 0.0 && swap_l_d != 0.0) {
                double nu = cfg.is_jpy_quote ? (b_lots * cfg.contract_size) : (b_lots * cfg.contract_size * mid_o);
                sw -= nu * swap_l_d * b.is_rollover;
            }
            if (s_lots > 0.0 && swap_s_d != 0.0) {
                double nu = cfg.is_jpy_quote ? (s_lots * cfg.contract_size) : (s_lots * cfg.contract_size * mid_o);
                sw -= nu * swap_s_d * b.is_rollover;
            }
            balance += sw; tot_swap += sw; r_swap += sw;
        }

        if (!active) {
            if (can_open_new_round(b)) {
                start_round(b);
            } else {
                if (b.is_day_end || i + 1 == end) {
                    int32_t d = b.day_idx - first_day;
                    daily_eq[d] = balance; day_seen[d] = 1;
                }
                continue;
            }
        }

        // Fast skip when pending stops haven't filled yet
        if (b_lots == 0.0 && s_lots == 0.0 && b.ah < nb_trig && b.bl > ns_trig) {
            if (b.is_day_end || i + 1 == end) {
                int32_t d = b.day_idx - first_day;
                daily_eq[d] = balance; day_seen[d] = 1;
            }
            continue;
        }

        bool bull = (b.bc >= b.bo);
        double sb[4] = {b.bo, bull ? b.bl : b.bh, bull ? b.bh : b.bl, b.bc};
        double sa[4] = {b.ao, bull ? b.al : b.ah, bull ? b.ah : b.al, b.ac};

        double cur_eq = balance;
        for (int s = 0; s < 4; ++s) {
            double cb = sb[s], ca = sa[s];
            double bp = (b_lots > 0.0) ? pnl_usd(cb * b_lots - b_not, cb, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
            double sp = (s_lots > 0.0) ? pnl_usd(s_not - ca * s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
            double pc = (b_lots + s_lots) * half_comm;
            cur_eq = balance + bp + sp - pc;

            if (cur_eq > peak_eq) peak_eq = cur_eq;
            double ddu = peak_eq - cur_eq;
            if (ddu > max_dd_u) max_dd_u = ddu;
            if (peak_eq > 0.0 && ddu > max_dd_p * peak_eq) max_dd_p = ddu / peak_eq;

            double um = marg_usd(std::max(b_lots, s_lots), 0.5*(cb+ca), cfg.contract_size, cfg.leverage, cfg.is_jpy_quote);
            if (cur_eq <= 0.0 || (um > 0.0 && cur_eq <= cfg.stopout_level * um)) {
                res.blown = 1; res.blown_ts = G_DATA.ts0 + b.ts_rel;
                if (b_lots > 0.0 || s_lots > 0.0) close_round(cb, ca, i, false, 0.0);
                if (balance < 0.0) balance = 0.0;
                cur_eq = balance;
                break;
            }
            if (!active) break;

            double act_tgt = (cfg.decay_orders > 0 && (b_lvl + s_lvl) >= cfg.decay_orders) ? cfg.decay_target_usd : rtgt;
            if (b_lots > 0.0 || s_lots > 0.0) {
                if (bp + sp - pc - r_comm + r_swap >= act_tgt) {
                    close_round(cb, ca, i, true, act_tgt);
                    cur_eq = balance;
                    break;
                }
            }

            int g1 = 0;
            while (active && ca >= nb_trig && b_lvl < 40 && ++g1 < 20) {
                double fill = ((s == 0 && ca > nb_trig) ? ca : nb_trig) + cfg.slippage_entry;
                b_lvl++;
                double lot = rlot(cfg.base_lot * std::pow(cfg.lot_mult, b_lvl - 1));
                if (cfg.slippage_entry > 0.0) tot_slip += pnl_usd(cfg.slippage_entry * lot, fill, cfg.contract_size, cfg.is_jpy_quote);
                double c = lot * half_comm;
                balance -= c; tot_comm += c; r_comm += c;
                b_lots += lot; b_not += fill * lot;
                b_off += rstep * std::pow(cfg.step_mult, b_lvl - 1);
                nb_trig = center + b_off;
                if (b_lvl + s_lvl > res.max_orders_round) res.max_orders_round = b_lvl + s_lvl;
                if (b_lots + s_lots > res.max_open_lots) res.max_open_lots = b_lots + s_lots;

                act_tgt = (cfg.decay_orders > 0 && (b_lvl + s_lvl) >= cfg.decay_orders) ? cfg.decay_target_usd : rtgt;
                bp = pnl_usd(cb * b_lots - b_not, cb, cfg.contract_size, cfg.is_jpy_quote);
                sp = (s_lots > 0.0) ? pnl_usd(s_not - ca * s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
                pc = (b_lots + s_lots) * half_comm;
                if (bp + sp - pc - r_comm + r_swap >= act_tgt) {
                    close_round(cb, ca, i, true, act_tgt); cur_eq = balance; break;
                }
            }
            if (!active) break;

            int g2 = 0;
            while (active && cb <= ns_trig && s_lvl < 40 && ++g2 < 20) {
                double fill = ((s == 0 && cb < ns_trig) ? cb : ns_trig) - cfg.slippage_entry;
                s_lvl++;
                double lot = rlot(cfg.base_lot * std::pow(cfg.lot_mult, s_lvl - 1));
                if (cfg.slippage_entry > 0.0) tot_slip += pnl_usd(cfg.slippage_entry * lot, fill, cfg.contract_size, cfg.is_jpy_quote);
                double c = lot * half_comm;
                balance -= c; tot_comm += c; r_comm += c;
                s_lots += lot; s_not += fill * lot;
                s_off += rstep * std::pow(cfg.step_mult, s_lvl - 1);
                ns_trig = center - s_off;
                if (b_lvl + s_lvl > res.max_orders_round) res.max_orders_round = b_lvl + s_lvl;
                if (b_lots + s_lots > res.max_open_lots) res.max_open_lots = b_lots + s_lots;

                act_tgt = (cfg.decay_orders > 0 && (b_lvl + s_lvl) >= cfg.decay_orders) ? cfg.decay_target_usd : rtgt;
                bp = (b_lots > 0.0) ? pnl_usd(cb * b_lots - b_not, cb, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
                sp = pnl_usd(s_not - ca * s_lots, ca, cfg.contract_size, cfg.is_jpy_quote);
                pc = (b_lots + s_lots) * half_comm;
                if (bp + sp - pc - r_comm + r_swap >= act_tgt) {
                    close_round(cb, ca, i, true, act_tgt); cur_eq = balance; break;
                }
            }
            if (!active) break;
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
    if (!res.blown && active && (b_lots > 0.0 || s_lots > 0.0)) {
        const CompactBar& lb = bars[end - 1];
        double bp = (b_lots > 0.0) ? pnl_usd(lb.bc * b_lots - b_not, lb.bc, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double sp = (s_lots > 0.0) ? pnl_usd(s_not - lb.ac * s_lots, lb.ac, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        final_eq += bp + sp - (b_lots + s_lots) * half_comm;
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
    double cagr = 0.0;
    if (!res.blown && final_eq > 0.0 && years > 0.05) {
        cagr = (std::pow(final_eq / cfg.initial_balance, 1.0 / years) - 1.0) * 100.0;
    } else if (res.blown) {
        cagr = -100.0; tot_ret = -100.0; max_dd_p = 1.0;
    }

    res.final_equity = final_eq;
    res.total_return_pct = tot_ret;
    res.cagr_pct = cagr;
    res.max_dd_pct = max_dd_p * 100.0;
    res.max_dd_usd = max_dd_u;
    res.calmar = (!res.blown && res.max_dd_pct > 0.01) ? (cagr / res.max_dd_pct) : -99.0;
    res.daily_sharpe = sharpe;
    res.total_comm = tot_comm;
    res.total_swap = tot_swap;
    res.total_slip = tot_slip;
    res.avg_round_min = (res.rounds_closed > 0) ? (sum_rmin / res.rounds_closed) : 0.0;

    if (out_eq && out_n) {
        *out_n = n_days;
        std::memcpy(out_eq, daily_eq.data(), sizeof(double) * n_days);
    }
    return res;
}

void run_filter_batch(const FilterConfig* cfgs, FilterResult* res, int32_t n) {
    #pragma omp parallel for schedule(dynamic, 4)
    for (int32_t k = 0; k < n; ++k) res[k] = sim_one(cfgs[k], nullptr, nullptr);
}

void run_filter_detailed(const FilterConfig* cfg, FilterResult* res, double* out_eq, int32_t* out_n) {
    *res = sim_one(*cfg, out_eq, out_n);
}

} // extern "C"
