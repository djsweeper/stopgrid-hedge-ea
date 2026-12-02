#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <vector>

struct CompactBar {
    float bo, bh, bl, bc;
    float ao, ah, al, ac;
    float atr_d1, atr_h1;
    int32_t day_idx;
    int32_t ts_rel;
    uint8_t is_rollover;
    uint8_t is_day_end;
    uint16_t _pad;
};

struct BasketEvent {
    int32_t side;
    int32_t levels;
    int32_t open_bar;
    int32_t close_bar;
    int64_t open_ts;
    int64_t close_ts;
    double entry0;
    double exit_px;
    double total_lots;
    double gross_pnl;
    double comm;
    double swap;
    double max_dd_usd;
};

static inline double calc_step_unit(int step_mode, double step_val, double price, double atr_d1, double atr_h1) {
    double u = step_val;
    if (step_mode == 1) u = price * (step_val * 0.01);
    else if (step_mode == 2) u = atr_d1 * step_val;
    else if (step_mode == 3) u = atr_h1 * step_val;
    return (u < 1.0) ? 1.0 : u;
}

static inline double calc_lot(double base_lot, double lot_mult, int level) {
    double raw = base_lot * std::pow(lot_mult, level);
    double rounded = std::floor(raw * 100.0 + 0.5) * 0.01;
    return std::max(0.01, std::min(100.0, rounded));
}

int main(int argc, char** argv) {
    if (argc < 8) {
        std::fprintf(stderr, "Usage: %s <bin_path> <out_csv> <dir_mode> <step_mode> <step_val> <step_mult> <lot_mult> <tp_ratio>\n", argv[0]);
        return 1;
    }
    const char* bin_path = argv[1];
    const char* out_csv = argv[2];
    int dir_mode = std::atoi(argv[3]);
    int step_mode = std::atoi(argv[4]);
    double step_val = std::atof(argv[5]);
    double step_mult = std::atof(argv[6]);
    double lot_mult = std::atof(argv[7]);
    double tp_ratio = std::atof(argv[8]);

    FILE* f = std::fopen(bin_path, "rb");
    if (!f) return 2;
    int64_t hdr[3];
    if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) return 3;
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
    if (!ok) return 4;

    const double base_lot = 0.01;
    const double half_comm = 3.5;
    const double swap_l_daily = 0.045 / 365.0;
    const double swap_s_daily = 0.005 / 365.0;
    const bool do_buy = (dir_mode == 0 || dir_mode == 1);
    const bool do_sell = (dir_mode == 0 || dir_mode == 2);

    struct BState {
        int count = 0;
        double lots = 0.0;
        double notional = 0.0;
        double next_trig = 0.0;
        double tp = 0.0;
        double entry0 = 0.0;
        int open_bar = 0;
        int64_t open_ts = 0;
        double swap = 0.0;
        double max_dd = 0.0;
        bool need_reopen = false;
    } buy_b, sell_b;
    buy_b.need_reopen = do_buy;
    sell_b.need_reopen = do_sell;

    std::vector<BasketEvent> events;
    events.reserve(10000);

    auto add_buy = [&](double px, size_t i) {
        int lvl = buy_b.count;
        double lot = calc_lot(base_lot, lot_mult, lvl);
        double u = calc_step_unit(step_mode, step_val, px, atr_d1[i], atr_h1[i]);
        double tp_d = std::max(0.5, u * tp_ratio);
        double st_d = u * std::pow(step_mult, lvl);
        if (lvl == 0) {
            buy_b.entry0 = px;
            buy_b.open_bar = static_cast<int>(i);
            buy_b.open_ts = ts_sec[i];
            buy_b.swap = 0.0;
            buy_b.max_dd = 0.0;
        }
        buy_b.count++;
        buy_b.lots += lot;
        buy_b.notional += px * lot;
        buy_b.next_trig = px - st_d;
        buy_b.tp = (buy_b.notional / buy_b.lots) + tp_d;
    };

    auto add_sell = [&](double px, size_t i) {
        int lvl = sell_b.count;
        double lot = calc_lot(base_lot, lot_mult, lvl);
        double u = calc_step_unit(step_mode, step_val, px, atr_d1[i], atr_h1[i]);
        double tp_d = std::max(0.5, u * tp_ratio);
        double st_d = u * std::pow(step_mult, lvl);
        if (lvl == 0) {
            sell_b.entry0 = px;
            sell_b.open_bar = static_cast<int>(i);
            sell_b.open_ts = ts_sec[i];
            sell_b.swap = 0.0;
            sell_b.max_dd = 0.0;
        }
        sell_b.count++;
        sell_b.lots += lot;
        sell_b.notional += px * lot;
        sell_b.next_trig = px + st_d;
        sell_b.tp = (sell_b.notional / sell_b.lots) - tp_d;
    };

    for (size_t i = 0; i < n; ++i) {
        if (is_rollover[i] > 0) {
            double mid_o = 0.5 * (bo[i] + ao[i]);
            if (buy_b.count > 0) buy_b.swap -= buy_b.lots * 100.0 * mid_o * swap_l_daily * is_rollover[i];
            if (sell_b.count > 0) sell_b.swap -= sell_b.lots * 100.0 * mid_o * swap_s_daily * is_rollover[i];
        }
        if (do_buy && buy_b.count == 0 && buy_b.need_reopen) {
            buy_b.need_reopen = false;
            add_buy(ao[i], i);
        }
        if (do_sell && sell_b.count == 0 && sell_b.need_reopen) {
            sell_b.need_reopen = false;
            add_sell(bo[i], i);
        }

        bool bull = (bc[i] >= bo[i]);
        double sb[4] = {bo[i], bull ? bl[i] : bh[i], bull ? bh[i] : bl[i], bc[i]};
        double sa[4] = {ao[i], bull ? al[i] : ah[i], bull ? ah[i] : al[i], ac[i]};

        for (int s = 0; s < 4; ++s) {
            double cb = sb[s], ca = sa[s];
            if (buy_b.count > 0) {
                double mtm = (cb * buy_b.lots - buy_b.notional) * 100.0 - buy_b.lots * (2.0 * half_comm) + buy_b.swap;
                if (-mtm > buy_b.max_dd) buy_b.max_dd = -mtm;
                if (cb >= buy_b.tp) {
                    double gpnl = (buy_b.tp * buy_b.lots - buy_b.notional) * 100.0;
                    events.push_back({1, buy_b.count, buy_b.open_bar, static_cast<int>(i), buy_b.open_ts, ts_sec[i], buy_b.entry0, buy_b.tp, buy_b.lots, gpnl, buy_b.lots * 2.0 * half_comm, buy_b.swap, buy_b.max_dd});
                    buy_b = {};
                    buy_b.need_reopen = do_buy;
                } else if (ca <= buy_b.next_trig) {
                    while (buy_b.count < 200 && ca <= buy_b.next_trig) {
                        double fill = (s == 0 && ca < buy_b.next_trig) ? ca : buy_b.next_trig;
                        add_buy(fill, i);
                        if (s == 0 && ca < buy_b.next_trig) break;
                    }
                }
            }
            if (sell_b.count > 0) {
                double mtm = (sell_b.notional - ca * sell_b.lots) * 100.0 - sell_b.lots * (2.0 * half_comm) + sell_b.swap;
                if (-mtm > sell_b.max_dd) sell_b.max_dd = -mtm;
                if (ca <= sell_b.tp) {
                    double gpnl = (sell_b.notional - sell_b.tp * sell_b.lots) * 100.0;
                    events.push_back({-1, sell_b.count, sell_b.open_bar, static_cast<int>(i), sell_b.open_ts, ts_sec[i], sell_b.entry0, sell_b.tp, sell_b.lots, gpnl, sell_b.lots * 2.0 * half_comm, sell_b.swap, sell_b.max_dd});
                    sell_b = {};
                    sell_b.need_reopen = do_sell;
                } else if (cb >= sell_b.next_trig) {
                    while (sell_b.count < 200 && cb >= sell_b.next_trig) {
                        double fill = (s == 0 && cb > sell_b.next_trig) ? cb : sell_b.next_trig;
                        add_sell(fill, i);
                        if (s == 0 && cb > sell_b.next_trig) break;
                    }
                }
            }
        }
    }

    FILE* out = std::fopen(out_csv, "w");
    std::fprintf(out, "side,levels,open_bar,close_bar,trading_min,open_ts,close_ts,calendar_min,entry0,exit_px,total_lots,gross_pnl,comm,swap,net_pnl,max_dd_usd\n");
    for (const auto& e : events) {
        int tmin = e.close_bar - e.open_bar + 1;
        double cmin = static_cast<double>(e.close_ts - e.open_ts) / 60.0;
        double net = e.gross_pnl - e.comm + e.swap;
        std::fprintf(out, "%d,%d,%d,%d,%d,%lld,%lld,%.2f,%.3f,%.3f,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f\n",
            e.side, e.levels, e.open_bar, e.close_bar, tmin,
            static_cast<long long>(e.open_ts), static_cast<long long>(e.close_ts),
            cmin, e.entry0, e.exit_px, e.total_lots, e.gross_pnl, e.comm, e.swap, net, e.max_dd_usd);
    }
    std::fclose(out);
    std::printf("Logged %zu closed baskets to %s\n", events.size(), out_csv);
    return 0;
}
