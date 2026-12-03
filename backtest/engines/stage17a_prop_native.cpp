#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <vector>
#include <omp.h>

struct alignas(64) PropBar {
    float bo, bh, bl, bc;
    float ao, ah, al, ac;
    float atr_d1, atr_h1;
    int32_t day_idx;
    uint8_t is_rollover;
    uint8_t utc_hour;
    uint8_t utc_wd;
    uint8_t _p;
};

struct PropCtx {
    float d5_hi, d5_lo;
    float d10_hi, d10_lo;
    float d20_hi, d20_lo;
    float h1_ema20;
    float d1_ema20;
    float lon_hi, lon_lo; // Completed 07:00-07:59 UTC (1h London Open Range) for current day
    float ny_hi, ny_lo;   // Completed 12:00-12:59 UTC (1h NY Open Range) for current day
    uint8_t lon_ready;
    uint8_t ny_ready;
    uint8_t _p[2];
};

struct PropAsset {
    int64_t n_bars = 0;
    double contract_size = 100.0;
    int32_t is_jpy = 0;
    double min_step = 1.0;
    double slip_e = 0.25, slip_c = 0.12;
    double comm = 7.0, sw_l = 0.045, sw_s = 0.005;
    std::vector<int64_t> ts_sec;
    std::vector<PropBar> bars;
    std::vector<PropCtx> ctx;
};

static constexpr int MAX_PA = 11;
static PropAsset G_PA[MAX_PA];

static inline double p_pnl(double dl, double px, double cs, int jpy) { return jpy ? (dl * cs / px) : (dl * cs); }
static inline double p_rlot(double x, double mx = 25.0) {
    double r = std::floor(x * 100.0 + 0.5) * 0.01;
    return std::max(0.01, std::min(mx, r));
}

extern "C" {

int load_prop_asset(int slot, const char* path, double cs, int is_jpy, double min_step,
                    double slip_e, double slip_c, double comm, double sw_l, double sw_s) {
    if (slot < 0 || slot >= MAX_PA) return -9;
    FILE* f = std::fopen(path, "rb");
    if (!f) return -1;
    int64_t hdr[3];
    if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    PropAsset& A = G_PA[slot];
    A.n_bars = hdr[0];
    A.contract_size = cs; A.is_jpy = is_jpy; A.min_step = min_step;
    A.slip_e = slip_e; A.slip_c = slip_c; A.comm = comm; A.sw_l = sw_l; A.sw_s = sw_s;
    A.ts_sec.resize(n);
    std::vector<int32_t> day_idx(n), is_roll(n);
    std::vector<double> bo(n), bh(n), bl(n), bc(n), ao(n), ah(n), al(n), ac(n), atr_d1(n), atr_h1_in(n);
    bool ok = true;
    ok &= (std::fread(A.ts_sec.data(), sizeof(int64_t), n, f) == n);
    ok &= (std::fread(day_idx.data(), sizeof(int32_t), n, f) == n);
    ok &= (std::fread(is_roll.data(), sizeof(int32_t), n, f) == n);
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

    A.bars.resize(n);
    A.ctx.resize(n);

    double d_rhi[32], d_rlo[32];
    int d_len = 0, d_pos = 0;
    int32_t cur_d = day_idx[0];
    double d_hi = 0.5*(bh[0]+ah[0]), d_lo = 0.5*(bl[0]+al[0]), d_cl = 0.5*(bc[0]+ac[0]);
    double d_ema20 = d_cl;
    float c_d5h = static_cast<float>(d_hi), c_d5l = static_cast<float>(d_lo);
    float c_d10h = c_d5h, c_d10l = c_d5l, c_d20h = c_d5h, c_d20l = c_d5l;

    int64_t cur_hb = A.ts_sec[0] / 3600;
    double h_hi = d_hi, h_lo = d_lo, h_cl = d_cl, prev_hcl = 0.5*(bo[0]+ao[0]);
    double h_atr = h_hi - h_lo, h_ema20 = h_cl;
    int h_cnt = 0;

    double lon_hi = -1e18, lon_lo = 1e18, ny_hi = -1e18, ny_lo = 1e18;
    bool lon_seen = false, ny_seen = false;
    const double a20 = 2.0 / 21.0;

    for (size_t i = 0; i < n; ++i) {
        double mh = 0.5*(bh[i]+ah[i]), ml = 0.5*(bl[i]+al[i]), mc = 0.5*(bc[i]+ac[i]);
        int uh = static_cast<int>((A.ts_sec[i] % 86400) / 3600);
        int uw = static_cast<int>(((A.ts_sec[i] / 86400) + 3) % 7);

        if (day_idx[i] != cur_d) {
            d_ema20 += a20 * (d_cl - d_ema20);
            d_rhi[d_pos] = d_hi; d_rlo[d_pos] = d_lo;
            d_pos = (d_pos + 1) & 31;
            if (d_len < 32) d_len++;

            auto calc_d = [&](int L, float& oh, float& ol) {
                int k = std::min(d_len, L);
                double mx = -1e18, mn = 1e18;
                for (int j = 1; j <= k; ++j) {
                    int idx = (d_pos - j) & 31;
                    if (d_rhi[idx] > mx) mx = d_rhi[idx];
                    if (d_rlo[idx] < mn) mn = d_rlo[idx];
                }
                oh = static_cast<float>(mx); ol = static_cast<float>(mn);
            };
            calc_d(5, c_d5h, c_d5l);
            calc_d(10, c_d10h, c_d10l);
            calc_d(20, c_d20h, c_d20l);

            cur_d = day_idx[i];
            d_hi = mh; d_lo = ml; d_cl = mc;
            lon_hi = -1e18; lon_lo = 1e18; lon_seen = false;
            ny_hi = -1e18; ny_lo = 1e18; ny_seen = false;
        } else {
            if (mh > d_hi) d_hi = mh;
            if (ml < d_lo) d_lo = ml;
            d_cl = mc;
        }

        // Accumulate London Open Range (07:00-07:59 UTC) and NY Open Range (12:00-12:59 UTC) causally!
        if (uh == 7) {
            if (mh > lon_hi) lon_hi = mh;
            if (ml < lon_lo) lon_lo = ml;
            lon_seen = true;
        }
        if (uh == 12) {
            if (mh > ny_hi) ny_hi = mh;
            if (ml < ny_lo) ny_lo = ml;
            ny_seen = true;
        }

        int64_t hb = A.ts_sec[i] / 3600;
        if (hb != cur_hb) {
            double tr = std::max(h_hi - h_lo, std::max(std::abs(h_hi - prev_hcl), std::abs(h_lo - prev_hcl)));
            h_cnt++;
            if (h_cnt <= 14) h_atr = ((h_cnt - 1) * h_atr + tr) / h_cnt;
            else h_atr = h_atr * (13.0 / 14.0) + tr * (1.0 / 14.0);
            h_ema20 += a20 * (h_cl - h_ema20);
            prev_hcl = h_cl; cur_hb = hb;
            h_hi = mh; h_lo = ml; h_cl = mc;
        } else {
            if (mh > h_hi) h_hi = mh;
            if (ml < h_lo) h_lo = ml;
            h_cl = mc;
        }

        PropBar& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]);
        b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]);
        b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(atr_d1[i]);
        b.atr_h1 = static_cast<float>(h_atr > 0.0 ? h_atr : atr_d1[i] * 0.2);
        b.day_idx = day_idx[i];
        b.is_rollover = static_cast<uint8_t>(is_roll[i]);
        b.utc_hour = static_cast<uint8_t>(uh);
        b.utc_wd = static_cast<uint8_t>(uw);

        PropCtx& c = A.ctx[i];
        c.d5_hi = c_d5h; c.d5_lo = c_d5l;
        c.d10_hi = c_d10h; c.d10_lo = c_d10l;
        c.d20_hi = c_d20h; c.d20_lo = c_d20l;
        c.h1_ema20 = static_cast<float>(h_ema20);
        c.d1_ema20 = static_cast<float>(d_ema20);
        c.lon_hi = static_cast<float>(lon_seen ? lon_hi : mh);
        c.lon_lo = static_cast<float>(lon_seen ? lon_lo : ml);
        c.ny_hi = static_cast<float>(ny_seen ? ny_hi : mh);
        c.ny_lo = static_cast<float>(ny_seen ? ny_lo : ml);
        c.lon_ready = (lon_seen && uh >= 8 && uh < 19) ? 1 : 0;
        c.ny_ready  = (ny_seen  && uh >= 13 && uh < 20) ? 1 : 0;
    }
    return 0;
}

// =========================================================================
// SINGLE-ASSET FAST SCANNER FOR 3 ZERO-MARTINGALE HARD-SL ALPHA FAMILIES!
// strat_type:
//   0 = London ORB (07:00-07:59 box, trade 08..19 UTC, EOD flat at 20:00 UTC)
//   1 = NY ORB (12:00-12:59 box, trade 13..19 UTC, EOD flat at 20:00 UTC)
//   2 = Intraday H1-EMA20 Exhaustion Mean-Reversion (fade >= param1 * H1_ATR, SL=param2*H1_ATR, TP=mean or param3*SL, EOD flat)
//   3 = Multi-Horizon CTA Breakout (param1=5/10/20 day Donchian, param2=SL/Trail ATR mult, param3=use_ema_filter 0/1)
// =========================================================================
struct PropStratCfg {
    int32_t asset_slot;
    int32_t strat_type;
    int32_t use_trend_filter; // 1 = only trade in direction of D1 EMA20
    int32_t _pad;
    double risk_pct;          // e.g. 0.005 (0.5% per trade)
    double param1;            // ORB: min_box_atr; MR: stretch_atr; CTA: lookback_days (5/10/20)
    double param2;            // ORB: sl_mult (box or atr); MR: sl_h1_atr; CTA: trail_d1_atr
    double param3;            // ORB: tp_rr (e.g. 2.0, 0=EOD only); MR: tp_rr (e.g. 1.5); CTA: tp_rr (0=trail only)
};

struct PropStratRes {
    int32_t n_trades;
    int32_t n_wins;
    double final_eq;
    double cagr_pct;
    double max_dd_pct;
    double max_daily_dd_pct;
    double calmar;
    double sharpe;
    double profit_factor;
};

static void run_single_alpha(const PropStratCfg& sc, PropStratRes& out, std::vector<double>* daily_pnl_out = nullptr, std::vector<int64_t>* daily_ts_out = nullptr) {
    std::memset(&out, 0, sizeof(out));
    const PropAsset& A = G_PA[sc.asset_slot];
    const size_t n = static_cast<size_t>(A.n_bars);
    if (n < 1000) return;

    double init_bal = 100000.0;
    double bal = init_bal, cur_eq = init_bal, peak_eq = init_bal;
    double max_dd_p = 0.0, max_day_dd = 0.0;
    int64_t cur_day = A.ts_sec[0] / 86400;
    double day_start_eq = init_bal;
    double prev_day_eq = init_bal;
    double gross_win = 0.0, gross_loss = 0.0;

    int dir = 0; // +1 long, -1 short
    double lot = 0.0, entry = 0.0, sl = 0.0, tp = 0.0, peak_px = 0.0, r_swap = 0.0, r_comm = 0.0;
    int32_t traded_day = -999999;

    std::vector<double> dret;
    dret.reserve(4000);
    if (daily_pnl_out) { daily_pnl_out->clear(); daily_pnl_out->reserve(4000); }
    if (daily_ts_out) { daily_ts_out->clear(); daily_ts_out->reserve(4000); }

    auto close_pos = [&](double px_raw) {
        double px = (dir > 0) ? (px_raw - A.slip_c) : (px_raw + A.slip_c);
        double gp = (dir > 0)
            ? p_pnl((px - entry) * lot, px, A.contract_size, A.is_jpy)
            : p_pnl((entry - px) * lot, px, A.contract_size, A.is_jpy);
        double cc = 0.5 * A.comm * lot;
        double realized = gp - cc;
        bal += realized;
        double trade_net = realized - r_comm + r_swap;
        out.n_trades++;
        if (trade_net > 0.0) { out.n_wins++; gross_win += trade_net; }
        else gross_loss += (-trade_net);
        dir = 0; lot = 0.0; entry = 0.0; sl = 0.0; tp = 0.0; peak_px = 0.0; r_swap = 0.0; r_comm = 0.0;
    };

    for (size_t i = 0; i < n; ++i) {
        const PropBar& b = A.bars[i];
        const PropCtx& c = A.ctx[i];
        int64_t nday = A.ts_sec[i] / 86400;
        if (nday != cur_day) {
            if (prev_day_eq > 1.0) dret.push_back((cur_eq - prev_day_eq) / prev_day_eq);
            if (daily_pnl_out) daily_pnl_out->push_back(cur_eq - prev_day_eq);
            if (daily_ts_out) daily_ts_out->push_back(cur_day * 86400);
            prev_day_eq = cur_eq;
            day_start_eq = std::max(bal, cur_eq);
            cur_day = nday;
        }

        if (b.is_rollover > 0 && dir != 0) {
            double mo = 0.5*(b.bo + b.ao);
            double sw = 0.0;
            if (dir > 0 && A.sw_l != 0.0) sw -= (A.is_jpy ? lot*A.contract_size : lot*A.contract_size*mo) * (A.sw_l/365.0) * b.is_rollover;
            if (dir < 0 && A.sw_s != 0.0) sw -= (A.is_jpy ? lot*A.contract_size : lot*A.contract_size*mo) * (A.sw_s/365.0) * b.is_rollover;
            bal += sw; r_swap += sw;
        }

        // EOD Flat for intraday strategies (0=LonORB, 1=NyORB, 2=MR) at 20:00 UTC or Friday 19:00 UTC!
        if (dir != 0 && sc.strat_type <= 2 && (b.utc_hour >= 20 || (b.utc_wd == 4 && b.utc_hour >= 19))) {
            close_pos(dir > 0 ? b.bo : b.ao);
        }

        // Fast skip if flat and cannot enter
        if (dir == 0) {
            bool can_try = false;
            if (sc.strat_type == 0) can_try = (c.lon_ready && b.day_idx > traded_day && (b.ah > c.lon_hi || b.bl < c.lon_lo));
            else if (sc.strat_type == 1) can_try = (c.ny_ready && b.day_idx > traded_day && (b.ah > c.ny_hi || b.bl < c.ny_lo));
            else if (sc.strat_type == 2) can_try = (b.utc_hour >= 7 && b.utc_hour < 18 && b.day_idx > traded_day);
            else if (sc.strat_type == 3) {
                float hi = (sc.param1 <= 6.0) ? c.d5_hi : ((sc.param1 <= 12.0) ? c.d10_hi : c.d20_hi);
                float lo = (sc.param1 <= 6.0) ? c.d5_lo : ((sc.param1 <= 12.0) ? c.d10_lo : c.d20_lo);
                can_try = (b.utc_hour >= 1 && b.utc_hour < 20 && b.day_idx > traded_day && (b.ah > hi || b.bl < lo));
            }
            if (!can_try) { cur_eq = bal; continue; }
        }

        bool bull = (b.bc >= b.bo);
        double sb[4] = {b.bo, bull ? b.bl : b.bh, bull ? b.bh : b.bl, b.bc};
        double sa[4] = {b.ao, bull ? b.al : b.ah, bull ? b.ah : b.al, b.ac};

        for (int sub = 0; sub < 4; ++sub) {
            double cb = sb[sub], ca = sa[sub];
            double fp = 0.0;
            if (dir > 0) fp = p_pnl((cb - entry)*lot, cb, A.contract_size, A.is_jpy) - 0.5*A.comm*lot;
            else if (dir < 0) fp = p_pnl((entry - ca)*lot, ca, A.contract_size, A.is_jpy) - 0.5*A.comm*lot;
            cur_eq = bal + fp;
            if (cur_eq > peak_eq) peak_eq = cur_eq;
            if (peak_eq > 0.0) max_dd_p = std::max(max_dd_p, (peak_eq - cur_eq) / peak_eq * 100.0);
            if (day_start_eq > 0.0) max_day_dd = std::max(max_day_dd, (day_start_eq - cur_eq) / day_start_eq * 100.0);

            if (dir != 0) {
                if (sc.strat_type == 3) {
                    // CTA Trailing Stop
                    double atr = std::max(A.min_step, static_cast<double>(b.atr_d1));
                    if (dir > 0) {
                        if (cb > peak_px) { peak_px = cb; double nsl = peak_px - sc.param2 * atr; if (nsl > sl) sl = nsl; }
                        if (cb <= sl) { close_pos(sub == 0 && cb < sl ? cb : sl); traded_day = b.day_idx; }
                        else if (tp > 0.0 && cb >= tp) { close_pos(tp); traded_day = b.day_idx; }
                    } else {
                        if (ca < peak_px) { peak_px = ca; double nsl = peak_px + sc.param2 * atr; if (nsl < sl) sl = nsl; }
                        if (ca >= sl) { close_pos(sub == 0 && ca > sl ? ca : sl); traded_day = b.day_idx; }
                        else if (tp > 0.0 && ca <= tp) { close_pos(tp); traded_day = b.day_idx; }
                    }
                } else {
                    // Hard SL / TP for ORB & MR
                    if (dir > 0) {
                        if (cb <= sl) { close_pos(sub == 0 && cb < sl ? cb : sl); }
                        else if (tp > 0.0 && cb >= tp) { close_pos(tp); }
                    } else {
                        if (ca >= sl) { close_pos(sub == 0 && ca > sl ? ca : sl); }
                        else if (tp > 0.0 && ca <= tp) { close_pos(tp); }
                    }
                }
            } else if (b.day_idx > traded_day) {
                double mid = 0.5*(cb + ca);
                double atr_d = std::max(A.min_step, static_cast<double>(b.atr_d1));
                double atr_h = std::max(A.min_step * 0.25, static_cast<double>(b.atr_h1));
                int want_dir = 0;
                double trig_px = 0.0, sl_dist = 0.0, tp_dist = 0.0;

                if (sc.strat_type == 0 || sc.strat_type == 1) {
                    bool rdy = (sc.strat_type == 0) ? (c.lon_ready != 0) : (c.ny_ready != 0);
                    double bhi = (sc.strat_type == 0) ? c.lon_hi : c.ny_hi;
                    double blo = (sc.strat_type == 0) ? c.lon_lo : c.ny_lo;
                    double bw = bhi - blo;
                    if (rdy && bw >= sc.param1 * atr_h && bw <= 4.0 * atr_h) {
                        if (ca > bhi && (!sc.use_trend_filter || mid >= c.d1_ema20)) {
                            want_dir = 1; trig_px = (sub == 0 && ca > bhi) ? ca : bhi;
                            sl_dist = std::max(bw * sc.param2, atr_h * 1.0);
                            tp_dist = sc.param3 > 0.0 ? (sl_dist * sc.param3) : 0.0;
                        } else if (cb < blo && (!sc.use_trend_filter || mid <= c.d1_ema20)) {
                            want_dir = -1; trig_px = (sub == 0 && cb < blo) ? cb : blo;
                            sl_dist = std::max(bw * sc.param2, atr_h * 1.0);
                            tp_dist = sc.param3 > 0.0 ? (sl_dist * sc.param3) : 0.0;
                        }
                    }
                } else if (sc.strat_type == 2) {
                    // Mean Reversion fade of stretched H1 EMA20
                    double stretch = sc.param1 * atr_h;
                    if (cb < c.h1_ema20 - stretch && (!sc.use_trend_filter || mid >= c.d1_ema20)) {
                        want_dir = 1; trig_px = ca;
                        sl_dist = sc.param2 * atr_h;
                        tp_dist = (sc.param3 > 0.0) ? (sl_dist * sc.param3) : (c.h1_ema20 - ca);
                    } else if (ca > c.h1_ema20 + stretch && (!sc.use_trend_filter || mid <= c.d1_ema20)) {
                        want_dir = -1; trig_px = cb;
                        sl_dist = sc.param2 * atr_h;
                        tp_dist = (sc.param3 > 0.0) ? (sl_dist * sc.param3) : (cb - c.h1_ema20);
                    }
                } else if (sc.strat_type == 3) {
                    double hi = (sc.param1 <= 6.0) ? c.d5_hi : ((sc.param1 <= 12.0) ? c.d10_hi : c.d20_hi);
                    double lo = (sc.param1 <= 6.0) ? c.d5_lo : ((sc.param1 <= 12.0) ? c.d10_lo : c.d20_lo);
                    if (hi > lo) {
                        if (ca > hi && (!sc.use_trend_filter || mid >= c.d1_ema20)) {
                            want_dir = 1; trig_px = (sub == 0 && ca > hi) ? ca : hi;
                            sl_dist = sc.param2 * atr_d;
                            tp_dist = sc.param3 > 0.0 ? (sl_dist * sc.param3) : 0.0;
                        } else if (cb < lo && (!sc.use_trend_filter || mid <= c.d1_ema20)) {
                            want_dir = -1; trig_px = (sub == 0 && cb < lo) ? cb : lo;
                            sl_dist = sc.param2 * atr_d;
                            tp_dist = sc.param3 > 0.0 ? (sl_dist * sc.param3) : 0.0;
                        }
                    }
                }

                if (want_dir != 0 && sl_dist > 1e-6) {
                    double risk_u = init_bal * sc.risk_pct;
                    double r1 = p_pnl(sl_dist, mid, A.contract_size, A.is_jpy);
                    if (r1 > 1e-6) {
                        lot = p_rlot(risk_u / r1, 25.0);
                        entry = (want_dir > 0) ? (trig_px + A.slip_e) : (trig_px - A.slip_e);
                        dir = want_dir;
                        sl = (dir > 0) ? (entry - sl_dist) : (entry + sl_dist);
                        tp = (tp_dist > 0.0) ? ((dir > 0) ? (entry + tp_dist) : (entry - tp_dist)) : 0.0;
                        peak_px = entry;
                        double cc = 0.5 * A.comm * lot;
                        bal -= cc; r_comm = cc; r_swap = 0.0;
                        traded_day = b.day_idx;
                    }
                }
            }
        }
    }

    if (dir != 0) close_pos(dir > 0 ? A.bars[n-1].bc : A.bars[n-1].ac);
    cur_eq = bal;
    double yrs = static_cast<double>(A.ts_sec[n-1] - A.ts_sec[0]) / (365.25 * 86400.0);
    double cagr = (cur_eq > 0.0 && yrs > 0.1) ? ((std::pow(cur_eq / init_bal, 1.0 / yrs) - 1.0) * 100.0) : -100.0;
    double sh = 0.0;
    if (dret.size() > 30) {
        double mean = 0.0; for (double r : dret) mean += r; mean /= dret.size();
        double var = 0.0; for (double r : dret) { double d = r - mean; var += d*d; }
        double sd = std::sqrt(var / dret.size());
        if (sd > 1e-12) sh = (mean / sd) * std::sqrt(252.0);
    }

    out.final_eq = cur_eq;
    out.cagr_pct = cagr;
    out.max_dd_pct = max_dd_p;
    out.max_daily_dd_pct = max_day_dd;
    out.calmar = max_dd_p > 0.01 ? (cagr / max_dd_p) : 0.0;
    out.sharpe = sh;
    out.profit_factor = gross_loss > 1e-6 ? (gross_win / gross_loss) : 0.0;
}

void run_prop_scan_batch(const PropStratCfg* cfgs, PropStratRes* outs, int32_t count) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < count; ++i) {
        run_single_alpha(cfgs[i], outs[i]);
    }
}

// =========================================================================
// TRUE SYNCHRONIZED M1 MULTI-ASSET FTMO 1,000-START SIMULATOR (PROP-NATIVE!)
// =========================================================================
struct PropPortResult {
    int32_t outcome;    // 1=PASS, 2=FAIL_DAILY, 3=FAIL_TOTAL, 0=TIMEOUT
    int32_t days_used;
    int32_t n_trades;
    double final_eq;
    double max_dd_pct;
    double max_day_dd_pct;
};

static PropPortResult sim_prop_portfolio_one(const PropStratCfg* strats, int n_strats,
                                             int64_t start_ts, double tgt_pct, double daily_dd_pct,
                                             double total_dd_pct, double daily_risk_cap_pct, double max_days) {
    PropPortResult res;
    std::memset(&res, 0, sizeof(res));

    bool used_a[MAX_PA] = {false};
    int a_list[MAX_PA], na = 0;
    for (int e = 0; e < n_strats; ++e) {
        int s = strats[e].asset_slot;
        if (s >= 0 && s < MAX_PA && !used_a[s]) { used_a[s] = true; a_list[na++] = s; }
    }

    size_t pos[MAX_PA] = {0};
    double last_b[MAX_PA] = {0}, last_a[MAX_PA] = {0};
    for (int i = 0; i < na; ++i) {
        int s = a_list[i];
        auto it = std::lower_bound(G_PA[s].ts_sec.begin(), G_PA[s].ts_sec.end(), start_ts);
        pos[s] = static_cast<size_t>(it - G_PA[s].ts_sec.begin());
        if (pos[s] < static_cast<size_t>(G_PA[s].n_bars)) {
            last_b[s] = G_PA[s].bars[pos[s]].bo;
            last_a[s] = G_PA[s].bars[pos[s]].ao;
        }
    }

    struct ESt { int dir = 0; double lot = 0.0, entry = 0.0, sl = 0.0, tp = 0.0, peak = 0.0; int32_t tday = -999999; };
    std::vector<ESt> st(n_strats);

    const double init_bal = 100000.0;
    const double pass_eq  = init_bal * (1.0 + tgt_pct / 100.0);
    const double fail_tot = init_bal * (1.0 - total_dd_pct / 100.0);

    double bal = init_bal, cur_eq = init_bal, peak_eq = init_bal;
    int64_t t_first = 0;
    int64_t cur_day = start_ts / 86400;
    double day_start_eq = init_bal;
    bool daily_paused = false;

    auto close_e = [&](int e, double px_raw) {
        const PropStratCfg& sc = strats[e];
        const PropAsset& A = G_PA[sc.asset_slot];
        ESt& x = st[e];
        double px = (x.dir > 0) ? (px_raw - A.slip_c) : (px_raw + A.slip_c);
        double gp = (x.dir > 0)
            ? p_pnl((px - x.entry) * x.lot, px, A.contract_size, A.is_jpy)
            : p_pnl((x.entry - px) * x.lot, px, A.contract_size, A.is_jpy);
        bal += gp - 0.5 * A.comm * x.lot;
        res.n_trades++;
        x.dir = 0; x.lot = 0.0; x.entry = 0.0; x.sl = 0.0; x.tp = 0.0; x.peak = 0.0;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = a_list[i];
            if (pos[s] < static_cast<size_t>(G_PA[s].n_bars)) {
                int64_t ts = G_PA[s].ts_sec[pos[s]];
                if (ts < t_now) t_now = ts;
            }
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_day = t_now / 86400; }
        double el_days = static_cast<double>(t_now - t_first) / 86400.0;
        if (max_days > 0.0 && el_days >= max_days) break;

        int64_t nday = t_now / 86400;
        if (nday != cur_day) {
            cur_day = nday;
            day_start_eq = std::max(bal, cur_eq);
            daily_paused = false;
        }

        bool adv[MAX_PA] = {false};
        const PropBar* bp[MAX_PA] = {nullptr};
        const PropCtx* cp[MAX_PA] = {nullptr};
        for (int i = 0; i < na; ++i) {
            int s = a_list[i];
            if (pos[s] < static_cast<size_t>(G_PA[s].n_bars) && G_PA[s].ts_sec[pos[s]] == t_now) {
                adv[s] = true;
                bp[s] = &G_PA[s].bars[pos[s]];
                cp[s] = &G_PA[s].ctx[pos[s]];
                pos[s]++;
            }
        }

        // Rollover swap & EOD flat for intraday strats
        bool any_work = false;
        for (int e = 0; e < n_strats; ++e) {
            const PropStratCfg& sc = strats[e];
            int s = sc.asset_slot;
            if (!adv[s]) { if (st[e].dir != 0) any_work = true; continue; }
            const PropBar& b = *bp[s];
            const PropAsset& A = G_PA[s];
            if (b.is_rollover > 0 && st[e].dir != 0) {
                double mo = 0.5*(b.bo + b.ao);
                double sw = 0.0;
                if (st[e].dir > 0 && A.sw_l != 0.0) sw -= (A.is_jpy ? st[e].lot*A.contract_size : st[e].lot*A.contract_size*mo) * (A.sw_l/365.0) * b.is_rollover;
                if (st[e].dir < 0 && A.sw_s != 0.0) sw -= (A.is_jpy ? st[e].lot*A.contract_size : st[e].lot*A.contract_size*mo) * (A.sw_s/365.0) * b.is_rollover;
                bal += sw;
            }
            if (st[e].dir != 0 && sc.strat_type <= 2 && (b.utc_hour >= 20 || (b.utc_wd == 4 && b.utc_hour >= 19))) {
                close_e(e, st[e].dir > 0 ? b.bo : b.ao);
            }
            if (st[e].dir != 0) any_work = true;
            else if (!daily_paused && b.day_idx > st[e].tday) {
                const PropCtx& c = *cp[s];
                if (sc.strat_type == 0 && c.lon_ready && (b.ah > c.lon_hi || b.bl < c.lon_lo)) any_work = true;
                else if (sc.strat_type == 1 && c.ny_ready && (b.ah > c.ny_hi || b.bl < c.ny_lo)) any_work = true;
                else if (sc.strat_type == 2 && b.utc_hour >= 7 && b.utc_hour < 18) any_work = true;
                else if (sc.strat_type == 3 && b.utc_hour >= 1 && b.utc_hour < 20) {
                    float hi = (sc.param1 <= 6.0) ? c.d5_hi : ((sc.param1 <= 12.0) ? c.d10_hi : c.d20_hi);
                    float lo = (sc.param1 <= 6.0) ? c.d5_lo : ((sc.param1 <= 12.0) ? c.d10_lo : c.d20_lo);
                    if (b.ah > hi || b.bl < lo) any_work = true;
                }
            }
        }
        if (!any_work) {
            for (int i = 0; i < na; ++i) { int s = a_list[i]; if (adv[s]) { last_b[s] = bp[s]->bc; last_a[s] = bp[s]->ac; } }
            cur_eq = bal;
            if (cur_eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el_days)); break; }
            continue;
        }

        double sb[MAX_PA][4], sa[MAX_PA][4];
        for (int i = 0; i < na; ++i) {
            int s = a_list[i];
            if (adv[s]) {
                const PropBar& b = *bp[s];
                bool bull = (b.bc >= b.bo);
                sb[s][0] = b.bo; sb[s][1] = bull ? b.bl : b.bh; sb[s][2] = bull ? b.bh : b.bl; sb[s][3] = b.bc;
                sa[s][0] = b.ao; sa[s][1] = bull ? b.al : b.ah; sa[s][2] = bull ? b.ah : b.al; sa[s][3] = b.ac;
            } else {
                for (int k = 0; k < 4; ++k) { sb[s][k] = last_b[s]; sa[s][k] = last_a[s]; }
            }
        }

        bool done = false;
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int e = 0; e < n_strats; ++e) {
                if (st[e].dir == 0) continue;
                int s = strats[e].asset_slot;
                const PropAsset& A = G_PA[s];
                if (st[e].dir > 0) fp += p_pnl((sb[s][sub] - st[e].entry)*st[e].lot, sb[s][sub], A.contract_size, A.is_jpy) - 0.5*A.comm*st[e].lot;
                else fp += p_pnl((st[e].entry - sa[s][sub])*st[e].lot, sa[s][sub], A.contract_size, A.is_jpy) - 0.5*A.comm*st[e].lot;
            }
            cur_eq = bal + fp;
            if (cur_eq > peak_eq) peak_eq = cur_eq;
            if (peak_eq > 0.0) res.max_dd_pct = std::max(res.max_dd_pct, (peak_eq - cur_eq) / peak_eq * 100.0);
            double ddd = (day_start_eq > 0.0) ? ((day_start_eq - cur_eq) / day_start_eq * 100.0) : 0.0;
            res.max_day_dd_pct = std::max(res.max_day_dd_pct, ddd);

            // Strict FTMO Prop Rules checked on EVERY M1 OHLC sub-step!
            if (ddd >= daily_dd_pct) { res.outcome = 2; res.days_used = std::max(1, static_cast<int32_t>(el_days)); done = true; break; }
            if (cur_eq <= fail_tot)  { res.outcome = 3; res.days_used = std::max(1, static_cast<int32_t>(el_days)); done = true; break; }
            if (cur_eq >= pass_eq)   { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el_days)); done = true; break; }

            // Clean Prop-Legal Daily Risk Cap: stop opening NEW trades for today if daily loss >= daily_risk_cap_pct
            if (daily_risk_cap_pct > 0.0 && ddd >= daily_risk_cap_pct) daily_paused = true;

            for (int e = 0; e < n_strats; ++e) {
                const PropStratCfg& sc = strats[e];
                int s = sc.asset_slot;
                if (!adv[s]) continue;
                const PropBar& b = *bp[s];
                const PropCtx& c = *cp[s];
                const PropAsset& A = G_PA[s];
                double cb = sb[s][sub], ca = sa[s][sub];
                ESt& x = st[e];

                if (x.dir != 0) {
                    if (sc.strat_type == 3) {
                        double atr = std::max(A.min_step, static_cast<double>(b.atr_d1));
                        if (x.dir > 0) {
                            if (cb > x.peak) { x.peak = cb; double nsl = x.peak - sc.param2 * atr; if (nsl > x.sl) x.sl = nsl; }
                            if (cb <= x.sl) { close_e(e, sub == 0 && cb < x.sl ? cb : x.sl); x.tday = b.day_idx; }
                            else if (x.tp > 0.0 && cb >= x.tp) { close_e(e, x.tp); x.tday = b.day_idx; }
                        } else {
                            if (ca < x.peak) { x.peak = ca; double nsl = x.peak + sc.param2 * atr; if (nsl < x.sl) x.sl = nsl; }
                            if (ca >= x.sl) { close_e(e, sub == 0 && ca > x.sl ? ca : x.sl); x.tday = b.day_idx; }
                            else if (x.tp > 0.0 && ca <= x.tp) { close_e(e, x.tp); x.tday = b.day_idx; }
                        }
                    } else {
                        if (x.dir > 0) {
                            if (cb <= x.sl) close_e(e, sub == 0 && cb < x.sl ? cb : x.sl);
                            else if (x.tp > 0.0 && cb >= x.tp) close_e(e, x.tp);
                        } else {
                            if (ca >= x.sl) close_e(e, sub == 0 && ca > x.sl ? ca : x.sl);
                            else if (x.tp > 0.0 && ca <= x.tp) close_e(e, x.tp);
                        }
                    }
                } else if (!daily_paused && b.day_idx > x.tday) {
                    double mid = 0.5*(cb + ca);
                    double atr_d = std::max(A.min_step, static_cast<double>(b.atr_d1));
                    double atr_h = std::max(A.min_step * 0.25, static_cast<double>(b.atr_h1));
                    int wd = 0; double tpx = 0.0, sld = 0.0, tpd = 0.0;

                    if (sc.strat_type == 0 || sc.strat_type == 1) {
                        bool rdy = (sc.strat_type == 0) ? (c.lon_ready != 0) : (c.ny_ready != 0);
                        double bhi = (sc.strat_type == 0) ? c.lon_hi : c.ny_hi;
                        double blo = (sc.strat_type == 0) ? c.lon_lo : c.ny_lo;
                        double bw = bhi - blo;
                        if (rdy && bw >= sc.param1 * atr_h && bw <= 4.0 * atr_h) {
                            if (ca > bhi && (!sc.use_trend_filter || mid >= c.d1_ema20)) {
                                wd = 1; tpx = (sub == 0 && ca > bhi) ? ca : bhi;
                                sld = std::max(bw * sc.param2, atr_h * 1.0);
                                tpd = sc.param3 > 0.0 ? (sld * sc.param3) : 0.0;
                            } else if (cb < blo && (!sc.use_trend_filter || mid <= c.d1_ema20)) {
                                wd = -1; tpx = (sub == 0 && cb < blo) ? cb : blo;
                                sld = std::max(bw * sc.param2, atr_h * 1.0);
                                tpd = sc.param3 > 0.0 ? (sld * sc.param3) : 0.0;
                            }
                        }
                    } else if (sc.strat_type == 2) {
                        double stretch = sc.param1 * atr_h;
                        if (cb < c.h1_ema20 - stretch && (!sc.use_trend_filter || mid >= c.d1_ema20)) {
                            wd = 1; tpx = ca; sld = sc.param2 * atr_h;
                            tpd = sc.param3 > 0.0 ? (sld * sc.param3) : (c.h1_ema20 - ca);
                        } else if (ca > c.h1_ema20 + stretch && (!sc.use_trend_filter || mid <= c.d1_ema20)) {
                            wd = -1; tpx = cb; sld = sc.param2 * atr_h;
                            tpd = sc.param3 > 0.0 ? (sld * sc.param3) : (cb - c.h1_ema20);
                        }
                    } else if (sc.strat_type == 3) {
                        double hi = (sc.param1 <= 6.0) ? c.d5_hi : ((sc.param1 <= 12.0) ? c.d10_hi : c.d20_hi);
                        double lo = (sc.param1 <= 6.0) ? c.d5_lo : ((sc.param1 <= 12.0) ? c.d10_lo : c.d20_lo);
                        if (hi > lo) {
                            if (ca > hi && (!sc.use_trend_filter || mid >= c.d1_ema20)) {
                                wd = 1; tpx = (sub == 0 && ca > hi) ? ca : hi;
                                sld = sc.param2 * atr_d; tpd = sc.param3 > 0.0 ? (sld * sc.param3) : 0.0;
                            } else if (cb < lo && (!sc.use_trend_filter || mid <= c.d1_ema20)) {
                                wd = -1; tpx = (sub == 0 && cb < lo) ? cb : lo;
                                sld = sc.param2 * atr_d; tpd = sc.param3 > 0.0 ? (sld * sc.param3) : 0.0;
                            }
                        }
                    }

                    if (wd != 0 && sld > 1e-6) {
                        double r1 = p_pnl(sld, mid, A.contract_size, A.is_jpy);
                        if (r1 > 1e-6) {
                            x.lot = p_rlot((init_bal * sc.risk_pct) / r1, 25.0);
                            x.entry = (wd > 0) ? (tpx + A.slip_e) : (tpx - A.slip_e);
                            x.dir = wd;
                            x.sl = (wd > 0) ? (x.entry - sld) : (x.entry + sld);
                            x.tp = (tpd > 0.0) ? ((wd > 0) ? (x.entry + tpd) : (x.entry - tpd)) : 0.0;
                            x.peak = x.entry;
                            bal -= 0.5 * A.comm * x.lot;
                            x.tday = b.day_idx;
                        }
                    }
                }
            }
        }
        if (done) break;
        for (int i = 0; i < na; ++i) { int s = a_list[i]; if (adv[s]) { last_b[s] = bp[s]->bc; last_a[s] = bp[s]->ac; } }
    }
    res.final_eq = cur_eq;
    return res;
}

void run_prop_portfolio_mc(const PropStratCfg* strats, int32_t n_strats,
                           const int64_t* start_ts_arr, int32_t n_starts,
                           double tgt_pct, double daily_dd_pct, double total_dd_pct,
                           double daily_risk_cap_pct, double max_days,
                           PropPortResult* out_arr) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < n_starts; ++i) {
        out_arr[i] = sim_prop_portfolio_one(strats, n_strats, start_ts_arr[i],
                                            tgt_pct, daily_dd_pct, total_dd_pct,
                                            daily_risk_cap_pct, max_days);
    }
}

} // extern "C"
