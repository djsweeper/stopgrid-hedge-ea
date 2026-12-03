// stage24_ftmo_turbo.cpp — Stage 24: FTMO $100k Swing TURBO SPRINTER Optimizer
// Supports per-engine custom risk (Oil-Halved!), arbitrary Donchian (10D..55D), Trail ATR,
// AND Anti-Martingale Pyramiding (Pyr2/Pyr3) simultaneously across up to 9 engines!

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <omp.h>

static constexpr int MAX_A24 = 4;
static constexpr int MAX_E24 = 9;

struct Bar24 {
    float bo, bh, bl, bc, ao, ah, al, ac, atr_d1;
    int32_t day_idx;
    uint8_t is_roll, utc_h, utc_wd, _p;
};

struct Asset24 {
    int64_t n_bars = 0;
    double cs = 100.0, ms = 1.0, se = 0.25, sc = 0.12, comm = 7.0, swl = 0.045, sws = 0.005;
    std::vector<int64_t> ts;
    std::vector<Bar24> bars;
    std::vector<float> d_hi, d_lo;
    std::vector<int32_t> bar_d_pos;
};

static Asset24 G24[MAX_A24];

static inline double rlot24(double x, double mx = 25.0) {
    return std::max(0.01, std::min(mx, std::floor(x * 100.0 + 0.5) * 0.01));
}

static inline void get_ch24(const Asset24& A, int32_t dpos, int L, double& oh, double& ol) {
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

int load_s24(int slot, const char* path, double cs, double ms, double se, double sc, double cm, double swl, double sws) {
    if (slot < 0 || slot >= MAX_A24) return -9;
    FILE* f = std::fopen(path, "rb"); if (!f) return -1;
    int64_t hdr[3]; if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    Asset24& A = G24[slot];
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
    std::fclose(f); if (!ok) return -3;

    A.bars.resize(n); A.bar_d_pos.resize(n);
    A.d_hi.clear(); A.d_lo.clear();
    A.d_hi.reserve(4000); A.d_lo.reserve(4000);

    int32_t cd = di[0];
    double dhi = 0.5*(bh[0]+ah[0]), dlo = 0.5*(bl[0]+al[0]);
    for (size_t i = 0; i < n; ++i) {
        double mh = 0.5*(bh[i]+ah[i]), ml = 0.5*(bl[i]+al[i]);
        if (di[i] != cd) {
            A.d_hi.push_back(static_cast<float>(dhi));
            A.d_lo.push_back(static_cast<float>(dlo));
            cd = di[i]; dhi = mh; dlo = ml;
        } else {
            if (mh > dhi) dhi = mh;
            if (ml < dlo) dlo = ml;
        }
        Bar24& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]); b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]); b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(ad1[i]); b.day_idx = di[i]; b.is_roll = static_cast<uint8_t>(ir[i]);
        b.utc_h = static_cast<uint8_t>((A.ts[i]%86400)/3600);
        b.utc_wd = static_cast<uint8_t>(((A.ts[i]/86400)+3)%7);
        A.bar_d_pos[i] = static_cast<int32_t>(A.d_hi.size()) - 1;
    }
    return 0;
}

struct TurboEng24 {
    int32_t slot, don_days, pyr_max, _pad;
    double risk_pct, trail_atr, pyr_step_atr, pyr_scale;
};

struct TurboRes24 {
    int32_t outcome; // 1=PASS, 2=FD, 3=FT, 0=TO
    int32_t days_used;
    double max_dd;
};

static TurboRes24 sim_one_24(const TurboEng24* engs, int ne, int64_t start_ts, double tgt_pct, double max_days, double daily_cap_pct) {
    TurboRes24 res{0, 0, 0.0};
    bool used[MAX_A24] = {false}; int alist[MAX_A24], na = 0;
    for (int e = 0; e < ne; ++e) if (!used[engs[e].slot]) { used[engs[e].slot] = true; alist[na++] = engs[e].slot; }
    size_t pos[MAX_A24] = {0}; double lb[MAX_A24] = {0}, la[MAX_A24] = {0};
    for (int i = 0; i < na; ++i) {
        int s = alist[i];
        auto it = std::lower_bound(G24[s].ts.begin(), G24[s].ts.end(), start_ts);
        pos[s] = static_cast<size_t>(it - G24[s].ts.begin());
        if (pos[s] < static_cast<size_t>(G24[s].n_bars)) { lb[s] = G24[s].bars[pos[s]].bo; la[s] = G24[s].bars[pos[s]].ao; }
    }

    struct St { int dir = 0, units = 0; double lot = 0, avg_ent = 0, last_add = 0, sl = 0, pk = 0; int32_t tday = -999999; } st[MAX_E24];
    const double init_b = 100000.0, pass_eq = init_b*(1.0 + tgt_pct/100.0), fail_tot = init_b*0.90;
    double bal = init_b, eq = init_b, pk = init_b, day_eq = init_b;
    int64_t t_first = 0, cur_d = start_ts / 86400;
    bool dpaused = false;

    auto cls = [&](int e, double pxr) {
        const Asset24& A = G24[engs[e].slot]; St& x = st[e];
        double px = x.dir > 0 ? (pxr - A.sc) : (pxr + A.sc);
        double gp = x.dir > 0 ? ((px - x.avg_ent) * x.lot * A.cs) : ((x.avg_ent - px) * x.lot * A.cs);
        bal += gp - 0.5 * A.comm * x.lot;
        x.dir = 0; x.units = 0; x.lot = x.avg_ent = x.last_add = x.sl = x.pk = 0.0;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (pos[s] < static_cast<size_t>(G24[s].n_bars) && G24[s].ts[pos[s]] < t_now) t_now = G24[s].ts[pos[s]];
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; }
        double el = static_cast<double>(t_now - t_first) / 86400.0;
        if (max_days > 0 && el >= max_days) break;
        int64_t nd = t_now / 86400;
        if (nd != cur_d) { cur_d = nd; day_eq = std::max(bal, eq); dpaused = false; }

        bool adv[MAX_A24] = {false}; const Bar24* bp[MAX_A24] = {nullptr}; size_t bi[MAX_A24] = {0};
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (pos[s] < static_cast<size_t>(G24[s].n_bars) && G24[s].ts[pos[s]] == t_now) {
                adv[s] = true; bi[s] = pos[s]; bp[s] = &G24[s].bars[pos[s]]; pos[s]++;
            }
        }

        double ch_hi[MAX_E24], ch_lo[MAX_E24];
        bool work = false;
        for (int e = 0; e < ne; ++e) {
            int s = engs[e].slot;
            if (!adv[s]) { if (st[e].dir != 0) work = true; continue; }
            const Bar24& b = *bp[s]; const Asset24& A = G24[s];
            if (b.is_roll > 0 && st[e].dir != 0) {
                double mo = 0.5*(b.bo + b.ao);
                bal -= (st[e].lot * A.cs * mo) * ((st[e].dir > 0 ? A.swl : A.sws) / 365.0) * b.is_roll;
            }
            if (st[e].dir != 0) work = true;
            else if (!dpaused && b.day_idx > st[e].tday && b.utc_h >= 1 && b.utc_h < 20) {
                get_ch24(A, A.bar_d_pos[bi[s]], engs[e].don_days, ch_hi[e], ch_lo[e]);
                if (b.ah > ch_hi[e] || b.bl < ch_lo[e]) work = true;
            }
        }
        if (!work) {
            for (int i = 0; i < na; ++i) { int s = alist[i]; if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; } }
            eq = bal;
            if (eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); break; }
            continue;
        }

        double sb[MAX_A24][4], sa[MAX_A24][4];
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (adv[s]) {
                const Bar24& b = *bp[s]; bool bull = (b.bc >= b.bo);
                sb[s][0]=b.bo; sb[s][1]=bull?b.bl:b.bh; sb[s][2]=bull?b.bh:b.bl; sb[s][3]=b.bc;
                sa[s][0]=b.ao; sa[s][1]=bull?b.al:b.ah; sa[s][2]=bull?b.ah:b.al; sa[s][3]=b.ac;
            } else { for (int k=0;k<4;++k){ sb[s][k]=lb[s]; sa[s][k]=la[s]; } }
        }

        bool done = false;
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int e = 0; e < ne; ++e) {
                if (st[e].dir == 0) continue;
                int s = engs[e].slot; const Asset24& A = G24[s];
                if (st[e].dir > 0) fp += (sb[s][sub] - st[e].avg_ent) * st[e].lot * A.cs - 0.5*A.comm*st[e].lot;
                else fp += (st[e].avg_ent - sa[s][sub]) * st[e].lot * A.cs - 0.5*A.comm*st[e].lot;
            }
            eq = bal + fp;
            if (eq > pk) pk = eq;
            if (pk > 0) res.max_dd = std::max(res.max_dd, (pk - eq)/pk*100.0);
            double ddd = day_eq > 0 ? ((day_eq - eq)/day_eq*100.0) : 0.0;
            if (ddd >= 5.0) { res.outcome = 2; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (eq <= fail_tot) { res.outcome = 3; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (daily_cap_pct > 0 && ddd >= daily_cap_pct) dpaused = true;

            for (int e = 0; e < ne; ++e) {
                const TurboEng24& ec = engs[e]; int s = ec.slot; if (!adv[s]) continue;
                const Bar24& b = *bp[s]; const Asset24& A = G24[s]; St& x = st[e];
                double cb = sb[s][sub], ca = sa[s][sub];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                double sld = ec.trail_atr * atr;
                if (x.dir > 0) {
                    if (cb > x.pk) { x.pk = cb; double nsl = x.pk - sld; if (nsl > x.sl) x.sl = nsl; }
                    if (cb <= x.sl) { cls(e, sub==0 && cb<x.sl ? cb : x.sl); x.tday = b.day_idx; }
                    else if (!dpaused && ec.pyr_max > 1 && x.units < ec.pyr_max && b.utc_h >= 1 && b.utc_h < 20) {
                        double trig = x.last_add + ec.pyr_step_atr * atr;
                        if (ca >= trig) {
                            double r1 = sld * A.cs;
                            if (r1 > 1e-6) {
                                double add_l = rlot24((init_b * ec.risk_pct * ec.pyr_scale) / r1);
                                double fill = ((sub==0 && ca>trig)?ca:trig) + A.se;
                                x.avg_ent = (x.avg_ent * x.lot + fill * add_l) / (x.lot + add_l);
                                x.lot += add_l; x.units++; x.last_add = fill;
                                bal -= 0.5 * A.comm * add_l;
                                double nsl = cb - sld; if (nsl > x.sl) x.sl = nsl;
                            }
                        }
                    }
                } else if (x.dir < 0) {
                    if (ca < x.pk) { x.pk = ca; double nsl = x.pk + sld; if (nsl < x.sl) x.sl = nsl; }
                    if (ca >= x.sl) { cls(e, sub==0 && ca>x.sl ? ca : x.sl); x.tday = b.day_idx; }
                    else if (!dpaused && ec.pyr_max > 1 && x.units < ec.pyr_max && b.utc_h >= 1 && b.utc_h < 20) {
                        double trig = x.last_add - ec.pyr_step_atr * atr;
                        if (cb <= trig) {
                            double r1 = sld * A.cs;
                            if (r1 > 1e-6) {
                                double add_l = rlot24((init_b * ec.risk_pct * ec.pyr_scale) / r1);
                                double fill = ((sub==0 && cb<trig)?cb:trig) - A.se;
                                x.avg_ent = (x.avg_ent * x.lot + fill * add_l) / (x.lot + add_l);
                                x.lot += add_l; x.units++; x.last_add = fill;
                                bal -= 0.5 * A.comm * add_l;
                                double nsl = ca + sld; if (nsl < x.sl) x.sl = nsl;
                            }
                        }
                    }
                } else if (!dpaused && b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20 && ch_hi[e] > ch_lo[e]) {
                    double r1 = sld * A.cs;
                    if (r1 > 1e-6) {
                        if (ca > ch_hi[e]) {
                            x.lot = rlot24((init_b * ec.risk_pct) / r1);
                            double fill = ((sub==0 && ca>ch_hi[e])?ca:ch_hi[e]) + A.se;
                            x.dir = 1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill - sld;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx;
                        } else if (cb < ch_lo[e]) {
                            x.lot = rlot24((init_b * ec.risk_pct) / r1);
                            double fill = ((sub==0 && cb<ch_lo[e])?cb:ch_lo[e]) - A.se;
                            x.dir = -1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill + sld;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx;
                        }
                    }
                }
            }
        }
        if (done) break;
        for (int i = 0; i < na; ++i) { int s = alist[i]; if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; } }
    }
    return res;
}

void run_s24_mc(const TurboEng24* engs, int32_t ne, const int64_t* starts, int32_t ns,
                double tgt_pct, double max_days, double daily_cap, TurboRes24* outs) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < ns; ++i) outs[i] = sim_one_24(engs, ne, starts[i], tgt_pct, max_days, daily_cap);
}

} // extern "C"
