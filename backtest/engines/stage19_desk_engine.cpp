#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <vector>
#include <omp.h>

struct alignas(64) Bar19 {
    float bo, bh, bl, bc, ao, ah, al, ac, atr_d1;
    int32_t day_idx;
    uint8_t is_roll, utc_h, utc_wd, _p;
};
struct Ctx19 {
    float d5_hi, d5_lo, d10_hi, d10_lo, d20_hi, d20_lo;
    float d2_hi, d2_lo, d3_hi, d3_lo;
    float ema50, ema200, rsi2, prev_d_cl;
};
struct Asset19 {
    int64_t n_bars = 0;
    double cs = 100.0, ms = 1.0, se = 0.25, sc = 0.12, comm = 7.0, swl = 0.045, sws = 0.005;
    int32_t jpy = 0;
    std::vector<int64_t> ts;
    std::vector<Bar19> bars;
    std::vector<Ctx19> ctx;
};

static constexpr int MAX_A19 = 10;
static Asset19 G19[MAX_A19];

static inline double pnl19(double dl, double px, double cs, int jpy) { return jpy ? (dl * cs / px) : (dl * cs); }
static inline double rlot19(double x, double mx = 25.0) { return std::max(0.01, std::min(mx, std::floor(x * 100.0 + 0.5) * 0.01)); }

extern "C" {

int load_s19(int slot, const char* path, double cs, int jpy, double ms, double se, double sc, double cm, double swl, double sws) {
    if (slot < 0 || slot >= MAX_A19) return -9;
    FILE* f = std::fopen(path, "rb"); if (!f) return -1;
    int64_t hdr[3]; if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    Asset19& A = G19[slot];
    A.n_bars = hdr[0]; A.cs = cs; A.jpy = jpy; A.ms = ms; A.se = se; A.sc = sc; A.comm = cm; A.swl = swl; A.sws = sws;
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

    A.bars.resize(n); A.ctx.resize(n);
    double rhi[32], rlo[32]; int rlen = 0, rpos = 0;
    int32_t cd = di[0];
    double dhi = 0.5*(bh[0]+ah[0]), dlo = 0.5*(bl[0]+al[0]), dcl = 0.5*(bc[0]+ac[0]);
    double prev_dcl = dcl, ema50 = dcl, ema200 = dcl;
    double avg_g = 0.0, avg_l = 0.0, rsi2 = 50.0;
    const double a50 = 2.0 / 51.0, a200 = 2.0 / 201.0;

    Ctx19 cur_c;
    cur_c.d5_hi = cur_c.d10_hi = cur_c.d20_hi = cur_c.d2_hi = cur_c.d3_hi = static_cast<float>(dhi);
    cur_c.d5_lo = cur_c.d10_lo = cur_c.d20_lo = cur_c.d2_lo = cur_c.d3_lo = static_cast<float>(dlo);
    cur_c.ema50 = static_cast<float>(ema50); cur_c.ema200 = static_cast<float>(ema200);
    cur_c.rsi2 = 50.0f; cur_c.prev_d_cl = static_cast<float>(dcl);

    for (size_t i = 0; i < n; ++i) {
        double mh = 0.5*(bh[i]+ah[i]), ml = 0.5*(bl[i]+al[i]), mc = 0.5*(bc[i]+ac[i]);
        if (di[i] != cd) {
            // Strictly causal completed daily bar updates!
            double chg = dcl - prev_dcl;
            double g = chg > 0 ? chg : 0.0, l = chg < 0 ? -chg : 0.0;
            avg_g = 0.5 * avg_g + 0.5 * g;
            avg_l = 0.5 * avg_l + 0.5 * l;
            rsi2 = (avg_l < 1e-12) ? (avg_g > 1e-12 ? 100.0 : 50.0) : (100.0 - 100.0 / (1.0 + avg_g / avg_l));
            ema50 += a50 * (dcl - ema50);
            ema200 += a200 * (dcl - ema200);
            prev_dcl = dcl;

            rhi[rpos] = dhi; rlo[rpos] = dlo; rpos = (rpos+1)&31; if (rlen < 32) rlen++;
            auto calc = [&](int L, float& oh, float& ol) {
                int k = std::min(rlen, L); double mx = -1e18, mn = 1e18;
                for (int j = 1; j <= k; ++j) { int idx = (rpos-j)&31; if (rhi[idx]>mx) mx=rhi[idx]; if (rlo[idx]<mn) mn=rlo[idx]; }
                oh = static_cast<float>(mx); ol = static_cast<float>(mn);
            };
            calc(2, cur_c.d2_hi, cur_c.d2_lo);
            calc(3, cur_c.d3_hi, cur_c.d3_lo);
            calc(5, cur_c.d5_hi, cur_c.d5_lo);
            calc(10, cur_c.d10_hi, cur_c.d10_lo);
            calc(20, cur_c.d20_hi, cur_c.d20_lo);
            cur_c.ema50 = static_cast<float>(ema50);
            cur_c.ema200 = static_cast<float>(ema200);
            cur_c.rsi2 = static_cast<float>(rsi2);
            cur_c.prev_d_cl = static_cast<float>(prev_dcl);

            cd = di[i]; dhi = mh; dlo = ml; dcl = mc;
        } else {
            if (mh > dhi) dhi = mh;
            if (ml < dlo) dlo = ml;
            dcl = mc;
        }

        Bar19& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]); b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]); b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(ad1[i]); b.day_idx = di[i]; b.is_roll = static_cast<uint8_t>(ir[i]);
        b.utc_h = static_cast<uint8_t>((A.ts[i]%86400)/3600);
        b.utc_wd = static_cast<uint8_t>(((A.ts[i]/86400)+3)%7);
        A.ctx[i] = cur_c;
    }
    return 0;
}

// =========================================================================
// EXP 19A: FTMO FUNDED ACCOUNT FULL-LIFECYCLE PAYOUT SIMULATOR (3-YEAR HORIZON)
// Exact FTMO Mechanics:
//   - Start with $100,000 Funded Account
//   - Every 30 calendar days: if Balance & Equity > $100,000 + buffer_usd:
//       withdraw (min(Bal,Eq) - ($100,000 + buffer_usd)) -> trader pockets 80%!
//       (optional scaling: every 120d if total withdrawn+eq >= +10%, scale balance +25% up to $200k!)
//   - Strict -5% Daily Loss & -10% Total Loss (relative to $100,000 initial balance) -> account terminated!
// =========================================================================
struct FundedEng19 {
    int32_t slot, don_days;
    double risk_pct, trail_atr;
};

struct FundedRes19 {
    int32_t breached;       // 0=Survived full horizon, 2=FailDaily, 3=FailTotal
    int32_t days_alive;
    int32_t n_payouts;
    double trader_cash_usd; // Total 80% real USD cash withdrawn into trader's bank!
    double final_eq;
    double max_dd_pct;
};

static FundedRes19 sim_funded_one(const FundedEng19* engs, int ne, int64_t start_ts,
                                  double horizon_days, double buffer_usd, double daily_cap_pct) {
    FundedRes19 res; std::memset(&res, 0, sizeof(res));
    bool used[MAX_A19] = {false}; int alist[MAX_A19], na = 0;
    for (int e = 0; e < ne; ++e) if (!used[engs[e].slot]) { used[engs[e].slot] = true; alist[na++] = engs[e].slot; }
    size_t pos[MAX_A19] = {0}; double lb[MAX_A19] = {0}, la[MAX_A19] = {0};
    for (int i = 0; i < na; ++i) {
        int s = alist[i];
        auto it = std::lower_bound(G19[s].ts.begin(), G19[s].ts.end(), start_ts);
        pos[s] = static_cast<size_t>(it - G19[s].ts.begin());
        if (pos[s] < static_cast<size_t>(G19[s].n_bars)) { lb[s] = G19[s].bars[pos[s]].bo; la[s] = G19[s].bars[pos[s]].ao; }
    }
    struct St { int dir = 0; double lot = 0, ent = 0, sl = 0, pk = 0; int32_t tday = -999999; };
    std::vector<St> st(ne);

    const double init_b = 100000.0, fail_tot = 90000.0;
    double bal = init_b, eq = init_b, pk = init_b, day_eq = init_b;
    int64_t t_first = 0, cur_d = start_ts / 86400, last_pay_ts = start_ts;
    bool dpaused = false;

    auto cls = [&](int e, double pxr) {
        const Asset19& A = G19[engs[e].slot]; St& x = st[e];
        double px = x.dir > 0 ? (pxr - A.sc) : (pxr + A.sc);
        double gp = x.dir > 0 ? pnl19((px - x.ent)*x.lot, px, A.cs, A.jpy) : pnl19((x.ent - px)*x.lot, px, A.cs, A.jpy);
        bal += gp - 0.5*A.comm*x.lot;
        x.dir = 0; x.lot = x.ent = x.sl = x.pk = 0;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (pos[s] < static_cast<size_t>(G19[s].n_bars)) {
                int64_t ts = G19[s].ts[pos[s]];
                if (ts < t_now) t_now = ts;
            }
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; last_pay_ts = t_now; }
        double el = static_cast<double>(t_now - t_first) / 86400.0;
        if (el >= horizon_days) { res.days_alive = static_cast<int32_t>(el); break; }

        int64_t nd = t_now / 86400;
        if (nd != cur_d) {
            cur_d = nd;
            // Monthly 30-day Payout Check (only withdraw safe realized profit above init_b + buffer_usd!)
            if ((t_now - last_pay_ts) >= 30 * 86400) {
                double safe_eq = std::min(bal, eq);
                double floor_keep = init_b + buffer_usd;
                if (safe_eq > floor_keep + 200.0) { // min $200 payout
                    double gross_w = safe_eq - floor_keep;
                    bal -= gross_w;
                    eq  -= gross_w;
                    pk = std::max(eq, pk - gross_w);
                    res.trader_cash_usd += gross_w * 0.80; // 80% FTMO profit split!
                    res.n_payouts++;
                }
                last_pay_ts = t_now;
            }
            day_eq = std::max(bal, eq);
            dpaused = false;
        }

        bool adv[MAX_A19] = {false}; const Bar19* bp[MAX_A19] = {nullptr}; const Ctx19* cp[MAX_A19] = {nullptr};
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (pos[s] < static_cast<size_t>(G19[s].n_bars) && G19[s].ts[pos[s]] == t_now) {
                adv[s] = true; bp[s] = &G19[s].bars[pos[s]]; cp[s] = &G19[s].ctx[pos[s]]; pos[s]++;
            }
        }

        bool work = false;
        for (int e = 0; e < ne; ++e) {
            int s = engs[e].slot;
            if (!adv[s]) { if (st[e].dir != 0) work = true; continue; }
            const Bar19& b = *bp[s]; const Asset19& A = G19[s];
            if (b.is_roll > 0 && st[e].dir != 0) {
                double mo = 0.5*(b.bo + b.ao), sw = 0.0;
                if (st[e].dir > 0 && A.swl != 0) sw -= (A.jpy ? st[e].lot*A.cs : st[e].lot*A.cs*mo)*(A.swl/365.0)*b.is_roll;
                if (st[e].dir < 0 && A.sws != 0) sw -= (A.jpy ? st[e].lot*A.cs : st[e].lot*A.cs*mo)*(A.sws/365.0)*b.is_roll;
                bal += sw;
            }
            if (st[e].dir != 0) work = true;
            else if (!dpaused && b.day_idx > st[e].tday && b.utc_h >= 1 && b.utc_h < 20) {
                const Ctx19& c = *cp[s];
                float hi = engs[e].don_days <= 6 ? c.d5_hi : (engs[e].don_days <= 12 ? c.d10_hi : c.d20_hi);
                float lo = engs[e].don_days <= 6 ? c.d5_lo : (engs[e].don_days <= 12 ? c.d10_lo : c.d20_lo);
                if (b.ah > hi || b.bl < lo) work = true;
            }
        }
        if (!work) {
            for (int i = 0; i < na; ++i) { int s = alist[i]; if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; } }
            eq = bal; continue;
        }

        double sb[MAX_A19][4], sa[MAX_A19][4];
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (adv[s]) {
                const Bar19& b = *bp[s]; bool bull = (b.bc >= b.bo);
                sb[s][0]=b.bo; sb[s][1]=bull?b.bl:b.bh; sb[s][2]=bull?b.bh:b.bl; sb[s][3]=b.bc;
                sa[s][0]=b.ao; sa[s][1]=bull?b.al:b.ah; sa[s][2]=bull?b.ah:b.al; sa[s][3]=b.ac;
            } else { for (int k=0;k<4;++k){ sb[s][k]=lb[s]; sa[s][k]=la[s]; } }
        }

        bool done = false;
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int e = 0; e < ne; ++e) {
                if (st[e].dir == 0) continue;
                int s = engs[e].slot; const Asset19& A = G19[s];
                if (st[e].dir > 0) fp += pnl19((sb[s][sub]-st[e].ent)*st[e].lot, sb[s][sub], A.cs, A.jpy) - 0.5*A.comm*st[e].lot;
                else fp += pnl19((st[e].ent-sa[s][sub])*st[e].lot, sa[s][sub], A.cs, A.jpy) - 0.5*A.comm*st[e].lot;
            }
            eq = bal + fp;
            if (eq > pk) pk = eq;
            if (pk > 0) res.max_dd_pct = std::max(res.max_dd_pct, (pk - eq)/pk*100.0);
            double ddd = day_eq > 0 ? ((day_eq - eq)/day_eq*100.0) : 0.0;
            if (ddd >= 5.0) { res.breached = 2; res.days_alive = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (eq <= fail_tot) { res.breached = 3; res.days_alive = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (daily_cap_pct > 0 && ddd >= daily_cap_pct) dpaused = true;

            for (int e = 0; e < ne; ++e) {
                const FundedEng19& ec = engs[e]; int s = ec.slot; if (!adv[s]) continue;
                const Bar19& b = *bp[s]; const Ctx19& c = *cp[s]; const Asset19& A = G19[s];
                double cb = sb[s][sub], ca = sa[s][sub]; St& x = st[e];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                if (x.dir > 0) {
                    if (cb > x.pk) { x.pk = cb; double nsl = x.pk - ec.trail_atr*atr; if (nsl > x.sl) x.sl = nsl; }
                    if (cb <= x.sl) { cls(e, sub==0 && cb<x.sl ? cb : x.sl); x.tday = b.day_idx; }
                } else if (x.dir < 0) {
                    if (ca < x.pk) { x.pk = ca; double nsl = x.pk + ec.trail_atr*atr; if (nsl < x.sl) x.sl = nsl; }
                    if (ca >= x.sl) { cls(e, sub==0 && ca>x.sl ? ca : x.sl); x.tday = b.day_idx; }
                } else if (!dpaused && b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20) {
                    double hi = ec.don_days <= 6 ? c.d5_hi : (ec.don_days <= 12 ? c.d10_hi : c.d20_hi);
                    double lo = ec.don_days <= 6 ? c.d5_lo : (ec.don_days <= 12 ? c.d10_lo : c.d20_lo);
                    double sld = ec.trail_atr*atr; double r1 = pnl19(sld, 0.5*(cb+ca), A.cs, A.jpy);
                    if (hi > lo && r1 > 1e-6) {
                        if (ca > hi) {
                            x.lot = rlot19((init_b*ec.risk_pct)/r1); x.ent = ((sub==0 && ca>hi)?ca:hi) + A.se;
                            x.dir = 1; x.pk = x.ent; x.sl = x.ent - sld; bal -= 0.5*A.comm*x.lot; x.tday = b.day_idx;
                        } else if (cb < lo) {
                            x.lot = rlot19((init_b*ec.risk_pct)/r1); x.ent = ((sub==0 && cb<lo)?cb:lo) - A.se;
                            x.dir = -1; x.pk = x.ent; x.sl = x.ent + sld; bal -= 0.5*A.comm*x.lot; x.tday = b.day_idx;
                        }
                    }
                }
            }
        }
        if (done) break;
        for (int i = 0; i < na; ++i) { int s = alist[i]; if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; } }
    }
    // If survived to end of horizon, include remaining unpaid profit (80% split)
    if (!res.breached && eq > init_b) res.trader_cash_usd += (eq - init_b) * 0.80;
    res.final_eq = eq;
    return res;
}

void run_funded_lifecycle_mc(const FundedEng19* engs, int32_t ne, const int64_t* starts, int32_t ns,
                             double horizon_days, double buffer_usd, double daily_cap, FundedRes19* outs) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < ns; ++i) outs[i] = sim_funded_one(engs, ne, starts[i], horizon_days, buffer_usd, daily_cap);
}

// =========================================================================
// EXP 19B: PILLAR 3 ZERO-MARTINGALE TREND-PULLBACK SNIPER SCANNER (ALL 10 ASSETS!)
// mode:
//   0 = RSI(2) < thresh in D1 EMA50 trend (symmetric Long & Short), exit on D1 > d2_hi/lo or TP or MaxHold
//   1 = RSI(2) < thresh in D1 EMA200 trend (symmetric Long & Short)
//   2 = 3-Day Dip (break d3_lo in EMA50 uptrend / d3_hi in EMA50 downtrend), exit on d2_hi/lo or TP
//   3 = RSI(2) < thresh in EMA50 LONG-ONLY (for Gold/Oil structural drift!)
// =========================================================================
struct PullbackCfg {
    int32_t slot, mode, max_hold_days, _pad;
    double rsi_thresh, sl_atr, tp_rr, risk_pct;
};
struct PullbackRes {
    int32_t trades, wins;
    double cagr, max_dd, calmar, sharpe, pf;
};

static PullbackRes eval_pullback_one(const PullbackCfg& pc) {
    PullbackRes out; std::memset(&out, 0, sizeof(out));
    const Asset19& A = G19[pc.slot];
    size_t n = static_cast<size_t>(A.n_bars);
    if (n < 5000) return out;

    double init_b = 100000.0, bal = init_b, eq = init_b, pk = init_b, mdd = 0.0;
    double gw = 0.0, gl = 0.0;
    int dir = 0; double lot = 0, ent = 0, sl = 0, tp = 0, rcm = 0, rsw = 0;
    int32_t ent_day = -999999, last_day = -999999;
    int64_t cur_d = A.ts[0] / 86400; double prev_deq = init_b;
    std::vector<double> dr; dr.reserve(4000);

    auto cls = [&](double pxr) {
        double px = dir > 0 ? (pxr - A.sc) : (pxr + A.sc);
        double gp = dir > 0 ? pnl19((px - ent)*lot, px, A.cs, A.jpy) : pnl19((ent - px)*lot, px, A.cs, A.jpy);
        double real = gp - 0.5*A.comm*lot;
        bal += real;
        double net = real - rcm + rsw;
        out.trades++;
        if (net > 0) { out.wins++; gw += net; } else gl += (-net);
        dir = 0; lot = ent = sl = tp = rcm = rsw = 0;
    };

    for (size_t i = 0; i < n; ++i) {
        const Bar19& b = A.bars[i]; const Ctx19& c = A.ctx[i];
        int64_t nd = A.ts[i] / 86400;
        if (nd != cur_d) {
            if (prev_deq > 1.0) dr.push_back((eq - prev_deq)/prev_deq);
            prev_deq = eq; cur_d = nd;
        }
        if (b.is_roll > 0 && dir != 0) {
            double mo = 0.5*(b.bo+b.ao), sw = 0.0;
            if (dir > 0 && A.swl != 0) sw -= (A.jpy ? lot*A.cs : lot*A.cs*mo)*(A.swl/365.0)*b.is_roll;
            if (dir < 0 && A.sws != 0) sw -= (A.jpy ? lot*A.cs : lot*A.cs*mo)*(A.sws/365.0)*b.is_roll;
            bal += sw; rsw += sw;
        }
        if (dir == 0 && (b.day_idx <= last_day || b.utc_h < 1 || b.utc_h >= 20)) { eq = bal; continue; }

        bool bull = (b.bc >= b.bo);
        double sb[4] = {b.bo, bull?b.bl:b.bh, bull?b.bh:b.bl, b.bc};
        double sa[4] = {b.ao, bull?b.al:b.ah, bull?b.ah:b.al, b.ac};

        for (int sub = 0; sub < 4; ++sub) {
            double cb = sb[sub], ca = sa[sub];
            double fp = 0.0;
            if (dir > 0) fp = pnl19((cb - ent)*lot, cb, A.cs, A.jpy) - 0.5*A.comm*lot;
            else if (dir < 0) fp = pnl19((ent - ca)*lot, ca, A.cs, A.jpy) - 0.5*A.comm*lot;
            eq = bal + fp;
            if (eq > pk) pk = eq;
            if (pk > 0) mdd = std::max(mdd, (pk - eq)/pk*100.0);

            if (dir != 0) {
                bool time_up = (pc.max_hold_days > 0 && (b.day_idx - ent_day) >= pc.max_hold_days && b.utc_h >= 19);
                if (dir > 0) {
                    if (cb <= sl) cls(sub==0 && cb<sl ? cb : sl);
                    else if (tp > 0 && cb >= tp) cls(tp);
                    else if (b.day_idx > ent_day && cb >= c.d2_hi) cls(cb);
                    else if (time_up) cls(cb);
                } else {
                    if (ca >= sl) cls(sub==0 && ca>sl ? ca : sl);
                    else if (tp > 0 && ca <= tp) cls(tp);
                    else if (b.day_idx > ent_day && ca <= c.d2_lo) cls(ca);
                    else if (time_up) cls(ca);
                }
            } else if (b.day_idx > last_day && b.utc_h >= 1 && b.utc_h < 20) {
                double ema = (pc.mode == 1) ? c.ema200 : c.ema50;
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                int wd = 0; double px_ent = 0.0;
                if (pc.mode == 0 || pc.mode == 1 || pc.mode == 3) {
                    if (sub == 0 && b.utc_h == 1) { // Enter cleanly once per day at 01:00 UTC after completed D1 RSI(2) signal!
                        if (c.prev_d_cl > ema && c.rsi2 <= pc.rsi_thresh) { wd = 1; px_ent = ca; }
                        else if (pc.mode != 3 && c.prev_d_cl < ema && c.rsi2 >= (100.0 - pc.rsi_thresh)) { wd = -1; px_ent = cb; }
                    }
                } else if (pc.mode == 2) {
                    if (c.prev_d_cl > ema && cb <= c.d3_lo) { wd = 1; px_ent = ca; }
                    else if (c.prev_d_cl < ema && ca >= c.d3_hi) { wd = -1; px_ent = cb; }
                }
                if (wd != 0) {
                    double sld = pc.sl_atr * atr;
                    double r1 = pnl19(sld, 0.5*(cb+ca), A.cs, A.jpy);
                    if (r1 > 1e-6) {
                        lot = rlot19((init_b * pc.risk_pct) / r1);
                        ent = wd > 0 ? (px_ent + A.se) : (px_ent - A.se);
                        dir = wd; sl = dir > 0 ? (ent - sld) : (ent + sld);
                        tp = pc.tp_rr > 0 ? (dir > 0 ? ent + sld*pc.tp_rr : ent - sld*pc.tp_rr) : 0.0;
                        double cc = 0.5*A.comm*lot; bal -= cc; rcm = cc; rsw = 0;
                        ent_day = b.day_idx; last_day = b.day_idx;
                    }
                }
            }
        }
    }
    if (dir != 0) cls(dir > 0 ? A.bars[n-1].bc : A.bars[n-1].ac);
    double yrs = static_cast<double>(A.ts[n-1] - A.ts[0]) / (365.25*86400.0);
    out.cagr = (bal > 0 && yrs > 0.1) ? ((std::pow(bal/init_b, 1.0/yrs) - 1.0)*100.0) : -100.0;
    out.max_dd = mdd;
    out.calmar = mdd > 0.01 ? (out.cagr / mdd) : 0.0;
    double sh = 0.0;
    if (dr.size() > 30) {
        double m = 0; for (double r : dr) m += r; m /= dr.size();
        double v = 0; for (double r : dr) { double d = r - m; v += d*d; }
        double sd = std::sqrt(v / dr.size());
        if (sd > 1e-12) sh = (m / sd) * std::sqrt(252.0);
    }
    out.sharpe = sh;
    out.pf = gl > 1e-6 ? (gw / gl) : 0.0;
    return out;
}

void run_pullback_scan(const PullbackCfg* cfgs, PullbackRes* outs, int32_t count) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < count; ++i) outs[i] = eval_pullback_one(cfgs[i]);
}

} // extern "C"
