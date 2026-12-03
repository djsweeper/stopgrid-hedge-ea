// stage23_cta_alpha.cpp — Stage 23B (20D+55D Ensemble) & Stage 23C (Correlation-Aware Risk Budget + Vol-Squeeze Filter)
// Tests Full 2018-2026 Portfolio, Walk-Forward H1/H2, FTMO 300-Start Ph1/Ph2, and FTMO Funded 2Y Monthly Payout (120 starts)
// 100% causal M1 Bid/Ask, real slippage + $7 comm + rollover swap.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <omp.h>

static constexpr int MAX_A23 = 6;
static constexpr int MAX_E23 = 12;

struct Bar23 {
    float bo, bh, bl, bc, ao, ah, al, ac, atr_d1, vol_ratio;
    int32_t day_idx;
    uint8_t is_roll, utc_h, utc_wd, _p;
};

struct Asset23 {
    int64_t n_bars = 0;
    int32_t is_jpy = 0;
    double cs = 100.0, ms = 1.0, se = 0.25, sc = 0.12, comm = 7.0, swl = 0.045, sws = 0.005;
    std::vector<int64_t> ts;
    std::vector<Bar23> bars;
    std::vector<float> d_hi, d_lo;
    std::vector<int32_t> bar_d_pos;
};

static Asset23 G23[MAX_A23];

static inline double pnl23(double dl, double px, double cs, int jpy) { return jpy ? (dl * cs / px) : (dl * cs); }
static inline double rlot23(double x, double mx = 25.0) { return std::max(0.01, std::min(mx, std::floor(x * 100.0 + 0.5) * 0.01)); }

static inline void get_ch23(const Asset23& A, int32_t dpos, int L, double& oh, double& ol) {
    if (dpos < 0) { oh = 1e18; ol = -1e18; return; }
    int st = std::max(0, dpos - L + 1);
    float mx = -1e18f, mn = 1e18f;
    for (int j = st; j <= dpos; ++j) {
        if (A.d_hi[j] > mx) mx = A.d_hi[j];
        if (A.d_lo[j] < mn) mn = A.d_lo[j];
    }
    oh = mx; ol = mn;
}

extern "C" {

int load_s23(int slot, const char* path, double cs, int is_jpy, double ms, double se, double sc, double cm, double swl, double sws) {
    if (slot < 0 || slot >= MAX_A23) return -9;
    FILE* f = std::fopen(path, "rb"); if (!f) return -1;
    int64_t hdr[3]; if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    Asset23& A = G23[slot];
    A.n_bars = hdr[0]; A.cs = cs; A.is_jpy = is_jpy; A.ms = ms; A.se = se; A.sc = sc; A.comm = cm; A.swl = swl; A.sws = sws;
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
    std::fclose(f); if (!ok) return -3;

    A.bars.resize(n); A.bar_d_pos.resize(n);
    A.d_hi.clear(); A.d_lo.clear();
    A.d_hi.reserve(4000); A.d_lo.reserve(4000);

    int32_t cd = di[0];
    double dhi = 0.5*(bh[0]+ah[0]), dlo = 0.5*(bl[0]+al[0]);
    double atr60 = std::max(1e-6, ad1[0]);
    const double a60 = 2.0 / 61.0;

    for (size_t i = 0; i < n; ++i) {
        double mh = 0.5*(bh[i]+ah[i]), ml = 0.5*(bl[i]+al[i]);
        if (di[i] != cd) {
            A.d_hi.push_back(static_cast<float>(dhi));
            A.d_lo.push_back(static_cast<float>(dlo));
            if (ad1[i] > 0.0) atr60 += a60 * (ad1[i] - atr60); // strictly causal: ad1[i] is yesterday's completed D1 ATR!
            cd = di[i]; dhi = mh; dlo = ml;
        } else {
            if (mh > dhi) dhi = mh;
            if (ml < dlo) dlo = ml;
        }
        Bar23& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]); b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]); b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(ad1[i]);
        b.vol_ratio = static_cast<float>(atr60 > 1e-9 ? (ad1[i] / atr60) : 1.0);
        b.day_idx = di[i]; b.is_roll = static_cast<uint8_t>(ir[i]);
        b.utc_h = static_cast<uint8_t>((A.ts[i]%86400)/3600);
        b.utc_wd = static_cast<uint8_t>(((A.ts[i]/86400)+3)%7);
        A.bar_d_pos[i] = static_cast<int32_t>(A.d_hi.size()) - 1;
    }
    return 0;
}

struct Eng23 {
    int32_t slot;
    int32_t don_days;
    double risk_pct;
    double trail_atr;
    double min_vol_ratio; // 0 = off, else require vol_ratio >= min_vol_ratio
    double max_vol_ratio; // 0 = off, else require vol_ratio <= max_vol_ratio
};

struct RunCfg23 {
    int32_t n_eng;
    int32_t mode; // 0=Full Portfolio, 1=FTMO Challenge (+tgt/-5%/-10%), 2=FTMO Funded 2Y Payout (80% split)
    int64_t start_ts;
    int64_t end_ts;
    double tgt_pct;       // mode 1: 10.0 or 5.0
    double max_days;      // mode 1: 365/180, mode 2: 730
    double buffer_usd;    // mode 2: 0 or 2000
    double daily_cap_pct; // mode 1/2: 2.5
    Eng23 eng[MAX_E23];
};

struct RunRes23 {
    int32_t outcome;    // mode1: 1=PASS,2=FD,3=FT,0=TO | mode2: 0=Surv,2=FD,3=FT
    int32_t days_used;
    int32_t trades;
    int32_t n_payouts;
    double final_eq;
    double cagr;
    double max_dd;
    double calmar;
    double sharpe;
    double pf;
    double trader_cash;
};

static RunRes23 sim_one_23(const RunCfg23& cfg) {
    RunRes23 res; std::memset(&res, 0, sizeof(res));
    int ne = std::max(1, std::min(MAX_E23, cfg.n_eng));
    bool used[MAX_A23] = {false}; int alist[MAX_A23], na = 0;
    for (int e = 0; e < ne; ++e) if (!used[cfg.eng[e].slot]) { used[cfg.eng[e].slot] = true; alist[na++] = cfg.eng[e].slot; }

    size_t pos[MAX_A23] = {0}; double lb[MAX_A23] = {0}, la[MAX_A23] = {0};
    for (int i = 0; i < na; ++i) {
        int s = alist[i];
        auto it = std::lower_bound(G23[s].ts.begin(), G23[s].ts.end(), cfg.start_ts);
        pos[s] = static_cast<size_t>(it - G23[s].ts.begin());
        if (pos[s] < static_cast<size_t>(G23[s].n_bars)) { lb[s] = G23[s].bars[pos[s]].bo; la[s] = G23[s].bars[pos[s]].ao; }
    }

    struct St { int dir = 0; double lot = 0, ent = 0, sl = 0, pk = 0, rcm = 0, rsw = 0; int32_t tday = -999999; } st[MAX_E23];
    const double init_b = 100000.0;
    const double pass_eq = init_b * (1.0 + cfg.tgt_pct / 100.0);
    const double fail_tot = init_b * 0.90;
    double bal = init_b, eq = init_b, pk = init_b, day_eq = init_b, prev_deq = init_b;
    double gw = 0.0, gl = 0.0;
    int64_t t_first = 0, t_last = cfg.start_ts, cur_d = cfg.start_ts / 86400, last_pay_ts = cfg.start_ts;
    bool dpaused = false;
    std::vector<double> dr;
    if (cfg.mode == 0) dr.reserve(3500);

    auto cls = [&](int e, double pxr) {
        const Asset23& A = G23[cfg.eng[e].slot]; St& x = st[e];
        double px = x.dir > 0 ? (pxr - A.sc) : (pxr + A.sc);
        double gp = x.dir > 0 ? pnl23((px - x.ent)*x.lot, px, A.cs, A.is_jpy)
                              : pnl23((x.ent - px)*x.lot, px, A.cs, A.is_jpy);
        double cc = 0.5*A.comm*x.lot;
        double real = gp - cc;
        bal += real;
        double net = real - x.rcm + x.rsw;
        res.trades++; if (net > 0) gw += net; else gl += (-net);
        x.dir = 0; x.lot = x.ent = x.sl = x.pk = x.rcm = x.rsw = 0.0;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (pos[s] < static_cast<size_t>(G23[s].n_bars) && G23[s].ts[pos[s]] < t_now)
                t_now = G23[s].ts[pos[s]];
        }
        if (t_now == INT64_MAX || (cfg.end_ts > 0 && t_now > cfg.end_ts)) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; last_pay_ts = t_now; }
        t_last = t_now;
        double el = static_cast<double>(t_now - t_first) / 86400.0;
        if (cfg.mode > 0 && cfg.max_days > 0 && el >= cfg.max_days) { res.days_used = static_cast<int32_t>(el); break; }

        int64_t nd = t_now / 86400;
        if (nd != cur_d) {
            if (cfg.mode == 0 && prev_deq > 1.0) dr.push_back((eq - prev_deq)/prev_deq);
            prev_deq = eq; cur_d = nd;
            if (cfg.mode == 2 && (t_now - last_pay_ts) >= 30 * 86400) {
                double safe_eq = std::min(bal, eq);
                double floor_keep = init_b + cfg.buffer_usd;
                if (safe_eq > floor_keep + 200.0) {
                    double gross_w = safe_eq - floor_keep;
                    bal -= gross_w; eq -= gross_w;
                    pk = std::max(eq, pk - gross_w);
                    res.trader_cash += gross_w * 0.80;
                    res.n_payouts++;
                }
                last_pay_ts = t_now;
            }
            day_eq = std::max(bal, eq);
            dpaused = false;
        }

        bool adv[MAX_A23] = {false}; const Bar23* bp[MAX_A23] = {nullptr}; size_t bi[MAX_A23] = {0};
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (pos[s] < static_cast<size_t>(G23[s].n_bars) && G23[s].ts[pos[s]] == t_now) {
                adv[s] = true; bi[s] = pos[s]; bp[s] = &G23[s].bars[pos[s]]; pos[s]++;
            }
        }

        double ch_hi[MAX_E23], ch_lo[MAX_E23];
        bool work = false;
        for (int e = 0; e < ne; ++e) {
            const Eng23& ec = cfg.eng[e]; int s = ec.slot;
            if (!adv[s]) { if (st[e].dir != 0) work = true; continue; }
            const Bar23& b = *bp[s]; const Asset23& A = G23[s];
            if (b.is_roll > 0 && st[e].dir != 0) {
                double mo = 0.5*(b.bo + b.ao);
                double sw = -((A.is_jpy ? st[e].lot*A.cs : st[e].lot*A.cs*mo)*((st[e].dir>0?A.swl:A.sws)/365.0))*b.is_roll;
                bal += sw; st[e].rsw += sw;
            }
            if (st[e].dir != 0) work = true;
            else if (!dpaused && b.day_idx > st[e].tday && b.utc_h >= 1 && b.utc_h < 20) {
                bool vok = true;
                if (ec.min_vol_ratio > 0.0 && b.vol_ratio < ec.min_vol_ratio) vok = false;
                if (ec.max_vol_ratio > 0.0 && b.vol_ratio > ec.max_vol_ratio) vok = false;
                if (vok) {
                    get_ch23(A, A.bar_d_pos[bi[s]], ec.don_days, ch_hi[e], ch_lo[e]);
                    if (b.ah > ch_hi[e] || b.bl < ch_lo[e]) work = true;
                } else { ch_hi[e] = 1e18; ch_lo[e] = -1e18; }
            }
        }
        if (!work) {
            for (int i = 0; i < na; ++i) { int s = alist[i]; if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; } }
            eq = bal;
            if (cfg.mode == 1 && eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); break; }
            continue;
        }

        double sb[MAX_A23][4], sa[MAX_A23][4];
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (adv[s]) {
                const Bar23& b = *bp[s]; bool bull = (b.bc >= b.bo);
                sb[s][0]=b.bo; sb[s][1]=bull?b.bl:b.bh; sb[s][2]=bull?b.bh:b.bl; sb[s][3]=b.bc;
                sa[s][0]=b.ao; sa[s][1]=bull?b.al:b.ah; sa[s][2]=bull?b.ah:b.al; sa[s][3]=b.ac;
            } else { for (int k=0;k<4;++k){ sb[s][k]=lb[s]; sa[s][k]=la[s]; } }
        }

        bool done = false;
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int e = 0; e < ne; ++e) {
                if (st[e].dir == 0) continue;
                int s = cfg.eng[e].slot; const Asset23& A = G23[s];
                fp += (st[e].dir > 0 ? pnl23((sb[s][sub]-st[e].ent)*st[e].lot, sb[s][sub], A.cs, A.is_jpy)
                                     : pnl23((st[e].ent-sa[s][sub])*st[e].lot, sa[s][sub], A.cs, A.is_jpy)) - 0.5*A.comm*st[e].lot;
            }
            eq = bal + fp;
            if (eq > pk) pk = eq;
            if (pk > 0) res.max_dd = std::max(res.max_dd, (pk - eq)/pk*100.0);
            if (cfg.mode > 0) {
                double ddd = day_eq > 0 ? ((day_eq - eq)/day_eq*100.0) : 0.0;
                if (ddd >= 5.0) { res.outcome = 2; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
                if (eq <= fail_tot) { res.outcome = 3; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
                if (cfg.mode == 1 && eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
                if (cfg.daily_cap_pct > 0 && ddd >= cfg.daily_cap_pct) dpaused = true;
            }

            for (int e = 0; e < ne; ++e) {
                const Eng23& ec = cfg.eng[e]; int s = ec.slot; if (!adv[s]) continue;
                const Bar23& b = *bp[s]; const Asset23& A = G23[s]; St& x = st[e];
                double cb = sb[s][sub], ca = sa[s][sub];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                double sld = ec.trail_atr * atr;
                if (x.dir > 0) {
                    if (cb > x.pk) { x.pk = cb; double nsl = x.pk - sld; if (nsl > x.sl) x.sl = nsl; }
                    if (cb <= x.sl) { cls(e, sub==0 && cb<x.sl ? cb : x.sl); x.tday = b.day_idx; }
                } else if (x.dir < 0) {
                    if (ca < x.pk) { x.pk = ca; double nsl = x.pk + sld; if (nsl < x.sl) x.sl = nsl; }
                    if (ca >= x.sl) { cls(e, sub==0 && ca>x.sl ? ca : x.sl); x.tday = b.day_idx; }
                } else if (!dpaused && b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20 && ch_hi[e] > ch_lo[e]) {
                    double r1 = pnl23(sld, 0.5*(cb+ca), A.cs, A.is_jpy);
                    if (r1 > 1e-6) {
                        if (ca > ch_hi[e]) {
                            x.lot = rlot23((init_b * ec.risk_pct) / r1);
                            x.ent = ((sub==0 && ca>ch_hi[e]) ? ca : ch_hi[e]) + A.se;
                            x.dir = 1; x.pk = x.ent; x.sl = x.ent - sld;
                            double cc = 0.5*A.comm*x.lot; bal -= cc; x.rcm = cc; x.rsw = 0.0; x.tday = b.day_idx;
                        } else if (cb < ch_lo[e]) {
                            x.lot = rlot23((init_b * ec.risk_pct) / r1);
                            x.ent = ((sub==0 && cb<ch_lo[e]) ? cb : ch_lo[e]) - A.se;
                            x.dir = -1; x.pk = x.ent; x.sl = x.ent + sld;
                            double cc = 0.5*A.comm*x.lot; bal -= cc; x.rcm = cc; x.rsw = 0.0; x.tday = b.day_idx;
                        }
                    }
                }
            }
        }
        if (done) break;
        for (int i = 0; i < na; ++i) { int s = alist[i]; if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; } }
    }

    if (cfg.mode == 2 && res.outcome == 0 && eq > init_b) res.trader_cash += (eq - init_b) * 0.80;
    res.final_eq = eq;
    double yrs = static_cast<double>(t_last - t_first) / (365.25 * 86400.0);
    res.cagr = (eq > 0 && yrs > 0.1) ? ((std::pow(eq / init_b, 1.0 / yrs) - 1.0) * 100.0) : -100.0;
    res.calmar = res.max_dd > 0.01 ? (res.cagr / res.max_dd) : 0.0;
    res.pf = gl > 1e-6 ? (gw / gl) : 0.0;
    if (cfg.mode == 0 && dr.size() > 30) {
        double m = 0; for (double r : dr) m += r; m /= dr.size();
        double v = 0; for (double r : dr) { double d = r - m; v += d*d; }
        double sd = std::sqrt(v / dr.size());
        if (sd > 1e-12) res.sharpe = (m / sd) * std::sqrt(252.0);
    }
    return res;
}

void run_s23_batch(const RunCfg23* cfgs, RunRes23* outs, int32_t count) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < count; ++i) outs[i] = sim_one_23(cfgs[i]);
}

} // extern "C"
