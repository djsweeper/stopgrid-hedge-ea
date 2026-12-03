// stage22_funded_turtle.cpp — Stage 22B: FTMO Funded $100k 2-Year Monthly Payout Simulator
// Supports arbitrary Donchian lookback (20D / 40D / 55D / 65D) + Anti-Martingale Pyramiding!
// Exact Stage 19 Funded rules: 80% split, 30-day payout cycle above $100k + buffer_usd,
// -5% Daily Loss / -10% Total Loss breach, -2.5% Soft Daily Cap, real Bid/Ask + slippage + $7 comm + swap.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <omp.h>

static constexpr int MAX_A22 = 4;

struct Bar22 {
    float bo, bh, bl, bc, ao, ah, al, ac, atr_d1;
    int32_t day_idx;
    uint8_t is_roll, utc_h, utc_wd, _p;
};

struct Asset22 {
    int64_t n_bars = 0;
    double cs = 100.0, ms = 1.0, se = 0.25, sc = 0.12, comm = 7.0, swl = 0.045, sws = 0.005;
    std::vector<int64_t> ts;
    std::vector<Bar22> bars;
    std::vector<float> d_hi, d_lo;
    std::vector<int32_t> bar_d_pos;
};

static Asset22 G22[MAX_A22];

static inline double rlot22(double x, double mx = 25.0) {
    return std::max(0.01, std::min(mx, std::floor(x * 100.0 + 0.5) * 0.01));
}

static inline void get_ch22(const Asset22& A, int32_t dpos, int L, double& oh, double& ol) {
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

int load_s22_funded(int slot, const char* path, double cs, double ms, double se, double sc, double cm, double swl, double sws) {
    if (slot < 0 || slot >= MAX_A22) return -9;
    FILE* f = std::fopen(path, "rb"); if (!f) return -1;
    int64_t hdr[3]; if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    Asset22& A = G22[slot];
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
        Bar22& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]); b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]); b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(ad1[i]); b.day_idx = di[i]; b.is_roll = static_cast<uint8_t>(ir[i]);
        b.utc_h = static_cast<uint8_t>((A.ts[i]%86400)/3600);
        b.utc_wd = static_cast<uint8_t>(((A.ts[i]/86400)+3)%7);
        A.bar_d_pos[i] = static_cast<int32_t>(A.d_hi.size()) - 1;
    }
    return 0;
}

struct FundedCfg22 {
    int32_t n_assets;     // 3 = Comm-3 (XAU, WTI, BRENT)
    int32_t don_days;     // 20, 40, 55, 65
    int32_t pyr_max;      // 1 = NoPyr, 2 or 3 = Anti-Martingale Pyramiding
    int32_t _pad;
    double risk_pct;      // e.g. 0.0125
    double trail_atr;     // e.g. 3.0
    double pyr_step_atr;  // e.g. 1.5 or 2.0
    double pyr_scale;     // e.g. 0.5 or 1.0
    double horizon_days;  // 730.0 (2 Years)
    double buffer_usd;    // 0.0 or 2000.0
    double daily_cap_pct; // 2.5
};

struct FundedRes22 {
    int32_t breached;     // 0=Survived, 2=FailDaily, 3=FailTotal
    int32_t days_alive;
    int32_t n_payouts;
    int32_t _pad;
    double trader_cash_usd;
    double final_eq;
    double max_dd_pct;
};

static FundedRes22 sim_one(const FundedCfg22& cfg, int64_t start_ts) {
    FundedRes22 res; std::memset(&res, 0, sizeof(res));
    int na = cfg.n_assets;
    size_t pos[MAX_A22] = {0};
    double lb[MAX_A22] = {0}, la[MAX_A22] = {0};
    for (int s = 0; s < na; ++s) {
        auto it = std::lower_bound(G22[s].ts.begin(), G22[s].ts.end(), start_ts);
        pos[s] = static_cast<size_t>(it - G22[s].ts.begin());
        if (pos[s] < static_cast<size_t>(G22[s].n_bars)) { lb[s] = G22[s].bars[pos[s]].bo; la[s] = G22[s].bars[pos[s]].ao; }
    }
    struct St {
        int dir = 0, units = 0;
        double lot = 0, avg_ent = 0, last_add = 0, sl = 0, pk = 0;
        int32_t tday = -999999;
    } st[MAX_A22];

    const double init_b = 100000.0, fail_tot = 90000.0;
    double bal = init_b, eq = init_b, pk = init_b, day_eq = init_b;
    int64_t t_first = 0, cur_d = start_ts / 86400, last_pay_ts = start_ts;
    bool dpaused = false;

    auto cls = [&](int s, double pxr) {
        const Asset22& A = G22[s]; St& x = st[s];
        double px = x.dir > 0 ? (pxr - A.sc) : (pxr + A.sc);
        double gp = x.dir > 0 ? ((px - x.avg_ent) * x.lot * A.cs) : ((x.avg_ent - px) * x.lot * A.cs);
        bal += gp - 0.5 * A.comm * x.lot;
        x.dir = 0; x.units = 0; x.lot = x.avg_ent = x.last_add = x.sl = x.pk = 0.0;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int s = 0; s < na; ++s) {
            if (pos[s] < static_cast<size_t>(G22[s].n_bars) && G22[s].ts[pos[s]] < t_now)
                t_now = G22[s].ts[pos[s]];
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; last_pay_ts = t_now; }
        double el = static_cast<double>(t_now - t_first) / 86400.0;
        if (el >= cfg.horizon_days) { res.days_alive = static_cast<int32_t>(el); break; }

        int64_t nd = t_now / 86400;
        if (nd != cur_d) {
            cur_d = nd;
            if ((t_now - last_pay_ts) >= 30 * 86400) {
                double safe_eq = std::min(bal, eq);
                double floor_keep = init_b + cfg.buffer_usd;
                if (safe_eq > floor_keep + 200.0) {
                    double gross_w = safe_eq - floor_keep;
                    bal -= gross_w; eq -= gross_w;
                    pk = std::max(eq, pk - gross_w);
                    res.trader_cash_usd += gross_w * 0.80;
                    res.n_payouts++;
                }
                last_pay_ts = t_now;
            }
            day_eq = std::max(bal, eq);
            dpaused = false;
        }

        bool adv[MAX_A22] = {false}; const Bar22* bp[MAX_A22] = {nullptr}; size_t bi[MAX_A22] = {0};
        for (int s = 0; s < na; ++s) {
            if (pos[s] < static_cast<size_t>(G22[s].n_bars) && G22[s].ts[pos[s]] == t_now) {
                adv[s] = true; bi[s] = pos[s]; bp[s] = &G22[s].bars[pos[s]]; pos[s]++;
            }
        }

        double hi_c[MAX_A22], lo_c[MAX_A22];
        bool work = false;
        for (int s = 0; s < na; ++s) {
            if (!adv[s]) { if (st[s].dir != 0) work = true; continue; }
            const Bar22& b = *bp[s]; const Asset22& A = G22[s];
            if (b.is_roll > 0 && st[s].dir != 0) {
                double mo = 0.5*(b.bo + b.ao), sw = 0.0;
                if (st[s].dir > 0 && A.swl != 0) sw -= (st[s].lot * A.cs * mo) * (A.swl / 365.0) * b.is_roll;
                if (st[s].dir < 0 && A.sws != 0) sw -= (st[s].lot * A.cs * mo) * (A.sws / 365.0) * b.is_roll;
                bal += sw;
            }
            if (st[s].dir != 0) work = true;
            else if (!dpaused && b.day_idx > st[s].tday && b.utc_h >= 1 && b.utc_h < 20) {
                get_ch22(A, A.bar_d_pos[bi[s]], cfg.don_days, hi_c[s], lo_c[s]);
                if (b.ah > hi_c[s] || b.bl < lo_c[s]) work = true;
            }
        }
        if (!work) {
            for (int s = 0; s < na; ++s) if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; }
            eq = bal; continue;
        }

        double sb[MAX_A22][4], sa[MAX_A22][4];
        for (int s = 0; s < na; ++s) {
            if (adv[s]) {
                const Bar22& b = *bp[s]; bool bull = (b.bc >= b.bo);
                sb[s][0]=b.bo; sb[s][1]=bull?b.bl:b.bh; sb[s][2]=bull?b.bh:b.bl; sb[s][3]=b.bc;
                sa[s][0]=b.ao; sa[s][1]=bull?b.al:b.ah; sa[s][2]=bull?b.ah:b.al; sa[s][3]=b.ac;
            } else { for (int k=0;k<4;++k){ sb[s][k]=lb[s]; sa[s][k]=la[s]; } }
        }

        bool done = false;
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int s = 0; s < na; ++s) {
                if (st[s].dir == 0) continue;
                const Asset22& A = G22[s];
                if (st[s].dir > 0) fp += (sb[s][sub] - st[s].avg_ent) * st[s].lot * A.cs - 0.5*A.comm*st[s].lot;
                else fp += (st[s].avg_ent - sa[s][sub]) * st[s].lot * A.cs - 0.5*A.comm*st[s].lot;
            }
            eq = bal + fp;
            if (eq > pk) pk = eq;
            if (pk > 0) res.max_dd_pct = std::max(res.max_dd_pct, (pk - eq)/pk*100.0);
            double ddd = day_eq > 0 ? ((day_eq - eq)/day_eq*100.0) : 0.0;
            if (ddd >= 5.0) { res.breached = 2; res.days_alive = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (eq <= fail_tot) { res.breached = 3; res.days_alive = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (cfg.daily_cap_pct > 0 && ddd >= cfg.daily_cap_pct) dpaused = true;

            for (int s = 0; s < na; ++s) {
                if (!adv[s]) continue;
                const Bar22& b = *bp[s]; const Asset22& A = G22[s]; St& x = st[s];
                double cb = sb[s][sub], ca = sa[s][sub];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                double sld = cfg.trail_atr * atr;
                if (x.dir > 0) {
                    if (cb > x.pk) { x.pk = cb; double nsl = x.pk - sld; if (nsl > x.sl) x.sl = nsl; }
                    if (cb <= x.sl) { cls(s, sub==0 && cb<x.sl ? cb : x.sl); x.tday = b.day_idx; }
                    else if (!dpaused && cfg.pyr_max > 1 && x.units < cfg.pyr_max && b.utc_h >= 1 && b.utc_h < 20) {
                        double trig = x.last_add + cfg.pyr_step_atr * atr;
                        if (ca >= trig) {
                            double r1 = sld * A.cs;
                            if (r1 > 1e-6) {
                                double add_l = rlot22((init_b * cfg.risk_pct * cfg.pyr_scale) / r1);
                                double fill = ((sub==0 && ca>trig)?ca:trig) + A.se;
                                x.avg_ent = (x.avg_ent * x.lot + fill * add_l) / (x.lot + add_l);
                                x.lot += add_l; x.units++; x.last_add = fill;
                                bal -= 0.5 * A.comm * add_l;
                                double nsl = fill - sld; if (nsl > x.sl) x.sl = nsl;
                            }
                        }
                    }
                } else if (x.dir < 0) {
                    if (ca < x.pk) { x.pk = ca; double nsl = x.pk + sld; if (nsl < x.sl) x.sl = nsl; }
                    if (ca >= x.sl) { cls(s, sub==0 && ca>x.sl ? ca : x.sl); x.tday = b.day_idx; }
                    else if (!dpaused && cfg.pyr_max > 1 && x.units < cfg.pyr_max && b.utc_h >= 1 && b.utc_h < 20) {
                        double trig = x.last_add - cfg.pyr_step_atr * atr;
                        if (cb <= trig) {
                            double r1 = sld * A.cs;
                            if (r1 > 1e-6) {
                                double add_l = rlot22((init_b * cfg.risk_pct * cfg.pyr_scale) / r1);
                                double fill = ((sub==0 && cb<trig)?cb:trig) - A.se;
                                x.avg_ent = (x.avg_ent * x.lot + fill * add_l) / (x.lot + add_l);
                                x.lot += add_l; x.units++; x.last_add = fill;
                                bal -= 0.5 * A.comm * add_l;
                                double nsl = fill + sld; if (nsl < x.sl) x.sl = nsl;
                            }
                        }
                    }
                } else if (!dpaused && b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20) {
                    double hi = hi_c[s], lo = lo_c[s];
                    double r1 = sld * A.cs;
                    if (hi > lo && r1 > 1e-6) {
                        if (ca > hi) {
                            x.lot = rlot22((init_b * cfg.risk_pct) / r1);
                            double fill = ((sub==0 && ca>hi)?ca:hi) + A.se;
                            x.dir = 1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill - sld;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx;
                        } else if (cb < lo) {
                            x.lot = rlot22((init_b * cfg.risk_pct) / r1);
                            double fill = ((sub==0 && cb<lo)?cb:lo) - A.se;
                            x.dir = -1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill + sld;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx;
                        }
                    }
                }
            }
        }
        if (done) break;
        for (int s = 0; s < na; ++s) if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; }
    }
    if (!res.breached && eq > init_b) res.trader_cash_usd += (eq - init_b) * 0.80;
    res.final_eq = eq;
    return res;
}

void run_s22_funded_mc(const FundedCfg22* cfg, const int64_t* starts, int32_t ns, FundedRes22* outs) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < ns; ++i) outs[i] = sim_one(*cfg, starts[i]);
}

} // extern "C"
