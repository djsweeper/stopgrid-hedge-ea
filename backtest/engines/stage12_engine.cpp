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
    uint8_t utc_wd;
};

// Accessed ONLY when starting a new round (zero hot-loop overhead!)
struct RoundContext {
    float don_hi[4]; // 0=4h, 1=8h, 2=12h, 3=24h (strictly causal completed H1 bars)
    float don_lo[4];
    float ema_d1[3]; // 0=EMA20, 1=EMA50, 2=EMA100 (strictly causal completed D1 closes)
};

struct MarketData {
    int64_t n_bars = 0;
    int64_t n_days = 0;
    int64_t oos_start_idx = 0;
    int64_t ts0 = 0;
    double median_spread = 0.0;
    std::vector<CompactBar> bars;
    std::vector<RoundContext> ctx;
};

static MarketData G_DATA;

extern "C" {

int load_data_s12(const char* path, int mirror_bear, double spread_mult) {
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

    // Strictly causal H1 ATR(14), H1 Donchian (4h, 8h, 12h, 24h), and D1 EMA(20, 50, 100)
    G_DATA.bars.resize(n);
    G_DATA.ctx.resize(n);

    int64_t cur_hb = ts_sec[0] / 3600;
    double h_hi = 0.5 * (bh[0] + ah[0]), h_lo = 0.5 * (bl[0] + al[0]), h_cl = 0.5 * (bc[0] + ac[0]);
    double prev_h_cl = 0.5 * (bo[0] + ao[0]), h_atr = h_hi - h_lo;
    int h_cnt = 0;

    // Ring buffer of 32 completed H1 bars
    double ring_hi[32], ring_lo[32];
    int ring_len = 0, ring_pos = 0;
    const int don_lens[4] = {4, 8, 12, 24};
    float cur_don_hi[4], cur_don_lo[4];
    for (int k = 0; k < 4; ++k) { cur_don_hi[k] = static_cast<float>(h_hi); cur_don_lo[k] = static_cast<float>(h_lo); }

    // Strictly causal D1 EMAs (updated ONLY when a day finishes!)
    int32_t cur_d = day_idx[0];
    double d_cl = 0.5 * (bc[0] + ac[0]);
    double ema20 = d_cl, ema50 = d_cl, ema100 = d_cl;
    const double a20 = 2.0 / 21.0, a50 = 2.0 / 51.0, a100 = 2.0 / 101.0;

    std::vector<double> sp_sample;
    sp_sample.reserve(n / 60 + 10);
    G_DATA.ts0 = ts_sec[0];

    for (size_t i = 0; i < n; ++i) {
        if (i % 60 == 0) sp_sample.push_back(ao[i] - bo[i]);

        // Update D1 EMAs causally at day transition
        if (day_idx[i] != cur_d) {
            ema20 = ema20 + a20 * (d_cl - ema20);
            ema50 = ema50 + a50 * (d_cl - ema50);
            ema100 = ema100 + a100 * (d_cl - ema100);
            cur_d = day_idx[i];
        }
        d_cl = 0.5 * (bc[i] + ac[i]);

        // Update H1 ATR & Donchian causally at hour transition
        int64_t hb = ts_sec[i] / 3600;
        if (hb != cur_hb) {
            double tr = std::max(h_hi - h_lo, std::max(std::abs(h_hi - prev_h_cl), std::abs(h_lo - prev_h_cl)));
            h_cnt++;
            if (h_cnt <= 14) h_atr = ((h_cnt - 1) * h_atr + tr) / h_cnt;
            else h_atr = h_atr * (13.0 / 14.0) + tr * (1.0 / 14.0);

            ring_hi[ring_pos] = h_hi;
            ring_lo[ring_pos] = h_lo;
            ring_pos = (ring_pos + 1) & 31;
            if (ring_len < 32) ring_len++;

            for (int k = 0; k < 4; ++k) {
                int L = std::min(ring_len, don_lens[k]);
                double mx = -1e18, mn = 1e18;
                for (int j = 1; j <= L; ++j) {
                    int idx = (ring_pos - j) & 31;
                    if (ring_hi[idx] > mx) mx = ring_hi[idx];
                    if (ring_lo[idx] < mn) mn = ring_lo[idx];
                }
                cur_don_hi[k] = static_cast<float>(mx);
                cur_don_lo[k] = static_cast<float>(mn);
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

        CompactBar& b = G_DATA.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]);
        b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]);
        b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(atr_d1[i]);
        b.atr_h1 = static_cast<float>(h_atr > 0.0 ? h_atr : atr_d1[i] * 0.2);
        b.day_idx = day_idx[i];
        b.ts_rel = static_cast<int32_t>(ts_sec[i] - G_DATA.ts0);
        b.is_rollover = static_cast<uint8_t>(is_rollover[i]);
        b.is_day_end = (i + 1 == n || day_idx[i + 1] != day_idx[i]) ? 1 : 0;
        b.utc_hour = static_cast<uint8_t>((ts_sec[i] % 86400) / 3600);
        b.utc_wd = static_cast<uint8_t>(((ts_sec[i] / 86400) + 3) % 7);

        RoundContext& c = G_DATA.ctx[i];
        for (int k = 0; k < 4; ++k) { c.don_hi[k] = cur_don_hi[k]; c.don_lo[k] = cur_don_lo[k]; }
        c.ema_d1[0] = static_cast<float>(ema20);
        c.ema_d1[1] = static_cast<float>(ema50);
        c.ema_d1[2] = static_cast<float>(ema100);
    }

    std::nth_element(sp_sample.begin(), sp_sample.begin() + sp_sample.size() / 2, sp_sample.end());
    G_DATA.median_spread = std::max(1e-7, sp_sample[sp_sample.size() / 2]);
    return 0;
}

double get_median_spread_s12() { return G_DATA.median_spread; }

struct S12Config {
    int32_t start_idx;
    int32_t end_idx;
    int32_t first_half;
    int32_t target_mode;        // 0 = Fixed USD, 1 = DynATR
    // 12A: Donchian Structural Stop-Grid
    int32_t donchian_mode;      // 0=Off, 1=4h, 2=8h, 3=12h, 4=24h
    int32_t don_step_mode;      // 0=Keep ATR step_val, 1=Step from clamped Donchian width
    // 12B: Macro Trend-Tilted Stop-Grid
    int32_t tilt_mode;          // 0=Off, 1=Asymmetric Distance, 2=Trend-First 2x Lot, 3=Both Dist+Lot
    int32_t tilt_ema_idx;       // 0=EMA20, 1=EMA50, 2=EMA100
    // 12C: Inner-Box Hedge Monetizer (Piggy Bank Scalper)
    int32_t monetize_mode;      // 0=Off, 1=Inner Mean-Reversion Scalp while net_lot==0
    // 12D: Smart Layer-Escape
    int32_t escape_mode;        // 0=Off, 1=BE Escape at escape_be_orders, 2=BE + Micro-Haircut at escape_cut_orders
    int32_t escape_be_orders;   // e.g. 4
    int32_t escape_cut_orders;  // e.g. 6
    // 12E: Free-Roll Breakout Pyramid
    int32_t pyramid_mode;       // 0=Off, 1=Free-Roll Pyramid on clean 1-order breakout
    int32_t session_start_h;
    int32_t session_end_h;
    int32_t is_jpy_quote;

    double initial_balance;
    double base_lot;
    double step_val;
    double step_mult;
    double lot_mult;
    double target_val;
    double tilt_dist_frac;      // e.g. 0.30 (with-trend 0.30S, counter-trend 0.70S)
    double tilt_lot_mult;       // e.g. 2.0 (2x base_lot if first order is with-trend)
    double monetize_lot_mult;   // e.g. 1.0 or 2.0 (relative to base_lot)
    double monetize_tp_frac;    // e.g. 0.35 (fraction of box width)
    double escape_haircut_pct;  // e.g. 0.005 (0.5% of balance) or 0.015 (1.5%)
    double pyr_arm_frac;        // e.g. 0.80 (arm BE shield + add pyramid at 80% of target)
    double pyr_floor_frac;      // e.g. 0.40 (lock at least 40% of target)
    double pyr_target_mult;     // e.g. 2.5 (aim for 2.5x normal target!)
    double pyr_add_mult;        // e.g. 1.0 (add 1.0x base_lot on pyramid)

    double slippage_entry;
    double slippage_close;
    double max_spread_mult;
    double max_h1_d1_ratio;
    double contract_size;
    double min_step_floor;
    double leverage;
    double stopout_level;
    double comm_per_lot;
    double swap_long_annual;
    double swap_short_annual;
};

struct S12Result {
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
    int32_t extra_events;       // monetize wins / haircut escapes / pyramid wins
    double extra_pnl;           // total monetize bank PnL or pyramid extra PnL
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

static S12Result sim_s12(const S12Config& cfg, double* out_eq, int32_t* out_n) {
    S12Result res;
    std::memset(&res, 0, sizeof(res));
    const int32_t start = std::max(0, cfg.start_idx);
    const int32_t end = std::min(static_cast<int32_t>(G_DATA.n_bars), cfg.end_idx);
    if (start >= end) return res;

    const CompactBar* bars = G_DATA.bars.data();
    const RoundContext* ctxs = G_DATA.ctx.data();
    const double half_comm = 0.5 * cfg.comm_per_lot;
    const double sw_l = cfg.swap_long_annual / 365.0;
    const double sw_s = cfg.swap_short_annual / 365.0;
    const double sp_lim = (cfg.max_spread_mult > 0.0) ? (cfg.max_spread_mult * G_DATA.median_spread) : 1e18;

    double balance = cfg.initial_balance;
    double peak_eq = cfg.initial_balance;
    double max_dd_u = 0.0, max_dd_p = 0.0;
    double tot_comm = 0.0, tot_swap = 0.0, sum_rpnl = 0.0;

    const int32_t first_day = bars[start].day_idx;
    const int32_t last_day = bars[end - 1].day_idx;
    const int32_t n_days = last_day - first_day + 1;
    std::vector<double> daily_eq(n_days, cfg.initial_balance);
    std::vector<uint8_t> day_seen(n_days, 0);

    // Round state
    bool h_act = false;
    double h_ctr = 0.0, h_step = 0.0, h_tgt = 0.0, r_base_lot = cfg.base_lot;
    int32_t h_open_ts = 0, b_lvl = 0, s_lvl = 0, r_trend_dir = 0;
    double b_lots = 0.0, s_lots = 0.0, b_not = 0.0, s_not = 0.0, r_swap = 0.0, r_comm = 0.0;
    double nb_trig = 1e18, ns_trig = -1e18, b_off = 0.0, s_off = 0.0;

    // 12C Inner-Box Monetizer state
    double r_bank = 0.0;
    int32_t m_dir = 0; // +1 Buy, -1 Sell, 0 Flat
    double m_lot = 0.0, m_entry = 0.0, m_tp = 0.0, m_sl = 0.0;

    // 12E Free-Roll Breakout Pyramid state
    bool pyr_armed = false;
    double pyr_floor = -1e18, pyr_tgt = 1e18;

    auto can_open = [&](const CompactBar& b) -> bool {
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

    auto start_round = [&](const CompactBar& b, int32_t bar_idx) {
        const RoundContext& cx = ctxs[bar_idx];
        double mid = 0.5 * (b.bo + b.ao);
        h_step = std::max(cfg.min_step_floor, b.atr_d1 * cfg.step_val);
        h_ctr = mid;
        r_base_lot = cfg.base_lot;
        r_trend_dir = 0;

        if (cfg.tilt_mode > 0) {
            int ei = std::max(0, std::min(2, cfg.tilt_ema_idx));
            r_trend_dir = (mid >= cx.ema_d1[ei]) ? 1 : -1;
        }

        double b_first = cfg.first_half ? (0.5 * h_step) : h_step;
        double s_first = b_first;

        // 12A: Donchian Structural boundaries
        if (cfg.donchian_mode >= 1 && cfg.donchian_mode <= 4) {
            int di = cfg.donchian_mode - 1;
            double dhi = cx.don_hi[di];
            double dlo = cx.don_lo[di];
            double min_pad = std::max(cfg.min_step_floor * 0.5, b.atr_d1 * 0.20);
            double b_t = std::max(dhi, static_cast<double>(b.ao) + min_pad);
            double s_t = std::min(dlo, static_cast<double>(b.bo) - min_pad);
            double dw = b_t - s_t;
            if (cfg.don_step_mode == 1) {
                h_step = std::max(cfg.min_step_floor, std::min(b.atr_d1 * 1.40, std::max(b.atr_d1 * 0.50, dw)));
            }
            h_ctr = 0.5 * (b_t + s_t);
            b_first = b_t - h_ctr;
            s_first = h_ctr - s_t;
        }

        // 12B: Asymmetric Distance Tilt (mode 1 or 3)
        if ((cfg.tilt_mode == 1 || cfg.tilt_mode == 3) && r_trend_dir != 0) {
            double tot_w = b_first + s_first;
            double f = std::max(0.15, std::min(0.48, cfg.tilt_dist_frac));
            if (r_trend_dir > 0) { b_first = tot_w * f; s_first = tot_w * (1.0 - f); }
            else                 { s_first = tot_w * f; b_first = tot_w * (1.0 - f); }
        }

        if (cfg.target_mode == 1) {
            double atr_u = pnl_u(b.atr_d1 * r_base_lot, mid, cfg.contract_size, cfg.is_jpy_quote);
            h_tgt = std::max(5.0, cfg.target_val * atr_u);
        } else {
            h_tgt = cfg.target_val;
        }

        h_open_ts = b.ts_rel;
        h_act = true;
        b_lvl = 0; s_lvl = 0; b_lots = 0.0; s_lots = 0.0; b_not = 0.0; s_not = 0.0;
        r_swap = 0.0; r_comm = 0.0; r_bank = 0.0;
        m_dir = 0; m_lot = 0.0;
        pyr_armed = false; pyr_floor = -1e18; pyr_tgt = 1e18;
        b_off = b_first; s_off = s_first;
        nb_trig = h_ctr + b_off; ns_trig = h_ctr - s_off;
    };

    auto close_monetizer = [&](double cb, double ca) {
        if (m_dir == 0) return;
        double epx = (m_dir > 0) ? (cb - cfg.slippage_close) : (ca + cfg.slippage_close);
        double gross = (m_dir > 0) ? pnl_u((epx - m_entry) * m_lot, epx, cfg.contract_size, cfg.is_jpy_quote)
                                   : pnl_u((m_entry - epx) * m_lot, epx, cfg.contract_size, cfg.is_jpy_quote);
        double cc = m_lot * half_comm;
        double net_m = gross - cc - m_lot * half_comm; // entry comm already deducted from balance
        balance += gross - cc;
        tot_comm += cc;
        r_bank += net_m;
        res.extra_pnl += net_m;
        if (net_m > 0.0) res.extra_events++;
        m_dir = 0; m_lot = 0.0;
    };

    auto close_round = [&](double cb, double ca, int32_t bar_idx, bool cap_to_lvl, double cap_val) {
        if (m_dir != 0) close_monetizer(cb, ca);
        double ecb = cb - cfg.slippage_close, eca = ca + cfg.slippage_close;
        double bp = (b_lots > 0.0) ? pnl_u(ecb * b_lots - b_not, ecb, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double sp = (s_lots > 0.0) ? pnl_u(s_not - eca * s_lots, eca, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double cc = (b_lots + s_lots) * half_comm;
        double realized = bp + sp - cc;
        double rnet = realized - r_comm + r_swap + r_bank;
        if (cap_to_lvl) {
            double slip_d = pnl_u(cfg.slippage_close * (b_lots + s_lots), 0.5*(cb+ca), cfg.contract_size, cfg.is_jpy_quote);
            double cap = cap_val - slip_d;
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
        h_act = false; pyr_armed = false;
        b_lvl = 0; s_lvl = 0; b_lots = 0.0; s_lots = 0.0; b_not = 0.0; s_not = 0.0;
        r_swap = 0.0; r_comm = 0.0; r_bank = 0.0;
    };

    for (int32_t i = start; i < end; ++i) {
        const CompactBar& b = bars[i];

        if (__builtin_expect(b.is_rollover > 0, 0)) {
            double mo = 0.5 * (b.bo + b.ao);
            if (h_act && (b_lots > 0.0 || s_lots > 0.0)) {
                double sw = 0.0;
                if (b_lots > 0.0 && sw_l != 0.0) sw -= (cfg.is_jpy_quote ? b_lots*cfg.contract_size : b_lots*cfg.contract_size*mo) * sw_l * b.is_rollover;
                if (s_lots > 0.0 && sw_s != 0.0) sw -= (cfg.is_jpy_quote ? s_lots*cfg.contract_size : s_lots*cfg.contract_size*mo) * sw_s * b.is_rollover;
                balance += sw; tot_swap += sw; r_swap += sw;
            }
            if (m_dir != 0) {
                double sw = -((cfg.is_jpy_quote ? m_lot*cfg.contract_size : m_lot*cfg.contract_size*mo) * (m_dir > 0 ? sw_l : sw_s) * b.is_rollover);
                balance += sw; tot_swap += sw; r_bank += sw;
            }
        }

        if (!h_act && can_open(b)) {
            start_round(b, i);
        }

        if (!h_act || (b_lots == 0.0 && s_lots == 0.0 && b.ah < nb_trig && b.bl > ns_trig)) {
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
            double hb_p = (b_lots > 0.0) ? (pnl_u(cb * b_lots - b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - b_lots * half_comm) : 0.0;
            double hs_p = (s_lots > 0.0) ? (pnl_u(s_not - ca * s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - s_lots * half_comm) : 0.0;
            double mp = 0.0;
            if (m_dir != 0) {
                mp = (m_dir > 0) ? (pnl_u((cb - m_entry) * m_lot, cb, cfg.contract_size, cfg.is_jpy_quote) - m_lot * half_comm)
                                 : (pnl_u((m_entry - ca) * m_lot, ca, cfg.contract_size, cfg.is_jpy_quote) - m_lot * half_comm);
            }
            cur_eq = balance + hb_p + hs_p + mp;

            if (cur_eq > peak_eq) peak_eq = cur_eq;
            double ddu = peak_eq - cur_eq;
            if (ddu > max_dd_u) max_dd_u = ddu;
            if (peak_eq > 0.0 && ddu > max_dd_p * peak_eq) max_dd_p = ddu / peak_eq;

            double tot_b = b_lots + (m_dir > 0 ? m_lot : 0.0);
            double tot_s = s_lots + (m_dir < 0 ? m_lot : 0.0);
            double um = mrg_u(std::max(tot_b, tot_s), 0.5*(cb+ca), cfg.contract_size, cfg.leverage, cfg.is_jpy_quote);
            if (cur_eq <= 0.0 || (um > 0.0 && cur_eq <= cfg.stopout_level * um)) {
                res.blown = 1; res.blown_ts = G_DATA.ts0 + b.ts_rel;
                balance = 0.0; cur_eq = 0.0;
                break;
            }

            if (h_act) {
                // 12C: Manage Inner-Box Hedge Monetizer (only when locked in net_lot == 0)
                if (cfg.monetize_mode == 1) {
                    bool is_locked = (b_lvl >= 1 && s_lvl >= 1 && std::abs(b_lots - s_lots) < 1e-6);
                    if (m_dir != 0) {
                        bool hit_tp = (m_dir > 0 && cb >= m_tp) || (m_dir < 0 && ca <= m_tp);
                        bool hit_sl = (m_dir > 0 && cb <= m_sl) || (m_dir < 0 && ca >= m_sl);
                        if (!is_locked || hit_tp || hit_sl) {
                            close_monetizer(cb, ca);
                        }
                    }
                    if (is_locked && m_dir == 0) {
                        double bw = nb_trig - ns_trig;
                        if (bw > 4.0 * std::max(0.01, ca - cb)) {
                            if (ca <= ns_trig + 0.25 * bw && cb > ns_trig + 0.05 * bw) {
                                m_dir = 1;
                                m_lot = rlot(r_base_lot * cfg.monetize_lot_mult);
                                m_entry = ca + cfg.slippage_entry;
                                m_tp = m_entry + cfg.monetize_tp_frac * bw;
                                m_sl = ns_trig;
                                double c = m_lot * half_comm;
                                balance -= c; tot_comm += c;
                            } else if (cb >= nb_trig - 0.25 * bw && ca < nb_trig - 0.05 * bw) {
                                m_dir = -1;
                                m_lot = rlot(r_base_lot * cfg.monetize_lot_mult);
                                m_entry = cb - cfg.slippage_entry;
                                m_tp = m_entry - cfg.monetize_tp_frac * bw;
                                m_sl = nb_trig;
                                double c = m_lot * half_comm;
                                balance -= c; tot_comm += c;
                            }
                        }
                    }
                }

                // 12D: Compute active target (with Smart Layer-Escape)
                int tot_ord = b_lvl + s_lvl;
                double act_tgt = h_tgt;
                bool is_haircut = false;
                if (cfg.escape_mode == 1 && tot_ord >= cfg.escape_be_orders) {
                    act_tgt = 1.0;
                } else if (cfg.escape_mode == 2) {
                    if (tot_ord >= cfg.escape_cut_orders) {
                        act_tgt = -cfg.escape_haircut_pct * balance;
                        is_haircut = true;
                    } else if (tot_ord >= cfg.escape_be_orders) {
                        act_tgt = 0.0;
                    }
                }

                if (b_lots > 0.0 || s_lots > 0.0) {
                    double rnet = hb_p + hs_p - r_comm + r_swap + r_bank;
                    // 12E: Free-Roll Breakout Pyramid (clean 1-sided breakout only!)
                    if (cfg.pyramid_mode == 1 && !pyr_armed && ((b_lvl >= 1 && s_lvl == 0) || (s_lvl >= 1 && b_lvl == 0))) {
                        if (rnet >= cfg.pyr_arm_frac * h_tgt) {
                            pyr_armed = true;
                            pyr_floor = std::max(2.0, cfg.pyr_floor_frac * h_tgt);
                            pyr_tgt = cfg.pyr_target_mult * h_tgt;
                            // Add pyramid lot in the winning direction!
                            double add_l = rlot(r_base_lot * cfg.pyr_add_mult);
                            double c = add_l * half_comm;
                            balance -= c; tot_comm += c; r_comm += c;
                            if (b_lvl >= 1) {
                                double fill = ca + cfg.slippage_entry;
                                b_lots += add_l; b_not += fill * add_l;
                                hb_p = pnl_u(cb * b_lots - b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - b_lots * half_comm;
                            } else {
                                double fill = cb - cfg.slippage_entry;
                                s_lots += add_l; s_not += fill * add_l;
                                hs_p = pnl_u(s_not - ca * s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - s_lots * half_comm;
                            }
                            rnet = hb_p + hs_p - r_comm + r_swap + r_bank;
                        }
                    }

                    if (pyr_armed) {
                        // Step up floor once rnet passes 1.5x h_tgt
                        if (rnet >= 1.5 * h_tgt && pyr_floor < h_tgt) pyr_floor = h_tgt;
                        if (rnet >= pyr_tgt) {
                            res.extra_events++;
                            res.extra_pnl += (pyr_tgt - h_tgt);
                            close_round(cb, ca, i, true, pyr_tgt);
                        } else if (rnet <= pyr_floor) {
                            close_round(cb, ca, i, true, pyr_floor);
                        }
                    } else if (rnet >= act_tgt) {
                        if (is_haircut) res.extra_events++;
                        close_round(cb, ca, i, true, act_tgt);
                    }
                }

                // Trigger pending stops (disabled while Free-Roll Pyramid is armed!)
                int g1 = 0;
                while (h_act && !pyr_armed && ca >= nb_trig && b_lvl < 40 && ++g1 < 20) {
                    double fill = ((s == 0 && ca > nb_trig) ? ca : nb_trig) + cfg.slippage_entry;
                    // 12B: Trend-First 2x Lot (mode 2 or 3) — set round's r_base_lot on the VERY FIRST order!
                    if (b_lvl == 0 && s_lvl == 0 && (cfg.tilt_mode == 2 || cfg.tilt_mode == 3) && r_trend_dir > 0) {
                        r_base_lot = rlot(cfg.base_lot * cfg.tilt_lot_mult);
                        if (cfg.target_mode == 1) h_tgt = std::max(5.0, cfg.target_val * pnl_u(b.atr_d1 * r_base_lot, fill, cfg.contract_size, cfg.is_jpy_quote));
                        else h_tgt = cfg.target_val * (r_base_lot / std::max(0.01, cfg.base_lot));
                    }
                    b_lvl++;
                    double lot = rlot(r_base_lot * std::pow(cfg.lot_mult, b_lvl - 1));
                    double c = lot * half_comm;
                    balance -= c; tot_comm += c; r_comm += c;
                    b_lots += lot; b_not += fill * lot;
                    b_off += h_step * std::pow(cfg.step_mult, b_lvl - 1);
                    nb_trig = h_ctr + b_off;
                    if (b_lvl + s_lvl > res.max_orders_round) res.max_orders_round = b_lvl + s_lvl;
                    if (cfg.pyramid_mode == 0) {
                        int to2 = b_lvl + s_lvl;
                        double at2 = h_tgt;
                        if (cfg.escape_mode == 1 && to2 >= cfg.escape_be_orders) at2 = 1.0;
                        else if (cfg.escape_mode == 2 && to2 >= cfg.escape_cut_orders) at2 = -cfg.escape_haircut_pct * balance;
                        else if (cfg.escape_mode == 2 && to2 >= cfg.escape_be_orders) at2 = 0.0;
                        double bp2 = pnl_u(cb*b_lots - b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - b_lots*half_comm;
                        double sp2 = (s_lots > 0.0) ? (pnl_u(s_not - ca*s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - s_lots*half_comm) : 0.0;
                        if (bp2 + sp2 - r_comm + r_swap + r_bank >= at2) { close_round(cb, ca, i, true, at2); break; }
                    }
                }
                int g2 = 0;
                while (h_act && !pyr_armed && cb <= ns_trig && s_lvl < 40 && ++g2 < 20) {
                    double fill = ((s == 0 && cb < ns_trig) ? cb : ns_trig) - cfg.slippage_entry;
                    if (b_lvl == 0 && s_lvl == 0 && (cfg.tilt_mode == 2 || cfg.tilt_mode == 3) && r_trend_dir < 0) {
                        r_base_lot = rlot(cfg.base_lot * cfg.tilt_lot_mult);
                        if (cfg.target_mode == 1) h_tgt = std::max(5.0, cfg.target_val * pnl_u(b.atr_d1 * r_base_lot, fill, cfg.contract_size, cfg.is_jpy_quote));
                        else h_tgt = cfg.target_val * (r_base_lot / std::max(0.01, cfg.base_lot));
                    }
                    s_lvl++;
                    double lot = rlot(r_base_lot * std::pow(cfg.lot_mult, s_lvl - 1));
                    double c = lot * half_comm;
                    balance -= c; tot_comm += c; r_comm += c;
                    s_lots += lot; s_not += fill * lot;
                    s_off += h_step * std::pow(cfg.step_mult, s_lvl - 1);
                    ns_trig = h_ctr - s_off;
                    if (b_lvl + s_lvl > res.max_orders_round) res.max_orders_round = b_lvl + s_lvl;
                    if (cfg.pyramid_mode == 0) {
                        int to2 = b_lvl + s_lvl;
                        double at2 = h_tgt;
                        if (cfg.escape_mode == 1 && to2 >= cfg.escape_be_orders) at2 = 1.0;
                        else if (cfg.escape_mode == 2 && to2 >= cfg.escape_cut_orders) at2 = -cfg.escape_haircut_pct * balance;
                        else if (cfg.escape_mode == 2 && to2 >= cfg.escape_be_orders) at2 = 0.0;
                        double bp2 = (b_lots > 0.0) ? (pnl_u(cb*b_lots - b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - b_lots*half_comm) : 0.0;
                        double sp2 = pnl_u(s_not - ca*s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - s_lots*half_comm;
                        if (bp2 + sp2 - r_comm + r_swap + r_bank >= at2) { close_round(cb, ca, i, true, at2); break; }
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
        if (h_act && b_lots > 0.0) final_eq += pnl_u(lb.bc*b_lots - b_not, lb.bc, cfg.contract_size, cfg.is_jpy_quote) - b_lots*half_comm;
        if (h_act && s_lots > 0.0) final_eq += pnl_u(s_not - lb.ac*s_lots, lb.ac, cfg.contract_size, cfg.is_jpy_quote) - s_lots*half_comm;
        if (m_dir != 0) {
            final_eq += (m_dir > 0) ? (pnl_u((lb.bc - m_entry)*m_lot, lb.bc, cfg.contract_size, cfg.is_jpy_quote) - m_lot*half_comm)
                                    : (pnl_u((m_entry - lb.ac)*m_lot, lb.ac, cfg.contract_size, cfg.is_jpy_quote) - m_lot*half_comm);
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
    res.total_swap = tot_swap;
    res.total_comm = tot_comm;

    if (out_eq && out_n) {
        *out_n = n_days;
        std::memcpy(out_eq, daily_eq.data(), sizeof(double) * n_days);
    }
    return res;
}

void run_s12_batch(const S12Config* cfgs, S12Result* res, int32_t n) {
    #pragma omp parallel for schedule(dynamic, 4)
    for (int32_t k = 0; k < n; ++k) res[k] = sim_s12(cfgs[k], nullptr, nullptr);
}

} // extern "C"
