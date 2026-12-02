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
    uint16_t _pad;
};

struct AssetData {
    int64_t n_bars = 0;
    int64_t ts0 = 0;
    std::vector<CompactBar> bars;
    std::vector<int64_t> ts_abs;
};

static AssetData G_ASSETS[4]; // 0=XAUUSD, 1=LIGHTCMDUSD, 2=BRENTCMDUSD, 3=USDJPY

extern "C" {

int load_asset(int slot, const char* path) {
    if (slot < 0 || slot >= 4) return -1;
    FILE* f = std::fopen(path, "rb");
    if (!f) return -2;
    int64_t hdr[3];
    if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -3; }
    size_t n = static_cast<size_t>(hdr[0]);

    std::vector<int64_t> ts_sec(n);
    std::vector<int32_t> day_idx(n), is_rollover(n);
    std::vector<double> bo(n), bh(n), bl(n), bc(n), ao(n), ah(n), al(n), ac(n), atr_d1(n), atr_h1(n);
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
    ok &= (std::fread(atr_h1.data(), sizeof(double), n, f) == n);
    std::fclose(f);
    if (!ok) return -4;

    AssetData& A = G_ASSETS[slot];
    A.n_bars = static_cast<int64_t>(n);
    A.ts0 = ts_sec[0];
    A.ts_abs = std::move(ts_sec);
    A.bars.resize(n);
    for (size_t i = 0; i < n; ++i) {
        CompactBar& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]);
        b.bh = static_cast<float>(bh[i]);
        b.bl = static_cast<float>(bl[i]);
        b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]);
        b.ah = static_cast<float>(ah[i]);
        b.al = static_cast<float>(al[i]);
        b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(atr_d1[i]);
        b.atr_h1 = static_cast<float>(atr_h1[i]);
        b.day_idx = day_idx[i];
        b.ts_rel = static_cast<int32_t>(A.ts_abs[i] - A.ts0);
        b.is_rollover = static_cast<uint8_t>(is_rollover[i]);
        b.is_day_end = (i + 1 == n || day_idx[i + 1] != day_idx[i]) ? 1 : 0;
        b._pad = 0;
    }
    return 0;
}

struct AssetSpec {
    int32_t enabled;
    int32_t first_half;
    int32_t target_mode;   // 0=Fixed USD, 1=DynATR
    int32_t decay_orders;  // 0 or 6
    int32_t is_jpy_quote;
    int32_t _pad;
    double base_lot;
    double step_val;       // D1 ATR multiple
    double step_mult;
    double lot_mult;
    double target_val;
    double contract_size;
    double min_step_floor;
    double swap_long_annual;
    double swap_short_annual;
    double slip_entry;
    double slip_close;
};

struct MultiConfig {
    int64_t start_ts;
    int64_t end_ts;
    double initial_balance;
    double risk_mult;           // scales base_lot & target_val cleanly (e.g. 1.0, 2.0, 3.0) OR keep base_lot=1x and reduce initial_balance!
    double leverage;            // 500.0
    double stopout_level;       // 0.50
    double comm_per_lot;        // 7.0
    int32_t enable_xau_buyonly; // 0=off, 1=BuyOnly-A, 2=BuyOnly-C (on slot 0 XAUUSD)
    double bo_base_lot;
    double ratchet_step_usd;    // 0=off, else integer step-up multiplier = max(1, floor(balance / ratchet_step_usd))
    double ratchet_max_mult;    // cap (e.g. 6.0)
    int32_t monthly_withdraw;   // 1=withdraw profit > initial_balance every 30d when equity > initial_balance * 1.05
    int32_t _pad;
    AssetSpec specs[4];
};

struct MultiResult {
    int32_t blown;
    int64_t blown_ts;
    double final_balance;
    double final_equity;
    double total_withdrawn;
    double total_wealth;
    double total_return_pct;
    double cagr_pct;
    double max_dd_pct;
    double max_dd_usd;
    double calmar;
    double daily_sharpe;
    double min_margin_level_pct;
    double max_used_margin_usd;
    double total_comm;
    double total_swap;
    int32_t total_rounds;
    int32_t payback_days;
};

static inline double rlot(double x) {
    double r = std::floor(x * 100.0 + 0.5) * 0.01;
    if (r < 0.01) r = 0.01;
    if (r > 100.0) r = 100.0;
    return r;
}

static inline double pnl_usd(double diff_lots, double px, double cs, int jpy) {
    return jpy ? (diff_lots * cs / px) : (diff_lots * cs * 1.0);
}

static inline double marg_usd(double lots, double px, double cs, double lev, int jpy) {
    return jpy ? (lots * cs / lev) : (lots * cs * px / lev);
}

struct AState {
    bool active = false;
    double center = 0.0, step = 0.0, target = 0.0, eff_base = 0.01, lot_scale = 1.0;
    int32_t b_lvl = 0, s_lvl = 0;
    double b_lots = 0.0, s_lots = 0.0;
    double b_not = 0.0, s_not = 0.0;
    double r_swap = 0.0, r_comm = 0.0;
    double nb_trig = 1e18, ns_trig = -1e18;
    double b_off = 0.0, s_off = 0.0;
    double last_bid = 0.0, last_ask = 0.0;
};

struct BOState {
    int32_t count = 0;
    double lots = 0.0, notional = 0.0, next_trig = -1e18, tp = 1e18;
    bool need_reopen = false;
};

static MultiResult simulate_multi_one(const MultiConfig& cfg, double* out_daily_eq, int64_t* out_daily_ts, int32_t* out_n_days) {
    MultiResult res;
    std::memset(&res, 0, sizeof(res));
    res.min_margin_level_pct = 1e9;

    const double half_comm = 0.5 * cfg.comm_per_lot;
    double balance = cfg.initial_balance;
    double total_withdrawn = 0.0;
    double peak_wealth = cfg.initial_balance;
    double max_dd_usd = 0.0, max_dd_pct = 0.0;
    double total_comm = 0.0, total_swap = 0.0;

    // Initialize bar pointers for all 4 assets at start_ts
    size_t ptr[4], end_ptr[4];
    AState st[4];
    for (int a = 0; a < 4; ++a) {
        if (!cfg.specs[a].enabled || G_ASSETS[a].n_bars == 0) {
            ptr[a] = end_ptr[a] = 0;
            continue;
        }
        const auto& ts = G_ASSETS[a].ts_abs;
        ptr[a] = static_cast<size_t>(std::lower_bound(ts.begin(), ts.end(), cfg.start_ts) - ts.begin());
        end_ptr[a] = static_cast<size_t>(std::upper_bound(ts.begin(), ts.end(), cfg.end_ts) - ts.begin());
        if (ptr[a] < end_ptr[a]) {
            st[a].last_bid = G_ASSETS[a].bars[ptr[a]].bo;
            st[a].last_ask = G_ASSETS[a].bars[ptr[a]].ao;
        }
    }

    BOState bo;
    bo.need_reopen = (cfg.enable_xau_buyonly > 0 && cfg.specs[0].enabled);
    const double bo_step_atr = (cfg.enable_xau_buyonly == 1) ? 4.0 : 0.75;
    const double bo_tp_ratio = (cfg.enable_xau_buyonly == 1) ? 0.60 : 0.35;

    std::vector<double> daily_eq;
    std::vector<int64_t> daily_ts;
    daily_eq.reserve(3500);
    daily_ts.reserve(3500);
    int64_t cur_day_bucket = cfg.start_ts / 86400;
    int64_t last_wd_ts = cfg.start_ts;

    auto get_ratchet = [&]() -> double {
        if (cfg.ratchet_step_usd <= 0.0) return 1.0;
        double m = std::floor(balance / cfg.ratchet_step_usd);
        if (m < 1.0) m = 1.0;
        if (m > cfg.ratchet_max_mult) m = cfg.ratchet_max_mult;
        return m;
    };

    auto start_asset_round = [&](int a, const CompactBar& b) {
        const AssetSpec& sp = cfg.specs[a];
        AState& s = st[a];
        double rmult = get_ratchet();
        s.lot_scale = rmult * cfg.risk_mult;
        s.eff_base = rlot(sp.base_lot * s.lot_scale);
        s.center = 0.5 * (b.bo + b.ao);
        double stp = std::max(sp.min_step_floor, b.atr_d1 * sp.step_val);
        s.step = stp;
        if (sp.target_mode == 1) {
            double atr_u = pnl_usd(b.atr_d1 * s.eff_base, s.center, sp.contract_size, sp.is_jpy_quote);
            s.target = std::max(5.0 * s.lot_scale, sp.target_val * atr_u);
        } else {
            s.target = sp.target_val * (s.eff_base / sp.base_lot);
        }
        s.active = true;
        s.b_lvl = 0; s.s_lvl = 0;
        s.b_lots = 0.0; s.s_lots = 0.0;
        s.b_not = 0.0; s.s_not = 0.0;
        s.r_swap = 0.0; s.r_comm = 0.0;
        double foff = sp.first_half ? (0.5 * stp) : stp;
        s.b_off = foff; s.s_off = foff;
        s.nb_trig = s.center + foff;
        s.ns_trig = s.center - foff;
    };

    auto close_asset_round = [&](int a, double cb, double ca, bool is_tp, double act_tgt) {
        const AssetSpec& sp = cfg.specs[a];
        AState& s = st[a];
        double ecb = cb - sp.slip_close, eca = ca + sp.slip_close;
        double bp = (s.b_lots > 0.0) ? pnl_usd(ecb * s.b_lots - s.b_not, ecb, sp.contract_size, sp.is_jpy_quote) : 0.0;
        double spnl = (s.s_lots > 0.0) ? pnl_usd(s.s_not - eca * s.s_lots, eca, sp.contract_size, sp.is_jpy_quote) : 0.0;
        double cc = (s.b_lots + s.s_lots) * half_comm;
        double realized = bp + spnl - cc;
        if (is_tp) {
            double rnet = realized - s.r_comm + s.r_swap;
            double slip_d = pnl_usd(sp.slip_close * (s.b_lots + s.s_lots), 0.5*(cb+ca), sp.contract_size, sp.is_jpy_quote);
            double cap = act_tgt - slip_d;
            if (rnet > cap) realized -= (rnet - cap);
        }
        balance += realized;
        total_comm += cc;
        res.total_rounds++;
        s.active = false;
        s.b_lvl = 0; s.s_lvl = 0;
        s.b_lots = 0.0; s.s_lots = 0.0;
        s.b_not = 0.0; s.s_not = 0.0;
        s.r_swap = 0.0; s.r_comm = 0.0;
    };

    auto eval_portfolio = [&](double& eq_out, double& um_out) {
        double fpnl = 0.0;
        double um = 0.0;
        for (int a = 0; a < 4; ++a) {
            if (!cfg.specs[a].enabled) continue;
            const AssetSpec& sp = cfg.specs[a];
            const AState& s = st[a];
            double cb = s.last_bid, ca = s.last_ask;
            double bl = s.b_lots, sl = s.s_lots;
            if (a == 0 && bo.count > 0) {
                bl += bo.lots;
                fpnl += pnl_usd(cb * bo.lots - bo.notional, cb, sp.contract_size, 0) - bo.lots * half_comm;
            }
            if (s.b_lots > 0.0) fpnl += pnl_usd(cb * s.b_lots - s.b_not, cb, sp.contract_size, sp.is_jpy_quote) - s.b_lots * half_comm;
            if (s.s_lots > 0.0) fpnl += pnl_usd(s.s_not - ca * s.s_lots, ca, sp.contract_size, sp.is_jpy_quote) - s.s_lots * half_comm;
            if (bl > 0.0 || sl > 0.0) {
                um += marg_usd(std::max(bl, sl), 0.5 * (cb + ca), sp.contract_size, cfg.leverage, sp.is_jpy_quote);
            }
        }
        eq_out = balance + fpnl;
        um_out = um;
        if (um > res.max_used_margin_usd) res.max_used_margin_usd = um;
    };

    int64_t last_ts = cfg.start_ts;
    while (true) {
        // Find earliest timestamp among all active assets
        int64_t next_ts = INT64_MAX;
        for (int a = 0; a < 4; ++a) {
            if (ptr[a] < end_ptr[a]) {
                int64_t t = G_ASSETS[a].ts_abs[ptr[a]];
                if (t < next_ts) next_ts = t;
            }
        }
        if (next_ts == INT64_MAX) break;
        last_ts = next_ts;

        // Record daily equity on UTC day transition
        int64_t db = next_ts / 86400;
        if (db > cur_day_bucket) {
            double eq_now = 0.0, um_now = 0.0;
            eval_portfolio(eq_now, um_now);
            daily_eq.push_back(eq_now + total_withdrawn);
            daily_ts.push_back(cur_day_bucket * 86400);
            cur_day_bucket = db;
        }

        // Optional monthly profit withdrawal (withdraw excess above initial_balance when Equity >= initial_balance * 1.05 & free margin plenty)
        if (cfg.monthly_withdraw && (next_ts - last_wd_ts >= 30 * 86400)) {
            double eq_now = 0.0, um_now = 0.0;
            eval_portfolio(eq_now, um_now);
            double excess = std::min(balance, eq_now) - cfg.initial_balance;
            if (excess > 50.0) {
                balance -= excess;
                total_withdrawn += excess;
                last_wd_ts = next_ts;
                if (res.payback_days == 0 && total_withdrawn >= cfg.initial_balance) {
                    res.payback_days = static_cast<int32_t>((next_ts - cfg.start_ts) / 86400);
                }
            }
        }

        // Identify which assets have a bar at next_ts
        bool has_bar[4] = {false, false, false, false};
        const CompactBar* cb_arr[4] = {nullptr, nullptr, nullptr, nullptr};
        for (int a = 0; a < 4; ++a) {
            if (ptr[a] < end_ptr[a] && G_ASSETS[a].ts_abs[ptr[a]] == next_ts) {
                has_bar[a] = true;
                cb_arr[a] = &G_ASSETS[a].bars[ptr[a]];
                ptr[a]++;

                // Rollover swap
                const CompactBar& b = *cb_arr[a];
                const AssetSpec& sp = cfg.specs[a];
                if (b.is_rollover > 0) {
                    double mid_o = 0.5 * (b.bo + b.ao);
                    if (a == 0 && bo.count > 0) {
                        double sw = -(bo.lots * sp.contract_size * mid_o) * (sp.swap_long_annual / 365.0) * b.is_rollover;
                        balance += sw; total_swap += sw;
                    }
                    AState& s = st[a];
                    if (s.active && (s.b_lots > 0.0 || s.s_lots > 0.0)) {
                        double sw = 0.0;
                        if (s.b_lots > 0.0) {
                            double nu = sp.is_jpy_quote ? (s.b_lots * sp.contract_size) : (s.b_lots * sp.contract_size * mid_o);
                            sw -= nu * (sp.swap_long_annual / 365.0) * b.is_rollover;
                        }
                        if (s.s_lots > 0.0) {
                            double nu = sp.is_jpy_quote ? (s.s_lots * sp.contract_size) : (s.s_lots * sp.contract_size * mid_o);
                            sw -= nu * (sp.swap_short_annual / 365.0) * b.is_rollover;
                        }
                        balance += sw; total_swap += sw; s.r_swap += sw;
                    }
                }
                if (!st[a].active) start_asset_round(a, b);
                if (a == 0 && cfg.enable_xau_buyonly > 0 && bo.count == 0 && bo.need_reopen) {
                    bo.need_reopen = false;
                    double lot = rlot(cfg.bo_base_lot * cfg.risk_mult);
                    double c = lot * half_comm;
                    balance -= c; total_comm += c;
                    double px = b.ao + sp.slip_entry;
                    double u = std::max(sp.min_step_floor, b.atr_d1 * bo_step_atr);
                    bo.count = 1; bo.lots = lot; bo.notional = px * lot;
                    bo.next_trig = px - u;
                    bo.tp = px + std::max(0.5, u * bo_tp_ratio);
                }
            }
        }

        // 4 synchronized M1 sub-steps across all assets active at this minute
        for (int sub = 0; sub < 4; ++sub) {
            for (int a = 0; a < 4; ++a) {
                if (!has_bar[a]) continue;
                const CompactBar& b = *cb_arr[a];
                bool bull = (b.bc >= b.bo);
                if (sub == 0) { st[a].last_bid = b.bo; st[a].last_ask = b.ao; }
                else if (sub == 1) { st[a].last_bid = bull ? b.bl : b.bh; st[a].last_ask = bull ? b.al : b.ah; }
                else if (sub == 2) { st[a].last_bid = bull ? b.bh : b.bl; st[a].last_ask = bull ? b.ah : b.al; }
                else { st[a].last_bid = b.bc; st[a].last_ask = b.ac; }
            }

            // Combined portfolio MTM & Stop-out check!
            double eq = 0.0, um = 0.0;
            eval_portfolio(eq, um);
            double wealth = eq + total_withdrawn;
            if (wealth > peak_wealth) peak_wealth = wealth;
            double ddu = peak_wealth - wealth;
            if (ddu > max_dd_usd) max_dd_usd = ddu;
            if (peak_wealth > 0.0 && ddu > max_dd_pct * peak_wealth) max_dd_pct = ddu / peak_wealth;

            if (um > 0.0) {
                double ml = (eq / um) * 100.0;
                if (ml < res.min_margin_level_pct) res.min_margin_level_pct = ml;
            }
            if (eq <= 0.0 || (um > 0.0 && eq <= cfg.stopout_level * um)) {
                res.blown = 1;
                res.blown_ts = next_ts;
                balance = 0.0;
                break;
            }

            // Process Buy-Only companion on XAUUSD (slot 0)
            if (has_bar[0] && cfg.enable_xau_buyonly > 0 && bo.count > 0) {
                const AssetSpec& sp = cfg.specs[0];
                const CompactBar& b = *cb_arr[0];
                double cb = st[0].last_bid, ca = st[0].last_ask;
                if (cb >= bo.tp) {
                    double pnl = pnl_usd(bo.tp * bo.lots - bo.notional, bo.tp, sp.contract_size, 0);
                    double c = bo.lots * half_comm;
                    balance += pnl - c; total_comm += c;
                    bo.count = 0; bo.lots = 0.0; bo.notional = 0.0; bo.need_reopen = true;
                } else if (ca <= bo.next_trig) {
                    while (bo.count < 40 && ca <= bo.next_trig) {
                        double fill = ((sub == 0 && ca < bo.next_trig) ? ca : bo.next_trig) + sp.slip_entry;
                        double lot = rlot(cfg.bo_base_lot * cfg.risk_mult * std::pow(2.0, bo.count));
                        double c = lot * half_comm;
                        balance -= c; total_comm += c;
                        double u = std::max(sp.min_step_floor, b.atr_d1 * bo_step_atr);
                        double st_d = u * std::pow(1.15, bo.count);
                        bo.count++; bo.lots += lot; bo.notional += fill * lot;
                        bo.next_trig = fill - st_d;
                        bo.tp = (bo.notional / bo.lots) + std::max(0.5, u * bo_tp_ratio);
                        if (sub == 0 && ca < bo.next_trig) break;
                    }
                }
            }

            // Process each asset's Stop-Grid Hedge
            for (int a = 0; a < 4; ++a) {
                if (!has_bar[a] || !st[a].active) continue;
                const AssetSpec& sp = cfg.specs[a];
                AState& s = st[a];
                double cb = s.last_bid, ca = s.last_ask;

                auto active_tgt = [&]() -> double {
                    if (sp.decay_orders > 0 && (s.b_lvl + s.s_lvl) >= sp.decay_orders) return 0.0;
                    return s.target;
                };

                if (s.b_lots > 0.0 || s.s_lots > 0.0) {
                    double bp = (s.b_lots > 0.0) ? pnl_usd(cb * s.b_lots - s.b_not, cb, sp.contract_size, sp.is_jpy_quote) : 0.0;
                    double spnl = (s.s_lots > 0.0) ? pnl_usd(s.s_not - ca * s.s_lots, ca, sp.contract_size, sp.is_jpy_quote) : 0.0;
                    double pc = (s.b_lots + s.s_lots) * half_comm;
                    double tgt = active_tgt();
                    if (bp + spnl - pc - s.r_comm + s.r_swap >= tgt) {
                        close_asset_round(a, cb, ca, true, tgt);
                        continue;
                    }
                }

                // Buy Stops
                int g1 = 0;
                while (s.active && ca >= s.nb_trig && s.b_lvl < 40 && ++g1 < 20) {
                    double fill = ((sub == 0 && ca > s.nb_trig) ? ca : s.nb_trig) + sp.slip_entry;
                    s.b_lvl++;
                    double lot = rlot(s.eff_base * std::pow(sp.lot_mult, s.b_lvl - 1));
                    double c = lot * half_comm;
                    balance -= c; total_comm += c; s.r_comm += c;
                    s.b_lots += lot; s.b_not += fill * lot;
                    s.b_off += s.step * std::pow(sp.step_mult, s.b_lvl - 1);
                    s.nb_trig = s.center + s.b_off;

                    double bp = pnl_usd(cb * s.b_lots - s.b_not, cb, sp.contract_size, sp.is_jpy_quote);
                    double spnl = (s.s_lots > 0.0) ? pnl_usd(s.s_not - ca * s.s_lots, ca, sp.contract_size, sp.is_jpy_quote) : 0.0;
                    double pc = (s.b_lots + s.s_lots) * half_comm;
                    double tgt = active_tgt();
                    if (bp + spnl - pc - s.r_comm + s.r_swap >= tgt) {
                        close_asset_round(a, cb, ca, true, tgt);
                        break;
                    }
                }

                // Sell Stops
                int g2 = 0;
                while (s.active && cb <= s.ns_trig && s.s_lvl < 40 && ++g2 < 20) {
                    double fill = ((sub == 0 && cb < s.ns_trig) ? cb : s.ns_trig) - sp.slip_entry;
                    s.s_lvl++;
                    double lot = rlot(s.eff_base * std::pow(sp.lot_mult, s.s_lvl - 1));
                    double c = lot * half_comm;
                    balance -= c; total_comm += c; s.r_comm += c;
                    s.s_lots += lot; s.s_not += fill * lot;
                    s.s_off += s.step * std::pow(sp.step_mult, s.s_lvl - 1);
                    s.ns_trig = s.center - s.s_off;

                    double bp = (s.b_lots > 0.0) ? pnl_usd(cb * s.b_lots - s.b_not, cb, sp.contract_size, sp.is_jpy_quote) : 0.0;
                    double spnl = pnl_usd(s.s_not - ca * s.s_lots, ca, sp.contract_size, sp.is_jpy_quote);
                    double pc = (s.b_lots + s.s_lots) * half_comm;
                    double tgt = active_tgt();
                    if (bp + spnl - pc - s.r_comm + s.r_swap >= tgt) {
                        close_asset_round(a, cb, ca, true, tgt);
                        break;
                    }
                }
            }
        }
        if (res.blown) break;
    }

    double final_eq = 0.0, dummy_um = 0.0;
    if (!res.blown) {
        eval_portfolio(final_eq, dummy_um);
        if (final_eq < 0.0) final_eq = 0.0;
        daily_eq.push_back(final_eq + total_withdrawn);
        daily_ts.push_back(cur_day_bucket * 86400);
    }

    double total_wealth = final_eq + total_withdrawn;
    double sharpe = 0.0;
    if (!res.blown && daily_eq.size() > 30) {
        std::vector<double> dret;
        dret.reserve(daily_eq.size());
        for (size_t k = 1; k < daily_eq.size(); ++k) {
            if (daily_eq[k - 1] > 1e-6) dret.push_back((daily_eq[k] - daily_eq[k - 1]) / daily_eq[k - 1]);
        }
        double mean = 0.0;
        for (double r : dret) mean += r;
        mean /= static_cast<double>(dret.size());
        double var = 0.0;
        for (double r : dret) { double d = r - mean; var += d * d; }
        double sd = std::sqrt(var / static_cast<double>(dret.size()));
        if (sd > 1e-12) sharpe = (mean / sd) * std::sqrt(252.0);
    }

    double years = static_cast<double>(last_ts - cfg.start_ts) / (365.25 * 86400.0);
    double tot_ret = (total_wealth / cfg.initial_balance - 1.0) * 100.0;
    double cagr = 0.0;
    if (!res.blown && total_wealth > 0.0 && years > 0.05) {
        cagr = (std::pow(total_wealth / cfg.initial_balance, 1.0 / years) - 1.0) * 100.0;
    } else if (res.blown) {
        cagr = -100.0; tot_ret = -100.0; max_dd_pct = 1.0;
    }

    res.final_balance = balance;
    res.final_equity = final_eq;
    res.total_withdrawn = total_withdrawn;
    res.total_wealth = total_wealth;
    res.total_return_pct = tot_ret;
    res.cagr_pct = cagr;
    res.max_dd_pct = max_dd_pct * 100.0;
    res.max_dd_usd = max_dd_usd;
    res.calmar = (!res.blown && res.max_dd_pct > 0.01) ? (cagr / res.max_dd_pct) : -99.0;
    res.daily_sharpe = sharpe;
    res.total_comm = total_comm;
    res.total_swap = total_swap;

    if (out_daily_eq && out_daily_ts && out_n_days) {
        *out_n_days = static_cast<int32_t>(daily_eq.size());
        std::memcpy(out_daily_eq, daily_eq.data(), sizeof(double) * daily_eq.size());
        std::memcpy(out_daily_ts, daily_ts.data(), sizeof(int64_t) * daily_ts.size());
    }
    return res;
}

void run_multi_batch(const MultiConfig* cfgs, MultiResult* res, int32_t n) {
    #pragma omp parallel for schedule(dynamic, 2)
    for (int32_t k = 0; k < n; ++k) {
        res[k] = simulate_multi_one(cfgs[k], nullptr, nullptr, nullptr);
    }
}

void run_multi_detailed(const MultiConfig* cfg, MultiResult* res, double* out_eq, int64_t* out_ts, int32_t* out_n) {
    *res = simulate_multi_one(*cfg, out_eq, out_ts, out_n);
}

} // extern "C"
