// stage27a_turtle_exit_and_cashflow.cpp — Stage 27 Final Research Seal (Tracks 1 & 2)
// 100% causal M1 Bid/Ask, real slippage + $7 comm + rollover swap (incl. Wed triple swap).
// Covers:
//   (1A) Classic Turtle System 2 Channel Exit (20D/25D/30D) vs 3.0 ATR Trail vs Hybrid Tighter(Trail, Channel)
//   (1B) Year-by-Year FTMO Challenge Stress (2018..2025) & Dual-Speed 55D->30D + -1.5%->0.40x Shield Combo
//   (2)  3-Year Monthly Cashflow & Dry-Spell Simulator (36-month vector per path) for 1-Acc & Diversified 4-Acc ($400k) Desks

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <omp.h>

static constexpr int MAX_A27 = 4;

struct Bar27 {
    float bo, bh, bl, bc, ao, ah, al, ac, atr_d1;
    int32_t day_idx;
    uint8_t is_roll, utc_h, utc_wd, _p;
};

struct Asset27 {
    int64_t n_bars = 0;
    double cs = 100.0, ms = 1.0, se = 0.25, sc = 0.12, comm = 7.0, swl = 0.045, sws = 0.005;
    std::vector<int64_t> ts;
    std::vector<Bar27> bars;
    std::vector<float> d_hi, d_lo;
    std::vector<int32_t> bar_d_pos;
};

static Asset27 G27[MAX_A27];

static inline double rlot27(double x, double mx = 50.0) {
    return std::max(0.01, std::min(mx, std::floor(x * 100.0 + 0.5) * 0.01));
}

static inline void get_dch27(const Asset27& A, int32_t dpos, int L, double& oh, double& ol) {
    if (dpos < 0 || L <= 0) { oh = 1e18; ol = -1e18; return; }
    int st = std::max(0, dpos - L + 1);
    float mx = -1e18f, mn = 1e18f;
    for (int j = st; j <= dpos; ++j) {
        if (A.d_hi[j] > mx) mx = A.d_hi[j];
        if (A.d_lo[j] < mn) mn = A.d_lo[j];
    }
    oh = mx; ol = mn;
}

extern "C" {

int load_s27(int slot, const char* path, double cs, double ms, double se, double sc, double cm, double swl, double sws) {
    if (slot < 0 || slot >= MAX_A27) return -9;
    FILE* f = std::fopen(path, "rb");
    if (!f) return -1;
    int64_t hdr[3];
    if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    Asset27& A = G27[slot];
    A.n_bars = hdr[0]; A.cs = cs; A.ms = ms; A.se = se; A.sc = sc; A.comm = cm; A.swl = swl; A.sws = sws;
    A.ts.resize(n);
    std::vector<int32_t> di(n), ir(n);
    std::vector<double> bo(n), bh(n), bl(n), bc(n), ao(n), ah(n), al(n), ac(n), ad1(n), ah1(n);
    bool ok = true;
    ok &= (std::fread(A.ts.data(), sizeof(int64_t), n, f) == n);
    ok &= (std::fread(di.data(), sizeof(int32_t), n, f) == n);
    ok &= (std::fread(ir.data(), sizeof(int32_t), n, f) == n);
    ok &= (std::fread(bo.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(bh.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(bl.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(bc.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(ao.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(ah.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(al.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(ac.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(ad1.data(), sizeof(double), n, f) == n);
    ok &= (std::fread(ah1.data(), sizeof(double), n, f) == n);
    std::fclose(f);
    if (!ok) return -3;

    A.bars.resize(n);
    A.bar_d_pos.resize(n);
    A.d_hi.clear(); A.d_lo.clear();
    A.d_hi.reserve(4000); A.d_lo.reserve(4000);

    int32_t cd = di[0];
    double dhi = 0.5 * (bh[0] + ah[0]), dlo = 0.5 * (bl[0] + al[0]);
    for (size_t i = 0; i < n; ++i) {
        double mh = 0.5 * (bh[i] + ah[i]), ml = 0.5 * (bl[i] + al[i]);
        if (di[i] != cd) {
            A.d_hi.push_back(static_cast<float>(dhi));
            A.d_lo.push_back(static_cast<float>(dlo));
            cd = di[i]; dhi = mh; dlo = ml;
        } else {
            if (mh > dhi) dhi = mh;
            if (ml < dlo) dlo = ml;
        }
        Bar27& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]);
        b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]);
        b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(ad1[i]);
        b.day_idx = di[i];
        b.is_roll = static_cast<uint8_t>(ir[i]);
        b.utc_h = static_cast<uint8_t>((A.ts[i] % 86400) / 3600);
        b.utc_wd = static_cast<uint8_t>(((A.ts[i] / 86400) + 3) % 7);
        A.bar_d_pos[i] = static_cast<int32_t>(A.d_hi.size()) - 1;
    }
    return 0;
}

// ============================================================================
// PART 1: Full 10Y Portfolio & Challenge with Optional Classic Turtle Channel Exit
// exit_mode: 0 = Pure ATR Trail (default), 1 = Classic Turtle (Hard init_sl + Donchian exit_don_days),
//            2 = Hybrid Tighter(ATR Trail, Donchian exit_don_days)
// ============================================================================
struct Cfg27 {
    int32_t n_assets;
    int32_t slots[MAX_A27];
    double  risks[MAX_A27];
    int32_t don_days;
    int32_t hm_don_days;    // Dual-Speed HM Donchian (0=same)
    int32_t exit_mode;      // 0=ATR Trail, 1=Turtle Channel Exit + Hard Init SL, 2=Hybrid Tighter(Trail, Channel)
    int32_t exit_don_days;  // e.g. 20, 25, 30
    int32_t pyr_max;
    int32_t _pad;
    double  trail_atr;
    double  pyr_step_atr;
    double  pyr_scale;
    double  hm_up_pct;
    double  hm_up_mult;
    double  hm_dn_pct;
    double  hm_dn_mult;
    double  tgt_pct;
    double  max_days;
    double  daily_cap_pct;
};

struct PortRes27 {
    double cagr_pct, max_dd_pct, sharpe, wf_h1, wf_h2, pf, total_swap_usd, avg_hold_days;
    int32_t trades, _pad;
};

struct ChalRes27 {
    int32_t outcome; // 1=PASS, 2=FD, 3=FT, 0=TO
    int32_t days_used;
    double  max_dd;
};

void run_s27_portfolio(const Cfg27* cfg, int64_t split_ts, PortRes27* out) {
    std::memset(out, 0, sizeof(*out));
    int na = std::max(1, std::min(MAX_A27, cfg->n_assets));
    size_t pos[MAX_A27] = {0};
    double lb[MAX_A27] = {0}, la[MAX_A27] = {0};
    for (int i = 0; i < na; ++i) {
        int s = cfg->slots[i];
        if (G27[s].n_bars > 0) { lb[i] = G27[s].bars[0].bo; la[i] = G27[s].bars[0].ao; }
    }
    struct St { int dir = 0; double lot = 0, ent = 0, sl = 0, pk = 0; int32_t tday = -999999; int64_t ets = 0; } st[MAX_A27];
    const double init_b = 100000.0;
    double bal = init_b, eq = init_b, pk = init_b, prev_day_eq = init_b;
    double gross_w = 0.0, gross_l = 0.0, tot_swap = 0.0, tot_hold_d = 0.0;
    int32_t n_trades = 0;
    int64_t t_first = 0, t_last = 0, cur_d = -1;
    int open_cnt = 0;

    std::vector<double> d_all, d_h1, d_h2;
    d_all.reserve(4000); d_h1.reserve(2000); d_h2.reserve(2000);

    auto cls = [&](int i, double pxr, int64_t t_now) {
        const Asset27& A = G27[cfg->slots[i]]; St& x = st[i];
        double px = x.dir > 0 ? (pxr - A.sc) : (pxr + A.sc);
        double gp = x.dir > 0 ? ((px - x.ent) * x.lot * A.cs) : ((x.ent - px) * x.lot * A.cs);
        double net = gp - 0.5 * A.comm * x.lot;
        bal += net;
        double tr_net = net - 0.5 * A.comm * x.lot;
        if (tr_net >= 0) gross_w += tr_net; else gross_l -= tr_net;
        tot_hold_d += std::max(0.0, static_cast<double>(t_now - x.ets) / 86400.0);
        n_trades++;
        x.dir = 0; x.lot = x.ent = x.sl = x.pk = 0.0;
        open_cnt--;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = cfg->slots[i];
            if (pos[i] < static_cast<size_t>(G27[s].n_bars) && G27[s].ts[pos[i]] < t_now) t_now = G27[s].ts[pos[i]];
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; }
        t_last = t_now;
        int64_t nd = t_now / 86400;
        if (nd != cur_d) {
            double r = (prev_day_eq > 0) ? ((eq - prev_day_eq) / prev_day_eq) : 0.0;
            d_all.push_back(r);
            if (t_now < split_ts) d_h1.push_back(r); else d_h2.push_back(r);
            prev_day_eq = eq; cur_d = nd;
        }

        bool adv[MAX_A27] = {false}; const Bar27* bp[MAX_A27] = {nullptr}; size_t bi[MAX_A27] = {0};
        for (int i = 0; i < na; ++i) {
            int s = cfg->slots[i];
            if (pos[i] < static_cast<size_t>(G27[s].n_bars) && G27[s].ts[pos[i]] == t_now) {
                adv[i] = true; bi[i] = pos[i]; bp[i] = &G27[s].bars[pos[i]]; pos[i]++;
            }
        }

        double ch_hi[MAX_A27], ch_lo[MAX_A27], ex_hi[MAX_A27], ex_lo[MAX_A27];
        bool work = (open_cnt > 0);
        for (int i = 0; i < na; ++i) {
            ex_hi[i] = 1e18; ex_lo[i] = -1e18;
            if (!adv[i]) continue;
            const Bar27& b = *bp[i]; const Asset27& A = G27[cfg->slots[i]];
            if (b.is_roll > 0 && st[i].dir != 0) {
                double mo = 0.5 * (b.bo + b.ao);
                double sw = (st[i].lot * A.cs * mo) * ((st[i].dir > 0 ? A.swl : A.sws) / 365.0) * b.is_roll;
                bal -= sw; tot_swap += sw;
            }
            if (st[i].dir != 0 && cfg->exit_mode > 0 && cfg->exit_don_days > 0) {
                get_dch27(A, A.bar_d_pos[bi[i]], cfg->exit_don_days, ex_hi[i], ex_lo[i]);
            }
            if (st[i].dir == 0 && b.day_idx > st[i].tday && b.utc_h >= 1 && b.utc_h < 20) {
                get_dch27(A, A.bar_d_pos[bi[i]], cfg->don_days, ch_hi[i], ch_lo[i]);
                if (ch_hi[i] > ch_lo[i] && (b.ah > ch_hi[i] || b.bl < ch_lo[i])) work = true;
            } else { ch_hi[i] = 1e18; ch_lo[i] = -1e18; }
        }
        if (!work) {
            for (int i = 0; i < na; ++i) if (adv[i]) { lb[i] = bp[i]->bc; la[i] = bp[i]->ac; }
            eq = bal; continue;
        }

        double sb[MAX_A27][4], sa[MAX_A27][4];
        for (int i = 0; i < na; ++i) {
            if (adv[i]) {
                const Bar27& b = *bp[i]; bool bull = (b.bc >= b.bo);
                sb[i][0] = b.bo; sb[i][1] = bull ? b.bl : b.bh; sb[i][2] = bull ? b.bh : b.bl; sb[i][3] = b.bc;
                sa[i][0] = b.ao; sa[i][1] = bull ? b.al : b.ah; sa[i][2] = bull ? b.ah : b.al; sa[i][3] = b.ac;
            } else { for (int k = 0; k < 4; ++k) { sb[i][k] = lb[i]; sa[i][k] = la[i]; } }
        }

        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int i = 0; i < na; ++i) {
                if (st[i].dir == 0) continue;
                const Asset27& A = G27[cfg->slots[i]];
                if (st[i].dir > 0) fp += (sb[i][sub] - st[i].ent) * st[i].lot * A.cs - 0.5 * A.comm * st[i].lot;
                else fp += (st[i].ent - sa[i][sub]) * st[i].lot * A.cs - 0.5 * A.comm * st[i].lot;
            }
            eq = bal + fp;
            if (eq > pk) pk = eq;
            if (pk > 0) out->max_dd_pct = std::max(out->max_dd_pct, (pk - eq) / pk * 100.0);

            for (int i = 0; i < na; ++i) {
                if (!adv[i]) continue;
                const Bar27& b = *bp[i]; const Asset27& A = G27[cfg->slots[i]]; St& x = st[i];
                double cb = sb[i][sub], ca = sa[i][sub];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                double sld = cfg->trail_atr * atr;
                if (x.dir > 0) {
                    if (cfg->exit_mode != 1 && cb > x.pk) {
                        x.pk = cb; double nsl = x.pk - sld; if (nsl > x.sl) x.sl = nsl;
                    }
                    double eff_sl = x.sl;
                    if (cfg->exit_mode > 0 && ex_lo[i] > -1e17 && ex_lo[i] > eff_sl) eff_sl = ex_lo[i];
                    if (cb <= eff_sl) { cls(i, sub == 0 && cb < eff_sl ? cb : eff_sl, t_now); x.tday = b.day_idx; }
                } else if (x.dir < 0) {
                    if (cfg->exit_mode != 1 && ca < x.pk) {
                        x.pk = ca; double nsl = x.pk + sld; if (nsl < x.sl) x.sl = nsl;
                    }
                    double eff_sl = x.sl;
                    if (cfg->exit_mode > 0 && ex_hi[i] < 1e17 && ex_hi[i] < eff_sl) eff_sl = ex_hi[i];
                    if (ca >= eff_sl) { cls(i, sub == 0 && ca > eff_sl ? ca : eff_sl, t_now); x.tday = b.day_idx; }
                } else if (b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20 && ch_hi[i] > ch_lo[i]) {
                    double r1 = sld * A.cs;
                    if (r1 > 1e-6) {
                        if (ca > ch_hi[i]) {
                            x.lot = rlot27((eq * cfg->risks[i]) / r1, 50.0);
                            double fill = ((sub == 0 && ca > ch_hi[i]) ? ca : ch_hi[i]) + A.se;
                            x.dir = 1; x.ent = fill; x.pk = fill; x.sl = fill - sld; x.ets = t_now;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx; open_cnt++;
                        } else if (cb < ch_lo[i]) {
                            x.lot = rlot27((eq * cfg->risks[i]) / r1, 50.0);
                            double fill = ((sub == 0 && cb < ch_lo[i]) ? cb : ch_lo[i]) - A.se;
                            x.dir = -1; x.ent = fill; x.pk = fill; x.sl = fill + sld; x.ets = t_now;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx; open_cnt++;
                        }
                    }
                }
            }
        }
        for (int i = 0; i < na; ++i) if (adv[i]) { lb[i] = bp[i]->bc; la[i] = bp[i]->ac; }
    }
    auto calc_sh = [](const std::vector<double>& v) {
        if (v.size() < 20) return 0.0;
        double m = 0.0; for (double x : v) m += x; m /= v.size();
        double s2 = 0.0; for (double x : v) s2 += (x - m) * (x - m);
        double sd = std::sqrt(s2 / (v.size() - 1));
        return (sd > 1e-12) ? (m / sd * std::sqrt(252.0)) : 0.0;
    };
    double yrs = std::max(0.5, static_cast<double>(t_last - t_first) / (365.25 * 86400.0));
    out->cagr_pct = (eq > 0) ? ((std::pow(eq / init_b, 1.0 / yrs) - 1.0) * 100.0) : -100.0;
    out->sharpe = calc_sh(d_all);
    out->wf_h1 = calc_sh(d_h1);
    out->wf_h2 = calc_sh(d_h2);
    out->pf = (gross_l > 1e-6) ? (gross_w / gross_l) : 99.0;
    out->total_swap_usd = tot_swap;
    out->avg_hold_days = (n_trades > 0) ? (tot_hold_d / n_trades) : 0.0;
    out->trades = n_trades;
}

static ChalRes27 sim_chal27_one(const Cfg27& cfg, int64_t start_ts) {
    ChalRes27 res{0, 0, 0.0};
    int na = std::max(1, std::min(MAX_A27, cfg.n_assets));
    size_t pos[MAX_A27] = {0}; double lb[MAX_A27] = {0}, la[MAX_A27] = {0};
    for (int i = 0; i < na; ++i) {
        int s = cfg.slots[i];
        auto it = std::lower_bound(G27[s].ts.begin(), G27[s].ts.end(), start_ts);
        pos[i] = static_cast<size_t>(it - G27[s].ts.begin());
        if (pos[i] < static_cast<size_t>(G27[s].n_bars)) { lb[i] = G27[s].bars[pos[i]].bo; la[i] = G27[s].bars[pos[i]].ao; }
    }
    struct St { int dir = 0, units = 0; double lot = 0, avg_ent = 0, last_add = 0, sl = 0, pk = 0; int32_t tday = -999999; } st[MAX_A27];
    const double init_b = 100000.0, pass_eq = init_b * (1.0 + cfg.tgt_pct / 100.0), fail_tot = init_b * 0.90;
    double bal = init_b, eq = init_b, pk = init_b, day_eq = init_b;
    int64_t t_first = 0, cur_d = start_ts / 86400;
    bool dpaused = false;
    int open_cnt = 0;

    auto cls = [&](int i, double pxr) {
        const Asset27& A = G27[cfg.slots[i]]; St& x = st[i];
        double px = x.dir > 0 ? (pxr - A.sc) : (pxr + A.sc);
        double gp = x.dir > 0 ? ((px - x.avg_ent) * x.lot * A.cs) : ((x.avg_ent - px) * x.lot * A.cs);
        bal += gp - 0.5 * A.comm * x.lot;
        x.dir = 0; x.units = 0; x.lot = x.avg_ent = x.last_add = x.sl = x.pk = 0.0;
        open_cnt--;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = cfg.slots[i];
            if (pos[i] < static_cast<size_t>(G27[s].n_bars) && G27[s].ts[pos[i]] < t_now) t_now = G27[s].ts[pos[i]];
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; }
        double el = static_cast<double>(t_now - t_first) / 86400.0;
        if (cfg.max_days > 0 && el >= cfg.max_days) break;
        int64_t nd = t_now / 86400;
        if (nd != cur_d) { cur_d = nd; day_eq = std::max(bal, eq); dpaused = false; }

        bool adv[MAX_A27] = {false}; const Bar27* bp[MAX_A27] = {nullptr}; size_t bi[MAX_A27] = {0};
        for (int i = 0; i < na; ++i) {
            int s = cfg.slots[i];
            if (pos[i] < static_cast<size_t>(G27[s].n_bars) && G27[s].ts[pos[i]] == t_now) {
                adv[i] = true; bi[i] = pos[i]; bp[i] = &G27[s].bars[pos[i]]; pos[i]++;
            }
        }

        double ret_pre = (eq - init_b) / init_b * 100.0;
        int cur_don = (cfg.hm_don_days > 0 && cfg.hm_up_pct > 0.0 && ret_pre >= cfg.hm_up_pct) ? cfg.hm_don_days : cfg.don_days;
        double ch_hi[MAX_A27], ch_lo[MAX_A27], ex_hi[MAX_A27], ex_lo[MAX_A27];
        bool work = (open_cnt > 0);
        for (int i = 0; i < na; ++i) {
            ex_hi[i] = 1e18; ex_lo[i] = -1e18;
            if (!adv[i]) continue;
            const Bar27& b = *bp[i]; const Asset27& A = G27[cfg.slots[i]];
            if (b.is_roll > 0 && st[i].dir != 0) {
                double mo = 0.5 * (b.bo + b.ao);
                bal -= (st[i].lot * A.cs * mo) * ((st[i].dir > 0 ? A.swl : A.sws) / 365.0) * b.is_roll;
            }
            if (st[i].dir != 0 && cfg.exit_mode > 0 && cfg.exit_don_days > 0) {
                get_dch27(A, A.bar_d_pos[bi[i]], cfg.exit_don_days, ex_hi[i], ex_lo[i]);
            }
            if (st[i].dir == 0 && !dpaused && b.day_idx > st[i].tday && b.utc_h >= 1 && b.utc_h < 20) {
                get_dch27(A, A.bar_d_pos[bi[i]], cur_don, ch_hi[i], ch_lo[i]);
                if (ch_hi[i] > ch_lo[i] && (b.ah > ch_hi[i] || b.bl < ch_lo[i])) work = true;
            } else { ch_hi[i] = 1e18; ch_lo[i] = -1e18; }
        }
        if (!work) {
            for (int i = 0; i < na; ++i) if (adv[i]) { lb[i] = bp[i]->bc; la[i] = bp[i]->ac; }
            eq = bal;
            if (eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); break; }
            continue;
        }

        double sb[MAX_A27][4], sa[MAX_A27][4];
        for (int i = 0; i < na; ++i) {
            if (adv[i]) {
                const Bar27& b = *bp[i]; bool bull = (b.bc >= b.bo);
                sb[i][0] = b.bo; sb[i][1] = bull ? b.bl : b.bh; sb[i][2] = bull ? b.bh : b.bl; sb[i][3] = b.bc;
                sa[i][0] = b.ao; sa[i][1] = bull ? b.al : b.ah; sa[i][2] = bull ? b.ah : b.al; sa[i][3] = b.ac;
            } else { for (int k = 0; k < 4; ++k) { sb[i][k] = lb[i]; sa[i][k] = la[i]; } }
        }

        bool done = false;
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int i = 0; i < na; ++i) {
                if (st[i].dir == 0) continue;
                const Asset27& A = G27[cfg.slots[i]];
                if (st[i].dir > 0) fp += (sb[i][sub] - st[i].avg_ent) * st[i].lot * A.cs - 0.5 * A.comm * st[i].lot;
                else fp += (st[i].avg_ent - sa[i][sub]) * st[i].lot * A.cs - 0.5 * A.comm * st[i].lot;
            }
            eq = bal + fp;
            if (eq > pk) pk = eq;
            if (pk > 0) res.max_dd = std::max(res.max_dd, (pk - eq) / pk * 100.0);
            double ddd = day_eq > 0 ? ((day_eq - eq) / day_eq * 100.0) : 0.0;
            if (ddd >= 5.0) { res.outcome = 2; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (eq <= fail_tot) { res.outcome = 3; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (cfg.daily_cap_pct > 0 && ddd >= cfg.daily_cap_pct) dpaused = true;

            double ret_pct = (eq - init_b) / init_b * 100.0;
            double hm_mult = 1.0;
            if (cfg.hm_up_pct > 0.0 && ret_pct >= cfg.hm_up_pct) hm_mult = cfg.hm_up_mult;
            else if (cfg.hm_dn_pct > 0.0 && ret_pct <= -cfg.hm_dn_pct) hm_mult = cfg.hm_dn_mult;

            for (int i = 0; i < na; ++i) {
                if (!adv[i]) continue;
                const Bar27& b = *bp[i]; const Asset27& A = G27[cfg.slots[i]]; St& x = st[i];
                double cb = sb[i][sub], ca = sa[i][sub];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                double sld = cfg.trail_atr * atr;

                if (x.dir > 0) {
                    if (cfg.exit_mode != 1 && cb > x.pk) { x.pk = cb; double nsl = x.pk - sld; if (nsl > x.sl) x.sl = nsl; }
                    double eff_sl = x.sl;
                    if (cfg.exit_mode > 0 && ex_lo[i] > -1e17 && ex_lo[i] > eff_sl) eff_sl = ex_lo[i];
                    if (cb <= eff_sl) { cls(i, sub == 0 && cb < eff_sl ? cb : eff_sl); x.tday = b.day_idx; }
                } else if (x.dir < 0) {
                    if (cfg.exit_mode != 1 && ca < x.pk) { x.pk = ca; double nsl = x.pk + sld; if (nsl < x.sl) x.sl = nsl; }
                    double eff_sl = x.sl;
                    if (cfg.exit_mode > 0 && ex_hi[i] < 1e17 && ex_hi[i] < eff_sl) eff_sl = ex_hi[i];
                    if (ca >= eff_sl) { cls(i, sub == 0 && ca > eff_sl ? ca : eff_sl); x.tday = b.day_idx; }
                } else if (!dpaused && b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20 && ch_hi[i] > ch_lo[i]) {
                    double r1 = sld * A.cs;
                    if (r1 > 1e-6) {
                        if (ca > ch_hi[i]) {
                            x.lot = rlot27((init_b * cfg.risks[i] * hm_mult) / r1, 25.0);
                            double fill = ((sub == 0 && ca > ch_hi[i]) ? ca : ch_hi[i]) + A.se;
                            x.dir = 1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill - sld;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx; open_cnt++;
                        } else if (cb < ch_lo[i]) {
                            x.lot = rlot27((init_b * cfg.risks[i] * hm_mult) / r1, 25.0);
                            double fill = ((sub == 0 && cb < ch_lo[i]) ? cb : ch_lo[i]) - A.se;
                            x.dir = -1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill + sld;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx; open_cnt++;
                        }
                    }
                }
            }
        }
        if (done) break;
        for (int i = 0; i < na; ++i) if (adv[i]) { lb[i] = bp[i]->bc; la[i] = bp[i]->ac; }
    }
    return res;
}

void run_s27_chal_mc(const Cfg27* cfg, const int64_t* starts, int32_t ns, ChalRes27* outs) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < ns; ++i) outs[i] = sim_chal27_one(*cfg, starts[i]);
}

// ============================================================================
// PART 2: 3-Year (36-Month) Monthly Cashflow & Dry-Spell Funded Simulator (with FTMO Scaling!)
// ============================================================================
struct CashRes27 {
    int32_t breached;
    int32_t n_payouts;
    int32_t n_scales;
    int32_t max_dry_months;
    double  total_cash_usd;
    double  final_scale_bal;
    double  monthly_cash[36]; // Exact trader cash received in month 0..35!
};

static CashRes27 sim_cash27_one(const Cfg27& cfg, int64_t start_ts, int enable_scaling) {
    CashRes27 res; std::memset(&res, 0, sizeof(res));
    int na = std::max(1, std::min(MAX_A27, cfg.n_assets));
    size_t pos[MAX_A27] = {0}; double lb[MAX_A27] = {0}, la[MAX_A27] = {0};
    for (int i = 0; i < na; ++i) {
        int s = cfg.slots[i];
        auto it = std::lower_bound(G27[s].ts.begin(), G27[s].ts.end(), start_ts);
        pos[i] = static_cast<size_t>(it - G27[s].ts.begin());
        if (pos[i] < static_cast<size_t>(G27[s].n_bars)) { lb[i] = G27[s].bars[pos[i]].bo; la[i] = G27[s].bars[pos[i]].ao; }
    }
    struct St { int dir = 0, units = 0; double lot = 0, avg_ent = 0, last_add = 0, sl = 0, pk = 0; int32_t tday = -999999; } st[MAX_A27];
    const double orig_init = 100000.0;
    double scale_bal = orig_init, bal = orig_init, eq = orig_init, pk = orig_init, day_eq = orig_init;
    double fail_tot = scale_bal * 0.90, cur_split = 0.80;
    int64_t t_first = 0, cur_d = start_ts / 86400, last_pay_ts = start_ts, last_scale_ts = start_ts;
    double cycle_gross = 0.0;
    int cycle_pays = 0, m_idx = 0, open_cnt = 0;
    bool dpaused = false;

    auto cls = [&](int i, double pxr) {
        const Asset27& A = G27[cfg.slots[i]]; St& x = st[i];
        double px = x.dir > 0 ? (pxr - A.sc) : (pxr + A.sc);
        double gp = x.dir > 0 ? ((px - x.avg_ent) * x.lot * A.cs) : ((x.avg_ent - px) * x.lot * A.cs);
        bal += gp - 0.5 * A.comm * x.lot;
        x.dir = 0; x.units = 0; x.lot = x.avg_ent = x.last_add = x.sl = x.pk = 0.0;
        open_cnt--;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = cfg.slots[i];
            if (pos[i] < static_cast<size_t>(G27[s].n_bars) && G27[s].ts[pos[i]] < t_now) t_now = G27[s].ts[pos[i]];
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; last_pay_ts = t_now; last_scale_ts = t_now; }
        double el = static_cast<double>(t_now - t_first) / 86400.0;
        if (el >= 1080.0) break; // Exactly 36 x 30-day months!

        int64_t nd = t_now / 86400;
        if (nd != cur_d) {
            cur_d = nd;
            if ((t_now - last_pay_ts) >= 30 * 86400 && m_idx < 36) {
                double safe_eq = std::min(bal, eq);
                if (safe_eq > scale_bal + 200.0) {
                    double gross_w = safe_eq - scale_bal;
                    bal -= gross_w; eq -= gross_w;
                    pk = std::max(eq, pk - gross_w);
                    double cash = gross_w * cur_split;
                    res.monthly_cash[m_idx] = cash;
                    res.total_cash_usd += cash;
                    res.n_payouts++;
                    cycle_gross += gross_w;
                    cycle_pays++;
                }
                m_idx++;
                last_pay_ts += 30 * 86400;
            }
            if (enable_scaling && (t_now - last_scale_ts) >= 120 * 86400) {
                double net_in_cycle = cycle_gross + (eq - scale_bal);
                if (net_in_cycle >= scale_bal * 0.10 && cycle_pays >= 2 && eq >= scale_bal && scale_bal < 2000000.0) {
                    double bump = orig_init * 0.25;
                    scale_bal += bump; bal += bump; eq += bump; pk += bump;
                    fail_tot = scale_bal * 0.90; cur_split = 0.90;
                    res.n_scales++; cycle_gross = 0.0; cycle_pays = 0; last_scale_ts = t_now;
                } else {
                    last_scale_ts += 30 * 86400;
                }
            }
            day_eq = std::max(bal, eq); dpaused = false;
        }

        bool adv[MAX_A27] = {false}; const Bar27* bp[MAX_A27] = {nullptr}; size_t bi[MAX_A27] = {0};
        for (int i = 0; i < na; ++i) {
            int s = cfg.slots[i];
            if (pos[i] < static_cast<size_t>(G27[s].n_bars) && G27[s].ts[pos[i]] == t_now) {
                adv[i] = true; bi[i] = pos[i]; bp[i] = &G27[s].bars[pos[i]]; pos[i]++;
            }
        }

        double ch_hi[MAX_A27], ch_lo[MAX_A27], ex_hi[MAX_A27], ex_lo[MAX_A27];
        bool work = (open_cnt > 0);
        for (int i = 0; i < na; ++i) {
            ex_hi[i] = 1e18; ex_lo[i] = -1e18;
            if (!adv[i]) continue;
            const Bar27& b = *bp[i]; const Asset27& A = G27[cfg.slots[i]];
            if (b.is_roll > 0 && st[i].dir != 0) {
                double mo = 0.5 * (b.bo + b.ao);
                bal -= (st[i].lot * A.cs * mo) * ((st[i].dir > 0 ? A.swl : A.sws) / 365.0) * b.is_roll;
            }
            if (st[i].dir != 0 && cfg.exit_mode > 0 && cfg.exit_don_days > 0) {
                get_dch27(A, A.bar_d_pos[bi[i]], cfg.exit_don_days, ex_hi[i], ex_lo[i]);
            }
            if (st[i].dir == 0 && !dpaused && b.day_idx > st[i].tday && b.utc_h >= 1 && b.utc_h < 20) {
                get_dch27(A, A.bar_d_pos[bi[i]], cfg.don_days, ch_hi[i], ch_lo[i]);
                if (ch_hi[i] > ch_lo[i] && (b.ah > ch_hi[i] || b.bl < ch_lo[i])) work = true;
            } else { ch_hi[i] = 1e18; ch_lo[i] = -1e18; }
        }
        if (!work) {
            for (int i = 0; i < na; ++i) if (adv[i]) { lb[i] = bp[i]->bc; la[i] = bp[i]->ac; }
            eq = bal; continue;
        }

        double sb[MAX_A27][4], sa[MAX_A27][4];
        for (int i = 0; i < na; ++i) {
            if (adv[i]) {
                const Bar27& b = *bp[i]; bool bull = (b.bc >= b.bo);
                sb[i][0] = b.bo; sb[i][1] = bull ? b.bl : b.bh; sb[i][2] = bull ? b.bh : b.bl; sb[i][3] = b.bc;
                sa[i][0] = b.ao; sa[i][1] = bull ? b.al : b.ah; sa[i][2] = bull ? b.ah : b.al; sa[i][3] = b.ac;
            } else { for (int k = 0; k < 4; ++k) { sb[i][k] = lb[i]; sa[i][k] = la[i]; } }
        }

        bool done = false;
        double max_lot = 25.0 * (scale_bal / orig_init);
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int i = 0; i < na; ++i) {
                if (st[i].dir == 0) continue;
                const Asset27& A = G27[cfg.slots[i]];
                if (st[i].dir > 0) fp += (sb[i][sub] - st[i].avg_ent) * st[i].lot * A.cs - 0.5 * A.comm * st[i].lot;
                else fp += (st[i].avg_ent - sa[i][sub]) * st[i].lot * A.cs - 0.5 * A.comm * st[i].lot;
            }
            eq = bal + fp;
            if (eq > pk) pk = eq;
            double ddd = day_eq > 0 ? ((day_eq - eq) / day_eq * 100.0) : 0.0;
            if (ddd >= 5.0) { res.breached = 2; done = true; break; }
            if (eq <= fail_tot) { res.breached = 3; done = true; break; }
            if (cfg.daily_cap_pct > 0 && ddd >= cfg.daily_cap_pct) dpaused = true;

            for (int i = 0; i < na; ++i) {
                if (!adv[i]) continue;
                const Bar27& b = *bp[i]; const Asset27& A = G27[cfg.slots[i]]; St& x = st[i];
                double cb = sb[i][sub], ca = sa[i][sub];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                double sld = cfg.trail_atr * atr;

                if (x.dir > 0) {
                    if (cfg.exit_mode != 1 && cb > x.pk) { x.pk = cb; double nsl = x.pk - sld; if (nsl > x.sl) x.sl = nsl; }
                    double eff_sl = x.sl;
                    if (cfg.exit_mode > 0 && ex_lo[i] > -1e17 && ex_lo[i] > eff_sl) eff_sl = ex_lo[i];
                    if (cb <= eff_sl) { cls(i, sub == 0 && cb < eff_sl ? cb : eff_sl); x.tday = b.day_idx; }
                    else if (!dpaused && cfg.pyr_max > 1 && x.units < cfg.pyr_max && b.utc_h >= 1 && b.utc_h < 20) {
                        double trig = x.last_add + cfg.pyr_step_atr * atr;
                        if (ca >= trig) {
                            double r1 = sld * A.cs;
                            if (r1 > 1e-6) {
                                double add_l = rlot27((scale_bal * cfg.risks[i] * cfg.pyr_scale) / r1, max_lot);
                                double fill = ((sub == 0 && ca > trig) ? ca : trig) + A.se;
                                x.avg_ent = (x.avg_ent * x.lot + fill * add_l) / (x.lot + add_l);
                                x.lot += add_l; x.units++; x.last_add = fill;
                                bal -= 0.5 * A.comm * add_l;
                                double nsl = cb - sld; if (nsl > x.sl) x.sl = nsl;
                            }
                        }
                    }
                } else if (x.dir < 0) {
                    if (cfg.exit_mode != 1 && ca < x.pk) { x.pk = ca; double nsl = x.pk + sld; if (nsl < x.sl) x.sl = nsl; }
                    double eff_sl = x.sl;
                    if (cfg.exit_mode > 0 && ex_hi[i] < 1e17 && ex_hi[i] < eff_sl) eff_sl = ex_hi[i];
                    if (ca >= eff_sl) { cls(i, sub == 0 && ca > eff_sl ? ca : eff_sl); x.tday = b.day_idx; }
                    else if (!dpaused && cfg.pyr_max > 1 && x.units < cfg.pyr_max && b.utc_h >= 1 && b.utc_h < 20) {
                        double trig = x.last_add - cfg.pyr_step_atr * atr;
                        if (cb <= trig) {
                            double r1 = sld * A.cs;
                            if (r1 > 1e-6) {
                                double add_l = rlot27((scale_bal * cfg.risks[i] * cfg.pyr_scale) / r1, max_lot);
                                double fill = ((sub == 0 && cb < trig) ? cb : trig) - A.se;
                                x.avg_ent = (x.avg_ent * x.lot + fill * add_l) / (x.lot + add_l);
                                x.lot += add_l; x.units++; x.last_add = fill;
                                bal -= 0.5 * A.comm * add_l;
                                double nsl = ca + sld; if (nsl < x.sl) x.sl = nsl;
                            }
                        }
                    }
                } else if (!dpaused && b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20 && ch_hi[i] > ch_lo[i]) {
                    double r1 = sld * A.cs;
                    if (r1 > 1e-6) {
                        if (ca > ch_hi[i]) {
                            x.lot = rlot27((scale_bal * cfg.risks[i]) / r1, max_lot);
                            double fill = ((sub == 0 && ca > ch_hi[i]) ? ca : ch_hi[i]) + A.se;
                            x.dir = 1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill - sld;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx; open_cnt++;
                        } else if (cb < ch_lo[i]) {
                            x.lot = rlot27((scale_bal * cfg.risks[i]) / r1, max_lot);
                            double fill = ((sub == 0 && cb < ch_lo[i]) ? cb : ch_lo[i]) - A.se;
                            x.dir = -1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill + sld;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx; open_cnt++;
                        }
                    }
                }
            }
        }
        if (done) break;
        for (int i = 0; i < na; ++i) if (adv[i]) { lb[i] = bp[i]->bc; la[i] = bp[i]->ac; }
    }
    if (!res.breached && eq > scale_bal) {
        double rem = (eq - scale_bal) * cur_split;
        res.total_cash_usd += rem;
        if (m_idx > 0) res.monthly_cash[std::min(35, m_idx - 1)] += rem;
    }
    int cur_dry = 0, mx_dry = 0;
    for (int m = 0; m < 36; ++m) {
        if (res.monthly_cash[m] <= 0.0) { cur_dry++; if (cur_dry > mx_dry) mx_dry = cur_dry; }
        else cur_dry = 0;
    }
    res.max_dry_months = mx_dry;
    res.final_scale_bal = scale_bal;
    return res;
}

void run_s27_cash_mc(const Cfg27* cfg, const int64_t* starts, int32_t ns, int enable_scaling, CashRes27* outs) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < ns; ++i) outs[i] = sim_cash27_one(*cfg, starts[i], enable_scaling);
}

} // extern "C"
