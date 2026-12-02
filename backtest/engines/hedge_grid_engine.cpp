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

struct HedgeConfig {
    int32_t start_idx;
    int32_t end_idx;
    int32_t variant;          // 0 = Symmetric Stop-Grid Hedge, 1 = Classic 2-Line Zone Recovery
    int32_t step_mode;        // 0 = Fixed $, 1 = Pct %, 2 = D1 ATR
    int32_t lot_scheme;       // 0 = Geometric, 1 = Linear
    int32_t first_half;       // 1 = +/-0.5*S (gap=1S), 0 = +/-1.0*S (gap=2S)
    int32_t target_mode;      // 0 = Fixed USD (target_val), 1 = Dynamic ATR-scaled (max(5.0, target_val * atr_d1 * base_lot * 100))
    int32_t _pad;
    double initial_balance;
    double base_lot;
    double step_val;
    double step_mult;
    double lot_mult;
    double target_val;        // Fixed USD if target_mode==0, else ATR multiple if target_mode==1
    double leverage;
    double stopout_level;
    double comm_per_lot;
    double swap_long_annual;
    double swap_short_annual;
    double max_lots_cap;
};

struct HedgeResult {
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
    double daily_sharpe;
    double total_comm;
    double total_swap;
    double gross_pnl;
    int32_t rounds_closed;
    int32_t total_orders;
    int32_t max_buy_lvl;
    int32_t max_sell_lvl;
    int32_t max_total_orders_round;
    double max_open_lots;
    double max_round_days;
    double avg_round_min;
    double min_margin_level_pct;
};

struct RoundLogRow {
    int32_t buy_lvl;
    int32_t sell_lvl;
    int32_t total_orders;
    int32_t trading_min;
    int64_t open_ts;
    int64_t close_ts;
    double calendar_min;
    double total_lots;
    double target_usd;
    double net_pnl;
    double swap;
    double max_dd_usd;
};

static inline double calc_step(int step_mode, double step_val, double px, double atr_d1) {
    double s = step_val;
    if (step_mode == 1) s = px * (step_val * 0.01);
    else if (step_mode == 2) s = atr_d1 * step_val;
    return (s < 1.0) ? 1.0 : s;
}

static inline double calc_lot_k(double base_lot, double lot_mult, int k_1based, int lot_scheme, double cap) {
    double raw = (lot_scheme == 1) ? (base_lot * k_1based) : (base_lot * std::pow(lot_mult, k_1based - 1));
    double r = std::floor(raw * 100.0 + 0.5) * 0.01;
    if (r < 0.01) r = 0.01;
    if (r > cap) r = cap;
    return r;
}

static HedgeResult simulate_hedge_one(
    const HedgeConfig& cfg,
    double* out_daily_eq,
    int32_t* out_n_days,
    std::vector<RoundLogRow>* round_log
) {
    HedgeResult res;
    std::memset(&res, 0, sizeof(res));
    res.min_margin_level_pct = 1e9;

    const int32_t start = std::max(0, cfg.start_idx);
    const int32_t end = std::min(static_cast<int32_t>(G_DATA.n_bars), cfg.end_idx);
    if (start >= end) return res;

    const CompactBar* bars = G_DATA.bars.data();
    const double half_comm = 0.5 * cfg.comm_per_lot;
    const double inv_lev_100 = 100.0 / cfg.leverage;
    const double swap_l_daily = cfg.swap_long_annual / 365.0;
    const double swap_s_daily = cfg.swap_short_annual / 365.0;

    double balance = cfg.initial_balance;
    double peak_equity = cfg.initial_balance;
    double max_dd_usd = 0.0;
    double max_dd_pct = 0.0;
    double total_comm = 0.0;
    double total_swap = 0.0;
    double gross_pnl = 0.0;
    double sum_round_min = 0.0;

    const int32_t first_day = bars[start].day_idx;
    const int32_t last_day = bars[end - 1].day_idx;
    const int32_t num_sim_days = last_day - first_day + 1;
    std::vector<double> daily_eq(num_sim_days, cfg.initial_balance);
    std::vector<uint8_t> day_seen(num_sim_days, 0);

    bool round_active = false;
    double center_px = 0.0;
    double round_step = 5.0;
    double round_target_usd = cfg.target_val;
    int32_t round_open_ts_rel = 0;
    int32_t round_open_bar = 0;
    double round_max_dd = 0.0;

    int32_t buy_lvl = 0, sell_lvl = 0;
    double buy_lots = 0.0, sell_lots = 0.0;
    double buy_notional = 0.0, sell_notional = 0.0;
    double round_swap = 0.0, round_comm = 0.0;

    double next_buy_trig = 1e18, next_sell_trig = -1e18;
    double buy_offset = 0.0, sell_offset = 0.0;

    int32_t zr_next_side = 0, zr_step_k = 0;
    double zr_up = 0.0, zr_dn = 0.0;

    auto start_new_round = [&](int32_t bar_idx) {
        const CompactBar& b = bars[bar_idx];
        center_px = 0.5 * (b.bo + b.ao);
        round_step = calc_step(cfg.step_mode, cfg.step_val, center_px, b.atr_d1);
        if (cfg.target_mode == 1) {
            round_target_usd = std::max(5.0, cfg.target_val * b.atr_d1 * cfg.base_lot * 100.0);
        } else {
            round_target_usd = cfg.target_val;
        }
        round_open_ts_rel = b.ts_rel;
        round_open_bar = bar_idx;
        round_max_dd = 0.0;
        round_active = true;

        buy_lvl = 0; sell_lvl = 0;
        buy_lots = 0.0; sell_lots = 0.0;
        buy_notional = 0.0; sell_notional = 0.0;
        round_swap = 0.0; round_comm = 0.0;

        double first_off = cfg.first_half ? (0.5 * round_step) : round_step;
        if (cfg.variant == 0) {
            buy_offset = first_off;
            sell_offset = first_off;
            next_buy_trig = center_px + buy_offset;
            next_sell_trig = center_px - sell_offset;
        } else {
            zr_up = center_px + first_off;
            zr_dn = center_px - first_off;
            zr_next_side = 0;
            zr_step_k = 0;
            next_buy_trig = zr_up;
            next_sell_trig = zr_dn;
        }
    };

    auto open_buy = [&](double fill_px) {
        double lot = 0.01;
        if (cfg.variant == 0) {
            buy_lvl++;
            lot = calc_lot_k(cfg.base_lot, cfg.lot_mult, buy_lvl, cfg.lot_scheme, cfg.max_lots_cap);
            buy_offset += round_step * std::pow(cfg.step_mult, buy_lvl - 1);
            next_buy_trig = center_px + buy_offset;
        } else {
            buy_lvl++;
            zr_step_k++;
            lot = calc_lot_k(cfg.base_lot, cfg.lot_mult, zr_step_k, cfg.lot_scheme, cfg.max_lots_cap);
            zr_next_side = -1;
            next_buy_trig = 1e18;
            next_sell_trig = zr_dn;
        }
        double c = lot * half_comm;
        balance -= c;
        total_comm += c;
        round_comm += c;
        buy_lots += lot;
        buy_notional += fill_px * lot;
        res.total_orders++;
        if (buy_lvl > res.max_buy_lvl) res.max_buy_lvl = buy_lvl;
        if (buy_lvl + sell_lvl > res.max_total_orders_round) res.max_total_orders_round = buy_lvl + sell_lvl;
        double tot_l = buy_lots + sell_lots;
        if (tot_l > res.max_open_lots) res.max_open_lots = tot_l;
    };

    auto open_sell = [&](double fill_px) {
        double lot = 0.01;
        if (cfg.variant == 0) {
            sell_lvl++;
            lot = calc_lot_k(cfg.base_lot, cfg.lot_mult, sell_lvl, cfg.lot_scheme, cfg.max_lots_cap);
            sell_offset += round_step * std::pow(cfg.step_mult, sell_lvl - 1);
            next_sell_trig = center_px - sell_offset;
        } else {
            sell_lvl++;
            zr_step_k++;
            lot = calc_lot_k(cfg.base_lot, cfg.lot_mult, zr_step_k, cfg.lot_scheme, cfg.max_lots_cap);
            zr_next_side = 1;
            next_sell_trig = -1e18;
            next_buy_trig = zr_up;
        }
        double c = lot * half_comm;
        balance -= c;
        total_comm += c;
        round_comm += c;
        sell_lots += lot;
        sell_notional += fill_px * lot;
        res.total_orders++;
        if (sell_lvl > res.max_sell_lvl) res.max_sell_lvl = sell_lvl;
        if (buy_lvl + sell_lvl > res.max_total_orders_round) res.max_total_orders_round = buy_lvl + sell_lvl;
        double tot_l = buy_lots + sell_lots;
        if (tot_l > res.max_open_lots) res.max_open_lots = tot_l;
    };

    auto close_round = [&](double bid, double ask, int32_t bar_idx, bool is_tp_target) {
        double bpnl = (buy_lots > 0.0) ? (bid * buy_lots - buy_notional) * 100.0 : 0.0;
        double spnl = (sell_lots > 0.0) ? (sell_notional - ask * sell_lots) * 100.0 : 0.0;
        double close_c = (buy_lots + sell_lots) * half_comm;
        double realized_net = bpnl + spnl - close_c;
        double round_final_net = bpnl + spnl - close_c - round_comm + round_swap;

        if (is_tp_target && round_final_net > round_target_usd) {
            double excess = round_final_net - round_target_usd;
            realized_net -= excess;
            bpnl -= excess;
            round_final_net = round_target_usd;
        }

        balance += realized_net;
        gross_pnl += (bpnl + spnl);
        total_comm += close_c;

        double dur_min = static_cast<double>(bars[bar_idx].ts_rel - round_open_ts_rel) / 60.0;
        sum_round_min += dur_min;
        if (dur_min / 1440.0 > res.max_round_days) res.max_round_days = dur_min / 1440.0;
        res.rounds_closed++;

        if (round_log) {
            round_log->push_back({
                buy_lvl, sell_lvl, buy_lvl + sell_lvl,
                bar_idx - round_open_bar + 1,
                G_DATA.ts0 + round_open_ts_rel,
                G_DATA.ts0 + bars[bar_idx].ts_rel,
                dur_min, buy_lots + sell_lots, round_target_usd,
                round_final_net, round_swap, round_max_dd
            });
        }

        round_active = false;
        buy_lvl = 0; sell_lvl = 0;
        buy_lots = 0.0; sell_lots = 0.0;
        buy_notional = 0.0; sell_notional = 0.0;
        round_swap = 0.0; round_comm = 0.0;
        next_buy_trig = 1e18;
        next_sell_trig = -1e18;
    };

    for (int32_t i = start; i < end; ++i) {
        const CompactBar& b = bars[i];

        if (__builtin_expect(b.is_rollover > 0, 0)) {
            if (buy_lots > 0.0 || sell_lots > 0.0) {
                double mid_o = 0.5 * (b.bo + b.ao);
                double sw = 0.0;
                if (buy_lots > 0.0 && swap_l_daily != 0.0) sw -= buy_lots * 100.0 * mid_o * swap_l_daily * b.is_rollover;
                if (sell_lots > 0.0 && swap_s_daily != 0.0) sw -= sell_lots * 100.0 * mid_o * swap_s_daily * b.is_rollover;
                balance += sw;
                total_swap += sw;
                round_swap += sw;
            }
        }

        if (!round_active) {
            start_new_round(i);
        }

        if (buy_lots == 0.0 && sell_lots == 0.0) {
            if (b.ah < next_buy_trig && b.bl > next_sell_trig) {
                if (b.is_day_end || i + 1 == end) {
                    int32_t d = b.day_idx - first_day;
                    daily_eq[d] = balance;
                    day_seen[d] = 1;
                }
                continue;
            }
        }

        bool bullish = (b.bc >= b.bo);
        double sb[4] = {b.bo, bullish ? b.bl : b.bh, bullish ? b.bh : b.bl, b.bc};
        double sa[4] = {b.ao, bullish ? b.al : b.ah, bullish ? b.ah : b.al, b.ac};

        double cur_eq = balance;
        for (int s = 0; s < 4; ++s) {
            double cb = sb[s], ca = sa[s];

            double bpnl = (buy_lots > 0.0) ? (cb * buy_lots - buy_notional) * 100.0 : 0.0;
            double spnl = (sell_lots > 0.0) ? (sell_notional - ca * sell_lots) * 100.0 : 0.0;
            double pending_c = (buy_lots + sell_lots) * half_comm;
            cur_eq = balance + bpnl + spnl - pending_c;

            if (round_log && (buy_lots > 0.0 || sell_lots > 0.0)) {
                double r_net_now = bpnl + spnl - pending_c - round_comm + round_swap;
                if (-r_net_now > round_max_dd) round_max_dd = -r_net_now;
            }

            if (cur_eq > peak_equity) peak_equity = cur_eq;
            double dd_usd = peak_equity - cur_eq;
            if (dd_usd > max_dd_usd) max_dd_usd = dd_usd;
            if (peak_equity > 0.0 && dd_usd > max_dd_pct * peak_equity) max_dd_pct = dd_usd / peak_equity;

            double max_side_l = std::max(buy_lots, sell_lots);
            double mid = 0.5 * (cb + ca);
            double used_margin = max_side_l * mid * inv_lev_100;
            if (used_margin > 0.0) {
                double ml = (cur_eq / used_margin) * 100.0;
                if (ml < res.min_margin_level_pct) res.min_margin_level_pct = ml;
            }
            if (cur_eq <= 0.0 || (used_margin > 0.0 && cur_eq <= cfg.stopout_level * used_margin)) {
                res.blown = 1;
                res.blown_bar = i;
                res.blown_ts = G_DATA.ts0 + b.ts_rel;
                if (buy_lots > 0.0 || sell_lots > 0.0) close_round(cb, ca, i, false);
                if (balance < 0.0) balance = 0.0;
                cur_eq = balance;
                break;
            }

            if (!round_active) break;

            if (buy_lots > 0.0 || sell_lots > 0.0) {
                double round_net = bpnl + spnl - pending_c - round_comm + round_swap;
                if (round_net >= round_target_usd) {
                    close_round(cb, ca, i, true);
                    cur_eq = balance;
                    break;
                }
            }

            if (cfg.variant == 0) {
                int guard = 0;
                while (round_active && ca >= next_buy_trig && buy_lvl < 40 && ++guard < 20) {
                    double fill = (s == 0 && ca > next_buy_trig) ? ca : next_buy_trig;
                    open_buy(fill);
                    bpnl = (cb * buy_lots - buy_notional) * 100.0;
                    spnl = (sell_lots > 0.0) ? (sell_notional - ca * sell_lots) * 100.0 : 0.0;
                    pending_c = (buy_lots + sell_lots) * half_comm;
                    cur_eq = balance + bpnl + spnl - pending_c;
                    max_side_l = std::max(buy_lots, sell_lots);
                    used_margin = max_side_l * mid * inv_lev_100;
                    if (cur_eq <= 0.0 || (used_margin > 0.0 && cur_eq <= cfg.stopout_level * used_margin)) {
                        res.blown = 1; res.blown_bar = i; res.blown_ts = G_DATA.ts0 + b.ts_rel;
                        close_round(cb, ca, i, false);
                        if (balance < 0.0) balance = 0.0;
                        cur_eq = balance;
                        break;
                    }
                    double round_net = bpnl + spnl - pending_c - round_comm + round_swap;
                    if (round_net >= round_target_usd) {
                        close_round(cb, ca, i, true);
                        cur_eq = balance;
                        break;
                    }
                }
                if (res.blown || !round_active) break;

                guard = 0;
                while (round_active && cb <= next_sell_trig && sell_lvl < 40 && ++guard < 20) {
                    double fill = (s == 0 && cb < next_sell_trig) ? cb : next_sell_trig;
                    open_sell(fill);
                    bpnl = (buy_lots > 0.0) ? (cb * buy_lots - buy_notional) * 100.0 : 0.0;
                    spnl = (sell_notional - ca * sell_lots) * 100.0;
                    pending_c = (buy_lots + sell_lots) * half_comm;
                    cur_eq = balance + bpnl + spnl - pending_c;
                    max_side_l = std::max(buy_lots, sell_lots);
                    used_margin = max_side_l * mid * inv_lev_100;
                    if (cur_eq <= 0.0 || (used_margin > 0.0 && cur_eq <= cfg.stopout_level * used_margin)) {
                        res.blown = 1; res.blown_bar = i; res.blown_ts = G_DATA.ts0 + b.ts_rel;
                        close_round(cb, ca, i, false);
                        if (balance < 0.0) balance = 0.0;
                        cur_eq = balance;
                        break;
                    }
                    double round_net = bpnl + spnl - pending_c - round_comm + round_swap;
                    if (round_net >= round_target_usd) {
                        close_round(cb, ca, i, true);
                        cur_eq = balance;
                        break;
                    }
                }
                if (res.blown || !round_active) break;
            } else {
                if ((zr_next_side == 0 || zr_next_side == 1) && ca >= next_buy_trig && zr_step_k < 40) {
                    double fill = (s == 0 && ca > next_buy_trig) ? ca : next_buy_trig;
                    open_buy(fill);
                } else if ((zr_next_side == 0 || zr_next_side == -1) && cb <= next_sell_trig && zr_step_k < 40) {
                    double fill = (s == 0 && cb < next_sell_trig) ? cb : next_sell_trig;
                    open_sell(fill);
                }
            }
        }

        if (b.is_day_end || i + 1 == end || res.blown) {
            int32_t d = b.day_idx - first_day;
            daily_eq[d] = cur_eq;
            day_seen[d] = 1;
        }
        if (res.blown) {
            int32_t d = b.day_idx - first_day;
            for (int32_t dd = d + 1; dd < num_sim_days; ++dd) daily_eq[dd] = balance;
            break;
        }
    }

    double final_eq = balance;
    if (!res.blown && (buy_lots > 0.0 || sell_lots > 0.0)) {
        const CompactBar& lb = bars[end - 1];
        double bpnl = (buy_lots > 0.0) ? (lb.bc * buy_lots - buy_notional) * 100.0 : 0.0;
        double spnl = (sell_lots > 0.0) ? (sell_notional - lb.ac * sell_lots) * 100.0 : 0.0;
        final_eq += bpnl + spnl - (buy_lots + sell_lots) * half_comm;
        if (final_eq < 0.0) final_eq = 0.0;
    }

    double prev_e = cfg.initial_balance;
    std::vector<double> dret;
    dret.reserve(num_sim_days);
    for (int32_t d = 0; d < num_sim_days; ++d) {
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
        cagr = -100.0; tot_ret = -100.0; max_dd_pct = 1.0;
    }

    res.final_balance = balance;
    res.final_equity = final_eq;
    res.total_return_pct = tot_ret;
    res.cagr_pct = cagr;
    res.max_dd_pct = max_dd_pct * 100.0;
    res.max_dd_usd = max_dd_usd;
    res.calmar = (!res.blown && res.max_dd_pct > 0.01) ? (cagr / res.max_dd_pct) : -99.0;
    res.daily_sharpe = sharpe;
    res.total_comm = total_comm;
    res.total_swap = total_swap;
    res.gross_pnl = gross_pnl;
    res.avg_round_min = (res.rounds_closed > 0) ? (sum_round_min / res.rounds_closed) : 0.0;

    if (out_daily_eq && out_n_days) {
        *out_n_days = num_sim_days;
        std::memcpy(out_daily_eq, daily_eq.data(), sizeof(double) * num_sim_days);
    }
    return res;
}

void run_hedge_batch(const HedgeConfig* cfgs, HedgeResult* res, int32_t n) {
    #pragma omp parallel for schedule(dynamic, 4)
    for (int32_t k = 0; k < n; ++k) {
        res[k] = simulate_hedge_one(cfgs[k], nullptr, nullptr, nullptr);
    }
}

void run_hedge_detailed(const HedgeConfig* cfg, HedgeResult* res, double* out_eq, int32_t* out_n) {
    *res = simulate_hedge_one(*cfg, out_eq, out_n, nullptr);
}

int run_hedge_round_log(const HedgeConfig* cfg, HedgeResult* res, double* out_eq, int32_t* out_n, const char* csv_path) {
    std::vector<RoundLogRow> logs;
    logs.reserve(10000);
    *res = simulate_hedge_one(*cfg, out_eq, out_n, &logs);
    FILE* out = std::fopen(csv_path, "w");
    if (!out) return -1;
    std::fprintf(out, "buy_lvl,sell_lvl,total_orders,trading_min,open_ts,close_ts,calendar_min,total_lots,target_usd,net_pnl,swap,max_dd_usd\n");
    for (const auto& r : logs) {
        std::fprintf(out, "%d,%d,%d,%d,%lld,%lld,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f\n",
            r.buy_lvl, r.sell_lvl, r.total_orders, r.trading_min,
            static_cast<long long>(r.open_ts), static_cast<long long>(r.close_ts),
            r.calendar_min, r.total_lots, r.target_usd, r.net_pnl, r.swap, r.max_dd_usd);
    }
    std::fclose(out);
    return static_cast<int>(logs.size());
}

} // extern "C"
