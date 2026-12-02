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

struct MarketData {
    int64_t n_bars = 0;
    int64_t n_days = 0;
    int64_t oos_start_idx = 0;
    int64_t ts0 = 0;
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
    if (!ok) return -3;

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
        b.atr_h1 = static_cast<float>(atr_h1[i]);
        b.day_idx = day_idx[i];
        b.ts_rel = static_cast<int32_t>(ts_sec[i] - G_DATA.ts0);
        b.is_rollover = static_cast<uint8_t>(is_rollover[i]);
        b.is_day_end = (i + 1 == n || day_idx[i + 1] != day_idx[i]) ? 1 : 0;
        b._pad = 0;
    }
    return 0;
}

// Unified config supporting:
// - Slippage (entry & close, plus volatility spike multiplier)
// - Adaptive Target Decay (when total_orders >= decay_orders, drop target to decay_target_usd)
// - Multi-Instance Staggered Stop-Grid Hedge (n_instances = 1..6, stagger_bars)
// - Optional Simultaneous Buy-Only Grid in the SAME shared account (enable_buyonly = 1)
// - Profit-Lock Ratchet Compounding (ratchet_step_usd > 0) OR Monthly Profit Withdrawal (monthly_withdraw = 1)
// - Cross-Asset support (contract_size, is_jpy_quote, min_step_floor)
struct AdvConfig {
    int32_t start_idx;
    int32_t end_idx;
    int32_t step_mode;            // 0=Fixed, 1=Pct%, 2=D1_ATR
    int32_t first_half;           // 1=+/-0.5S, 0=+/-1.0S
    int32_t target_mode;          // 0=Fixed USD, 1=DynATR
    int32_t decay_orders;         // 0=disabled, else if buy_lvl+sell_lvl >= decay_orders -> target becomes decay_target_usd
    int32_t n_instances;          // 1..6 parallel staggered Stop-Grid Hedge instances
    int32_t stagger_bars;         // M1 bars delay between instance openings
    int32_t enable_buyonly;       // 0=Hedge only, 1=Run Buy-Only Grid simultaneously in SAME shared account!
    int32_t monthly_withdraw;     // 1=withdraw profits above initial_balance every ~30 days when flat
    int32_t is_jpy_quote;         // 1 for USDJPY (PnL divided by price, margin = lots*contract/lev)
    int32_t _pad;

    double initial_balance;
    double base_lot;
    double step_val;
    double step_mult;
    double lot_mult;
    double target_val;
    double decay_target_usd;      // e.g. 0.0 (breakeven) or 5.0
    double slippage_entry;        // adverse slippage in price units on every Stop order fill
    double slippage_close;        // adverse slippage in price units on market close
    double ratchet_step_usd;      // 0=fixed base_lot, else step up base_lot by +0.01 per ratchet_step_usd of balance when flat!
    double ratchet_max_mult;      // cap multiplier on base_lot (e.g. 5.0)

    // Buy-Only companion params (used only when enable_buyonly == 1)
    double bo_base_lot;
    double bo_step_atr;           // e.g., 0.75 (Buy-Only C) or 4.0 (Buy-Only A)
    double bo_step_mult;          // e.g., 1.15
    double bo_lot_mult;           // e.g., 2.0
    double bo_tp_ratio;           // e.g., 0.35 or 0.60

    // Asset & Broker specs
    double contract_size;         // 100.0 for XAUUSD, 100000.0 for FX, 100.0 or 1000.0 for Oil
    double min_step_floor;        // 1.0 for Gold, 0.0005 for EURUSD, 0.05 for USDJPY, 0.2 for Oil
    double leverage;              // 500.0
    double stopout_level;         // 0.50
    double comm_per_lot;          // 7.0
    double swap_long_annual;      // 0.045
    double swap_short_annual;     // 0.005
};

struct AdvResult {
    int32_t blown;
    int32_t blown_bar;
    int64_t blown_ts;
    double final_balance;
    double final_equity;
    double total_withdrawn;
    double total_wealth;          // final_equity + total_withdrawn
    double total_return_pct;
    double cagr_pct;
    double max_dd_pct;
    double max_dd_usd;
    double calmar;
    double daily_sharpe;
    double total_comm;
    double total_swap;
    double total_slippage_cost;
    int32_t rounds_closed;
    int32_t bo_baskets_closed;
    int32_t max_orders_round;
    double max_open_lots;
    double max_round_days;
    double avg_round_min;
    double min_margin_level_pct;
    int32_t payback_days;         // days until total_withdrawn >= initial_balance (0 if never)
};

struct HedgeInst {
    bool active = false;
    int32_t start_allowed_bar = 0;
    double center_px = 0.0;
    double round_step = 0.0;
    double round_target_usd = 0.0;
    double eff_base_lot = 0.01;
    int32_t open_ts_rel = 0;
    int32_t buy_lvl = 0, sell_lvl = 0;
    double buy_lots = 0.0, sell_lots = 0.0;
    double buy_notional = 0.0, sell_notional = 0.0;
    double round_swap = 0.0, round_comm = 0.0;
    double next_buy_trig = 1e18, next_sell_trig = -1e18;
    double buy_offset = 0.0, sell_offset = 0.0;
};

struct BuyOnlyState {
    int32_t count = 0;
    double lots = 0.0;
    double notional = 0.0;
    double next_trig = -1e18;
    double tp = 1e18;
    bool need_reopen = false;
};

static inline double round_lot(double raw) {
    double r = std::floor(raw * 100.0 + 0.5) * 0.01;
    if (r < 0.01) r = 0.01;
    if (r > 100.0) r = 100.0;
    return r;
}

static inline double pnl_to_usd(double price_diff_x_lots, double ref_price, double contract_size, int is_jpy) {
    double raw = price_diff_x_lots * contract_size;
    return is_jpy ? (raw / ref_price) : raw;
}

static inline double margin_usd(double lots, double mid_px, double contract_size, double leverage, int is_jpy) {
    return is_jpy ? (lots * contract_size / leverage) : (lots * contract_size * mid_px / leverage);
}

static AdvResult simulate_adv_one(const AdvConfig& cfg, double* out_daily_eq, int32_t* out_n_days) {
    AdvResult res;
    std::memset(&res, 0, sizeof(res));
    res.min_margin_level_pct = 1e9;

    const int32_t start = std::max(0, cfg.start_idx);
    const int32_t end = std::min(static_cast<int32_t>(G_DATA.n_bars), cfg.end_idx);
    if (start >= end) return res;

    const CompactBar* bars = G_DATA.bars.data();
    const int n_inst = std::max(1, std::min(6, cfg.n_instances));
    const double half_comm = 0.5 * cfg.comm_per_lot;
    const double swap_l_daily = cfg.swap_long_annual / 365.0;
    const double swap_s_daily = cfg.swap_short_annual / 365.0;

    double balance = cfg.initial_balance;
    double total_withdrawn = 0.0;
    double peak_wealth = cfg.initial_balance;
    double max_dd_usd = 0.0;
    double max_dd_pct = 0.0;
    double total_comm = 0.0, total_swap = 0.0, total_slip = 0.0;
    double sum_round_min = 0.0;
    int32_t last_withdraw_ts = bars[start].ts_rel;
    double ratchet_hwm_mult = 1.0;

    const int32_t first_day = bars[start].day_idx;
    const int32_t last_day = bars[end - 1].day_idx;
    const int32_t num_sim_days = last_day - first_day + 1;
    std::vector<double> daily_eq(num_sim_days, cfg.initial_balance);
    std::vector<uint8_t> day_seen(num_sim_days, 0);

    HedgeInst insts[6];
    for (int k = 0; k < n_inst; ++k) {
        insts[k].start_allowed_bar = start + k * cfg.stagger_bars;
    }

    BuyOnlyState bo;
    bo.need_reopen = (cfg.enable_buyonly == 1);

    auto get_ratchet_mult = [&]() -> double {
        if (cfg.ratchet_step_usd <= 0.0) return 1.0;
        double steps = std::floor(balance / cfg.ratchet_step_usd);
        if (steps < 1.0) steps = 1.0;
        if (steps > cfg.ratchet_max_mult) steps = cfg.ratchet_max_mult;
        // Profit-lock ratchet: can step UP when balance hits milestone, and step DOWN if balance fell below previous milestone
        ratchet_hwm_mult = steps;
        return ratchet_hwm_mult;
    };

    auto start_inst = [&](HedgeInst& h, int32_t bar_idx) {
        const CompactBar& b = bars[bar_idx];
        double rmult = get_ratchet_mult();
        h.eff_base_lot = round_lot(cfg.base_lot * rmult);
        h.center_px = 0.5 * (b.bo + b.ao);

        double s = cfg.step_val;
        if (cfg.step_mode == 1) s = h.center_px * (cfg.step_val * 0.01);
        else if (cfg.step_mode == 2) s = b.atr_d1 * cfg.step_val;
        if (s < cfg.min_step_floor) s = cfg.min_step_floor;
        h.round_step = s;

        if (cfg.target_mode == 1) {
            double atr_val_usd = pnl_to_usd(b.atr_d1 * h.eff_base_lot, h.center_px, cfg.contract_size, cfg.is_jpy_quote);
            h.round_target_usd = std::max(5.0 * rmult, cfg.target_val * atr_val_usd);
        } else {
            h.round_target_usd = cfg.target_val * (h.eff_base_lot / cfg.base_lot);
        }

        h.open_ts_rel = b.ts_rel;
        h.active = true;
        h.buy_lvl = 0; h.sell_lvl = 0;
        h.buy_lots = 0.0; h.sell_lots = 0.0;
        h.buy_notional = 0.0; h.sell_notional = 0.0;
        h.round_swap = 0.0; h.round_comm = 0.0;

        double first_off = cfg.first_half ? (0.5 * s) : s;
        h.buy_offset = first_off;
        h.sell_offset = first_off;
        h.next_buy_trig = h.center_px + first_off;
        h.next_sell_trig = h.center_px - first_off;
    };

    auto add_bo_layer = [&](double fill_px, int32_t bar_idx) {
        int lvl = bo.count;
        if (lvl >= 40) return;
        double lot = round_lot(cfg.bo_base_lot * std::pow(cfg.bo_lot_mult, lvl));
        double c = lot * half_comm;
        balance -= c;
        total_comm += c;
        double u = std::max(cfg.min_step_floor, bars[bar_idx].atr_d1 * cfg.bo_step_atr);
        double tp_d = std::max(0.5 * cfg.min_step_floor, u * cfg.bo_tp_ratio);
        double st_d = u * std::pow(cfg.bo_step_mult, lvl);
        bo.count++;
        bo.lots += lot;
        bo.notional += fill_px * lot;
        bo.next_trig = fill_px - st_d;
        bo.tp = (bo.notional / bo.lots) + tp_d;
    };

    auto compute_totals = [&](double cb, double ca, double& eq_out, double& used_margin_out, double& tot_lots_out) {
        double tot_b_lots = bo.lots;
        double tot_s_lots = 0.0;
        double float_pnl = 0.0;
        if (bo.count > 0) {
            float_pnl += pnl_to_usd(cb * bo.lots - bo.notional, cb, cfg.contract_size, cfg.is_jpy_quote) - bo.lots * half_comm;
        }
        for (int k = 0; k < n_inst; ++k) {
            const HedgeInst& h = insts[k];
            if (!h.active) continue;
            tot_b_lots += h.buy_lots;
            tot_s_lots += h.sell_lots;
            if (h.buy_lots > 0.0) {
                float_pnl += pnl_to_usd(cb * h.buy_lots - h.buy_notional, cb, cfg.contract_size, cfg.is_jpy_quote) - h.buy_lots * half_comm;
            }
            if (h.sell_lots > 0.0) {
                float_pnl += pnl_to_usd(h.sell_notional - ca * h.sell_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - h.sell_lots * half_comm;
            }
        }
        eq_out = balance + float_pnl;
        tot_lots_out = tot_b_lots + tot_s_lots;
        if (tot_lots_out > res.max_open_lots) res.max_open_lots = tot_lots_out;
        double mid = 0.5 * (cb + ca);
        used_margin_out = margin_usd(std::max(tot_b_lots, tot_s_lots), mid, cfg.contract_size, cfg.leverage, cfg.is_jpy_quote);
    };

    auto close_inst = [&](HedgeInst& h, double cb, double ca, int32_t bar_idx, bool is_tp_target, double active_tgt) {
        double eff_cb = cb - cfg.slippage_close;
        double eff_ca = ca + cfg.slippage_close;
        if (cfg.slippage_close > 0.0) {
            total_slip += pnl_to_usd(cfg.slippage_close * (h.buy_lots + h.sell_lots), 0.5*(cb+ca), cfg.contract_size, cfg.is_jpy_quote);
        }
        double bpnl = (h.buy_lots > 0.0) ? pnl_to_usd(eff_cb * h.buy_lots - h.buy_notional, eff_cb, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double spnl = (h.sell_lots > 0.0) ? pnl_to_usd(h.sell_notional - eff_ca * h.sell_lots, eff_ca, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double close_c = (h.buy_lots + h.sell_lots) * half_comm;
        double realized = bpnl + spnl - close_c;

        if (is_tp_target) {
            double rnet = realized - h.round_comm + h.round_swap;
            double slip_drag = pnl_to_usd(cfg.slippage_close * (h.buy_lots + h.sell_lots), 0.5*(cb+ca), cfg.contract_size, cfg.is_jpy_quote);
            double cap_net = active_tgt - slip_drag;
            if (rnet > cap_net) {
                realized -= (rnet - cap_net);
            }
        }
        balance += realized;
        total_comm += close_c;
        double dmin = static_cast<double>(bars[bar_idx].ts_rel - h.open_ts_rel) / 60.0;
        sum_round_min += dmin;
        if (dmin / 1440.0 > res.max_round_days) res.max_round_days = dmin / 1440.0;
        res.rounds_closed++;

        h.active = false;
        h.buy_lvl = 0; h.sell_lvl = 0;
        h.buy_lots = 0.0; h.sell_lots = 0.0;
        h.buy_notional = 0.0; h.sell_notional = 0.0;
        h.round_swap = 0.0; h.round_comm = 0.0;
    };

    for (int32_t i = start; i < end; ++i) {
        const CompactBar& b = bars[i];

        // 1. Rollover swap
        if (__builtin_expect(b.is_rollover > 0, 0)) {
            double mid_o = 0.5 * (b.bo + b.ao);
            if (bo.count > 0 && swap_l_daily != 0.0) {
                double notional_usd = cfg.is_jpy_quote ? (bo.lots * cfg.contract_size) : (bo.lots * cfg.contract_size * mid_o);
                double sw = -notional_usd * swap_l_daily * b.is_rollover;
                balance += sw; total_swap += sw;
            }
            for (int k = 0; k < n_inst; ++k) {
                HedgeInst& h = insts[k];
                if (!h.active || (h.buy_lots == 0.0 && h.sell_lots == 0.0)) continue;
                double sw = 0.0;
                if (h.buy_lots > 0.0 && swap_l_daily != 0.0) {
                    double nu = cfg.is_jpy_quote ? (h.buy_lots * cfg.contract_size) : (h.buy_lots * cfg.contract_size * mid_o);
                    sw -= nu * swap_l_daily * b.is_rollover;
                }
                if (h.sell_lots > 0.0 && swap_s_daily != 0.0) {
                    double nu = cfg.is_jpy_quote ? (h.sell_lots * cfg.contract_size) : (h.sell_lots * cfg.contract_size * mid_o);
                    sw -= nu * swap_s_daily * b.is_rollover;
                }
                balance += sw; total_swap += sw; h.round_swap += sw;
            }
        }

        // 2. Monthly profit withdrawal check (only when completely flat!)
        if (cfg.monthly_withdraw && (b.ts_rel - last_withdraw_ts >= 30 * 86400)) {
            bool all_flat = (bo.count == 0);
            for (int k = 0; k < n_inst; ++k) {
                if (insts[k].active && (insts[k].buy_lots > 0.0 || insts[k].sell_lots > 0.0)) all_flat = false;
            }
            if (all_flat && balance > cfg.initial_balance) {
                double wd = balance - cfg.initial_balance;
                balance = cfg.initial_balance;
                total_withdrawn += wd;
                last_withdraw_ts = b.ts_rel;
                if (res.payback_days == 0 && total_withdrawn >= cfg.initial_balance) {
                    res.payback_days = (b.ts_rel - bars[start].ts_rel) / 86400;
                }
            }
        }

        // 3. Start idle instances & BuyOnly Layer 0
        if (cfg.enable_buyonly && bo.count == 0 && bo.need_reopen) {
            bo.need_reopen = false;
            add_bo_layer(b.ao + cfg.slippage_entry, i);
        }
        for (int k = 0; k < n_inst; ++k) {
            if (!insts[k].active && i >= insts[k].start_allowed_bar) {
                start_inst(insts[k], i);
            }
        }

        // 4. 4-point M1 intra-bar simulation
        bool bullish = (b.bc >= b.bo);
        double sb[4] = {b.bo, bullish ? b.bl : b.bh, bullish ? b.bh : b.bl, b.bc};
        double sa[4] = {b.ao, bullish ? b.al : b.ah, bullish ? b.ah : b.al, b.ac};

        double cur_eq = balance;
        for (int s = 0; s < 4; ++s) {
            double cb = sb[s], ca = sa[s];
            double used_m = 0.0, tot_l = 0.0;
            compute_totals(cb, ca, cur_eq, used_m, tot_l);

            double wealth = cur_eq + total_withdrawn;
            if (wealth > peak_wealth) peak_wealth = wealth;
            double dd_u = peak_wealth - wealth;
            if (dd_u > max_dd_usd) max_dd_usd = dd_u;
            if (peak_wealth > 0.0 && dd_u > max_dd_pct * peak_wealth) max_dd_pct = dd_u / peak_wealth;

            if (used_m > 0.0) {
                double ml = (cur_eq / used_m) * 100.0;
                if (ml < res.min_margin_level_pct) res.min_margin_level_pct = ml;
            }
            if (cur_eq <= 0.0 || (used_m > 0.0 && cur_eq <= cfg.stopout_level * used_m)) {
                res.blown = 1; res.blown_bar = i; res.blown_ts = G_DATA.ts0 + b.ts_rel;
                if (bo.count > 0) {
                    balance += pnl_to_usd(cb * bo.lots - bo.notional, cb, cfg.contract_size, cfg.is_jpy_quote) - bo.lots * half_comm;
                    bo.count = 0; bo.lots = 0.0; bo.notional = 0.0;
                }
                for (int k = 0; k < n_inst; ++k) {
                    if (insts[k].active && (insts[k].buy_lots > 0.0 || insts[k].sell_lots > 0.0)) {
                        close_inst(insts[k], cb, ca, i, false, 0.0);
                    }
                }
                if (balance < 0.0) balance = 0.0;
                cur_eq = balance;
                break;
            }

            // Buy-Only companion TP & Grid add
            if (cfg.enable_buyonly && bo.count > 0) {
                if (cb >= bo.tp) {
                    double pnl = pnl_to_usd(bo.tp * bo.lots - bo.notional, bo.tp, cfg.contract_size, cfg.is_jpy_quote);
                    double c = bo.lots * half_comm;
                    balance += pnl - c;
                    total_comm += c;
                    res.bo_baskets_closed++;
                    bo.count = 0; bo.lots = 0.0; bo.notional = 0.0; bo.need_reopen = true;
                } else if (ca <= bo.next_trig) {
                    while (bo.count < 40 && ca <= bo.next_trig) {
                        double fill = (s == 0 && ca < bo.next_trig) ? ca : bo.next_trig;
                        add_bo_layer(fill + cfg.slippage_entry, i);
                        if (s == 0 && ca < bo.next_trig) break;
                    }
                }
            }

            // Hedge Instances TP & Pending Stop fills
            for (int k = 0; k < n_inst; ++k) {
                HedgeInst& h = insts[k];
                if (!h.active) continue;

                // Determine active target (with optional Adaptive Target Decay!)
                int tot_ord = h.buy_lvl + h.sell_lvl;
                double active_tgt = h.round_target_usd;
                if (cfg.decay_orders > 0 && tot_ord >= cfg.decay_orders) {
                    active_tgt = cfg.decay_target_usd * (h.eff_base_lot / cfg.base_lot);
                }

                if (h.buy_lots > 0.0 || h.sell_lots > 0.0) {
                    double bp = (h.buy_lots > 0.0) ? pnl_to_usd(cb * h.buy_lots - h.buy_notional, cb, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
                    double sp = (h.sell_lots > 0.0) ? pnl_to_usd(h.sell_notional - ca * h.sell_lots, ca, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
                    double pc = (h.buy_lots + h.sell_lots) * half_comm;
                    double rnet = bp + sp - pc - h.round_comm + h.round_swap;
                    if (rnet >= active_tgt) {
                        close_inst(h, cb, ca, i, true, active_tgt);
                        continue;
                    }
                }

                // Trigger Buy Stops
                int g1 = 0;
                while (h.active && ca >= h.next_buy_trig && h.buy_lvl < 40 && ++g1 < 20) {
                    double base_fill = (s == 0 && ca > h.next_buy_trig) ? ca : h.next_buy_trig;
                    double fill = base_fill + cfg.slippage_entry;
                    h.buy_lvl++;
                    double lot = round_lot(h.eff_base_lot * std::pow(cfg.lot_mult, h.buy_lvl - 1));
                    if (cfg.slippage_entry > 0.0) {
                        total_slip += pnl_to_usd(cfg.slippage_entry * lot, fill, cfg.contract_size, cfg.is_jpy_quote);
                    }
                    double c = lot * half_comm;
                    balance -= c; total_comm += c; h.round_comm += c;
                    h.buy_lots += lot; h.buy_notional += fill * lot;
                    h.buy_offset += h.round_step * std::pow(cfg.step_mult, h.buy_lvl - 1);
                    h.next_buy_trig = h.center_px + h.buy_offset;
                    if (h.buy_lvl + h.sell_lvl > res.max_orders_round) res.max_orders_round = h.buy_lvl + h.sell_lvl;

                    tot_ord = h.buy_lvl + h.sell_lvl;
                    active_tgt = (cfg.decay_orders > 0 && tot_ord >= cfg.decay_orders) ? (cfg.decay_target_usd * (h.eff_base_lot / cfg.base_lot)) : h.round_target_usd;
                    double bp = pnl_to_usd(cb * h.buy_lots - h.buy_notional, cb, cfg.contract_size, cfg.is_jpy_quote);
                    double sp = (h.sell_lots > 0.0) ? pnl_to_usd(h.sell_notional - ca * h.sell_lots, ca, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
                    double pc = (h.buy_lots + h.sell_lots) * half_comm;
                    if (bp + sp - pc - h.round_comm + h.round_swap >= active_tgt) {
                        close_inst(h, cb, ca, i, true, active_tgt);
                        break;
                    }
                }

                // Trigger Sell Stops
                int g2 = 0;
                while (h.active && cb <= h.next_sell_trig && h.sell_lvl < 40 && ++g2 < 20) {
                    double base_fill = (s == 0 && cb < h.next_sell_trig) ? cb : h.next_sell_trig;
                    double fill = base_fill - cfg.slippage_entry;
                    h.sell_lvl++;
                    double lot = round_lot(h.eff_base_lot * std::pow(cfg.lot_mult, h.sell_lvl - 1));
                    if (cfg.slippage_entry > 0.0) {
                        total_slip += pnl_to_usd(cfg.slippage_entry * lot, fill, cfg.contract_size, cfg.is_jpy_quote);
                    }
                    double c = lot * half_comm;
                    balance -= c; total_comm += c; h.round_comm += c;
                    h.sell_lots += lot; h.sell_notional += fill * lot;
                    h.sell_offset += h.round_step * std::pow(cfg.step_mult, h.sell_lvl - 1);
                    h.next_sell_trig = h.center_px - h.sell_offset;
                    if (h.buy_lvl + h.sell_lvl > res.max_orders_round) res.max_orders_round = h.buy_lvl + h.sell_lvl;

                    tot_ord = h.buy_lvl + h.sell_lvl;
                    active_tgt = (cfg.decay_orders > 0 && tot_ord >= cfg.decay_orders) ? (cfg.decay_target_usd * (h.eff_base_lot / cfg.base_lot)) : h.round_target_usd;
                    double bp = (h.buy_lots > 0.0) ? pnl_to_usd(cb * h.buy_lots - h.buy_notional, cb, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
                    double sp = pnl_to_usd(h.sell_notional - ca * h.sell_lots, ca, cfg.contract_size, cfg.is_jpy_quote);
                    double pc = (h.buy_lots + h.sell_lots) * half_comm;
                    if (bp + sp - pc - h.round_comm + h.round_swap >= active_tgt) {
                        close_inst(h, cb, ca, i, true, active_tgt);
                        break;
                    }
                }
            }
        }

        if (b.is_day_end || i + 1 == end || res.blown) {
            int32_t d = b.day_idx - first_day;
            daily_eq[d] = cur_eq + total_withdrawn;
            day_seen[d] = 1;
        }
        if (res.blown) {
            int32_t d = b.day_idx - first_day;
            for (int32_t dd = d + 1; dd < num_sim_days; ++dd) daily_eq[dd] = balance + total_withdrawn;
            break;
        }
    }

    double final_eq = balance;
    if (!res.blown) {
        const CompactBar& lb = bars[end - 1];
        double dummy_m = 0.0, dummy_l = 0.0;
        compute_totals(lb.bc, lb.ac, final_eq, dummy_m, dummy_l);
        if (final_eq < 0.0) final_eq = 0.0;
    }

    double total_wealth = final_eq + total_withdrawn;
    double prev_w = cfg.initial_balance;
    std::vector<double> dret;
    dret.reserve(num_sim_days);
    for (int32_t d = 0; d < num_sim_days; ++d) {
        if (!day_seen[d]) daily_eq[d] = prev_w;
        else {
            if (prev_w > 1e-6) dret.push_back((daily_eq[d] - prev_w) / prev_w);
            prev_w = daily_eq[d];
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
    res.total_slippage_cost = total_slip;
    res.avg_round_min = (res.rounds_closed > 0) ? (sum_round_min / res.rounds_closed) : 0.0;

    if (out_daily_eq && out_n_days) {
        *out_n_days = num_sim_days;
        std::memcpy(out_daily_eq, daily_eq.data(), sizeof(double) * num_sim_days);
    }
    return res;
}

void run_adv_batch(const AdvConfig* cfgs, AdvResult* res, int32_t n) {
    #pragma omp parallel for schedule(dynamic, 4)
    for (int32_t k = 0; k < n; ++k) {
        res[k] = simulate_adv_one(cfgs[k], nullptr, nullptr);
    }
}

void run_adv_detailed(const AdvConfig* cfg, AdvResult* res, double* out_eq, int32_t* out_n) {
    *res = simulate_adv_one(*cfg, out_eq, out_n);
}

} // extern "C"
