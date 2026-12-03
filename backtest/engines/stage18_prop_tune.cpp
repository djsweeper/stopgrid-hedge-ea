#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <vector>
#include <omp.h>

struct alignas(64) PBar18 {
    float bo, bh, bl, bc, ao, ah, al, ac, atr_d1;
    int32_t day_idx;
    uint8_t is_roll, utc_h, utc_wd, _p;
};
struct PCtx18 { float d5_hi, d5_lo, d10_hi, d10_lo, d20_hi, d20_lo; };
struct PAsset18 {
    int64_t n_bars = 0;
    double cs = 100.0, min_step = 1.0, slp_e = 0.25, slp_c = 0.12, comm = 7.0, sw_l = 0.045, sw_s = 0.005;
    int32_t is_jpy = 0;
    std::vector<int64_t> ts_sec;
    std::vector<PBar18> bars;
    std::vector<PCtx18> ctx;
};

static constexpr int MAX_A18 = 6;
static PAsset18 G18[MAX_A18];

static inline double pnl18(double dl, double px, double cs, int jpy) { return jpy ? (dl * cs / px) : (dl * cs); }
static inline double rlot18(double x, double mx = 25.0) { return std::max(0.01, std::min(mx, std::floor(x * 100.0 + 0.5) * 0.01)); }

struct CtaEng18 {
    int32_t slot, don_days;
    double risk_pct, trail_atr, be_trigger_r; // be_trigger_r: 0=Off, else move SL to entry+0.1R when profit >= be_trigger_r * init_sl
};

struct PropRes18 {
    int32_t outcome; // 1=PASS, 2=FAIL_DAY, 3=FAIL_TOT, 0=TO
    int32_t days_used;
    int32_t trades;
    double max_dd;
};

extern "C" {

int load_s18(int slot, const char* path, double cs, int is_jpy, double ms, double se, double sc, double cm, double swl, double sws) {
    FILE* f = std::fopen(path, "rb"); if (!f) return -1;
    int64_t hdr[3]; if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    PAsset18& A = G18[slot];
    A.n_bars = hdr[0]; A.cs = cs; A.is_jpy = is_jpy; A.min_step = ms; A.slp_e = se; A.slp_c = sc; A.comm = cm; A.sw_l = swl; A.sw_s = sws;
    A.ts_sec.resize(n);
    std::vector<int32_t> di(n), ir(n);
    std::vector<double> bo(n), bh(n), bl(n), bc(n), ao(n), ah(n), al(n), ac(n), ad1(n), ah1(n);
    bool ok = true;
    ok &= (std::fread(A.ts_sec.data(), sizeof(int64_t), n, f) == n);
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
    double dhi = 0.5*(bh[0]+ah[0]), dlo = 0.5*(bl[0]+al[0]);
    float c5h = static_cast<float>(dhi), c5l = static_cast<float>(dlo), c10h = c5h, c10l = c5l, c20h = c5h, c20l = c5l;

    for (size_t i = 0; i < n; ++i) {
        double mh = 0.5*(bh[i]+ah[i]), ml = 0.5*(bl[i]+al[i]);
        if (di[i] != cd) {
            rhi[rpos] = dhi; rlo[rpos] = dlo; rpos = (rpos+1)&31; if (rlen < 32) rlen++;
            auto calc = [&](int L, float& oh, float& ol) {
                int k = std::min(rlen, L); double mx = -1e18, mn = 1e18;
                for (int j = 1; j <= k; ++j) { int idx = (rpos-j)&31; if (rhi[idx]>mx) mx=rhi[idx]; if (rlo[idx]<mn) mn=rlo[idx]; }
                oh = static_cast<float>(mx); ol = static_cast<float>(mn);
            };
            calc(5, c5h, c5l); calc(10, c10h, c10l); calc(20, c20h, c20l);
            cd = di[i]; dhi = mh; dlo = ml;
        } else { if (mh > dhi) dhi = mh; if (ml < dlo) dlo = ml; }

        PBar18& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]); b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]); b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(ad1[i]); b.day_idx = di[i]; b.is_roll = static_cast<uint8_t>(ir[i]);
        b.utc_h = static_cast<uint8_t>((A.ts_sec[i]%86400)/3600);
        b.utc_wd = static_cast<uint8_t>(((A.ts_sec[i]/86400)+3)%7);
        A.ctx[i] = {c5h, c5l, c10h, c10l, c20h, c20l};
    }
    return 0;
}

static PropRes18 run_one(const CtaEng18* engs, int ne, int64_t start_ts, double tgt_pct,
                         double max_days, int close_fri_h, double daily_cap_pct) {
    PropRes18 res; std::memset(&res, 0, sizeof(res));
    bool used[MAX_A18] = {false}; int alist[MAX_A18], na = 0;
    for (int e = 0; e < ne; ++e) if (!used[engs[e].slot]) { used[engs[e].slot] = true; alist[na++] = engs[e].slot; }
    size_t pos[MAX_A18] = {0}; double lb[MAX_A18] = {0}, la[MAX_A18] = {0};
    for (int i = 0; i < na; ++i) {
        int s = alist[i];
        auto it = std::lower_bound(G18[s].ts_sec.begin(), G18[s].ts_sec.end(), start_ts);
        pos[s] = static_cast<size_t>(it - G18[s].ts_sec.begin());
        if (pos[s] < static_cast<size_t>(G18[s].n_bars)) { lb[s] = G18[s].bars[pos[s]].bo; la[s] = G18[s].bars[pos[s]].ao; }
    }
    struct St { int dir = 0; double lot = 0, ent = 0, sl = 0, init_r = 0, pk = 0; int32_t tday = -999999; bool be_done = false; };
    std::vector<St> st(ne);

    const double init_b = 100000.0, pass_eq = init_b*(1.0 + tgt_pct/100.0), fail_tot = init_b*0.90;
    double bal = init_b, eq = init_b, pk = init_b, day_eq = init_b;
    int64_t t_first = 0, cur_d = start_ts / 86400;
    bool dpaused = false;

    auto cls = [&](int e, double pxr) {
        const PAsset18& A = G18[engs[e].slot]; St& x = st[e];
        double px = x.dir > 0 ? (pxr - A.slp_c) : (pxr + A.slp_c);
        double gp = x.dir > 0 ? pnl18((px - x.ent)*x.lot, px, A.cs, A.is_jpy) : pnl18((x.ent - px)*x.lot, px, A.cs, A.is_jpy);
        bal += gp - 0.5*A.comm*x.lot;
        res.trades++; x.dir = 0; x.lot = x.ent = x.sl = x.init_r = x.pk = 0; x.be_done = false;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (pos[s] < static_cast<size_t>(G18[s].n_bars)) {
                int64_t ts = G18[s].ts_sec[pos[s]];
                if (ts < t_now) t_now = ts;
            }
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; }
        double el = static_cast<double>(t_now - t_first) / 86400.0;
        if (max_days > 0 && el >= max_days) break;
        int64_t nd = t_now / 86400;
        if (nd != cur_d) { cur_d = nd; day_eq = std::max(bal, eq); dpaused = false; }

        bool adv[MAX_A18] = {false}; const PBar18* bp[MAX_A18] = {nullptr}; const PCtx18* cp[MAX_A18] = {nullptr};
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (pos[s] < static_cast<size_t>(G18[s].n_bars) && G18[s].ts_sec[pos[s]] == t_now) {
                adv[s] = true; bp[s] = &G18[s].bars[pos[s]]; cp[s] = &G18[s].ctx[pos[s]]; pos[s]++;
            }
        }

        bool work = false;
        for (int e = 0; e < ne; ++e) {
            const CtaEng18& ec = engs[e]; int s = ec.slot;
            if (!adv[s]) { if (st[e].dir != 0) work = true; continue; }
            const PBar18& b = *bp[s]; const PAsset18& A = G18[s];
            if (b.is_roll > 0 && st[e].dir != 0) {
                double mo = 0.5*(b.bo + b.ao), sw = 0.0;
                if (st[e].dir > 0 && A.sw_l != 0) sw -= (A.is_jpy ? st[e].lot*A.cs : st[e].lot*A.cs*mo)*(A.sw_l/365.0)*b.is_roll;
                if (st[e].dir < 0 && A.sw_s != 0) sw -= (A.is_jpy ? st[e].lot*A.cs : st[e].lot*A.cs*mo)*(A.sw_s/365.0)*b.is_roll;
                bal += sw;
            }
            // FTMO Standard (No Weekend Holding!) option: close Friday >= close_fri_h UTC!
            if (close_fri_h >= 0 && st[e].dir != 0 && b.utc_wd == 4 && b.utc_h >= close_fri_h) {
                cls(e, st[e].dir > 0 ? b.bo : b.ao);
                st[e].tday = b.day_idx;
            }
            if (st[e].dir != 0) work = true;
            else if (!dpaused && b.day_idx > st[e].tday && b.utc_h >= 1 && b.utc_h < 20 && !(close_fri_h >= 0 && b.utc_wd == 4 && b.utc_h >= close_fri_h - 1)) {
                const PCtx18& c = *cp[s];
                float hi = ec.don_days <= 6 ? c.d5_hi : (ec.don_days <= 12 ? c.d10_hi : c.d20_hi);
                float lo = ec.don_days <= 6 ? c.d5_lo : (ec.don_days <= 12 ? c.d10_lo : c.d20_lo);
                if (b.ah > hi || b.bl < lo) work = true;
            }
        }
        if (!work) {
            for (int i = 0; i < na; ++i) { int s = alist[i]; if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; } }
            eq = bal;
            if (eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); break; }
            continue;
        }

        double sb[MAX_A18][4], sa[MAX_A18][4];
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (adv[s]) {
                const PBar18& b = *bp[s]; bool bull = (b.bc >= b.bo);
                sb[s][0]=b.bo; sb[s][1]=bull?b.bl:b.bh; sb[s][2]=bull?b.bh:b.bl; sb[s][3]=b.bc;
                sa[s][0]=b.ao; sa[s][1]=bull?b.al:b.ah; sa[s][2]=bull?b.ah:b.al; sa[s][3]=b.ac;
            } else { for (int k=0;k<4;++k){ sb[s][k]=lb[s]; sa[s][k]=la[s]; } }
        }

        bool done = false;
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int e = 0; e < ne; ++e) {
                if (st[e].dir == 0) continue;
                int s = engs[e].slot; const PAsset18& A = G18[s];
                if (st[e].dir > 0) fp += pnl18((sb[s][sub]-st[e].ent)*st[e].lot, sb[s][sub], A.cs, A.is_jpy) - 0.5*A.comm*st[e].lot;
                else fp += pnl18((st[e].ent-sa[s][sub])*st[e].lot, sa[s][sub], A.cs, A.is_jpy) - 0.5*A.comm*st[e].lot;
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
                const CtaEng18& ec = engs[e]; int s = ec.slot; if (!adv[s]) continue;
                const PBar18& b = *bp[s]; const PCtx18& c = *cp[s]; const PAsset18& A = G18[s];
                double cb = sb[s][sub], ca = sa[s][sub]; St& x = st[e];
                double atr = std::max(A.min_step, static_cast<double>(b.atr_d1));
                if (x.dir > 0) {
                    if (ec.be_trigger_r > 0 && !x.be_done && (cb - x.ent) >= ec.be_trigger_r * x.init_r) {
                        x.be_done = true;
                        double be_sl = x.ent + 0.05 * x.init_r;
                        if (be_sl > x.sl) x.sl = be_sl;
                    }
                    if (cb > x.pk) { x.pk = cb; double nsl = x.pk - ec.trail_atr * atr; if (nsl > x.sl) x.sl = nsl; }
                    if (cb <= x.sl) { cls(e, sub == 0 && cb < x.sl ? cb : x.sl); x.tday = b.day_idx; }
                } else if (x.dir < 0) {
                    if (ec.be_trigger_r > 0 && !x.be_done && (x.ent - ca) >= ec.be_trigger_r * x.init_r) {
                        x.be_done = true;
                        double be_sl = x.ent - 0.05 * x.init_r;
                        if (be_sl < x.sl) x.sl = be_sl;
                    }
                    if (ca < x.pk) { x.pk = ca; double nsl = x.pk + ec.trail_atr * atr; if (nsl < x.sl) x.sl = nsl; }
                    if (ca >= x.sl) { cls(e, sub == 0 && ca > x.sl ? ca : x.sl); x.tday = b.day_idx; }
                } else if (!dpaused && b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20 && !(close_fri_h >= 0 && b.utc_wd == 4 && b.utc_h >= close_fri_h - 1)) {
                    double hi = ec.don_days <= 6 ? c.d5_hi : (ec.don_days <= 12 ? c.d10_hi : c.d20_hi);
                    double lo = ec.don_days <= 6 ? c.d5_lo : (ec.don_days <= 12 ? c.d10_lo : c.d20_lo);
                    double sld = ec.trail_atr * atr;
                    double r1 = pnl18(sld, 0.5*(cb+ca), A.cs, A.is_jpy);
                    if (hi > lo && r1 > 1e-6) {
                        if (ca > hi) {
                            x.lot = rlot18((init_b * ec.risk_pct) / r1); x.ent = ((sub==0 && ca>hi) ? ca : hi) + A.slp_e;
                            x.dir = 1; x.pk = x.ent; x.sl = x.ent - sld; x.init_r = sld; x.be_done = false;
                            bal -= 0.5*A.comm*x.lot; x.tday = b.day_idx;
                        } else if (cb < lo) {
                            x.lot = rlot18((init_b * ec.risk_pct) / r1); x.ent = ((sub==0 && cb<lo) ? cb : lo) - A.slp_e;
                            x.dir = -1; x.pk = x.ent; x.sl = x.ent + sld; x.init_r = sld; x.be_done = false;
                            bal -= 0.5*A.comm*x.lot; x.tday = b.day_idx;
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

void run_s18_mc(const CtaEng18* engs, int32_t ne, const int64_t* starts, int32_t ns,
                double tgt_pct, double max_days, int32_t close_fri_h, double daily_cap, PropRes18* outs) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < ns; ++i) outs[i] = run_one(engs, ne, starts[i], tgt_pct, max_days, close_fri_h, daily_cap);
}

} // extern "C"
