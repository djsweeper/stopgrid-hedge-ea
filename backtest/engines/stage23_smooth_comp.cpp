#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <vector>

struct alignas(64) M1Bar16 {
    float bo, bh, bl, bc;
    float ao, ah, al, ac;
    float atr_d1, atr_h1;
    int32_t day_idx;
    int32_t ts_rel;
    uint8_t is_rollover;
    uint8_t utc_hour;
    uint8_t utc_wd; // 0=Mon .. 4=Fri, 5=Sat, 6=Sun
    uint8_t _p;
};

struct M1Ctx16 {
    float hi[4];      // 0=24h, 1=36h, 2=48h, 3=72h (completed H1 bars)
    float lo[4];
    float ema20;      // completed D1 EMA20
    float d20_hi;     // completed 20-day Donchian high (causal, for CTA Trend-Following)
    float d20_lo;     // completed 20-day Donchian low
    float d10_hi;     // completed 10-day Donchian high (CTA exit)
    float d10_lo;     // completed 10-day Donchian low
    float d40_hi;     // completed 40-day Donchian high
    float d40_lo;     // completed 40-day Donchian low
    float d55_hi;     // completed 55-day Donchian high (Turtle System 2!)
    float d55_lo;     // completed 55-day Donchian low
    float atr_base;   // completed 60-day EMA of D1 ATR (for Vol-Inverse sizing)
};

struct AssetStore16 {
    int64_t n_bars = 0;
    int64_t ts0 = 0;
    double median_spread = 0.0;
    std::vector<int64_t> ts_sec;
    std::vector<M1Bar16> bars;
    std::vector<M1Ctx16> ctx;
};

static constexpr int MAX_ASSETS16 = 10;
static constexpr int MAX_ENGINES16 = 16;
static AssetStore16 G_A16[MAX_ASSETS16];

static inline uint64_t xorshift64(uint64_t& s) {
    s ^= s << 13;
    s ^= s >> 7;
    s ^= s << 17;
    return s;
}

extern "C" {

int load_asset_s16(int slot, const char* path, double spread_mult) {
    if (slot < 0 || slot >= MAX_ASSETS16) return -9;
    FILE* f = std::fopen(path, "rb");
    if (!f) return -1;
    int64_t hdr[3];
    if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    AssetStore16& A = G_A16[slot];
    A.n_bars = hdr[0];
    A.ts_sec.resize(n);
    std::vector<int32_t> day_idx(n), is_rollover(n);
    std::vector<double> bo(n), bh(n), bl(n), bc(n), ao(n), ah(n), al(n), ac(n), atr_d1(n), atr_h1_in(n);
    bool ok = true;
    ok &= (std::fread(A.ts_sec.data(), sizeof(int64_t), n, f) == n);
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

    if (spread_mult > 1.0001) {
        for (size_t i = 0; i < n; ++i) {
            auto w = [&](double& b, double& a) { double m = 0.5*(b+a), h = 0.5*(a-b)*spread_mult; b = m-h; a = m+h; };
            w(bo[i], ao[i]); w(bh[i], ah[i]); w(bl[i], al[i]); w(bc[i], ac[i]);
        }
    }

    A.ts0 = A.ts_sec[0];
    A.bars.resize(n);
    A.ctx.resize(n);

    // Causal H1 Donchian ring
    double ring_hi[128], ring_lo[128];
    int ring_len = 0, ring_pos = 0;
    const int don_lens[4] = {24, 36, 48, 72};

    int64_t cur_hb = A.ts_sec[0] / 3600;
    double h_hi = 0.5*(bh[0]+ah[0]), h_lo = 0.5*(bl[0]+al[0]), h_cl = 0.5*(bc[0]+ac[0]);
    double prev_h_cl = 0.5*(bo[0]+ao[0]), h_atr = h_hi - h_lo;
    int h_cnt = 0;

    // Causal D1 rings for 20D/10D Donchian + EMA20 + 60D ATR EMA baseline
    double d_ring_hi[64], d_ring_lo[64];
    int d_ring_len = 0, d_ring_pos = 0;
    int32_t cur_d = day_idx[0];
    double d_hi = h_hi, d_lo = h_lo, d_cl = h_cl;
    double ema20 = d_cl;
    double atr_base = std::max(1e-6, atr_d1[0]);
    const double a20 = 2.0 / 21.0;
    const double a60 = 2.0 / 61.0;
    float cur_d20_hi = static_cast<float>(d_hi), cur_d20_lo = static_cast<float>(d_lo);
    float cur_d10_hi = static_cast<float>(d_hi), cur_d10_lo = static_cast<float>(d_lo);
    float cur_d40_hi = static_cast<float>(d_hi), cur_d40_lo = static_cast<float>(d_lo);
    float cur_d55_hi = static_cast<float>(d_hi), cur_d55_lo = static_cast<float>(d_lo);

    float cur_hi[4], cur_lo[4];
    for (int k = 0; k < 4; ++k) { cur_hi[k] = static_cast<float>(h_hi); cur_lo[k] = static_cast<float>(h_lo); }

    std::vector<double> sp_sample;
    sp_sample.reserve(n / 60 + 10);

    for (size_t i = 0; i < n; ++i) {
        if (i % 60 == 0) sp_sample.push_back(ao[i] - bo[i]);
        double mh = 0.5*(bh[i]+ah[i]), ml = 0.5*(bl[i]+al[i]), mc = 0.5*(bc[i]+ac[i]);

        if (day_idx[i] != cur_d) {
            // Finalize strictly completed previous day BEFORE using on new day
            ema20 += a20 * (d_cl - ema20);
            if (atr_d1[i] > 0.0) atr_base += a60 * (atr_d1[i] - atr_base);
            d_ring_hi[d_ring_pos] = d_hi;
            d_ring_lo[d_ring_pos] = d_lo;
            d_ring_pos = (d_ring_pos + 1) & 63;
            if (d_ring_len < 64) d_ring_len++;

            int l55 = std::min(d_ring_len, 55);
            int l40 = std::min(d_ring_len, 40);
            int l20 = std::min(d_ring_len, 20);
            int l10 = std::min(d_ring_len, 10);
            double mx55 = -1e18, mn55 = 1e18, mx40 = -1e18, mn40 = 1e18;
            double mx20 = -1e18, mn20 = 1e18, mx10 = -1e18, mn10 = 1e18;
            for (int j = 1; j <= l55; ++j) {
                int idx = (d_ring_pos - j) & 63;
                if (d_ring_hi[idx] > mx55) mx55 = d_ring_hi[idx];
                if (d_ring_lo[idx] < mn55) mn55 = d_ring_lo[idx];
                if (j <= l40) { if (d_ring_hi[idx] > mx40) mx40 = d_ring_hi[idx]; if (d_ring_lo[idx] < mn40) mn40 = d_ring_lo[idx]; }
                if (j <= l20) { if (d_ring_hi[idx] > mx20) mx20 = d_ring_hi[idx]; if (d_ring_lo[idx] < mn20) mn20 = d_ring_lo[idx]; }
                if (j <= l10) { if (d_ring_hi[idx] > mx10) mx10 = d_ring_hi[idx]; if (d_ring_lo[idx] < mn10) mn10 = d_ring_lo[idx]; }
            }
            cur_d55_hi = static_cast<float>(mx55); cur_d55_lo = static_cast<float>(mn55);
            cur_d40_hi = static_cast<float>(mx40); cur_d40_lo = static_cast<float>(mn40);
            cur_d20_hi = static_cast<float>(mx20); cur_d20_lo = static_cast<float>(mn20);
            cur_d10_hi = static_cast<float>(mx10); cur_d10_lo = static_cast<float>(mn10);
            cur_d = day_idx[i];
            d_hi = mh; d_lo = ml; d_cl = mc;
        } else {
            if (mh > d_hi) d_hi = mh;
            if (ml < d_lo) d_lo = ml;
            d_cl = mc;
        }

        int64_t hb = A.ts_sec[i] / 3600;
        if (hb != cur_hb) {
            double tr = std::max(h_hi - h_lo, std::max(std::abs(h_hi - prev_h_cl), std::abs(h_lo - prev_h_cl)));
            h_cnt++;
            if (h_cnt <= 14) h_atr = ((h_cnt - 1) * h_atr + tr) / h_cnt;
            else h_atr = h_atr * (13.0 / 14.0) + tr * (1.0 / 14.0);

            ring_hi[ring_pos] = h_hi; ring_lo[ring_pos] = h_lo;
            ring_pos = (ring_pos + 1) & 127;
            if (ring_len < 128) ring_len++;

            for (int k = 0; k < 4; ++k) {
                int L = std::min(ring_len, don_lens[k]);
                double mx = -1e18, mn = 1e18;
                for (int j = 1; j <= L; ++j) {
                    int idx = (ring_pos - j) & 127;
                    if (ring_hi[idx] > mx) mx = ring_hi[idx];
                    if (ring_lo[idx] < mn) mn = ring_lo[idx];
                }
                cur_hi[k] = static_cast<float>(mx);
                cur_lo[k] = static_cast<float>(mn);
            }
            prev_h_cl = h_cl; cur_hb = hb;
            h_hi = mh; h_lo = ml; h_cl = mc;
        } else {
            if (mh > h_hi) h_hi = mh;
            if (ml < h_lo) h_lo = ml;
            h_cl = mc;
        }

        M1Bar16& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]);
        b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]);
        b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(atr_d1[i]);
        b.atr_h1 = static_cast<float>(h_atr > 0.0 ? h_atr : atr_d1[i] * 0.2);
        b.day_idx = day_idx[i];
        b.ts_rel = static_cast<int32_t>(A.ts_sec[i] - A.ts0);
        b.is_rollover = static_cast<uint8_t>(is_rollover[i]);
        b.utc_hour = static_cast<uint8_t>((A.ts_sec[i] % 86400) / 3600);
        b.utc_wd = static_cast<uint8_t>(((A.ts_sec[i] / 86400) + 3) % 7);

        M1Ctx16& c = A.ctx[i];
        for (int k = 0; k < 4; ++k) { c.hi[k] = cur_hi[k]; c.lo[k] = cur_lo[k]; }
        c.ema20 = static_cast<float>(ema20);
        c.d20_hi = cur_d20_hi; c.d20_lo = cur_d20_lo;
        c.d10_hi = cur_d10_hi; c.d10_lo = cur_d10_lo;
        c.d40_hi = cur_d40_hi; c.d40_lo = cur_d40_lo;
        c.d55_hi = cur_d55_hi; c.d55_lo = cur_d55_lo;
        c.atr_base = static_cast<float>(atr_base);
    }

    std::nth_element(sp_sample.begin(), sp_sample.begin() + sp_sample.size() / 2, sp_sample.end());
    A.median_spread = std::max(1e-7, sp_sample[sp_sample.size() / 2]);
    return 0;
}

struct PortEngSpec16 {
    int32_t asset_slot;        // 0..MAX_ASSETS16-1
    int32_t engine_type;       // 0=StopGridHedge, 1=CTA_TrendBreakout (Zero Martingale!)
    int32_t anchor_mode;       // 0=Classic ATR, 1=Don24h, 2=Don36h, 3=Don48h, 4=Don72h
    int32_t step_from_channel;
    int32_t first_half;
    int32_t tilt_mode;         // 0=Off, 1=EMA20
    int32_t is_jpy_quote;
    int32_t vol_inv_mode;      // 0=Off, 1=Scale lot by clamp(atr_base/atr_d1, vol_inv_min, vol_inv_max)
    int32_t asym_tp_mode;      // 0=Off, 1=Scale TP with/against EMA20 trend
    int32_t _pad;

    double base_lot;
    double step_val;
    double step_mult;
    double lot_mult;
    double target_val;
    double tilt_lot_mult;
    double contract_size;
    double min_step_floor;
    double slippage_entry;
    double slippage_close;
    double comm_per_lot;
    double swap_long_annual;
    double swap_short_annual;

    // 16B Vol-Inverse & Asymmetric TP params
    double vol_inv_min;        // e.g. 0.50
    double vol_inv_max;        // e.g. 1.50
    double asym_with_mult;     // e.g. 1.33 (0.80/0.60)
    double asym_counter_mult;  // e.g. 0.75 (0.45/0.60)

    // 16A CTA Trend-Following params (active when engine_type == 1)
    double cta_risk_pct;       // e.g. 0.005 (0.5% equity risk per trade)
    double cta_sl_atr;         // e.g. 2.5 (initial & trailing stop distance in D1 ATR)
    double cta_use_d10_exit;   // 1.0 = also exit on 10-day Donchian reverse break
    double cta_max_lot;        // hard cap on CTA lot
};

struct PortConfig16 {
    int32_t n_engines;
    int32_t session_start_h;
    int32_t session_end_h;
    int32_t friday_cutoff_h;   // -1=Off, else block new StopGrid rounds on Fri >= hour

    int64_t start_ts;
    uint64_t rng_seed;
    double initial_balance;
    double leverage;
    double stopout_level;
    double max_spread_mult;
    double max_h1_d1_ratio;

    double comp_unit_usd;
    double max_comp_mult;
    double skim_pct;           // 90-day Profit Vault skim fraction (e.g. 0.30)

    // 16D Broker Nightmare Torture controls
    double dyn_lev_drop;       // 0=Off, else drop leverage to this value (e.g. 50.0) on Fri>=18h..Mon<1h & News H1/D1>0.30
    double slip_spike_prob;    // 0=Off, else prob [0..1] of multiplying slippage by slip_spike_mult
    double slip_spike_mult;    // e.g. 4.0

    PortEngSpec16 eng[MAX_ENGINES16];
};

struct PortResult16 {
    int32_t blown;
    int32_t rounds_closed;
    int32_t cta_trades;
    int32_t skim_events;
    int32_t n_daily_pts;
    int32_t dyn_lev_hits;
    int64_t blown_ts;
    double final_live_equity;
    double vault_banked_usd;
    double total_wealth_usd;
    double cagr_total_pct;
    double m1_max_dd_pct;
    double m1_max_dd_usd;
    double daily_max_dd_pct;
    double calmar_m1;
    double daily_sharpe;
    double max_margin_used;
    double total_comm;
    double total_swap;
    double cta_net_pnl;
};

struct PortEngState16 {
    bool act = false;
    double ctr = 0.0, step = 0.0, tgt = 0.0, r_base_lot = 0.01;
    int32_t b_lvl = 0, s_lvl = 0, trend_dir = 0;
    double b_lots = 0.0, s_lots = 0.0, b_not = 0.0, s_not = 0.0, r_swap = 0.0, r_comm = 0.0;
    double nb_trig = 1e18, ns_trig = -1e18, b_off = 0.0, s_off = 0.0;
    // CTA Trend-Following state (engine_type == 1)
    int32_t cta_dir = 0;       // 0=flat, +1=long, -1=short
    double cta_lot = 0.0, cta_entry = 0.0, cta_sl = 0.0, cta_peak = 0.0;
    int32_t cta_last_exit_day = -999999;
};

static inline double rlot16(double x, double mx = 100.0) {
    double r = std::floor(x * 100.0 + 0.5) * 0.01;
    return std::max(0.01, std::min(mx, r));
}
static inline double pnl_u16(double dl, double px, double cs, int jpy) { return jpy ? (dl * cs / px) : (dl * cs); }
static inline double mrg_u16(double l, double px, double cs, double lev, int jpy) { return jpy ? (l * cs / lev) : (l * cs * px / lev); }

void run_s23_portfolio(const PortConfig16* pcfg, int32_t smooth_comp, double dd_brake_pct, PortResult16* out_res, double* out_daily_wealth, int32_t max_daily_pts) {
    const PortConfig16& cfg = *pcfg;
    PortResult16 res;
    std::memset(&res, 0, sizeof(res));
    const int ne = std::max(1, std::min(MAX_ENGINES16, cfg.n_engines));
    uint64_t rng = cfg.rng_seed ? cfg.rng_seed : 88172645463325252ULL;

    auto eff_slip = [&](double base_s) -> double {
        if (cfg.slip_spike_prob > 0.0 && base_s > 0.0) {
            double u = static_cast<double>(xorshift64(rng) >> 11) * (1.0 / 9007199254740992.0);
            if (u < cfg.slip_spike_prob) return base_s * cfg.slip_spike_mult;
        }
        return base_s;
    };

    bool used_a[MAX_ASSETS16] = {false};
    int a_list[MAX_ASSETS16], na = 0;
    for (int e = 0; e < ne; ++e) {
        int s = cfg.eng[e].asset_slot;
        if (s >= 0 && s < MAX_ASSETS16 && !used_a[s]) { used_a[s] = true; a_list[na++] = s; }
    }

    size_t pos[MAX_ASSETS16] = {0};
    double last_b[MAX_ASSETS16] = {0}, last_a[MAX_ASSETS16] = {0};
    int64_t t_start = cfg.start_ts;
    for (int i = 0; i < na; ++i) {
        int s = a_list[i];
        const AssetStore16& A = G_A16[s];
        auto it = std::lower_bound(A.ts_sec.begin(), A.ts_sec.end(), t_start);
        pos[s] = static_cast<size_t>(it - A.ts_sec.begin());
        if (pos[s] < static_cast<size_t>(A.n_bars)) {
            last_b[s] = A.bars[pos[s]].bo;
            last_a[s] = A.bars[pos[s]].ao;
        }
    }

    PortEngState16 st[MAX_ENGINES16];
    double balance = cfg.initial_balance;
    double cur_eq = cfg.initial_balance;
    double peak_eq = cfg.initial_balance;
    bool dd_brake_on = false;
    double max_dd_u = 0.0, max_dd_p = 0.0;
    double vault_usd = 0.0;
    double skim_hwm = cfg.initial_balance;
    int64_t last_skim_ts = t_start;

    std::vector<double> daily_wealth;
    daily_wealth.reserve(4000);
    int64_t cur_utc_day = t_start / 86400;
    int64_t t_first = 0, t_last = t_start;
    int32_t last_dyn_day = -1;

    auto calc_float_and_margin = [&](const double cur_b[MAX_ASSETS16], const double cur_a[MAX_ASSETS16], double eff_lev, double& out_fp, double& out_mrg) {
        out_fp = 0.0;
        double a_b[MAX_ASSETS16] = {0}, a_s[MAX_ASSETS16] = {0};
        for (int e = 0; e < ne; ++e) {
            const PortEngState16& x = st[e];
            const PortEngSpec16& es = cfg.eng[e];
            int s = es.asset_slot;
            double cb = cur_b[s], ca = cur_a[s];
            double hc = 0.5 * es.comm_per_lot;
            if (es.engine_type == 0) {
                if (!x.act) continue;
                if (x.b_lots > 0.0) { out_fp += pnl_u16(cb*x.b_lots - x.b_not, cb, es.contract_size, es.is_jpy_quote) - x.b_lots*hc; a_b[s] += x.b_lots; }
                if (x.s_lots > 0.0) { out_fp += pnl_u16(x.s_not - ca*x.s_lots, ca, es.contract_size, es.is_jpy_quote) - x.s_lots*hc; a_s[s] += x.s_lots; }
            } else {
                if (x.cta_dir > 0) {
                    out_fp += pnl_u16((cb - x.cta_entry)*x.cta_lot, cb, es.contract_size, es.is_jpy_quote) - x.cta_lot*hc;
                    a_b[s] += x.cta_lot;
                } else if (x.cta_dir < 0) {
                    out_fp += pnl_u16((x.cta_entry - ca)*x.cta_lot, ca, es.contract_size, es.is_jpy_quote) - x.cta_lot*hc;
                    a_s[s] += x.cta_lot;
                }
            }
        }
        out_mrg = 0.0;
        for (int i = 0; i < na; ++i) {
            int s = a_list[i];
            double mx_l = std::max(a_b[s], a_s[s]);
            if (mx_l > 0.0) {
                for (int e = 0; e < ne; ++e) {
                    if (cfg.eng[e].asset_slot == s) {
                        out_mrg += mrg_u16(mx_l, 0.5*(cur_b[s]+cur_a[s]), cfg.eng[e].contract_size, eff_lev, cfg.eng[e].is_jpy_quote);
                        break;
                    }
                }
            }
        }
    };

    auto close_grid = [&](int e, double cb, double ca) {
        PortEngState16& x = st[e];
        const PortEngSpec16& es = cfg.eng[e];
        double hc = 0.5 * es.comm_per_lot;
        double slp = eff_slip(es.slippage_close);
        double ecb = cb - slp, eca = ca + slp;
        double bp = (x.b_lots > 0.0) ? pnl_u16(ecb*x.b_lots - x.b_not, ecb, es.contract_size, es.is_jpy_quote) : 0.0;
        double sp = (x.s_lots > 0.0) ? pnl_u16(x.s_not - eca*x.s_lots, eca, es.contract_size, es.is_jpy_quote) : 0.0;
        double cc = (x.b_lots + x.s_lots) * hc;
        double realized = bp + sp - cc;
        double rnet = realized - x.r_comm + x.r_swap;
        double slip_d = pnl_u16(slp * (x.b_lots + x.s_lots), 0.5*(cb+ca), es.contract_size, es.is_jpy_quote);
        double cap = x.tgt - slip_d;
        if (rnet > cap) realized -= (rnet - cap);
        balance += realized;
        res.total_comm += cc;
        res.rounds_closed++;
        x.act = false;
        x.b_lvl = 0; x.s_lvl = 0; x.b_lots = 0.0; x.s_lots = 0.0; x.b_not = 0.0; x.s_not = 0.0;
        x.r_swap = 0.0; x.r_comm = 0.0;
    };

    auto close_cta = [&](int e, double exit_px, int32_t d_idx) {
        PortEngState16& x = st[e];
        const PortEngSpec16& es = cfg.eng[e];
        double hc = 0.5 * es.comm_per_lot;
        double slp = eff_slip(es.slippage_close);
        double px = (x.cta_dir > 0) ? (exit_px - slp) : (exit_px + slp);
        double gross = (x.cta_dir > 0)
            ? pnl_u16((px - x.cta_entry) * x.cta_lot, px, es.contract_size, es.is_jpy_quote)
            : pnl_u16((x.cta_entry - px) * x.cta_lot, px, es.contract_size, es.is_jpy_quote);
        double cc = x.cta_lot * hc;
        double realized = gross - cc;
        balance += realized;
        res.total_comm += cc;
        res.cta_net_pnl += (realized - x.r_comm + x.r_swap);
        res.cta_trades++;
        x.cta_dir = 0; x.cta_lot = 0.0; x.cta_entry = 0.0; x.cta_sl = 0.0; x.cta_peak = 0.0;
        x.r_comm = 0.0; x.r_swap = 0.0;
        x.cta_last_exit_day = d_idx;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = a_list[i];
            if (pos[s] < static_cast<size_t>(G_A16[s].n_bars)) {
                int64_t ts = G_A16[s].ts_sec[pos[s]];
                if (ts < t_now) t_now = ts;
            }
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_utc_day = t_now / 86400; last_skim_ts = t_now; }
        t_last = t_now;

        int64_t nday = t_now / 86400;
        if (nday != cur_utc_day) {
            daily_wealth.push_back(cur_eq + vault_usd);
            cur_utc_day = nday;
            if (cfg.skim_pct > 0.0 && (t_now - last_skim_ts) >= 90 * 86400) {
                double safe_eq = std::min(balance, cur_eq);
                if (safe_eq > skim_hwm) {
                    double bank = (safe_eq - skim_hwm) * cfg.skim_pct;
                    balance -= bank;
                    cur_eq -= bank;
                    vault_usd += bank;
                    peak_eq = std::max(cur_eq, peak_eq - bank);
                    skim_hwm = std::max(cfg.initial_balance, balance);
                    res.skim_events++;
                }
                last_skim_ts = t_now;
            }
        }

        bool adv[MAX_ASSETS16] = {false};
        const M1Bar16* bar_ptr[MAX_ASSETS16] = {nullptr};
        size_t bar_idx[MAX_ASSETS16] = {0};
        bool news_spike_any = false;
        int utc_h = static_cast<int>((t_now % 86400) / 3600);
        int utc_wd = static_cast<int>(((t_now / 86400) + 3) % 7);

        for (int i = 0; i < na; ++i) {
            int s = a_list[i];
            if (pos[s] < static_cast<size_t>(G_A16[s].n_bars) && G_A16[s].ts_sec[pos[s]] == t_now) {
                adv[s] = true;
                bar_idx[s] = pos[s];
                bar_ptr[s] = &G_A16[s].bars[pos[s]];
                if (bar_ptr[s]->atr_d1 > 0.0f && (bar_ptr[s]->atr_h1 / bar_ptr[s]->atr_d1) > 0.30f) news_spike_any = true;
                pos[s]++;
            }
        }

        // Dynamic Leverage Drop check (Exness / IC Markets style Friday night + News spike!)
        double eff_lev = cfg.leverage;
        if (cfg.dyn_lev_drop > 0.0 && cfg.dyn_lev_drop < cfg.leverage) {
            bool fri_night = (utc_wd == 4 && utc_h >= 18) || (utc_wd >= 5) || (utc_wd == 0 && utc_h < 1);
            if (fri_night || news_spike_any) {
                eff_lev = cfg.dyn_lev_drop;
                if (static_cast<int32_t>(nday) != last_dyn_day) {
                    res.dyn_lev_hits++;
                    last_dyn_day = static_cast<int32_t>(nday);
                }
            }
        }

        // Rollover Swap & New Round Opens (StopGridHedge)
        for (int e = 0; e < ne; ++e) {
            const PortEngSpec16& es = cfg.eng[e];
            int s = es.asset_slot;
            if (!adv[s]) continue;
            const M1Bar16& b = *bar_ptr[s];
            PortEngState16& x = st[e];

            if (__builtin_expect(b.is_rollover > 0, 0)) {
                double mo = 0.5*(b.bo + b.ao);
                double sw = 0.0;
                if (es.engine_type == 0 && x.act && (x.b_lots > 0.0 || x.s_lots > 0.0)) {
                    if (x.b_lots > 0.0 && es.swap_long_annual != 0.0)
                        sw -= (es.is_jpy_quote ? x.b_lots*es.contract_size : x.b_lots*es.contract_size*mo) * (es.swap_long_annual/365.0) * b.is_rollover;
                    if (x.s_lots > 0.0 && es.swap_short_annual != 0.0)
                        sw -= (es.is_jpy_quote ? x.s_lots*es.contract_size : x.s_lots*es.contract_size*mo) * (es.swap_short_annual/365.0) * b.is_rollover;
                    balance += sw; res.total_swap += sw; x.r_swap += sw;
                } else if (es.engine_type == 1 && x.cta_dir != 0) {
                    if (x.cta_dir > 0 && es.swap_long_annual != 0.0)
                        sw -= (es.is_jpy_quote ? x.cta_lot*es.contract_size : x.cta_lot*es.contract_size*mo) * (es.swap_long_annual/365.0) * b.is_rollover;
                    if (x.cta_dir < 0 && es.swap_short_annual != 0.0)
                        sw -= (es.is_jpy_quote ? x.cta_lot*es.contract_size : x.cta_lot*es.contract_size*mo) * (es.swap_short_annual/365.0) * b.is_rollover;
                    balance += sw; res.total_swap += sw; x.r_swap += sw;
                }
            }

            if (es.engine_type == 0 && !x.act) {
                bool env_ok = true;
                if (cfg.session_start_h >= 0 && cfg.session_end_h >= 0) {
                    if (b.utc_hour < cfg.session_start_h || b.utc_hour >= cfg.session_end_h) env_ok = false;
                }
                if (env_ok && cfg.friday_cutoff_h >= 0 && b.utc_wd == 4 && b.utc_hour >= cfg.friday_cutoff_h) env_ok = false;
                if (env_ok && cfg.max_spread_mult > 0.0 && (b.ao - b.bo) > cfg.max_spread_mult * G_A16[s].median_spread) env_ok = false;
                if (env_ok && cfg.max_h1_d1_ratio > 0.0 && b.atr_d1 > 0.0f && (b.atr_h1 / b.atr_d1) > cfg.max_h1_d1_ratio) env_ok = false;

                if (env_ok) {
                    double mid = 0.5*(b.bo + b.ao);
                    const M1Ctx16& cx = G_A16[s].ctx[bar_idx[s]];
                    double eff_eq = std::min(balance, cur_eq);
                    double raw_cm = 1.0;
                    if (cfg.comp_unit_usd > 0.0) {
                        double ratio = eff_eq / cfg.comp_unit_usd;
                        raw_cm = smooth_comp ? std::max(1.0, ratio) : std::max(1.0, std::floor(ratio));
                        if (dd_brake_on) raw_cm = std::max(1.0, raw_cm * 0.5);
                        raw_cm = std::min(cfg.max_comp_mult, raw_cm);
                    }
                    double cm = raw_cm;

                    // 16B Volatility-Inverse Lot Scaling (independent per asset!)
                    double vi_mult = 1.0;
                    if (es.vol_inv_mode == 1 && b.atr_d1 > 1e-6f && cx.atr_base > 1e-6f) {
                        vi_mult = std::max(es.vol_inv_min, std::min(es.vol_inv_max, static_cast<double>(cx.atr_base) / static_cast<double>(b.atr_d1)));
                    }
                    x.r_base_lot = rlot16(es.base_lot * cm * vi_mult);
                    x.step = std::max(es.min_step_floor, b.atr_d1 * es.step_val);
                    x.ctr = mid;
                    x.trend_dir = (es.tilt_mode == 1 || es.asym_tp_mode == 1) ? ((mid >= cx.ema20) ? 1 : -1) : 0;

                    double bf = es.first_half ? (0.5 * x.step) : x.step;
                    double sf = bf;
                    if (es.anchor_mode >= 1 && es.anchor_mode <= 4) {
                        int ai = es.anchor_mode - 1;
                        double min_pad = std::max(es.min_step_floor * 0.5, b.atr_d1 * 0.20);
                        double bt = std::max(static_cast<double>(cx.hi[ai]), static_cast<double>(b.ao) + min_pad);
                        double s_t = std::min(static_cast<double>(cx.lo[ai]), static_cast<double>(b.bo) - min_pad);
                        double dw = bt - s_t;
                        if (es.step_from_channel)
                            x.step = std::max(es.min_step_floor, std::min(b.atr_d1 * 1.40, std::max(b.atr_d1 * 0.50, dw)));
                        x.ctr = 0.5*(bt + s_t);
                        bf = bt - x.ctr; sf = x.ctr - s_t;
                    }
                    double atr_u = pnl_u16(b.atr_d1 * x.r_base_lot, mid, es.contract_size, es.is_jpy_quote);
                    x.tgt = std::max(5.0 * (x.r_base_lot / 0.01), es.target_val * atr_u);
                    x.act = true;
                    x.b_lvl = 0; x.s_lvl = 0; x.b_lots = 0.0; x.s_lots = 0.0; x.b_not = 0.0; x.s_not = 0.0;
                    x.r_swap = 0.0; x.r_comm = 0.0;
                    x.b_off = bf; x.s_off = sf;
                    x.nb_trig = x.ctr + bf; x.ns_trig = x.ctr - sf;
                }
            }
        }

        // Fast skip check
        bool any_work = false;
        for (int e = 0; e < ne; ++e) {
            const PortEngState16& x = st[e];
            const PortEngSpec16& es = cfg.eng[e];
            int s = es.asset_slot;
            if (es.engine_type == 0) {
                if (!x.act) continue;
                if (x.b_lots > 0.0 || x.s_lots > 0.0) { any_work = true; break; }
                if (adv[s] && (bar_ptr[s]->ah >= x.nb_trig || bar_ptr[s]->bl <= x.ns_trig)) { any_work = true; break; }
            } else {
                if (x.cta_dir != 0) { any_work = true; break; }
                if (adv[s]) {
                    const M1Ctx16& cx = G_A16[s].ctx[bar_idx[s]];
                    float ch_hi = (es.cta_use_d10_exit >= 50.0) ? cx.d55_hi : ((es.cta_use_d10_exit >= 35.0) ? cx.d40_hi : cx.d20_hi);
                    float ch_lo = (es.cta_use_d10_exit >= 50.0) ? cx.d55_lo : ((es.cta_use_d10_exit >= 35.0) ? cx.d40_lo : cx.d20_lo);
                    if (bar_ptr[s]->ah > ch_hi || bar_ptr[s]->bl < ch_lo) { any_work = true; break; }
                }
            }
        }
        if (!any_work) {
            for (int i = 0; i < na; ++i) { int s = a_list[i]; if (adv[s]) { last_b[s] = bar_ptr[s]->bc; last_a[s] = bar_ptr[s]->ac; } }
            cur_eq = balance;
            continue;
        }

        double sb[MAX_ASSETS16][4], sa[MAX_ASSETS16][4];
        for (int i = 0; i < na; ++i) {
            int s = a_list[i];
            if (adv[s]) {
                const M1Bar16& b = *bar_ptr[s];
                bool bull = (b.bc >= b.bo);
                sb[s][0] = b.bo; sb[s][1] = bull ? b.bl : b.bh; sb[s][2] = bull ? b.bh : b.bl; sb[s][3] = b.bc;
                sa[s][0] = b.ao; sa[s][1] = bull ? b.al : b.ah; sa[s][2] = bull ? b.ah : b.al; sa[s][3] = b.ac;
            } else {
                for (int k = 0; k < 4; ++k) { sb[s][k] = last_b[s]; sa[s][k] = last_a[s]; }
            }
        }

        for (int sub = 0; sub < 4; ++sub) {
            double cb_arr[MAX_ASSETS16], ca_arr[MAX_ASSETS16];
            for (int i = 0; i < na; ++i) { int s = a_list[i]; cb_arr[s] = sb[s][sub]; ca_arr[s] = sa[s][sub]; }

            double fp = 0.0, um = 0.0;
            calc_float_and_margin(cb_arr, ca_arr, eff_lev, fp, um);
            cur_eq = balance + fp;
            if (um > res.max_margin_used) res.max_margin_used = um;

            if (cur_eq > peak_eq) peak_eq = cur_eq;
            double ddu = peak_eq - cur_eq;
            if (ddu > max_dd_u) max_dd_u = ddu;
            double ddp = (peak_eq > 0.0) ? (ddu / peak_eq) : 0.0;
            if (ddp > max_dd_p) max_dd_p = ddp;
            if (dd_brake_pct > 0.0) {
                if (ddp * 100.0 >= dd_brake_pct) dd_brake_on = true;
                else if (ddp * 100.0 <= dd_brake_pct * 0.5) dd_brake_on = false;
            }

            // TRUE M1 INTRADAY PORTFOLIO STOP-OUT (with Dynamic Leverage Drop!)
            if (cur_eq <= 0.0 || (um > 0.0 && cur_eq <= cfg.stopout_level * um)) {
                res.blown = 1; res.blown_ts = t_now;
                balance = 0.0; cur_eq = 0.0;
                break;
            }

            for (int e = 0; e < ne; ++e) {
                PortEngState16& x = st[e];
                const PortEngSpec16& es = cfg.eng[e];
                int s = es.asset_slot;
                if (!adv[s]) continue;
                double cb = cb_arr[s], ca = ca_arr[s];
                double hc = 0.5 * es.comm_per_lot;
                const M1Bar16& b = *bar_ptr[s];
                const M1Ctx16& cx = G_A16[s].ctx[bar_idx[s]];

                if (es.engine_type == 0) {
                    if (!x.act) continue;
                    if (x.b_lots > 0.0 || x.s_lots > 0.0) {
                        double hb = (x.b_lots > 0.0) ? (pnl_u16(cb*x.b_lots - x.b_not, cb, es.contract_size, es.is_jpy_quote) - x.b_lots*hc) : 0.0;
                        double hs = (x.s_lots > 0.0) ? (pnl_u16(x.s_not - ca*x.s_lots, ca, es.contract_size, es.is_jpy_quote) - x.s_lots*hc) : 0.0;
                        if (hb + hs - x.r_comm + x.r_swap >= x.tgt) { close_grid(e, cb, ca); continue; }
                    }

                    int g1 = 0;
                    while (x.act && ca >= x.nb_trig && x.b_lvl < 40 && ++g1 < 20) {
                        double slp = eff_slip(es.slippage_entry);
                        double fill = ((sub == 0 && ca > x.nb_trig) ? ca : x.nb_trig) + slp;
                        if (x.b_lvl == 0 && x.s_lvl == 0) {
                            if (es.tilt_mode > 0 && x.trend_dir > 0) {
                                x.r_base_lot = rlot16(x.r_base_lot * es.tilt_lot_mult);
                                x.tgt = std::max(5.0 * (x.r_base_lot / 0.01), es.target_val * pnl_u16(b.atr_d1 * x.r_base_lot, fill, es.contract_size, es.is_jpy_quote));
                            }
                            if (es.asym_tp_mode == 1 && x.trend_dir != 0) {
                                x.tgt *= (x.trend_dir > 0) ? es.asym_with_mult : es.asym_counter_mult;
                            }
                        }
                        x.b_lvl++;
                        double lot = rlot16(x.r_base_lot * std::pow(es.lot_mult, x.b_lvl - 1));
                        double c = lot * hc;
                        balance -= c; res.total_comm += c; x.r_comm += c;
                        x.b_lots += lot; x.b_not += fill * lot;
                        x.b_off += x.step * std::pow(es.step_mult, x.b_lvl - 1);
                        x.nb_trig = x.ctr + x.b_off;
                        double bp2 = pnl_u16(cb*x.b_lots - x.b_not, cb, es.contract_size, es.is_jpy_quote) - x.b_lots*hc;
                        double sp2 = (x.s_lots > 0.0) ? (pnl_u16(x.s_not - ca*x.s_lots, ca, es.contract_size, es.is_jpy_quote) - x.s_lots*hc) : 0.0;
                        if (bp2 + sp2 - x.r_comm + x.r_swap >= x.tgt) { close_grid(e, cb, ca); break; }
                    }
                    int g2 = 0;
                    while (x.act && cb <= x.ns_trig && x.s_lvl < 40 && ++g2 < 20) {
                        double slp = eff_slip(es.slippage_entry);
                        double fill = ((sub == 0 && cb < x.ns_trig) ? cb : x.ns_trig) - slp;
                        if (x.b_lvl == 0 && x.s_lvl == 0) {
                            if (es.tilt_mode > 0 && x.trend_dir < 0) {
                                x.r_base_lot = rlot16(x.r_base_lot * es.tilt_lot_mult);
                                x.tgt = std::max(5.0 * (x.r_base_lot / 0.01), es.target_val * pnl_u16(b.atr_d1 * x.r_base_lot, fill, es.contract_size, es.is_jpy_quote));
                            }
                            if (es.asym_tp_mode == 1 && x.trend_dir != 0) {
                                x.tgt *= (x.trend_dir < 0) ? es.asym_with_mult : es.asym_counter_mult;
                            }
                        }
                        x.s_lvl++;
                        double lot = rlot16(x.r_base_lot * std::pow(es.lot_mult, x.s_lvl - 1));
                        double c = lot * hc;
                        balance -= c; res.total_comm += c; x.r_comm += c;
                        x.s_lots += lot; x.s_not += fill * lot;
                        x.s_off += x.step * std::pow(es.step_mult, x.s_lvl - 1);
                        x.ns_trig = x.ctr - x.s_off;
                        double bp2 = (x.b_lots > 0.0) ? (pnl_u16(cb*x.b_lots - x.b_not, cb, es.contract_size, es.is_jpy_quote) - x.b_lots*hc) : 0.0;
                        double sp2 = pnl_u16(x.s_not - ca*x.s_lots, ca, es.contract_size, es.is_jpy_quote) - x.s_lots*hc;
                        if (bp2 + sp2 - x.r_comm + x.r_swap >= x.tgt) { close_grid(e, cb, ca); break; }
                    }
                } else {
                    // =========================================================================
                    // ENGINE TYPE 1: ORTHOGONAL CTA CRISIS-ALPHA TREND-FOLLOWING (ZERO MARTINGALE!)
                    // 20-Day Donchian Breakout + ATR Trailing Stop & 10-Day Exit
                    // =========================================================================
                    double atr = std::max(es.min_step_floor, static_cast<double>(b.atr_d1));
                    if (x.cta_dir > 0) {
                        if (cb > x.cta_peak) {
                            x.cta_peak = cb;
                            double new_sl = x.cta_peak - es.cta_sl_atr * atr;
                            if (new_sl > x.cta_sl) x.cta_sl = new_sl;
                        }
                        double exit_lvl = x.cta_sl;
                        if (es.cta_use_d10_exit > 0.5 && es.cta_use_d10_exit < 2.0 && cx.d10_lo > exit_lvl) exit_lvl = cx.d10_lo;
                        if (cb <= exit_lvl) {
                            double px = (sub == 0 && cb < exit_lvl) ? cb : exit_lvl;
                            close_cta(e, px, b.day_idx);
                        }
                    } else if (x.cta_dir < 0) {
                        if (ca < x.cta_peak) {
                            x.cta_peak = ca;
                            double new_sl = x.cta_peak + es.cta_sl_atr * atr;
                            if (new_sl < x.cta_sl) x.cta_sl = new_sl;
                        }
                        double exit_lvl = x.cta_sl;
                        if (es.cta_use_d10_exit > 0.5 && es.cta_use_d10_exit < 2.0 && cx.d10_hi < exit_lvl) exit_lvl = cx.d10_hi;
                        if (ca >= exit_lvl) {
                            double px = (sub == 0 && ca > exit_lvl) ? ca : exit_lvl;
                            close_cta(e, px, b.day_idx);
                        }
                    } else if (b.day_idx > x.cta_last_exit_day && b.utc_hour >= 1 && b.utc_hour < 20) {
                        // Flat: check 20-day Donchian breakout (once per day max, avoid rollover)
                        double sl_dist = es.cta_sl_atr * atr;
                        double eff_eq = std::min(balance, cur_eq);
                        double risk_usd = (cfg.comp_unit_usd > 0.0) ? (eff_eq * es.cta_risk_pct) : (cfg.initial_balance * es.cta_risk_pct);
                        double risk_per_1lot = pnl_u16(sl_dist, 0.5*(cb+ca), es.contract_size, es.is_jpy_quote);
                        if (risk_per_1lot > 1e-6 && risk_usd > 0.0) {
                            double maxl = es.cta_max_lot > 0.0 ? es.cta_max_lot : 5.0;
                            double ch_hi = (es.cta_use_d10_exit >= 50.0) ? cx.d55_hi : ((es.cta_use_d10_exit >= 35.0) ? cx.d40_hi : cx.d20_hi);
                            double ch_lo = (es.cta_use_d10_exit >= 50.0) ? cx.d55_lo : ((es.cta_use_d10_exit >= 35.0) ? cx.d40_lo : cx.d20_lo);
                            if (ca > ch_hi && ch_hi > ch_lo) {
                                double lot = rlot16(risk_usd / risk_per_1lot, maxl);
                                double slp = eff_slip(es.slippage_entry);
                                double fill = ((sub == 0 && ca > ch_hi) ? ca : ch_hi) + slp;
                                double c = lot * hc;
                                balance -= c; res.total_comm += c;
                                x.cta_dir = 1; x.cta_lot = lot; x.cta_entry = fill;
                                x.cta_peak = fill; x.cta_sl = fill - sl_dist;
                                x.r_comm = c; x.r_swap = 0.0;
                            } else if (cb < ch_lo && ch_hi > ch_lo) {
                                double lot = rlot16(risk_usd / risk_per_1lot, maxl);
                                double slp = eff_slip(es.slippage_entry);
                                double fill = ((sub == 0 && cb < ch_lo) ? cb : ch_lo) - slp;
                                double c = lot * hc;
                                balance -= c; res.total_comm += c;
                                x.cta_dir = -1; x.cta_lot = lot; x.cta_entry = fill;
                                x.cta_peak = fill; x.cta_sl = fill + sl_dist;
                                x.r_comm = c; x.r_swap = 0.0;
                            }
                        }
                    }
                }
            }
        }
        if (res.blown) break;
        for (int i = 0; i < na; ++i) { int s = a_list[i]; if (adv[s]) { last_b[s] = bar_ptr[s]->bc; last_a[s] = bar_ptr[s]->ac; } }
    }

    if (!res.blown) {
        double fp = 0.0, um = 0.0;
        calc_float_and_margin(last_b, last_a, cfg.leverage, fp, um);
        cur_eq = std::max(0.0, balance + fp);
    }
    daily_wealth.push_back(cur_eq + vault_usd);

    double d_pk = cfg.initial_balance, d_mdd = 0.0;
    std::vector<double> dret;
    dret.reserve(daily_wealth.size());
    double prev_w = cfg.initial_balance;
    for (double w : daily_wealth) {
        if (w > d_pk) d_pk = w;
        if (d_pk > 0.0) d_mdd = std::max(d_mdd, (d_pk - w) / d_pk * 100.0);
        if (prev_w > 1e-6) dret.push_back((w - prev_w) / prev_w);
        prev_w = w;
    }
    double sh = 0.0;
    if (dret.size() > 30) {
        double mean = 0.0; for (double r : dret) mean += r; mean /= dret.size();
        double var = 0.0; for (double r : dret) { double d = r - mean; var += d*d; }
        double sd = std::sqrt(var / dret.size());
        if (sd > 1e-12) sh = (mean / sd) * std::sqrt(252.0);
    }

    if (out_daily_wealth && max_daily_pts > 0) {
        int32_t np = std::min(max_daily_pts, static_cast<int32_t>(daily_wealth.size()));
        std::memcpy(out_daily_wealth, daily_wealth.data(), sizeof(double) * np);
        res.n_daily_pts = np;
    }

    double yrs = static_cast<double>(t_last - t_first) / (365.25 * 86400.0);
    double tot_w = cur_eq + vault_usd;
    double cagr = (tot_w > 0.0 && yrs > 0.05) ? ((std::pow(tot_w / cfg.initial_balance, 1.0 / yrs) - 1.0) * 100.0) : -100.0;

    res.final_live_equity = cur_eq;
    res.vault_banked_usd = vault_usd;
    res.total_wealth_usd = tot_w;
    res.cagr_total_pct = cagr;
    res.m1_max_dd_pct = res.blown ? 100.0 : (max_dd_p * 100.0);
    res.m1_max_dd_usd = max_dd_u;
    res.daily_max_dd_pct = d_mdd;
    res.calmar_m1 = (!res.blown && res.m1_max_dd_pct > 0.01) ? (cagr / res.m1_max_dd_pct) : -99.0;
    res.daily_sharpe = sh;
    *out_res = res;
}

} // extern "C"
