#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <vector>
#include <memory>

struct alignas(64) M1Bar {
    float bo, bh, bl, bc;
    float ao, ah, al, ac;
    float atr_d1, atr_h1;
    int32_t day_idx;
    int32_t ts_rel; // relative to asset ts0
    uint8_t is_rollover;
    uint8_t utc_hour;
    uint8_t utc_wd;
    uint8_t _p;
};

struct M1Ctx {
    float hi[4]; // 0=24h, 1=36h, 2=48h, 3=72h
    float lo[4];
    float ema20;
};

struct AssetStore {
    int64_t n_bars = 0;
    int64_t ts0 = 0;
    double median_spread = 0.0;
    std::vector<int64_t> ts_sec;
    std::vector<M1Bar> bars;
    std::vector<M1Ctx> ctx;
};

static constexpr int MAX_ASSETS = 10;
static constexpr int MAX_ENGINES = 12;
static AssetStore G_ASSETS[MAX_ASSETS];

extern "C" {

int load_asset_s15b(int slot, const char* path, double spread_mult) {
    if (slot < 0 || slot >= MAX_ASSETS) return -9;
    FILE* f = std::fopen(path, "rb");
    if (!f) return -1;
    int64_t hdr[3];
    if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    AssetStore& A = G_ASSETS[slot];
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

    double ring_hi[128], ring_lo[128];
    int ring_len = 0, ring_pos = 0;
    const int don_lens[4] = {24, 36, 48, 72};

    int64_t cur_hb = A.ts_sec[0] / 3600;
    double h_hi = 0.5*(bh[0]+ah[0]), h_lo = 0.5*(bl[0]+al[0]), h_cl = 0.5*(bc[0]+ac[0]);
    double prev_h_cl = 0.5*(bo[0]+ao[0]), h_atr = h_hi - h_lo;
    int h_cnt = 0;

    int32_t cur_d = day_idx[0];
    double d_cl = h_cl, ema20 = d_cl;
    const double a20 = 2.0 / 21.0;

    float cur_hi[4], cur_lo[4];
    for (int k = 0; k < 4; ++k) { cur_hi[k] = static_cast<float>(h_hi); cur_lo[k] = static_cast<float>(h_lo); }

    std::vector<double> sp_sample;
    sp_sample.reserve(n / 60 + 10);

    for (size_t i = 0; i < n; ++i) {
        if (i % 60 == 0) sp_sample.push_back(ao[i] - bo[i]);
        double mh = 0.5*(bh[i]+ah[i]), ml = 0.5*(bl[i]+al[i]), mc = 0.5*(bc[i]+ac[i]);
        if (day_idx[i] != cur_d) {
            ema20 += a20 * (d_cl - ema20);
            cur_d = day_idx[i];
        }
        d_cl = mc;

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

        M1Bar& b = A.bars[i];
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

        M1Ctx& c = A.ctx[i];
        for (int k = 0; k < 4; ++k) { c.hi[k] = cur_hi[k]; c.lo[k] = cur_lo[k]; }
        c.ema20 = static_cast<float>(ema20);
    }

    std::nth_element(sp_sample.begin(), sp_sample.begin() + sp_sample.size() / 2, sp_sample.end());
    A.median_spread = std::max(1e-7, sp_sample[sp_sample.size() / 2]);
    return 0;
}

struct PortEngSpec {
    int32_t asset_slot;        // 0..MAX_ASSETS-1
    int32_t anchor_mode;       // 0=Classic ATR, 1=Don24h, 2=Don36h, 3=Don48h, 4=Don72h
    int32_t step_from_channel;
    int32_t first_half;
    int32_t tilt_mode;         // 0=Off, 1=EMA20
    int32_t is_jpy_quote;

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
};

struct PortConfig {
    int32_t n_engines;
    int32_t session_start_h;
    int32_t session_end_h;
    int32_t _pad;

    int64_t start_ts;          // Unix timestamp to begin simulation
    double initial_balance;
    double leverage;
    double stopout_level;
    double max_spread_mult;
    double max_h1_d1_ratio;

    double comp_unit_usd;      // 0 = Static fixed lot, else floor(min(bal,eq) / comp_unit_usd)
    double max_comp_mult;      // e.g. 25.0 liquidity cap
    double heat_shield_dd_pct; // 0 = Off, else pause new rounds across ALL assets if live DD >= threshold
    double skim_pct;           // 0 = Off, else every 90 days bank skim_pct of new realized profits above HWM into Vault!

    PortEngSpec eng[MAX_ENGINES];
};

struct PortResult {
    int32_t blown;
    int32_t rounds_closed;
    int32_t heat_triggers;
    int32_t skim_events;
    int64_t blown_ts;
    double final_live_equity;
    double vault_banked_usd;
    double total_wealth_usd;   // final_live_equity + vault_banked_usd
    double cagr_total_pct;     // CAGR of total_wealth_usd
    double m1_max_dd_pct;      // TRUE M1 INTRADAY PORTFOLIO MAX DD!
    double m1_max_dd_usd;
    double daily_max_dd_pct;
    double calmar_m1;
    double daily_sharpe;
    double max_margin_used;
    double total_comm;
    double total_swap;
};

struct PortEngState {
    bool act = false;
    double ctr = 0.0, step = 0.0, tgt = 0.0, r_base_lot = 0.01;
    int32_t b_lvl = 0, s_lvl = 0, trend_dir = 0;
    double b_lots = 0.0, s_lots = 0.0, b_not = 0.0, s_not = 0.0, r_swap = 0.0, r_comm = 0.0;
    double nb_trig = 1e18, ns_trig = -1e18, b_off = 0.0, s_off = 0.0;
};

static inline double rlot(double x) {
    double r = std::floor(x * 100.0 + 0.5) * 0.01;
    return std::max(0.01, std::min(100.0, r));
}
static inline double pnl_u(double dl, double px, double cs, int jpy) { return jpy ? (dl * cs / px) : (dl * cs); }
static inline double mrg_u(double l, double px, double cs, double lev, int jpy) { return jpy ? (l * cs / lev) : (l * cs * px / lev); }

void run_true_m1_portfolio(const PortConfig* pcfg, PortResult* out_res) {
    const PortConfig& cfg = *pcfg;
    PortResult res;
    std::memset(&res, 0, sizeof(res));
    const int ne = std::max(1, std::min(MAX_ENGINES, cfg.n_engines));

    // Identify unique active asset slots
    bool used_a[MAX_ASSETS] = {false};
    int a_list[MAX_ASSETS], na = 0;
    for (int e = 0; e < ne; ++e) {
        int s = cfg.eng[e].asset_slot;
        if (s >= 0 && s < MAX_ASSETS && !used_a[s]) {
            used_a[s] = true;
            a_list[na++] = s;
        }
    }

    size_t pos[MAX_ASSETS] = {0};
    double last_b[MAX_ASSETS] = {0}, last_a[MAX_ASSETS] = {0};
    int64_t t_start = cfg.start_ts;
    for (int i = 0; i < na; ++i) {
        int s = a_list[i];
        const AssetStore& A = G_ASSETS[s];
        auto it = std::lower_bound(A.ts_sec.begin(), A.ts_sec.end(), t_start);
        pos[s] = static_cast<size_t>(it - A.ts_sec.begin());
        if (pos[s] < static_cast<size_t>(A.n_bars)) {
            last_b[s] = A.bars[pos[s]].bo;
            last_a[s] = A.bars[pos[s]].ao;
        }
    }

    PortEngState st[MAX_ENGINES];
    double balance = cfg.initial_balance;
    double cur_eq = cfg.initial_balance;
    double peak_eq = cfg.initial_balance;
    double max_dd_u = 0.0, max_dd_p = 0.0;
    double vault_usd = 0.0;
    double skim_hwm = cfg.initial_balance;
    int64_t last_skim_ts = t_start;
    bool heat_paused = false;

    std::vector<double> daily_wealth;
    daily_wealth.reserve(4000);
    int64_t cur_utc_day = t_start / 86400;
    int64_t t_first = 0, t_last = t_start;

    auto calc_float_and_margin = [&](const double cur_b[MAX_ASSETS], const double cur_a[MAX_ASSETS], double& out_fp, double& out_mrg) {
        out_fp = 0.0;
        double a_b[MAX_ASSETS] = {0}, a_s[MAX_ASSETS] = {0};
        for (int e = 0; e < ne; ++e) {
            const PortEngState& x = st[e];
            if (!x.act) continue;
            const PortEngSpec& es = cfg.eng[e];
            int s = es.asset_slot;
            double cb = cur_b[s], ca = cur_a[s];
            double hc = 0.5 * es.comm_per_lot;
            if (x.b_lots > 0.0) { out_fp += pnl_u(cb*x.b_lots - x.b_not, cb, es.contract_size, es.is_jpy_quote) - x.b_lots*hc; a_b[s] += x.b_lots; }
            if (x.s_lots > 0.0) { out_fp += pnl_u(x.s_not - ca*x.s_lots, ca, es.contract_size, es.is_jpy_quote) - x.s_lots*hc; a_s[s] += x.s_lots; }
        }
        out_mrg = 0.0;
        for (int i = 0; i < na; ++i) {
            int s = a_list[i];
            double mx_l = std::max(a_b[s], a_s[s]);
            if (mx_l > 0.0) {
                // Find an engine spec for this asset to get contract_size & is_jpy_quote
                for (int e = 0; e < ne; ++e) {
                    if (cfg.eng[e].asset_slot == s) {
                        out_mrg += mrg_u(mx_l, 0.5*(cur_b[s]+cur_a[s]), cfg.eng[e].contract_size, cfg.leverage, cfg.eng[e].is_jpy_quote);
                        break;
                    }
                }
            }
        }
    };

    auto close_e = [&](int e, double cb, double ca) {
        PortEngState& x = st[e];
        const PortEngSpec& es = cfg.eng[e];
        double hc = 0.5 * es.comm_per_lot;
        double ecb = cb - es.slippage_close, eca = ca + es.slippage_close;
        double bp = (x.b_lots > 0.0) ? pnl_u(ecb*x.b_lots - x.b_not, ecb, es.contract_size, es.is_jpy_quote) : 0.0;
        double sp = (x.s_lots > 0.0) ? pnl_u(x.s_not - eca*x.s_lots, eca, es.contract_size, es.is_jpy_quote) : 0.0;
        double cc = (x.b_lots + x.s_lots) * hc;
        double realized = bp + sp - cc;
        double rnet = realized - x.r_comm + x.r_swap;
        double slip_d = pnl_u(es.slippage_close * (x.b_lots + x.s_lots), 0.5*(cb+ca), es.contract_size, es.is_jpy_quote);
        double cap = x.tgt - slip_d;
        if (rnet > cap) realized -= (rnet - cap);
        balance += realized;
        res.total_comm += cc;
        res.rounds_closed++;
        x.act = false;
        x.b_lvl = 0; x.s_lvl = 0; x.b_lots = 0.0; x.s_lots = 0.0; x.b_not = 0.0; x.s_not = 0.0;
        x.r_swap = 0.0; x.r_comm = 0.0;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = a_list[i];
            if (pos[s] < static_cast<size_t>(G_ASSETS[s].n_bars)) {
                int64_t ts = G_ASSETS[s].ts_sec[pos[s]];
                if (ts < t_now) t_now = ts;
            }
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_utc_day = t_now / 86400; last_skim_ts = t_now; }
        t_last = t_now;

        // Daily close snapshot + Quarterly Profit Vault Skimming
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

        // Identify which assets advance at t_now
        bool adv[MAX_ASSETS] = {false};
        const M1Bar* bar_ptr[MAX_ASSETS] = {nullptr};
        size_t bar_idx[MAX_ASSETS] = {0};
        for (int i = 0; i < na; ++i) {
            int s = a_list[i];
            if (pos[s] < static_cast<size_t>(G_ASSETS[s].n_bars) && G_ASSETS[s].ts_sec[pos[s]] == t_now) {
                adv[s] = true;
                bar_idx[s] = pos[s];
                bar_ptr[s] = &G_ASSETS[s].bars[pos[s]];
                pos[s]++;
            }
        }

        // Rollover Swap & New Round Opens for advancing assets
        for (int e = 0; e < ne; ++e) {
            const PortEngSpec& es = cfg.eng[e];
            int s = es.asset_slot;
            if (!adv[s]) continue;
            const M1Bar& b = *bar_ptr[s];
            PortEngState& x = st[e];

            if (__builtin_expect(b.is_rollover > 0, 0) && x.act && (x.b_lots > 0.0 || x.s_lots > 0.0)) {
                double mo = 0.5*(b.bo + b.ao);
                double sw = 0.0;
                if (x.b_lots > 0.0 && es.swap_long_annual != 0.0)
                    sw -= (es.is_jpy_quote ? x.b_lots*es.contract_size : x.b_lots*es.contract_size*mo) * (es.swap_long_annual/365.0) * b.is_rollover;
                if (x.s_lots > 0.0 && es.swap_short_annual != 0.0)
                    sw -= (es.is_jpy_quote ? x.s_lots*es.contract_size : x.s_lots*es.contract_size*mo) * (es.swap_short_annual/365.0) * b.is_rollover;
                balance += sw; res.total_swap += sw; x.r_swap += sw;
            }

            if (!x.act && !heat_paused) {
                bool env_ok = true;
                if (cfg.session_start_h >= 0 && cfg.session_end_h >= 0) {
                    int h = b.utc_hour;
                    if (h < cfg.session_start_h || h >= cfg.session_end_h) env_ok = false;
                }
                if (env_ok && cfg.max_spread_mult > 0.0 && (b.ao - b.bo) > cfg.max_spread_mult * G_ASSETS[s].median_spread) env_ok = false;
                if (env_ok && cfg.max_h1_d1_ratio > 0.0 && b.atr_d1 > 0.0f && (b.atr_h1 / b.atr_d1) > cfg.max_h1_d1_ratio) env_ok = false;

                if (env_ok) {
                    double mid = 0.5*(b.bo + b.ao);
                    double eff_eq = std::min(balance, cur_eq);
                    double cm = (cfg.comp_unit_usd > 0.0) ? std::min(cfg.max_comp_mult, std::max(1.0, std::floor(eff_eq / cfg.comp_unit_usd))) : 1.0;
                    x.r_base_lot = rlot(es.base_lot * cm);
                    x.step = std::max(es.min_step_floor, b.atr_d1 * es.step_val);
                    x.ctr = mid;
                    const M1Ctx& cx = G_ASSETS[s].ctx[bar_idx[s]];
                    x.trend_dir = (es.tilt_mode == 1) ? ((mid >= cx.ema20) ? 1 : -1) : 0;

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
                    double atr_u = pnl_u(b.atr_d1 * x.r_base_lot, mid, es.contract_size, es.is_jpy_quote);
                    x.tgt = std::max(5.0 * (x.r_base_lot / 0.01), es.target_val * atr_u);
                    x.act = true;
                    x.b_lvl = 0; x.s_lvl = 0; x.b_lots = 0.0; x.s_lots = 0.0; x.b_not = 0.0; x.s_not = 0.0;
                    x.r_swap = 0.0; x.r_comm = 0.0;
                    x.b_off = bf; x.s_off = sf;
                    x.nb_trig = x.ctr + bf; x.ns_trig = x.ctr - sf;
                }
            }
        }

        // Fast skip check: if NO engine has open positions AND NO advancing engine can trigger on this bar
        bool any_work = false;
        for (int e = 0; e < ne; ++e) {
            const PortEngState& x = st[e];
            if (!x.act) continue;
            int s = cfg.eng[e].asset_slot;
            if (x.b_lots > 0.0 || x.s_lots > 0.0) { any_work = true; break; }
            if (adv[s] && (bar_ptr[s]->ah >= x.nb_trig || bar_ptr[s]->bl <= x.ns_trig)) { any_work = true; break; }
        }
        if (!any_work) {
            for (int i = 0; i < na; ++i) { int s = a_list[i]; if (adv[s]) { last_b[s] = bar_ptr[s]->bc; last_a[s] = bar_ptr[s]->ac; } }
            cur_eq = balance;
            continue;
        }

        // Prepare 4 OHLC sub-steps across all active assets simultaneously!
        double sb[MAX_ASSETS][4], sa[MAX_ASSETS][4];
        for (int i = 0; i < na; ++i) {
            int s = a_list[i];
            if (adv[s]) {
                const M1Bar& b = *bar_ptr[s];
                bool bull = (b.bc >= b.bo);
                sb[s][0] = b.bo; sb[s][1] = bull ? b.bl : b.bh; sb[s][2] = bull ? b.bh : b.bl; sb[s][3] = b.bc;
                sa[s][0] = b.ao; sa[s][1] = bull ? b.al : b.ah; sa[s][2] = bull ? b.ah : b.al; sa[s][3] = b.ac;
            } else {
                for (int k = 0; k < 4; ++k) { sb[s][k] = last_b[s]; sa[s][k] = last_a[s]; }
            }
        }

        for (int sub = 0; sub < 4; ++sub) {
            double cb_arr[MAX_ASSETS], ca_arr[MAX_ASSETS];
            for (int i = 0; i < na; ++i) { int s = a_list[i]; cb_arr[s] = sb[s][sub]; ca_arr[s] = sa[s][sub]; }

            double fp = 0.0, um = 0.0;
            calc_float_and_margin(cb_arr, ca_arr, fp, um);
            cur_eq = balance + fp;
            if (um > res.max_margin_used) res.max_margin_used = um;

            if (cur_eq > peak_eq) peak_eq = cur_eq;
            double ddu = peak_eq - cur_eq;
            if (ddu > max_dd_u) max_dd_u = ddu;
            double ddp = (peak_eq > 0.0) ? (ddu / peak_eq) : 0.0;
            if (ddp > max_dd_p) max_dd_p = ddp;

            // Cross-Asset Heat Shield hysteresis!
            if (cfg.heat_shield_dd_pct > 0.0) {
                if (!heat_paused && ddp * 100.0 >= cfg.heat_shield_dd_pct) {
                    heat_paused = true;
                    res.heat_triggers++;
                } else if (heat_paused && ddp * 100.0 <= cfg.heat_shield_dd_pct * 0.5) {
                    heat_paused = false;
                }
            }

            // TRUE M1 INTRADAY PORTFOLIO STOP-OUT!
            if (cur_eq <= 0.0 || (um > 0.0 && cur_eq <= cfg.stopout_level * um)) {
                res.blown = 1; res.blown_ts = t_now;
                balance = 0.0; cur_eq = 0.0;
                break;
            }

            // Process each advancing engine
            for (int e = 0; e < ne; ++e) {
                PortEngState& x = st[e];
                const PortEngSpec& es = cfg.eng[e];
                int s = es.asset_slot;
                if (!x.act || !adv[s]) continue;
                double cb = cb_arr[s], ca = ca_arr[s];
                double hc = 0.5 * es.comm_per_lot;

                if (x.b_lots > 0.0 || x.s_lots > 0.0) {
                    double hb = (x.b_lots > 0.0) ? (pnl_u(cb*x.b_lots - x.b_not, cb, es.contract_size, es.is_jpy_quote) - x.b_lots*hc) : 0.0;
                    double hs = (x.s_lots > 0.0) ? (pnl_u(x.s_not - ca*x.s_lots, ca, es.contract_size, es.is_jpy_quote) - x.s_lots*hc) : 0.0;
                    if (hb + hs - x.r_comm + x.r_swap >= x.tgt) { close_e(e, cb, ca); continue; }
                }

                int g1 = 0;
                while (x.act && ca >= x.nb_trig && x.b_lvl < 40 && ++g1 < 20) {
                    double fill = ((sub == 0 && ca > x.nb_trig) ? ca : x.nb_trig) + es.slippage_entry;
                    if (x.b_lvl == 0 && x.s_lvl == 0 && es.tilt_mode > 0 && x.trend_dir > 0) {
                        x.r_base_lot = rlot(x.r_base_lot * es.tilt_lot_mult);
                        x.tgt = std::max(5.0 * (x.r_base_lot / 0.01), es.target_val * pnl_u(bar_ptr[s]->atr_d1 * x.r_base_lot, fill, es.contract_size, es.is_jpy_quote));
                    }
                    x.b_lvl++;
                    double lot = rlot(x.r_base_lot * std::pow(es.lot_mult, x.b_lvl - 1));
                    double c = lot * hc;
                    balance -= c; res.total_comm += c; x.r_comm += c;
                    x.b_lots += lot; x.b_not += fill * lot;
                    x.b_off += x.step * std::pow(es.step_mult, x.b_lvl - 1);
                    x.nb_trig = x.ctr + x.b_off;
                    double bp2 = pnl_u(cb*x.b_lots - x.b_not, cb, es.contract_size, es.is_jpy_quote) - x.b_lots*hc;
                    double sp2 = (x.s_lots > 0.0) ? (pnl_u(x.s_not - ca*x.s_lots, ca, es.contract_size, es.is_jpy_quote) - x.s_lots*hc) : 0.0;
                    if (bp2 + sp2 - x.r_comm + x.r_swap >= x.tgt) { close_e(e, cb, ca); break; }
                }
                int g2 = 0;
                while (x.act && cb <= x.ns_trig && x.s_lvl < 40 && ++g2 < 20) {
                    double fill = ((sub == 0 && cb < x.ns_trig) ? cb : x.ns_trig) - es.slippage_entry;
                    if (x.b_lvl == 0 && x.s_lvl == 0 && es.tilt_mode > 0 && x.trend_dir < 0) {
                        x.r_base_lot = rlot(x.r_base_lot * es.tilt_lot_mult);
                        x.tgt = std::max(5.0 * (x.r_base_lot / 0.01), es.target_val * pnl_u(bar_ptr[s]->atr_d1 * x.r_base_lot, fill, es.contract_size, es.is_jpy_quote));
                    }
                    x.s_lvl++;
                    double lot = rlot(x.r_base_lot * std::pow(es.lot_mult, x.s_lvl - 1));
                    double c = lot * hc;
                    balance -= c; res.total_comm += c; x.r_comm += c;
                    x.s_lots += lot; x.s_not += fill * lot;
                    x.s_off += x.step * std::pow(es.step_mult, x.s_lvl - 1);
                    x.ns_trig = x.ctr - x.s_off;
                    double bp2 = (x.b_lots > 0.0) ? (pnl_u(cb*x.b_lots - x.b_not, cb, es.contract_size, es.is_jpy_quote) - x.b_lots*hc) : 0.0;
                    double sp2 = pnl_u(x.s_not - ca*x.s_lots, ca, es.contract_size, es.is_jpy_quote) - x.s_lots*hc;
                    if (bp2 + sp2 - x.r_comm + x.r_swap >= x.tgt) { close_e(e, cb, ca); break; }
                }
            }
        }
        if (res.blown) break;
        for (int i = 0; i < na; ++i) { int s = a_list[i]; if (adv[s]) { last_b[s] = bar_ptr[s]->bc; last_a[s] = bar_ptr[s]->ac; } }
    }

    // Final mark-to-market
    if (!res.blown) {
        double fp = 0.0, um = 0.0;
        calc_float_and_margin(last_b, last_a, fp, um);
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
