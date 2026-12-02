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
    uint8_t utc_wd; // 0=Mon..6=Sun (derived from Unix epoch: 1970-01-01 was Thursday=3)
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

// mode: 0 = normal real data, 1 = Mirrored Bear Market (K / price, starting at ~$4300 -> crashing to ~$933!)
int load_data_ex(const char* path, int mirror_bear, double spread_mult) {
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

    // Optional Mirrored Bear-Market transform: P_bear = K / P_orig, preserving exact log-returns & relative spread!
    if (mirror_bear) {
        double p0 = 0.5 * (bo[0] + ao[0]);
        double K = 4300.0 * p0; // starts at $4,300 -> crashes -78% down to $933!
        for (size_t i = 0; i < n; ++i) {
            double mo = 0.5 * (bo[i] + ao[i]), ho = 0.5 * (ao[i] - bo[i]);
            double mh = 0.5 * (bh[i] + ah[i]), hh = 0.5 * (ah[i] - bh[i]);
            double ml = 0.5 * (bl[i] + al[i]), hl = 0.5 * (al[i] - bl[i]);
            double mc = 0.5 * (bc[i] + ac[i]), hc = 0.5 * (ac[i] - bc[i]);

            double nmo = K / mo, nho = ho * (nmo / mo);
            double nmh = K / ml, nhh = hl * (nmh / ml); // orig low becomes bear high!
            double nml = K / mh, nhl = hh * (nml / mh); // orig high becomes bear low!
            double nmc = K / mc, nhc = hc * (nmc / mc);

            bo[i] = nmo - nho; ao[i] = nmo + nho;
            bh[i] = nmh - nhh; ah[i] = nmh + nhh;
            bl[i] = nml - nhl; al[i] = nml + nhl;
            bc[i] = nmc - nhc; ac[i] = nmc + nhc;
        }
        // Recompute strictly causal D1 ATR(14) on mirrored bars!
        int32_t cur_d = day_idx[0];
        double d_hi = 0.5 * (bh[0] + ah[0]), d_lo = 0.5 * (bl[0] + al[0]), d_cl = 0.5 * (bc[0] + ac[0]);
        double prev_d_cl = 0.5 * (bo[0] + ao[0]);
        double d_atr = 50.0;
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

    // Optional Cent-Account Spread Widening (symmetric around mid price!)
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

    // Causal H1 ATR(14) + median spread
    std::vector<float> causal_h1_atr(n, 0.0f);
    int64_t cur_hb = ts_sec[0] / 3600;
    double h_hi = 0.5 * (bh[0] + ah[0]), h_lo = 0.5 * (bl[0] + al[0]), h_cl = 0.5 * (bc[0] + ac[0]);
    double prev_h_cl = 0.5 * (bo[0] + ao[0]), h_atr = h_hi - h_lo;
    int h_cnt = 0;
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
        b.day_idx = day_idx[i];
        b.ts_rel = static_cast<int32_t>(ts_sec[i] - G_DATA.ts0);
        b.is_rollover = static_cast<uint8_t>(is_rollover[i]);
        b.is_day_end = (i + 1 == n || day_idx[i + 1] != day_idx[i]) ? 1 : 0;
        b.utc_hour = static_cast<uint8_t>((ts_sec[i] % 86400) / 3600);
        // 1970-01-01 was Thursday (wd=3 where Mon=0..Fri=4..Sun=6)
        b.utc_wd = static_cast<uint8_t>(((ts_sec[i] / 86400) + 3) % 7);
    }
    return 0;
}

double get_median_spread() { return G_DATA.median_spread; }

struct S10Config {
    int32_t start_idx;
    int32_t end_idx;
    int32_t mode;               // 0 = Stop-Grid Hedge, 1 = Buy-Only Grid, 2 = Dual-Engine (Hedge + Buy-Only in same account)
    int32_t first_half;
    int32_t target_mode;        // 0 = Fixed USD, 1 = DynATR
    int32_t trail_mode;         // 0 = Instant TP close, 1 = Pct Profit Lock (trail_param = lock fraction e.g. 0.75), 2 = ATR Profit Trail (trail_param = atr mult)
    int32_t decay_orders;
    int32_t session_start_h;
    int32_t session_end_h;
    int32_t friday_cutoff_h;    // -1 = off, else block NEW rounds on Friday (wd==4) when utc_hour >= friday_cutoff_h
    int32_t is_jpy_quote;
    int32_t _pad;

    double initial_balance;
    double base_lot;
    double step_val;
    double step_mult;
    double lot_mult;
    double target_val;
    double trail_param;         // lock fraction (0.65..0.85) or ATR mult (0.20..0.50)
    double decay_target_usd;
    double slippage_entry;
    double slippage_close;
    double max_spread_mult;
    double max_h1_d1_ratio;

    // Buy-Only params (when mode == 1 or 2)
    double bo_base_lot;
    double bo_step_atr;
    double bo_step_mult;
    double bo_lot_mult;
    double bo_tp_ratio;

    double contract_size;
    double min_step_floor;
    double leverage;
    double stopout_level;
    double comm_per_lot;
    double swap_long_annual;
    double swap_short_annual;
};

struct S10Result {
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
    double max_round_pnl;
    int32_t rounds_closed;
    int32_t max_orders_round;
    double max_round_days;
    double total_swap;
    double total_comm;
};

static inline double rlot(double x) {
    double r = std::floor(x * 100.0 + 0.5) * 0.01;
    return std::max(0.01, std::min(100.0, r));
}
static inline double pnl_u(double dl, double px, double cs, int jpy) { return jpy ? (dl * cs / px) : (dl * cs); }
static inline double mrg_u(double l, double px, double cs, double lev, int jpy) { return jpy ? (l * cs / lev) : (l * cs * px / lev); }

static S10Result sim_s10(const S10Config& cfg, double* out_eq, int32_t* out_n) {
    S10Result res;
    std::memset(&res, 0, sizeof(res));
    const int32_t start = std::max(0, cfg.start_idx);
    const int32_t end = std::min(static_cast<int32_t>(G_DATA.n_bars), cfg.end_idx);
    if (start >= end) return res;

    const CompactBar* bars = G_DATA.bars.data();
    const double half_comm = 0.5 * cfg.comm_per_lot;
    const double sw_l = cfg.swap_long_annual / 365.0;
    const double sw_s = cfg.swap_short_annual / 365.0;
    const double sp_lim = (cfg.max_spread_mult > 0.0) ? (cfg.max_spread_mult * G_DATA.median_spread) : 1e18;
    const bool do_hedge = (cfg.mode == 0 || cfg.mode == 2);
    const bool do_bo = (cfg.mode == 1 || cfg.mode == 2);

    double balance = cfg.initial_balance;
    double peak_eq = cfg.initial_balance;
    double max_dd_u = 0.0, max_dd_p = 0.0;
    double tot_comm = 0.0, tot_swap = 0.0, sum_rpnl = 0.0;

    const int32_t first_day = bars[start].day_idx;
    const int32_t last_day = bars[end - 1].day_idx;
    const int32_t n_days = last_day - first_day + 1;
    std::vector<double> daily_eq(n_days, cfg.initial_balance);
    std::vector<uint8_t> day_seen(n_days, 0);

    // Hedge state
    bool h_act = false, trail_armed = false;
    double h_ctr = 0.0, h_step = 0.0, h_tgt = 0.0, h_peak_net = -1e18, h_lock_floor = -1e18;
    int32_t h_open_ts = 0, b_lvl = 0, s_lvl = 0;
    double b_lots = 0.0, s_lots = 0.0, b_not = 0.0, s_not = 0.0, r_swap = 0.0, r_comm = 0.0;
    double nb_trig = 1e18, ns_trig = -1e18, b_off = 0.0, s_off = 0.0;

    // Buy-Only state
    int32_t bo_cnt = 0;
    double bo_lots = 0.0, bo_not = 0.0, bo_ntrig = -1e18, bo_tp = 1e18;
    bool bo_reopen = do_bo;

    auto can_open_hedge = [&](const CompactBar& b) -> bool {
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
        return true;
    };

    auto start_hedge = [&](const CompactBar& b) {
        h_ctr = 0.5 * (b.bo + b.ao);
        h_step = std::max(cfg.min_step_floor, b.atr_d1 * cfg.step_val);
        if (cfg.target_mode == 1) {
            double atr_u = pnl_u(b.atr_d1 * cfg.base_lot, h_ctr, cfg.contract_size, cfg.is_jpy_quote);
            h_tgt = std::max(5.0, cfg.target_val * atr_u);
        } else {
            h_tgt = cfg.target_val;
        }
        h_open_ts = b.ts_rel;
        h_act = true; trail_armed = false; h_peak_net = -1e18; h_lock_floor = -1e18;
        b_lvl = 0; s_lvl = 0; b_lots = 0.0; s_lots = 0.0; b_not = 0.0; s_not = 0.0;
        r_swap = 0.0; r_comm = 0.0;
        double foff = cfg.first_half ? (0.5 * h_step) : h_step;
        b_off = foff; s_off = foff;
        nb_trig = h_ctr + foff; ns_trig = h_ctr - foff;
    };

    auto close_hedge = [&](double cb, double ca, int32_t bar_idx, bool cap_to_lvl, double cap_net_val) {
        double ecb = cb - cfg.slippage_close, eca = ca + cfg.slippage_close;
        double bp = (b_lots > 0.0) ? pnl_u(ecb * b_lots - b_not, ecb, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double sp = (s_lots > 0.0) ? pnl_u(s_not - eca * s_lots, eca, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double cc = (b_lots + s_lots) * half_comm;
        double realized = bp + sp - cc;
        double rnet = realized - r_comm + r_swap;
        if (cap_to_lvl) {
            double slip_d = pnl_u(cfg.slippage_close * (b_lots + s_lots), 0.5*(cb+ca), cfg.contract_size, cfg.is_jpy_quote);
            double cap = cap_net_val - slip_d;
            if (rnet > cap) {
                realized -= (rnet - cap);
                rnet = cap;
            }
        }
        balance += realized;
        tot_comm += cc;
        sum_rpnl += rnet;
        if (rnet > res.max_round_pnl) res.max_round_pnl = rnet;
        double ddays = static_cast<double>(bars[bar_idx].ts_rel - h_open_ts) / 86400.0;
        if (ddays > res.max_round_days) res.max_round_days = ddays;
        res.rounds_closed++;
        h_act = false; trail_armed = false;
        b_lvl = 0; s_lvl = 0; b_lots = 0.0; s_lots = 0.0; b_not = 0.0; s_not = 0.0;
        r_swap = 0.0; r_comm = 0.0;
    };

    auto add_bo = [&](double px, int32_t bar_idx) {
        if (bo_cnt >= 40) return;
        double lot = rlot(cfg.bo_base_lot * std::pow(cfg.bo_lot_mult, bo_cnt));
        double c = lot * half_comm;
        balance -= c; tot_comm += c;
        double u = std::max(cfg.min_step_floor, bars[bar_idx].atr_d1 * cfg.bo_step_atr);
        double st_d = u * std::pow(cfg.bo_step_mult, bo_cnt);
        bo_cnt++; bo_lots += lot; bo_not += px * lot;
        bo_ntrig = px - st_d;
        bo_tp = (bo_not / bo_lots) + std::max(0.5 * cfg.min_step_floor, u * cfg.bo_tp_ratio);
    };

    for (int32_t i = start; i < end; ++i) {
        const CompactBar& b = bars[i];

        if (__builtin_expect(b.is_rollover > 0, 0)) {
            double mo = 0.5 * (b.bo + b.ao);
            if (bo_cnt > 0 && sw_l != 0.0) {
                double nu = cfg.is_jpy_quote ? (bo_lots * cfg.contract_size) : (bo_lots * cfg.contract_size * mo);
                double sw = -nu * sw_l * b.is_rollover;
                balance += sw; tot_swap += sw;
            }
            if (h_act && (b_lots > 0.0 || s_lots > 0.0)) {
                double sw = 0.0;
                if (b_lots > 0.0 && sw_l != 0.0) sw -= (cfg.is_jpy_quote ? b_lots*cfg.contract_size : b_lots*cfg.contract_size*mo) * sw_l * b.is_rollover;
                if (s_lots > 0.0 && sw_s != 0.0) sw -= (cfg.is_jpy_quote ? s_lots*cfg.contract_size : s_lots*cfg.contract_size*mo) * sw_s * b.is_rollover;
                balance += sw; tot_swap += sw; r_swap += sw;
            }
        }

        if (do_bo && bo_cnt == 0 && bo_reopen) {
            bo_reopen = false;
            add_bo(b.ao + cfg.slippage_entry, i);
        }
        if (do_hedge && !h_act && can_open_hedge(b)) {
            start_hedge(b);
        }

        // Fast skip if nothing can trigger
        if (!do_bo && (!h_act || (b_lots == 0.0 && s_lots == 0.0 && b.ah < nb_trig && b.bl > ns_trig))) {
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
            double bo_p = (bo_cnt > 0) ? (pnl_u(cb * bo_lots - bo_not, cb, cfg.contract_size, cfg.is_jpy_quote) - bo_lots * half_comm) : 0.0;
            double hb_p = (b_lots > 0.0) ? (pnl_u(cb * b_lots - b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - b_lots * half_comm) : 0.0;
            double hs_p = (s_lots > 0.0) ? (pnl_u(s_not - ca * s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - s_lots * half_comm) : 0.0;
            cur_eq = balance + bo_p + hb_p + hs_p;

            if (cur_eq > peak_eq) peak_eq = cur_eq;
            double ddu = peak_eq - cur_eq;
            if (ddu > max_dd_u) max_dd_u = ddu;
            if (peak_eq > 0.0 && ddu > max_dd_p * peak_eq) max_dd_p = ddu / peak_eq;

            double tot_b = bo_lots + b_lots;
            double um = mrg_u(std::max(tot_b, s_lots), 0.5*(cb+ca), cfg.contract_size, cfg.leverage, cfg.is_jpy_quote);
            if (cur_eq <= 0.0 || (um > 0.0 && cur_eq <= cfg.stopout_level * um)) {
                res.blown = 1; res.blown_ts = G_DATA.ts0 + b.ts_rel;
                balance = 0.0; cur_eq = 0.0;
                break;
            }

            // Buy-Only TP & Add
            if (do_bo && bo_cnt > 0) {
                if (cb >= bo_tp) {
                    double pnl = pnl_u(bo_tp * bo_lots - bo_not, bo_tp, cfg.contract_size, cfg.is_jpy_quote);
                    double c = bo_lots * half_comm;
                    balance += pnl - c; tot_comm += c;
                    bo_cnt = 0; bo_lots = 0.0; bo_not = 0.0; bo_reopen = true;
                } else if (ca <= bo_ntrig) {
                    while (bo_cnt < 40 && ca <= bo_ntrig) {
                        double fill = ((s == 0 && ca < bo_ntrig) ? ca : bo_ntrig) + cfg.slippage_entry;
                        add_bo(fill, i);
                        if (s == 0 && ca < bo_ntrig) break;
                    }
                }
            }

            // Hedge TP / Trailing Profit Lock & Pending Stop fills
            if (do_hedge && h_act) {
                double act_tgt = (cfg.decay_orders > 0 && (b_lvl + s_lvl) >= cfg.decay_orders) ? cfg.decay_target_usd : h_tgt;
                if (b_lots > 0.0 || s_lots > 0.0) {
                    double rnet = hb_p + hs_p - r_comm + r_swap;
                    if (cfg.trail_mode == 0) {
                        if (rnet >= act_tgt) {
                            close_hedge(cb, ca, i, true, act_tgt);
                        }
                    } else {
                        // Trailing Profit Lock!
                        if (rnet >= act_tgt) {
                            trail_armed = true;
                        }
                        if (trail_armed) {
                            if (rnet > h_peak_net) {
                                h_peak_net = rnet;
                                if (cfg.trail_mode == 1) {
                                    // Lock percentage of peak profit (floor at least 80% of initial target!)
                                    h_lock_floor = std::max(act_tgt * 0.80, h_peak_net * cfg.trail_param);
                                } else {
                                    // ATR distance trail behind peak profit
                                    double net_l = std::max(cfg.base_lot, std::abs(b_lots - s_lots));
                                    double trail_usd = pnl_u(cfg.trail_param * b.atr_d1 * net_l, 0.5*(cb+ca), cfg.contract_size, cfg.is_jpy_quote);
                                    h_lock_floor = std::max(act_tgt * 0.80, h_peak_net - trail_usd);
                                }
                            }
                            if (rnet <= h_lock_floor) {
                                close_hedge(cb, ca, i, true, h_lock_floor);
                            }
                        }
                    }
                }

                // Trigger Stops (cancelled once Trailing Profit Lock is armed — zero extra risk on winners!)
                int g1 = 0;
                while (h_act && !trail_armed && ca >= nb_trig && b_lvl < 40 && ++g1 < 20) {
                    double fill = ((s == 0 && ca > nb_trig) ? ca : nb_trig) + cfg.slippage_entry;
                    b_lvl++;
                    double lot = rlot(cfg.base_lot * std::pow(cfg.lot_mult, b_lvl - 1));
                    double c = lot * half_comm;
                    balance -= c; tot_comm += c; r_comm += c;
                    b_lots += lot; b_not += fill * lot;
                    b_off += h_step * std::pow(cfg.step_mult, b_lvl - 1);
                    nb_trig = h_ctr + b_off;
                    if (b_lvl + s_lvl > res.max_orders_round) res.max_orders_round = b_lvl + s_lvl;
                    if (cfg.trail_mode == 0) {
                        double at = (cfg.decay_orders > 0 && (b_lvl + s_lvl) >= cfg.decay_orders) ? cfg.decay_target_usd : h_tgt;
                        double bp2 = pnl_u(cb*b_lots - b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - b_lots*half_comm;
                        double sp2 = (s_lots > 0.0) ? (pnl_u(s_not - ca*s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - s_lots*half_comm) : 0.0;
                        if (bp2 + sp2 - r_comm + r_swap >= at) { close_hedge(cb, ca, i, true, at); break; }
                    }
                }
                int g2 = 0;
                while (h_act && !trail_armed && cb <= ns_trig && s_lvl < 40 && ++g2 < 20) {
                    double fill = ((s == 0 && cb < ns_trig) ? cb : ns_trig) - cfg.slippage_entry;
                    s_lvl++;
                    double lot = rlot(cfg.base_lot * std::pow(cfg.lot_mult, s_lvl - 1));
                    double c = lot * half_comm;
                    balance -= c; tot_comm += c; r_comm += c;
                    s_lots += lot; s_not += fill * lot;
                    s_off += h_step * std::pow(cfg.step_mult, s_lvl - 1);
                    ns_trig = h_ctr - s_off;
                    if (b_lvl + s_lvl > res.max_orders_round) res.max_orders_round = b_lvl + s_lvl;
                    if (cfg.trail_mode == 0) {
                        double at = (cfg.decay_orders > 0 && (b_lvl + s_lvl) >= cfg.decay_orders) ? cfg.decay_target_usd : h_tgt;
                        double bp2 = (b_lots > 0.0) ? (pnl_u(cb*b_lots - b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - b_lots*half_comm) : 0.0;
                        double sp2 = pnl_u(s_not - ca*s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - s_lots*half_comm;
                        if (bp2 + sp2 - r_comm + r_swap >= at) { close_hedge(cb, ca, i, true, at); break; }
                    }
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
        if (bo_cnt > 0) final_eq += pnl_u(lb.bc*bo_lots - bo_not, lb.bc, cfg.contract_size, cfg.is_jpy_quote) - bo_lots*half_comm;
        if (h_act && b_lots > 0.0) final_eq += pnl_u(lb.bc*b_lots - b_not, lb.bc, cfg.contract_size, cfg.is_jpy_quote) - b_lots*half_comm;
        if (h_act && s_lots > 0.0) final_eq += pnl_u(s_not - lb.ac*s_lots, lb.ac, cfg.contract_size, cfg.is_jpy_quote) - s_lots*half_comm;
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
    res.total_swap = tot_swap;
    res.total_comm = tot_comm;

    if (out_eq && out_n) {
        *out_n = n_days;
        std::memcpy(out_eq, daily_eq.data(), sizeof(double) * n_days);
    }
    return res;
}

void run_s10_batch(const S10Config* cfgs, S10Result* res, int32_t n) {
    #pragma omp parallel for schedule(dynamic, 4)
    for (int32_t k = 0; k < n; ++k) res[k] = sim_s10(cfgs[k], nullptr, nullptr);
}

void run_s10_detailed(const S10Config* cfg, S10Result* res, double* out_eq, int32_t* out_n) {
    *res = sim_s10(*cfg, out_eq, out_n);
}

} // extern "C"
