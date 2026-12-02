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
    int32_t ts_rel;     // seconds since ts0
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
    std::vector<int64_t> unique_day_sec;
};

static MarketData G_DATA;

extern "C" {

int load_data(const char* path) {
    FILE* f = std::fopen(path, "rb");
    if (!f) return -1;

    int64_t hdr[3];
    if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) {
        std::fclose(f);
        return -2;
    }
    G_DATA.n_bars = hdr[0];
    G_DATA.n_days = hdr[1];
    G_DATA.oos_start_idx = hdr[2];
    const size_t n = static_cast<size_t>(G_DATA.n_bars);
    const size_t nd = static_cast<size_t>(G_DATA.n_days);

    std::vector<int64_t> ts_sec(n);
    std::vector<int32_t> day_idx(n);
    std::vector<int32_t> is_rollover(n);
    std::vector<double> bo(n), bh(n), bl(n), bc(n);
    std::vector<double> ao(n), ah(n), al(n), ac(n);
    std::vector<double> atr_d1(n), atr_h1(n);
    G_DATA.unique_day_sec.resize(nd);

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
    ok &= (std::fread(G_DATA.unique_day_sec.data(), sizeof(int64_t), nd, f) == nd);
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

struct GridConfig {
    int32_t start_idx;
    int32_t end_idx;
    int32_t dir_mode;        // 0=Dual, 1=Buy-only, 2=Sell-only
    int32_t step_mode;       // 0=Fixed$, 1=Pct%, 2=D1_ATR, 3=H1_ATR
    int32_t sl_mode;         // 0=None, 1=AccountEquityDD, 2=PerBasketLossCap, 3=MaxLevelHardStop
    int32_t max_levels;      // 0=unlimited (cap 200), else max layers per side
    int32_t cooldown_bars;   // M1 bars to wait after SL
    int32_t tp_mode;         // 0=BasketTP, 1=IndividualLayerTP
    int32_t dynamic_lot;     // 0=Fixed base_lot, 1=Scale base_lot with balance/init
    int32_t _pad;
    double initial_balance;
    double base_lot;
    double step_val;
    double step_mult;        // progressive grid spacing multiplier (1.0 = uniform)
    double lot_mult;         // martingale lot multiplier
    double tp_ratio;         // TP distance as multiple of base step unit
    double sl_pct;           // SL threshold (fraction of balance, e.g. 0.30)
    double leverage;         // 500.0
    double stopout_level;    // 0.50
    double comm_per_lot;     // 7.0
    double swap_long_annual; // 0.045
    double swap_short_annual;// 0.005
};

struct GridResult {
    int32_t blown;
    int32_t blown_bar;
    int64_t blown_ts;
    double final_balance;
    double final_equity;
    double total_return_pct;
    double cagr_pct;
    double max_dd_pct;
    double max_dd_usd;
    double calmar;
    double ret_to_dd;
    double daily_sharpe;
    double daily_sortino;
    double total_comm;
    double total_swap;
    double gross_trading_pnl;
    int32_t total_baskets_closed;
    int32_t total_trades;
    int32_t sl_triggers;
    int32_t max_level_buy;
    int32_t max_level_sell;
    double max_open_lots;
    double max_stuck_days;
    double min_margin_level_pct;
};

struct Layer {
    double entry;
    double lots;
    double tp;
};

struct Basket {
    int32_t count = 0;
    double total_lots = 0.0;
    double entry_notional = 0.0;
    double last_entry = 0.0;
    double next_trigger = 0.0;
    double tp_price = 0.0;
    double hard_sl_price = 0.0;
    int32_t open_ts_rel = 0;
    int32_t cooldown_until = -1;
    bool need_reopen = true;
    Layer layers[200];

    inline void reset() {
        count = 0;
        total_lots = 0.0;
        entry_notional = 0.0;
        last_entry = 0.0;
        next_trigger = 0.0;
        tp_price = 0.0;
        hard_sl_price = 0.0;
        open_ts_rel = 0;
    }
};

static inline double calc_step_unit(int step_mode, double step_val, double price, double atr_d1, double atr_h1) {
    double u = step_val;
    if (step_mode == 1) {
        u = price * (step_val * 0.01);
    } else if (step_mode == 2) {
        u = atr_d1 * step_val;
    } else if (step_mode == 3) {
        u = atr_h1 * step_val;
    }
    return (u < 1.0) ? 1.0 : u;
}

static inline double calc_lot(double base_lot, double lot_mult, int level, int dynamic_lot, double balance, double init_bal) {
    double eff_base = base_lot;
    if (dynamic_lot && balance > init_bal) {
        eff_base = base_lot * (balance / init_bal);
    }
    double raw = eff_base * std::pow(lot_mult, level);
    double rounded = std::floor(raw * 100.0 + 0.5) * 0.01;
    if (rounded < 0.01) rounded = 0.01;
    if (rounded > 100.0) rounded = 100.0;
    return rounded;
}

static GridResult simulate_one(const GridConfig& cfg, double* out_daily_eq, double* out_daily_bal, int32_t* out_n_days) {
    GridResult res;
    std::memset(&res, 0, sizeof(res));
    res.min_margin_level_pct = 1e9;

    const int32_t start = std::max(0, cfg.start_idx);
    const int32_t end = std::min(static_cast<int32_t>(G_DATA.n_bars), cfg.end_idx);
    if (start >= end) return res;

    const CompactBar* bars = G_DATA.bars.data();
    const bool do_buy = (cfg.dir_mode == 0 || cfg.dir_mode == 1);
    const bool do_sell = (cfg.dir_mode == 0 || cfg.dir_mode == 2);
    const int32_t max_lvl = (cfg.max_levels > 0 && cfg.max_levels <= 200) ? cfg.max_levels : 200;
    const double half_comm = 0.5 * cfg.comm_per_lot;
    const double inv_lev_100 = 100.0 / cfg.leverage;
    const double stopout_factor = cfg.stopout_level * inv_lev_100;
    const double swap_l_daily = cfg.swap_long_annual / 365.0;
    const double swap_s_daily = cfg.swap_short_annual / 365.0;

    // Precompute step_mult powers
    double step_pows[205];
    step_pows[0] = 1.0;
    for (int k = 1; k < 205; ++k) step_pows[k] = step_pows[k - 1] * cfg.step_mult;

    double balance = cfg.initial_balance;
    double peak_equity = cfg.initial_balance;
    double max_dd_usd = 0.0;
    double max_dd_pct = 0.0;
    double total_comm = 0.0;
    double total_swap = 0.0;
    double gross_pnl = 0.0;

    Basket buy_b, sell_b;
    buy_b.need_reopen = do_buy;
    sell_b.need_reopen = do_sell;

    const int32_t first_day = bars[start].day_idx;
    const int32_t last_day = bars[end - 1].day_idx;
    const int32_t num_sim_days = last_day - first_day + 1;

    std::vector<double> daily_eq(num_sim_days, cfg.initial_balance);
    std::vector<double> daily_bal(num_sim_days, cfg.initial_balance);
    std::vector<uint8_t> day_seen(num_sim_days, 0);

    // Cached constants updated whenever positions or balance change
    double base_const_eq = balance; // balance - (buy_notional - sell_notional)*100 - pending_comm
    double buy_lots_100 = 0.0;
    double sell_lots_100 = 0.0;
    double max_side_lots = 0.0;
    double min_buy_indiv_tp = 1e18;
    double max_sell_indiv_tp = -1e18;

    auto refresh_cache = [&]() {
        buy_lots_100 = buy_b.total_lots * 100.0;
        sell_lots_100 = sell_b.total_lots * 100.0;
        max_side_lots = std::max(buy_b.total_lots, sell_b.total_lots);
        base_const_eq = balance
            + (sell_b.entry_notional - buy_b.entry_notional) * 100.0
            - (buy_b.total_lots + sell_b.total_lots) * half_comm;
        if (cfg.tp_mode == 1) {
            min_buy_indiv_tp = 1e18;
            for (int k = 0; k < buy_b.count; ++k)
                if (buy_b.layers[k].tp < min_buy_indiv_tp) min_buy_indiv_tp = buy_b.layers[k].tp;
            max_sell_indiv_tp = -1e18;
            for (int k = 0; k < sell_b.count; ++k)
                if (sell_b.layers[k].tp > max_sell_indiv_tp) max_sell_indiv_tp = sell_b.layers[k].tp;
        }
    };

    auto add_buy_layer = [&](double fill_price, int32_t bar_idx) {
        int lvl = buy_b.count;
        if (lvl >= max_lvl) return;
        double lot = calc_lot(cfg.base_lot, cfg.lot_mult, lvl, cfg.dynamic_lot, balance, cfg.initial_balance);
        double comm = lot * half_comm;
        balance -= comm;
        total_comm += comm;

        double u = calc_step_unit(cfg.step_mode, cfg.step_val, fill_price, bars[bar_idx].atr_d1, bars[bar_idx].atr_h1);
        double tp_dist = std::max(0.5, u * cfg.tp_ratio);
        double step_dist = u * step_pows[lvl];

        buy_b.layers[lvl] = {fill_price, lot, fill_price + tp_dist};
        if (lvl == 0) buy_b.open_ts_rel = bars[bar_idx].ts_rel;
        buy_b.count++;
        buy_b.total_lots += lot;
        buy_b.entry_notional += fill_price * lot;
        buy_b.last_entry = fill_price;
        buy_b.next_trigger = fill_price - step_dist;
        buy_b.tp_price = (buy_b.entry_notional / buy_b.total_lots) + tp_dist;
        buy_b.hard_sl_price = fill_price - step_dist;

        res.total_trades++;
        if (buy_b.count > res.max_level_buy) res.max_level_buy = buy_b.count;
        double tot_open = buy_b.total_lots + sell_b.total_lots;
        if (tot_open > res.max_open_lots) res.max_open_lots = tot_open;
        refresh_cache();
    };

    auto add_sell_layer = [&](double fill_price, int32_t bar_idx) {
        int lvl = sell_b.count;
        if (lvl >= max_lvl) return;
        double lot = calc_lot(cfg.base_lot, cfg.lot_mult, lvl, cfg.dynamic_lot, balance, cfg.initial_balance);
        double comm = lot * half_comm;
        balance -= comm;
        total_comm += comm;

        double u = calc_step_unit(cfg.step_mode, cfg.step_val, fill_price, bars[bar_idx].atr_d1, bars[bar_idx].atr_h1);
        double tp_dist = std::max(0.5, u * cfg.tp_ratio);
        double step_dist = u * step_pows[lvl];

        sell_b.layers[lvl] = {fill_price, lot, fill_price - tp_dist};
        if (lvl == 0) sell_b.open_ts_rel = bars[bar_idx].ts_rel;
        sell_b.count++;
        sell_b.total_lots += lot;
        sell_b.entry_notional += fill_price * lot;
        sell_b.last_entry = fill_price;
        sell_b.next_trigger = fill_price + step_dist;
        sell_b.tp_price = (sell_b.entry_notional / sell_b.total_lots) - tp_dist;
        sell_b.hard_sl_price = fill_price + step_dist;

        res.total_trades++;
        if (sell_b.count > res.max_level_sell) res.max_level_sell = sell_b.count;
        double tot_open = buy_b.total_lots + sell_b.total_lots;
        if (tot_open > res.max_open_lots) res.max_open_lots = tot_open;
        refresh_cache();
    };

    auto close_buy_basket = [&](double exit_bid, int32_t bar_idx, bool is_sl) {
        if (buy_b.count == 0) return;
        double pnl = (exit_bid * buy_b.total_lots - buy_b.entry_notional) * 100.0;
        double comm = buy_b.total_lots * half_comm;
        balance += pnl - comm;
        gross_pnl += pnl;
        total_comm += comm;
        double stuck = static_cast<double>(bars[bar_idx].ts_rel - buy_b.open_ts_rel) / 86400.0;
        if (stuck > res.max_stuck_days) res.max_stuck_days = stuck;
        res.total_baskets_closed++;
        buy_b.reset();
        buy_b.need_reopen = do_buy;
        if (is_sl) buy_b.cooldown_until = bar_idx + cfg.cooldown_bars;
        refresh_cache();
    };

    auto close_sell_basket = [&](double exit_ask, int32_t bar_idx, bool is_sl) {
        if (sell_b.count == 0) return;
        double pnl = (sell_b.entry_notional - exit_ask * sell_b.total_lots) * 100.0;
        double comm = sell_b.total_lots * half_comm;
        balance += pnl - comm;
        gross_pnl += pnl;
        total_comm += comm;
        double stuck = static_cast<double>(bars[bar_idx].ts_rel - sell_b.open_ts_rel) / 86400.0;
        if (stuck > res.max_stuck_days) res.max_stuck_days = stuck;
        res.total_baskets_closed++;
        sell_b.reset();
        sell_b.need_reopen = do_sell;
        if (is_sl) sell_b.cooldown_until = bar_idx + cfg.cooldown_bars;
        refresh_cache();
    };

    auto eval_equity_and_check_stopout = [&](double bid, double ask, int32_t bar_idx, double& eq_out) -> bool {
        double eq = base_const_eq + bid * buy_lots_100 - ask * sell_lots_100;
        eq_out = eq;

        if (eq > peak_equity) peak_equity = eq;
        double dd_usd = peak_equity - eq;
        if (dd_usd > max_dd_usd) max_dd_usd = dd_usd;
        if (peak_equity > 0.0) {
            double dd_pct = dd_usd / peak_equity;
            if (dd_pct > max_dd_pct) max_dd_pct = dd_pct;
        }

        double mid = 0.5 * (bid + ask);
        double used_margin = max_side_lots * mid * inv_lev_100;
        if (used_margin > 0.0) {
            double ml = (eq / used_margin) * 100.0;
            if (ml < res.min_margin_level_pct) res.min_margin_level_pct = ml;
        }

        if (eq <= 0.0 || (used_margin > 0.0 && eq <= cfg.stopout_level * used_margin)) {
            res.blown = 1;
            res.blown_bar = bar_idx;
            res.blown_ts = G_DATA.ts0 + bars[bar_idx].ts_rel;
            if (buy_b.count > 0) close_buy_basket(bid, bar_idx, true);
            if (sell_b.count > 0) close_sell_basket(ask, bar_idx, true);
            if (balance < 0.0) balance = 0.0;
            eq_out = balance;
            return true;
        }
        return false;
    };

    for (int32_t i = start; i < end; ++i) {
        const CompactBar& b = bars[i];

        // 1. Rollover swap
        if (__builtin_expect(b.is_rollover > 0, 0)) {
            if (buy_b.count > 0 || sell_b.count > 0) {
                double mid_open = 0.5 * (b.bo + b.ao);
                double sw = 0.0;
                if (buy_b.count > 0 && swap_l_daily != 0.0) {
                    sw -= buy_lots_100 * mid_open * swap_l_daily * b.is_rollover;
                }
                if (sell_b.count > 0 && swap_s_daily != 0.0) {
                    sw -= sell_lots_100 * mid_open * swap_s_daily * b.is_rollover;
                }
                balance += sw;
                total_swap += sw;
                base_const_eq += sw;
            }
        }

        // 2. Open Layer 0 if needed
        if (__builtin_expect((do_buy && buy_b.count == 0 && buy_b.need_reopen && i >= buy_b.cooldown_until) ||
                             (do_sell && sell_b.count == 0 && sell_b.need_reopen && i >= sell_b.cooldown_until), 0)) {
            if (do_buy && buy_b.count == 0 && buy_b.need_reopen && i >= buy_b.cooldown_until) {
                buy_b.need_reopen = false;
                add_buy_layer(b.ao, i);
            }
            if (do_sell && sell_b.count == 0 && sell_b.need_reopen && i >= sell_b.cooldown_until) {
                sell_b.need_reopen = false;
                add_sell_layer(b.bo, i);
            }
        }

        // 3. EXACT FAST-PATH: check if any TP, Grid Addition, Hard SL, Equity SL, or Stop-Out can occur on this bar
        bool trigger_possible = false;
        if (buy_b.count > 0) {
            if (cfg.tp_mode == 0) {
                if (b.bh >= buy_b.tp_price) trigger_possible = true;
            } else {
                if (b.bh >= min_buy_indiv_tp) trigger_possible = true;
            }
            if (buy_b.count < max_lvl && b.al <= buy_b.next_trigger) trigger_possible = true;
            if (cfg.sl_mode == 3 && buy_b.count >= max_lvl && b.bl <= buy_b.hard_sl_price) trigger_possible = true;
        }
        if (!trigger_possible && sell_b.count > 0) {
            if (cfg.tp_mode == 0) {
                if (b.al <= sell_b.tp_price) trigger_possible = true;
            } else {
                if (b.al <= max_sell_indiv_tp) trigger_possible = true;
            }
            if (sell_b.count < max_lvl && b.bh >= sell_b.next_trigger) trigger_possible = true;
            if (cfg.sl_mode == 3 && sell_b.count >= max_lvl && b.ah >= sell_b.hard_sl_price) trigger_possible = true;
        }

        if (__builtin_expect(!trigger_possible, 1)) {
            // Evaluate equity at the two extremes (L and H)
            double eq_l = base_const_eq + b.bl * buy_lots_100 - b.al * sell_lots_100;
            double eq_h = base_const_eq + b.bh * buy_lots_100 - b.ah * sell_lots_100;
            double eq_min = (eq_l < eq_h) ? eq_l : eq_h;
            double eq_max = (eq_l > eq_h) ? eq_l : eq_h;

            // Check if stop-out or SL could possibly trigger
            double max_mid = 0.5 * (b.bh + b.ah);
            double max_so_thresh = max_side_lots * max_mid * stopout_factor;
            bool risk_event = (eq_min <= max_so_thresh || eq_min <= 0.0);
            if (!risk_event && cfg.sl_mode == 1 && cfg.sl_pct > 0.0) {
                if ((balance - eq_min) >= cfg.sl_pct * balance) risk_event = true;
            }
            if (!risk_event && cfg.sl_mode == 2 && cfg.sl_pct > 0.0) {
                if (buy_b.count > 0) {
                    double b_mtm = (b.bl * buy_b.total_lots - buy_b.entry_notional) * 100.0 - buy_b.total_lots * half_comm;
                    if (-b_mtm >= cfg.sl_pct * balance) risk_event = true;
                }
                if (sell_b.count > 0) {
                    double s_mtm = (sell_b.entry_notional - b.ah * sell_b.total_lots) * 100.0 - sell_b.total_lots * half_comm;
                    if (-s_mtm >= cfg.sl_pct * balance) risk_event = true;
                }
            }

            if (__builtin_expect(!risk_event, 1)) {
                // Exact drawdown & peak tracking (preserve bullish/bearish ordering of L vs H!)
                bool bullish = (b.bc >= b.bo);
                double eq1 = bullish ? eq_l : eq_h;
                double eq2 = bullish ? eq_h : eq_l;
                if (eq1 > peak_equity) peak_equity = eq1;
                double dd1 = peak_equity - eq1;
                if (dd1 > max_dd_usd) max_dd_usd = dd1;
                if (dd1 > max_dd_pct * peak_equity) max_dd_pct = dd1 / peak_equity;

                if (eq2 > peak_equity) peak_equity = eq2;
                double dd2 = peak_equity - eq2;
                if (dd2 > max_dd_usd) max_dd_usd = dd2;
                if (dd2 > max_dd_pct * peak_equity) max_dd_pct = dd2 / peak_equity;

                if (max_side_lots > 0.0) {
                    double ml = (eq_min / (max_side_lots * max_mid * inv_lev_100)) * 100.0;
                    if (ml < res.min_margin_level_pct) res.min_margin_level_pct = ml;
                }

                if (__builtin_expect(b.is_day_end || i + 1 == end, 0)) {
                    double eq_c = base_const_eq + b.bc * buy_lots_100 - b.ac * sell_lots_100;
                    int32_t d = b.day_idx - first_day;
                    daily_eq[d] = eq_c;
                    daily_bal[d] = balance;
                    day_seen[d] = 1;
                }
                continue;
            }
        }

        // 4. SLOW PATH (Exact 4-point M1 intra-bar simulation when any trigger/risk event occurs)
        bool bullish = (b.bc >= b.bo);
        double sub_b[4], sub_a[4];
        sub_b[0] = b.bo; sub_a[0] = b.ao;
        if (bullish) {
            sub_b[1] = b.bl; sub_a[1] = b.al;
            sub_b[2] = b.bh; sub_a[2] = b.ah;
        } else {
            sub_b[1] = b.bh; sub_a[1] = b.ah;
            sub_b[2] = b.bl; sub_a[2] = b.al;
        }
        sub_b[3] = b.bc; sub_a[3] = b.ac;

        double cur_eq = balance;
        for (int s = 0; s < 4; ++s) {
            double cb = sub_b[s];
            double ca = sub_a[s];

            if (eval_equity_and_check_stopout(cb, ca, i, cur_eq)) {
                break;
            }

            if (cfg.sl_mode == 1 && cfg.sl_pct > 0.0) {
                if ((balance - cur_eq) >= cfg.sl_pct * balance) {
                    if (buy_b.count > 0) close_buy_basket(cb, i, true);
                    if (sell_b.count > 0) close_sell_basket(ca, i, true);
                    res.sl_triggers++;
                    cur_eq = balance;
                    continue;
                }
            } else if (cfg.sl_mode == 2 && cfg.sl_pct > 0.0) {
                if (buy_b.count > 0) {
                    double b_mtm = (cb * buy_b.total_lots - buy_b.entry_notional) * 100.0 - buy_b.total_lots * half_comm;
                    if (-b_mtm >= cfg.sl_pct * balance) {
                        close_buy_basket(cb, i, true);
                        res.sl_triggers++;
                    }
                }
                if (sell_b.count > 0) {
                    double s_mtm = (sell_b.entry_notional - ca * sell_b.total_lots) * 100.0 - sell_b.total_lots * half_comm;
                    if (-s_mtm >= cfg.sl_pct * balance) {
                        close_sell_basket(ca, i, true);
                        res.sl_triggers++;
                    }
                }
            } else if (cfg.sl_mode == 3) {
                if (buy_b.count >= max_lvl && cb <= buy_b.hard_sl_price) {
                    close_buy_basket(cb, i, true);
                    res.sl_triggers++;
                }
                if (sell_b.count >= max_lvl && ca >= sell_b.hard_sl_price) {
                    close_sell_basket(ca, i, true);
                    res.sl_triggers++;
                }
            }

            if (cfg.tp_mode == 0) {
                if (buy_b.count > 0 && cb >= buy_b.tp_price) {
                    close_buy_basket(buy_b.tp_price, i, false);
                }
                if (sell_b.count > 0 && ca <= sell_b.tp_price) {
                    close_sell_basket(sell_b.tp_price, i, false);
                }
            } else {
                if (buy_b.count > 0 && cb >= min_buy_indiv_tp) {
                    int w = 0;
                    double new_lots = 0.0, new_notional = 0.0;
                    for (int k = 0; k < buy_b.count; ++k) {
                        if (cb >= buy_b.layers[k].tp) {
                            double pnl = (buy_b.layers[k].tp - buy_b.layers[k].entry) * buy_b.layers[k].lots * 100.0;
                            double comm = buy_b.layers[k].lots * half_comm;
                            balance += pnl - comm;
                            gross_pnl += pnl;
                            total_comm += comm;
                            res.total_baskets_closed++;
                        } else {
                            buy_b.layers[w++] = buy_b.layers[k];
                            new_lots += buy_b.layers[k].lots;
                            new_notional += buy_b.layers[k].entry * buy_b.layers[k].lots;
                        }
                    }
                    buy_b.count = w;
                    buy_b.total_lots = new_lots;
                    buy_b.entry_notional = new_notional;
                    if (w == 0) {
                        buy_b.reset();
                        buy_b.need_reopen = do_buy;
                    } else {
                        buy_b.last_entry = buy_b.layers[w - 1].entry;
                        double u = calc_step_unit(cfg.step_mode, cfg.step_val, buy_b.last_entry, b.atr_d1, b.atr_h1);
                        buy_b.next_trigger = buy_b.last_entry - u * step_pows[w - 1];
                    }
                    refresh_cache();
                }
                if (sell_b.count > 0 && ca <= max_sell_indiv_tp) {
                    int w = 0;
                    double new_lots = 0.0, new_notional = 0.0;
                    for (int k = 0; k < sell_b.count; ++k) {
                        if (ca <= sell_b.layers[k].tp) {
                            double pnl = (sell_b.layers[k].entry - sell_b.layers[k].tp) * sell_b.layers[k].lots * 100.0;
                            double comm = sell_b.layers[k].lots * half_comm;
                            balance += pnl - comm;
                            gross_pnl += pnl;
                            total_comm += comm;
                            res.total_baskets_closed++;
                        } else {
                            sell_b.layers[w++] = sell_b.layers[k];
                            new_lots += sell_b.layers[k].lots;
                            new_notional += sell_b.layers[k].entry * sell_b.layers[k].lots;
                        }
                    }
                    sell_b.count = w;
                    sell_b.total_lots = new_lots;
                    sell_b.entry_notional = new_notional;
                    if (w == 0) {
                        sell_b.reset();
                        sell_b.need_reopen = do_sell;
                    } else {
                        sell_b.last_entry = sell_b.layers[w - 1].entry;
                        double u = calc_step_unit(cfg.step_mode, cfg.step_val, sell_b.last_entry, b.atr_d1, b.atr_h1);
                        sell_b.next_trigger = sell_b.last_entry + u * step_pows[w - 1];
                    }
                    refresh_cache();
                }
            }

            if (buy_b.count > 0 && buy_b.count < max_lvl && ca <= buy_b.next_trigger) {
                while (buy_b.count < max_lvl && ca <= buy_b.next_trigger) {
                    double fill = (s == 0 && ca < buy_b.next_trigger) ? ca : buy_b.next_trigger;
                    add_buy_layer(fill, i);
                    if (eval_equity_and_check_stopout(cb, ca, i, cur_eq)) break;
                    if (s == 0 && ca < buy_b.next_trigger) break;
                }
                if (res.blown) break;
            }
            if (sell_b.count > 0 && sell_b.count < max_lvl && cb >= sell_b.next_trigger) {
                while (sell_b.count < max_lvl && cb >= sell_b.next_trigger) {
                    double fill = (s == 0 && cb > sell_b.next_trigger) ? cb : sell_b.next_trigger;
                    add_sell_layer(fill, i);
                    if (eval_equity_and_check_stopout(cb, ca, i, cur_eq)) break;
                    if (s == 0 && cb > sell_b.next_trigger) break;
                }
                if (res.blown) break;
            }
        } // sub-steps

        if (b.is_day_end || i + 1 == end || res.blown) {
            int32_t d = b.day_idx - first_day;
            daily_eq[d] = cur_eq;
            daily_bal[d] = balance;
            day_seen[d] = 1;
        }

        if (res.blown) {
            int32_t d = b.day_idx - first_day;
            for (int32_t dd = d + 1; dd < num_sim_days; ++dd) {
                daily_eq[dd] = balance;
                daily_bal[dd] = balance;
            }
            break;
        }
    }

    double final_eq = balance;
    if (!res.blown) {
        const CompactBar& lb = bars[end - 1];
        if (buy_b.count > 0) {
            double stuck = static_cast<double>(lb.ts_rel - buy_b.open_ts_rel) / 86400.0;
            if (stuck > res.max_stuck_days) res.max_stuck_days = stuck;
            final_eq += (lb.bc * buy_b.total_lots - buy_b.entry_notional) * 100.0 - buy_b.total_lots * half_comm;
        }
        if (sell_b.count > 0) {
            double stuck = static_cast<double>(lb.ts_rel - sell_b.open_ts_rel) / 86400.0;
            if (stuck > res.max_stuck_days) res.max_stuck_days = stuck;
            final_eq += (sell_b.entry_notional - lb.ac * sell_b.total_lots) * 100.0 - sell_b.total_lots * half_comm;
        }
        if (final_eq < 0.0) final_eq = 0.0;
    }

    double prev_e = cfg.initial_balance;
    double prev_b = cfg.initial_balance;
    std::vector<double> dret;
    dret.reserve(num_sim_days);
    for (int32_t d = 0; d < num_sim_days; ++d) {
        if (!day_seen[d]) {
            daily_eq[d] = prev_e;
            daily_bal[d] = prev_b;
        } else {
            if (prev_e > 1e-6) {
                dret.push_back((daily_eq[d] - prev_e) / prev_e);
            }
            prev_e = daily_eq[d];
            prev_b = daily_bal[d];
        }
    }

    double sharpe = 0.0, sortino = 0.0;
    if (!res.blown && dret.size() > 30) {
        double mean = 0.0;
        for (double r : dret) mean += r;
        mean /= static_cast<double>(dret.size());
        double var = 0.0, down_var = 0.0;
        for (double r : dret) {
            double diff = r - mean;
            var += diff * diff;
            if (r < 0.0) down_var += r * r;
        }
        double std_d = std::sqrt(var / static_cast<double>(dret.size()));
        double down_std = std::sqrt(down_var / static_cast<double>(dret.size()));
        const double ann = std::sqrt(252.0);
        if (std_d > 1e-12) sharpe = (mean / std_d) * ann;
        if (down_std > 1e-12) sortino = (mean / down_std) * ann;
    }

    double years = static_cast<double>(bars[end - 1].ts_rel - bars[start].ts_rel) / (365.25 * 86400.0);
    double tot_ret = (final_eq / cfg.initial_balance - 1.0) * 100.0;
    double cagr = 0.0;
    if (!res.blown && final_eq > 0.0 && years > 0.05) {
        cagr = (std::pow(final_eq / cfg.initial_balance, 1.0 / years) - 1.0) * 100.0;
    } else if (res.blown) {
        cagr = -100.0;
        tot_ret = -100.0;
        max_dd_pct = 1.0;
    }

    res.final_balance = balance;
    res.final_equity = final_eq;
    res.total_return_pct = tot_ret;
    res.cagr_pct = cagr;
    res.max_dd_pct = max_dd_pct * 100.0;
    res.max_dd_usd = max_dd_usd;
    res.calmar = (!res.blown && res.max_dd_pct > 0.01) ? (cagr / res.max_dd_pct) : -99.0;
    res.ret_to_dd = (!res.blown && res.max_dd_pct > 0.01) ? (tot_ret / res.max_dd_pct) : -99.0;
    res.daily_sharpe = sharpe;
    res.daily_sortino = sortino;
    res.total_comm = total_comm;
    res.total_swap = total_swap;
    res.gross_trading_pnl = gross_pnl;

    if (out_daily_eq && out_daily_bal && out_n_days) {
        *out_n_days = num_sim_days;
        std::memcpy(out_daily_eq, daily_eq.data(), sizeof(double) * num_sim_days);
        std::memcpy(out_daily_bal, daily_bal.data(), sizeof(double) * num_sim_days);
    }

    return res;
}

void run_batch(const GridConfig* configs, GridResult* results, int32_t n_configs) {
    #pragma omp parallel for schedule(dynamic, 8)
    for (int32_t k = 0; k < n_configs; ++k) {
        results[k] = simulate_one(configs[k], nullptr, nullptr, nullptr);
    }
}

void run_single_detailed(const GridConfig* cfg, GridResult* res, double* out_daily_eq, double* out_daily_bal, int32_t* out_n_days) {
    *res = simulate_one(*cfg, out_daily_eq, out_daily_bal, out_n_days);
}

} // extern "C"
