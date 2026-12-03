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

struct StructCtx {
    // 0: Don16h, 1: Don24h, 2: Don36h, 3: Don48h, 4: Don72h
    float hi[5];
    float lo[5];
    float ema20;
    float ema50;
};

struct MarketData {
    int64_t n_bars = 0;
    int64_t n_days = 0;
    int64_t oos_start_idx = 0;
    int64_t ts0 = 0;
    double median_spread = 0.0;
    std::vector<CompactBar> bars;
    std::vector<StructCtx> ctx;
};

static MarketData G_DATA;

extern "C" {

int load_data_s15a(const char* path, int mirror_bear, double spread_mult) {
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
                prev_d_cl = d_cl; cur_d = day_idx[i];
                d_hi = 0.5 * (bh[i] + ah[i]); d_lo = 0.5 * (bl[i] + al[i]); d_cl = 0.5 * (bc[i] + ac[i]);
            } else {
                double mh = 0.5 * (bh[i] + ah[i]), ml = 0.5 * (bl[i] + al[i]);
                if (mh > d_hi) d_hi = mh; if (ml < d_lo) d_lo = ml; d_cl = 0.5 * (bc[i] + ac[i]);
            }
            atr_d1[i] = d_atr;
        }
    }

    if (spread_mult > 1.0001) {
        for (size_t i = 0; i < n; ++i) {
            auto widen = [&](double& b, double& a) {
                double m = 0.5 * (b + a); double h = 0.5 * (a - b) * spread_mult;
                b = m - h; a = m + h;
            };
            widen(bo[i], ao[i]); widen(bh[i], ah[i]); widen(bl[i], al[i]); widen(bc[i], ac[i]);
        }
    }

    G_DATA.bars.resize(n);
    G_DATA.ctx.resize(n);
    G_DATA.ts0 = ts_sec[0];

    double ring_hi[128], ring_lo[128];
    int ring_len = 0, ring_pos = 0;
    const int don_lens[5] = {16, 24, 36, 48, 72};

    int64_t cur_hb = ts_sec[0] / 3600;
    double h_hi = 0.5 * (bh[0] + ah[0]), h_lo = 0.5 * (bl[0] + al[0]), h_cl = 0.5 * (bc[0] + ac[0]);
    double prev_h_cl = 0.5 * (bo[0] + ao[0]), h_atr = h_hi - h_lo;
    int h_cnt = 0;

    int32_t cur_d = day_idx[0];
    double d_cl = h_cl, ema20 = d_cl, ema50 = d_cl;
    const double a20 = 2.0 / 21.0, a50 = 2.0 / 51.0;

    float cur_don_hi[5], cur_don_lo[5];
    for (int k = 0; k < 5; ++k) { cur_don_hi[k] = static_cast<float>(h_hi); cur_don_lo[k] = static_cast<float>(h_lo); }

    std::vector<double> sp_sample;
    sp_sample.reserve(n / 60 + 10);

    for (size_t i = 0; i < n; ++i) {
        if (i % 60 == 0) sp_sample.push_back(ao[i] - bo[i]);
        double mh = 0.5 * (bh[i] + ah[i]), ml = 0.5 * (bl[i] + al[i]), mc = 0.5 * (bc[i] + ac[i]);

        if (day_idx[i] != cur_d) {
            ema20 = ema20 + a20 * (d_cl - ema20);
            ema50 = ema50 + a50 * (d_cl - ema50);
            cur_d = day_idx[i];
        }
        d_cl = mc;

        int64_t hb = ts_sec[i] / 3600;
        if (hb != cur_hb) {
            double tr = std::max(h_hi - h_lo, std::max(std::abs(h_hi - prev_h_cl), std::abs(h_lo - prev_h_cl)));
            h_cnt++;
            if (h_cnt <= 14) h_atr = ((h_cnt - 1) * h_atr + tr) / h_cnt;
            else h_atr = h_atr * (13.0 / 14.0) + tr * (1.0 / 14.0);

            ring_hi[ring_pos] = h_hi; ring_lo[ring_pos] = h_lo;
            ring_pos = (ring_pos + 1) & 127;
            if (ring_len < 128) ring_len++;

            for (int k = 0; k < 5; ++k) {
                int L = std::min(ring_len, don_lens[k]);
                double mx = -1e18, mn = 1e18;
                for (int j = 1; j <= L; ++j) {
                    int idx = (ring_pos - j) & 127;
                    if (ring_hi[idx] > mx) mx = ring_hi[idx];
                    if (ring_lo[idx] < mn) mn = ring_lo[idx];
                }
                cur_don_hi[k] = static_cast<float>(mx);
                cur_don_lo[k] = static_cast<float>(mn);
            }
            prev_h_cl = h_cl; cur_hb = hb;
            h_hi = mh; h_lo = ml; h_cl = mc;
        } else {
            if (mh > h_hi) h_hi = mh; if (ml < h_lo) h_lo = ml; h_cl = mc;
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

        StructCtx& c = G_DATA.ctx[i];
        for (int k = 0; k < 5; ++k) { c.hi[k] = cur_don_hi[k]; c.lo[k] = cur_don_lo[k]; }
        c.ema20 = static_cast<float>(ema20);
        c.ema50 = static_cast<float>(ema50);
    }

    std::nth_element(sp_sample.begin(), sp_sample.begin() + sp_sample.size() / 2, sp_sample.end());
    G_DATA.median_spread = std::max(1e-7, sp_sample[sp_sample.size() / 2]);
    return 0;
}

double get_median_spread_s15a() { return G_DATA.median_spread; }

struct EngSpec15 {
    int32_t enabled;
    // anchor_mode: 0=Classic ATR, 1=Don16h, 2=Don24h, 3=Don36h, 4=Don48h, 5=Don72h
    int32_t anchor_mode;
    int32_t step_from_channel;
    int32_t first_half;
    int32_t tilt_mode;         // 0=Off, 1=EMA20, 2=EMA50
    int32_t session_start_h;
    int32_t session_end_h;
    int32_t _pad;

    double base_lot;
    double step_val;
    double step_mult;
    double lot_mult;
    double target_val;
    double ch_min_atr;
    double ch_max_atr;
    double tilt_lot_mult;
};

struct S15Config {
    int32_t start_idx;
    int32_t end_idx;
    int32_t is_jpy_quote;
    int32_t prop_mode;         // 0=Normal backtest, 1=Prop Firm Challenge!

    double initial_balance;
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

    // Prop firm params (active when prop_mode == 1)
    double prop_target_pct;    // e.g. 10.0 (+10% Phase 1) or 5.0 (+5% Phase 2)
    double prop_daily_dd_pct;  // e.g. 5.0 (-5% max daily loss from max(day_bal, day_eq))
    double prop_total_dd_pct;  // e.g. 10.0 (-10% max total loss from initial_balance)
    double prop_guard_daily;   // e.g. 3.5 (emergency flatten all at -3.5% daily loss to avoid -5% breach; 0=off)
    double prop_max_days;      // e.g. 180 or 365 (0=unlimited)

    EngSpec15 eng[2];
};

struct S15Result {
    int32_t blown;             // Normal: 1=blown. Prop: 0=timeout, 1=PASS, 2=FAIL_DAILY, 3=FAIL_TOTAL
    int32_t rounds_closed;
    int32_t max_orders_round;
    int32_t prop_days;
    double final_equity;
    double cagr_pct;
    double max_dd_pct;
    double max_daily_dd_pct;
    double calmar;
    double daily_sharpe;
};

struct EngState15 {
    bool act = false;
    double ctr = 0.0, step = 0.0, tgt = 0.0, r_base_lot = 0.01;
    int32_t open_ts = 0, b_lvl = 0, s_lvl = 0, trend_dir = 0;
    double b_lots = 0.0, s_lots = 0.0, b_not = 0.0, s_not = 0.0, r_swap = 0.0, r_comm = 0.0;
    double nb_trig = 1e18, ns_trig = -1e18, b_off = 0.0, s_off = 0.0;
};

static inline double rlot(double x) {
    double r = std::floor(x * 100.0 + 0.5) * 0.01;
    return std::max(0.01, std::min(100.0, r));
}
static inline double pnl_u(double dl, double px, double cs, int jpy) { return jpy ? (dl * cs / px) : (dl * cs); }
static inline double mrg_u(double l, double px, double cs, double lev, int jpy) { return jpy ? (l * cs / lev) : (l * cs * px / lev); }

static S15Result sim_s15a(const S15Config& cfg) {
    S15Result res;
    std::memset(&res, 0, sizeof(res));
    const int32_t start = std::max(0, cfg.start_idx);
    const int32_t end = std::min(static_cast<int32_t>(G_DATA.n_bars), cfg.end_idx);
    if (start >= end) return res;

    const CompactBar* bars = G_DATA.bars.data();
    const StructCtx* ctxs = G_DATA.ctx.data();
    const double half_comm = 0.5 * cfg.comm_per_lot;
    const double sw_l = cfg.swap_long_annual / 365.0;
    const double sw_s = cfg.swap_short_annual / 365.0;
    const double sp_lim = (cfg.max_spread_mult > 0.0) ? (cfg.max_spread_mult * G_DATA.median_spread) : 1e18;

    double balance = cfg.initial_balance;
    double peak_eq = cfg.initial_balance;
    double max_dd_p = 0.0, max_day_dd_p = 0.0;

    // Prop firm tracking
    const double prop_tgt_eq = cfg.initial_balance * (1.0 + cfg.prop_target_pct / 100.0);
    const double prop_min_eq = cfg.initial_balance * (1.0 - cfg.prop_total_dd_pct / 100.0);
    int32_t cur_day_id = bars[start].day_idx;
    double day_ref_eq = cfg.initial_balance; // FTMO rule: daily loss measured from max(day_start_balance, day_start_equity)
    bool paused_today = false;
    int32_t start_ts = bars[start].ts_rel;

    const int32_t first_day = bars[start].day_idx;
    const int32_t last_day = bars[end - 1].day_idx;
    const int32_t n_days = last_day - first_day + 1;
    std::vector<double> daily_eq;
    std::vector<uint8_t> day_seen;
    if (cfg.prop_mode == 0) {
        daily_eq.assign(n_days, cfg.initial_balance);
        day_seen.assign(n_days, 0);
    }

    EngState15 st[2];

    auto can_open_eng = [&](const EngSpec15& es, const CompactBar& b) -> bool {
        if (!es.enabled || paused_today) return false;
        if (es.session_start_h >= 0 && es.session_end_h >= 0) {
            int h = b.utc_hour;
            if (es.session_start_h < es.session_end_h) {
                if (h < es.session_start_h || h >= es.session_end_h) return false;
            } else {
                if (h < es.session_start_h && h >= es.session_end_h) return false;
            }
        }
        if (cfg.max_spread_mult > 0.0 && (b.ao - b.bo) > sp_lim) return false;
        if (cfg.max_h1_d1_ratio > 0.0 && b.atr_d1 > 0.0f && (b.atr_h1 / b.atr_d1) > cfg.max_h1_d1_ratio) return false;
        return true;
    };

    auto start_eng = [&](int k, const CompactBar& b, int32_t bar_idx) {
        const EngSpec15& es = cfg.eng[k];
        EngState15& e = st[k];
        const StructCtx& cx = ctxs[bar_idx];
        double mid = 0.5 * (b.bo + b.ao);

        e.step = std::max(cfg.min_step_floor, b.atr_d1 * es.step_val);
        e.ctr = mid;
        e.r_base_lot = es.base_lot;
        e.trend_dir = 0;
        if (es.tilt_mode == 1) e.trend_dir = (mid >= cx.ema20) ? 1 : -1;
        else if (es.tilt_mode == 2) e.trend_dir = (mid >= cx.ema50) ? 1 : -1;

        double b_first = es.first_half ? (0.5 * e.step) : e.step;
        double s_first = b_first;

        if (es.anchor_mode >= 1 && es.anchor_mode <= 5) {
            int ai = es.anchor_mode - 1;
            double ahi = cx.hi[ai], alo = cx.lo[ai];
            double min_pad = std::max(cfg.min_step_floor * 0.5, b.atr_d1 * 0.20);
            double bt = std::max(ahi, static_cast<double>(b.ao) + min_pad);
            double s_t = std::min(alo, static_cast<double>(b.bo) - min_pad);
            double dw = bt - s_t;
            if (es.step_from_channel == 1) {
                e.step = std::max(cfg.min_step_floor, std::min(b.atr_d1 * es.ch_max_atr, std::max(b.atr_d1 * es.ch_min_atr, dw)));
            }
            e.ctr = 0.5 * (bt + s_t);
            b_first = bt - e.ctr;
            s_first = e.ctr - s_t;
        }

        double atr_u = pnl_u(b.atr_d1 * e.r_base_lot, mid, cfg.contract_size, cfg.is_jpy_quote);
        e.tgt = std::max(5.0 * (e.r_base_lot / 0.01), es.target_val * atr_u);
        e.open_ts = b.ts_rel;
        e.act = true;
        e.b_lvl = 0; e.s_lvl = 0; e.b_lots = 0.0; e.s_lots = 0.0; e.b_not = 0.0; e.s_not = 0.0;
        e.r_swap = 0.0; e.r_comm = 0.0;
        e.b_off = b_first; e.s_off = s_first;
        e.nb_trig = e.ctr + b_first; e.ns_trig = e.ctr - s_first;
    };

    auto force_flatten_all = [&](double cb, double ca) {
        double ecb = cb - cfg.slippage_close, eca = ca + cfg.slippage_close;
        for (int k = 0; k < 2; ++k) {
            EngState15& e = st[k];
            if (!e.act) continue;
            if (e.b_lots > 0.0 || e.s_lots > 0.0) {
                double bp = (e.b_lots > 0.0) ? pnl_u(ecb*e.b_lots - e.b_not, ecb, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
                double sp = (e.s_lots > 0.0) ? pnl_u(e.s_not - eca*e.s_lots, eca, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
                balance += bp + sp - (e.b_lots + e.s_lots) * half_comm;
            }
            e.act = false; e.b_lvl = 0; e.s_lvl = 0;
            e.b_lots = 0.0; e.s_lots = 0.0; e.b_not = 0.0; e.s_not = 0.0;
            e.r_swap = 0.0; e.r_comm = 0.0;
        }
    };

    auto close_eng = [&](EngState15& e, double cb, double ca) {
        double ecb = cb - cfg.slippage_close, eca = ca + cfg.slippage_close;
        double bp = (e.b_lots > 0.0) ? pnl_u(ecb*e.b_lots - e.b_not, ecb, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double sp = (e.s_lots > 0.0) ? pnl_u(e.s_not - eca*e.s_lots, eca, cfg.contract_size, cfg.is_jpy_quote) : 0.0;
        double cc = (e.b_lots + e.s_lots) * half_comm;
        double realized = bp + sp - cc;
        double rnet = realized - e.r_comm + e.r_swap;
        double slip_d = pnl_u(cfg.slippage_close * (e.b_lots + e.s_lots), 0.5*(cb+ca), cfg.contract_size, cfg.is_jpy_quote);
        double cap = e.tgt - slip_d;
        if (rnet > cap) realized -= (rnet - cap);
        balance += realized;
        res.rounds_closed++;
        e.act = false;
        e.b_lvl = 0; e.s_lvl = 0; e.b_lots = 0.0; e.s_lots = 0.0; e.b_not = 0.0; e.s_not = 0.0;
        e.r_swap = 0.0; e.r_comm = 0.0;
    };

    double last_cur_eq = cfg.initial_balance;
    int32_t exit_bar = end - 1;

    for (int32_t i = start; i < end; ++i) {
        const CompactBar& b = bars[i];

        // Daily UTC reset for Prop Firm daily loss limit
        if (b.day_idx != cur_day_id) {
            cur_day_id = b.day_idx;
            day_ref_eq = std::max(balance, last_cur_eq);
            paused_today = false;
            if (cfg.prop_mode == 1 && cfg.prop_max_days > 0.0) {
                double elapsed_d = static_cast<double>(b.ts_rel - start_ts) / 86400.0;
                if (elapsed_d >= cfg.prop_max_days) { exit_bar = i; break; }
            }
        }

        if (__builtin_expect(b.is_rollover > 0, 0)) {
            double mo = 0.5 * (b.bo + b.ao);
            for (int k = 0; k < 2; ++k) {
                EngState15& e = st[k];
                if (e.act && (e.b_lots > 0.0 || e.s_lots > 0.0)) {
                    double sw = 0.0;
                    if (e.b_lots > 0.0 && sw_l != 0.0) sw -= (cfg.is_jpy_quote ? e.b_lots*cfg.contract_size : e.b_lots*cfg.contract_size*mo) * sw_l * b.is_rollover;
                    if (e.s_lots > 0.0 && sw_s != 0.0) sw -= (cfg.is_jpy_quote ? e.s_lots*cfg.contract_size : e.s_lots*cfg.contract_size*mo) * sw_s * b.is_rollover;
                    balance += sw; e.r_swap += sw;
                }
            }
        }

        for (int k = 0; k < 2; ++k) {
            if (cfg.eng[k].enabled && !st[k].act && can_open_eng(cfg.eng[k], b)) {
                start_eng(k, b, i);
            }
        }

        bool need_sim = false;
        for (int k = 0; k < 2; ++k) {
            if (!st[k].act) continue;
            if (st[k].b_lots > 0.0 || st[k].s_lots > 0.0 || b.ah >= st[k].nb_trig || b.bl <= st[k].ns_trig) {
                need_sim = true; break;
            }
        }
        if (!need_sim) {
            last_cur_eq = balance;
            if (cfg.prop_mode == 0 && (b.is_day_end || i + 1 == end)) {
                int32_t d = b.day_idx - first_day;
                daily_eq[d] = balance; day_seen[d] = 1;
            }
            continue;
        }

        bool bull = (b.bc >= b.bo);
        double sb[4] = {b.bo, bull ? b.bl : b.bh, bull ? b.bh : b.bl, b.bc};
        double sa[4] = {b.ao, bull ? b.al : b.ah, bull ? b.ah : b.al, b.ac};

        bool done = false;
        for (int s = 0; s < 4; ++s) {
            double cb = sb[s], ca = sa[s];
            double float_p = 0.0, tot_b = 0.0, tot_s = 0.0;
            for (int k = 0; k < 2; ++k) {
                const EngState15& e = st[k];
                if (!e.act) continue;
                if (e.b_lots > 0.0) float_p += pnl_u(cb*e.b_lots - e.b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - e.b_lots*half_comm;
                if (e.s_lots > 0.0) float_p += pnl_u(e.s_not - ca*e.s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - e.s_lots*half_comm;
                tot_b += e.b_lots; tot_s += e.s_lots;
            }
            double cur_eq = balance + float_p;
            last_cur_eq = cur_eq;

            if (cur_eq > peak_eq) peak_eq = cur_eq;
            double ddp = (peak_eq > 0.0) ? ((peak_eq - cur_eq) / peak_eq) : 0.0;
            if (ddp > max_dd_p) max_dd_p = ddp;

            double day_dd = (day_ref_eq > 0.0) ? ((day_ref_eq - cur_eq) / cfg.initial_balance * 100.0) : 0.0;
            if (day_dd > max_day_dd_p) max_day_dd_p = day_dd;

            if (cfg.prop_mode == 1) {
                // Check strict FTMO breach FIRST!
                if (cur_eq <= prop_min_eq) {
                    res.blown = 3; exit_bar = i; done = true; break; // FAIL TOTAL DD
                }
                if (day_dd >= cfg.prop_daily_dd_pct) {
                    res.blown = 2; exit_bar = i; done = true; break; // FAIL DAILY DD
                }
                // Emergency Daily Flatten Guard (before hitting -5%!)
                if (cfg.prop_guard_daily > 0.0 && day_dd >= cfg.prop_guard_daily && (tot_b > 0.0 || tot_s > 0.0)) {
                    force_flatten_all(cb, ca);
                    paused_today = true;
                    cur_eq = balance;
                    last_cur_eq = balance;
                    if (balance <= prop_min_eq) { res.blown = 3; exit_bar = i; done = true; break; }
                    continue;
                }
                // Check PASS target! (require realized or close immediately upon hitting target equity!)
                if (cur_eq >= prop_tgt_eq) {
                    force_flatten_all(cb, ca);
                    if (balance >= prop_tgt_eq * 0.999) {
                        res.blown = 1; exit_bar = i; done = true; break; // PASS!
                    }
                }
            } else {
                double um = mrg_u(std::max(tot_b, tot_s), 0.5*(cb+ca), cfg.contract_size, cfg.leverage, cfg.is_jpy_quote);
                if (cur_eq <= 0.0 || (um > 0.0 && cur_eq <= cfg.stopout_level * um)) {
                    res.blown = 1; balance = 0.0; last_cur_eq = 0.0; exit_bar = i; done = true; break;
                }
            }

            for (int k = 0; k < 2; ++k) {
                EngState15& e = st[k];
                const EngSpec15& es = cfg.eng[k];
                if (!e.act) continue;

                if (e.b_lots > 0.0 || e.s_lots > 0.0) {
                    double hb = (e.b_lots > 0.0) ? (pnl_u(cb*e.b_lots - e.b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - e.b_lots*half_comm) : 0.0;
                    double hs = (e.s_lots > 0.0) ? (pnl_u(e.s_not - ca*e.s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - e.s_lots*half_comm) : 0.0;
                    if (hb + hs - e.r_comm + e.r_swap >= e.tgt) { close_eng(e, cb, ca); continue; }
                }

                int g1 = 0;
                while (e.act && ca >= e.nb_trig && e.b_lvl < 40 && ++g1 < 20) {
                    double fill = ((s == 0 && ca > e.nb_trig) ? ca : e.nb_trig) + cfg.slippage_entry;
                    if (e.b_lvl == 0 && e.s_lvl == 0 && es.tilt_mode > 0 && e.trend_dir > 0) {
                        e.r_base_lot = rlot(e.r_base_lot * es.tilt_lot_mult);
                        e.tgt = std::max(5.0 * (e.r_base_lot / 0.01), es.target_val * pnl_u(b.atr_d1 * e.r_base_lot, fill, cfg.contract_size, cfg.is_jpy_quote));
                    }
                    e.b_lvl++;
                    double lot = rlot(e.r_base_lot * std::pow(es.lot_mult, e.b_lvl - 1));
                    double c = lot * half_comm;
                    balance -= c; e.r_comm += c;
                    e.b_lots += lot; e.b_not += fill * lot;
                    e.b_off += e.step * std::pow(es.step_mult, e.b_lvl - 1);
                    e.nb_trig = e.ctr + e.b_off;
                    if (e.b_lvl + e.s_lvl > res.max_orders_round) res.max_orders_round = e.b_lvl + e.s_lvl;
                    double bp2 = pnl_u(cb*e.b_lots - e.b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - e.b_lots*half_comm;
                    double sp2 = (e.s_lots > 0.0) ? (pnl_u(e.s_not - ca*e.s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - e.s_lots*half_comm) : 0.0;
                    if (bp2 + sp2 - e.r_comm + e.r_swap >= e.tgt) { close_eng(e, cb, ca); break; }
                }
                int g2 = 0;
                while (e.act && cb <= e.ns_trig && e.s_lvl < 40 && ++g2 < 20) {
                    double fill = ((s == 0 && cb < e.ns_trig) ? cb : e.ns_trig) - cfg.slippage_entry;
                    if (e.b_lvl == 0 && e.s_lvl == 0 && es.tilt_mode > 0 && e.trend_dir < 0) {
                        e.r_base_lot = rlot(e.r_base_lot * es.tilt_lot_mult);
                        e.tgt = std::max(5.0 * (e.r_base_lot / 0.01), es.target_val * pnl_u(b.atr_d1 * e.r_base_lot, fill, cfg.contract_size, cfg.is_jpy_quote));
                    }
                    e.s_lvl++;
                    double lot = rlot(e.r_base_lot * std::pow(es.lot_mult, e.s_lvl - 1));
                    double c = lot * half_comm;
                    balance -= c; e.r_comm += c;
                    e.s_lots += lot; e.s_not += fill * lot;
                    e.s_off += e.step * std::pow(es.step_mult, e.s_lvl - 1);
                    e.ns_trig = e.ctr - e.s_off;
                    if (e.b_lvl + e.s_lvl > res.max_orders_round) res.max_orders_round = e.b_lvl + e.s_lvl;
                    double bp2 = (e.b_lots > 0.0) ? (pnl_u(cb*e.b_lots - e.b_not, cb, cfg.contract_size, cfg.is_jpy_quote) - e.b_lots*half_comm) : 0.0;
                    double sp2 = pnl_u(e.s_not - ca*e.s_lots, ca, cfg.contract_size, cfg.is_jpy_quote) - e.s_lots*half_comm;
                    if (bp2 + sp2 - e.r_comm + e.r_swap >= e.tgt) { close_eng(e, cb, ca); break; }
                }
            }
        }
        if (done) break;

        if (cfg.prop_mode == 0 && (b.is_day_end || i + 1 == end)) {
            int32_t d = b.day_idx - first_day;
            daily_eq[d] = last_cur_eq; day_seen[d] = 1;
        }
    }

    res.prop_days = static_cast<int32_t>((bars[exit_bar].ts_rel - start_ts) / 86400);
    res.max_dd_pct = max_dd_p * 100.0;
    res.max_daily_dd_pct = max_day_dd_p;

    if (cfg.prop_mode == 1) {
        res.final_equity = last_cur_eq;
        return res;
    }

    double final_eq = balance;
    if (!res.blown) {
        const CompactBar& lb = bars[end - 1];
        for (int k = 0; k < 2; ++k) {
            if (!st[k].act) continue;
            if (st[k].b_lots > 0.0) final_eq += pnl_u(lb.bc*st[k].b_lots - st[k].b_not, lb.bc, cfg.contract_size, cfg.is_jpy_quote) - st[k].b_lots*half_comm;
            if (st[k].s_lots > 0.0) final_eq += pnl_u(st[k].s_not - lb.ac*st[k].s_lots, lb.ac, cfg.contract_size, cfg.is_jpy_quote) - st[k].s_lots*half_comm;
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
    double cagr = (!res.blown && final_eq > 0.0 && years > 0.05) ? ((std::pow(final_eq / cfg.initial_balance, 1.0 / years) - 1.0) * 100.0) : -100.0;
    if (res.blown) { max_dd_p = 1.0; }

    res.final_equity = final_eq;
    res.cagr_pct = cagr;
    res.max_dd_pct = max_dd_p * 100.0;
    res.calmar = (!res.blown && res.max_dd_pct > 0.01) ? (cagr / res.max_dd_pct) : -99.0;
    res.daily_sharpe = sharpe;
    return res;
}

void run_s15a_batch(const S15Config* cfgs, S15Result* res, int32_t n) {
    #pragma omp parallel for schedule(dynamic, 4)
    for (int32_t k = 0; k < n; ++k) res[k] = sim_s15a(cfgs[k]);
}

} // extern "C"
