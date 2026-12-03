#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <vector>
#include <omp.h>

// =========================================================================
// PART A: ULTRA-FAST OPENMP 2D PARAMETER PLATEAU SCANNER (XAUUSD, ANY DON HOURS 12..72)
// =========================================================================
struct alignas(64) PBar {
    float bo, bh, bl, bc;
    float ao, ah, al, ac;
    float atr_d1, atr_h1;
    float ema20;
    int32_t day_idx;
    int32_t h1_idx;   // index into G_H1_HI/G_H1_LO of the last COMPLETED H1 bar
    uint8_t is_roll;
    uint8_t utc_h;
    uint8_t _p[2];
};

static std::vector<PBar> G_PB;
static std::vector<int64_t> G_PTS;
static std::vector<float> G_H1_HI, G_H1_LO;
static double G_PMED_SP = 0.30;

struct PlateauCfg {
    int32_t e0_don_h;     // 0=Classic ATR, else 12..72 hours
    int32_t e0_tilt;      // 0=Off, 1=EMA20
    int32_t e1_enabled;
    int32_t e1_don_h;
    int32_t e1_tilt;
    int32_t _pad;
    double step_mult;
    double target_val;
    double tilt_mult;
};

struct PlateauRes {
    int32_t blown;
    int32_t rounds;
    double final_eq;
    double cagr;
    double m1_dd;
    double calmar;
    double sharpe;
};

static inline double rlot17(double x, double mx = 100.0) {
    double r = std::floor(x * 100.0 + 0.5) * 0.01;
    return std::max(0.01, std::min(mx, r));
}
static inline double pnl17(double dl, double px, double cs, int jpy) { return jpy ? (dl * cs / px) : (dl * cs); }
static inline double mrg17(double l, double px, double cs, double lev, int jpy) { return jpy ? (l * cs / lev) : (l * cs * px / lev); }

extern "C" {

int load_xau_plateau(const char* path) {
    FILE* f = std::fopen(path, "rb");
    if (!f) return -1;
    int64_t hdr[3];
    if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    G_PTS.resize(n);
    std::vector<int32_t> day_idx(n), is_roll(n);
    std::vector<double> bo(n), bh(n), bl(n), bc(n), ao(n), ah(n), al(n), ac(n), atr_d1(n), atr_h1_in(n);
    bool ok = true;
    ok &= (std::fread(G_PTS.data(), sizeof(int64_t), n, f) == n);
    ok &= (std::fread(day_idx.data(), sizeof(int32_t), n, f) == n);
    ok &= (std::fread(is_roll.data(), sizeof(int32_t), n, f) == n);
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

    G_PB.resize(n);
    G_H1_HI.clear(); G_H1_LO.clear();
    G_H1_HI.reserve(n / 40); G_H1_LO.reserve(n / 40);

    int64_t cur_hb = G_PTS[0] / 3600;
    double h_hi = 0.5*(bh[0]+ah[0]), h_lo = 0.5*(bl[0]+al[0]), h_cl = 0.5*(bc[0]+ac[0]);
    double prev_hcl = 0.5*(bo[0]+ao[0]), h_atr = h_hi - h_lo;
    int h_cnt = 0;

    int32_t cur_d = day_idx[0];
    double d_cl = h_cl, ema20 = d_cl;
    const double a20 = 2.0 / 21.0;

    std::vector<double> sp; sp.reserve(n / 60 + 10);
    for (size_t i = 0; i < n; ++i) {
        if (i % 60 == 0) sp.push_back(ao[i] - bo[i]);
        double mh = 0.5*(bh[i]+ah[i]), ml = 0.5*(bl[i]+al[i]), mc = 0.5*(bc[i]+ac[i]);
        if (day_idx[i] != cur_d) { ema20 += a20 * (d_cl - ema20); cur_d = day_idx[i]; }
        d_cl = mc;

        int64_t hb = G_PTS[i] / 3600;
        if (hb != cur_hb) {
            double tr = std::max(h_hi - h_lo, std::max(std::abs(h_hi - prev_hcl), std::abs(h_lo - prev_hcl)));
            h_cnt++;
            if (h_cnt <= 14) h_atr = ((h_cnt - 1) * h_atr + tr) / h_cnt;
            else h_atr = h_atr * (13.0 / 14.0) + tr * (1.0 / 14.0);
            G_H1_HI.push_back(static_cast<float>(h_hi));
            G_H1_LO.push_back(static_cast<float>(h_lo));
            prev_hcl = h_cl; cur_hb = hb;
            h_hi = mh; h_lo = ml; h_cl = mc;
        } else {
            if (mh > h_hi) h_hi = mh;
            if (ml < h_lo) h_lo = ml;
            h_cl = mc;
        }
        PBar& b = G_PB[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]);
        b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]);
        b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(atr_d1[i]);
        b.atr_h1 = static_cast<float>(h_atr > 0.0 ? h_atr : atr_d1[i]*0.2);
        b.ema20 = static_cast<float>(ema20);
        b.day_idx = day_idx[i];
        b.h1_idx = static_cast<int32_t>(G_H1_HI.size()) - 1;
        b.is_roll = static_cast<uint8_t>(is_roll[i]);
        b.utc_h = static_cast<uint8_t>((G_PTS[i] % 86400) / 3600);
    }
    std::nth_element(sp.begin(), sp.begin() + sp.size()/2, sp.end());
    G_PMED_SP = std::max(1e-5, sp[sp.size()/2]);
    return 0;
}

static PlateauRes eval_plateau_one(const PlateauCfg& pc) {
    PlateauRes res; std::memset(&res, 0, sizeof(res));
    const size_t n = G_PB.size();
    const int ne = pc.e1_enabled ? 2 : 1;
    int don_h[2] = {pc.e0_don_h, pc.e1_don_h};
    int tilt[2]  = {pc.e0_tilt, pc.e1_tilt};

    struct ES {
        bool act = false;
        double ctr = 0, step = 0, tgt = 0, rlot = 0.01;
        int bl = 0, sl = 0, tdir = 0;
        double blot = 0, slot = 0, bnot = 0, snot = 0, rsw = 0, rcm = 0;
        double nb = 1e18, ns = -1e18, boff = 0, soff = 0;
    } st[2];

    const double init_b = 10000.0, cs = 100.0, lev = 500.0, slp_e = 0.25, slp_c = 0.12, hc = 3.5;
    double bal = init_b, eq = init_b, pk = init_b, mdd = 0.0;
    int32_t cur_d = G_PB[0].day_idx;
    double prev_deq = init_b;
    std::vector<double> dret; dret.reserve(3500);

    auto close_e = [&](int k, double cb, double ca) {
        ES& x = st[k];
        double ecb = cb - slp_c, eca = ca + slp_c;
        double bp = x.blot > 0 ? (ecb*x.blot - x.bnot)*cs : 0.0;
        double sp = x.slot > 0 ? (x.snot - eca*x.slot)*cs : 0.0;
        double cc = (x.blot + x.slot)*hc;
        double real = bp + sp - cc;
        double rnet = real - x.rcm + x.rsw;
        double cap = x.tgt - slp_c*(x.blot + x.slot)*cs;
        if (rnet > cap) real -= (rnet - cap);
        bal += real; res.rounds++;
        x.act = false; x.bl = x.sl = 0; x.blot = x.slot = x.bnot = x.snot = x.rsw = x.rcm = 0.0;
    };

    for (size_t i = 0; i < n; ++i) {
        const PBar& b = G_PB[i];
        if (b.day_idx != cur_d) {
            if (prev_deq > 1.0) dret.push_back((eq - prev_deq) / prev_deq);
            prev_deq = eq; cur_d = b.day_idx;
        }
        if (b.is_roll > 0) {
            double mo = 0.5*(b.bo + b.ao);
            for (int k = 0; k < ne; ++k) {
                ES& x = st[k];
                if (!x.act || (x.blot == 0 && x.slot == 0)) continue;
                double sw = -(x.blot*cs*mo*(0.045/365.0) + x.slot*cs*mo*(0.005/365.0)) * b.is_roll;
                bal += sw; x.rsw += sw;
            }
        }
        for (int k = 0; k < ne; ++k) {
            ES& x = st[k];
            if (!x.act && b.utc_h >= 1 && b.utc_h < 20 && (b.ao - b.bo) <= 2.0*G_PMED_SP && b.atr_d1 > 0 && (b.atr_h1/b.atr_d1) <= 0.25) {
                double mid = 0.5*(b.bo + b.ao);
                x.rlot = 0.01;
                x.step = std::max(1.0, b.atr_d1 * 0.90);
                x.ctr = mid;
                x.tdir = tilt[k] ? (mid >= b.ema20 ? 1 : -1) : 0;
                double bf = 0.5*x.step, sf = bf;
                if (don_h[k] > 0 && b.h1_idx >= 0) {
                    int L = std::min(don_h[k], b.h1_idx + 1);
                    float mx = -1e18f, mn = 1e18f;
                    for (int j = 0; j < L; ++j) {
                        float vh = G_H1_HI[b.h1_idx - j], vl = G_H1_LO[b.h1_idx - j];
                        if (vh > mx) mx = vh;
                        if (vl < mn) mn = vl;
                    }
                    double pad = std::max(0.5, b.atr_d1 * 0.20);
                    double bt = std::max(static_cast<double>(mx), static_cast<double>(b.ao) + pad);
                    double s_t = std::min(static_cast<double>(mn), static_cast<double>(b.bo) - pad);
                    x.step = std::max(1.0, std::min(b.atr_d1*1.40, std::max(b.atr_d1*0.50, bt - s_t)));
                    x.ctr = 0.5*(bt + s_t);
                    bf = bt - x.ctr; sf = x.ctr - s_t;
                }
                x.tgt = std::max(5.0, pc.target_val * b.atr_d1 * x.rlot * cs);
                x.act = true; x.bl = x.sl = 0; x.blot = x.slot = x.bnot = x.snot = x.rsw = x.rcm = 0.0;
                x.boff = bf; x.soff = sf; x.nb = x.ctr + bf; x.ns = x.ctr - sf;
            }
        }
        bool work = false;
        for (int k = 0; k < ne; ++k) if (st[k].act && (st[k].blot > 0 || st[k].slot > 0 || b.ah >= st[k].nb || b.bl <= st[k].ns)) { work = true; break; }
        if (!work) { eq = bal; continue; }

        bool bull = (b.bc >= b.bo);
        double sb[4] = {b.bo, bull ? b.bl : b.bh, bull ? b.bh : b.bl, b.bc};
        double sa[4] = {b.ao, bull ? b.al : b.ah, bull ? b.ah : b.al, b.ac};
        for (int sub = 0; sub < 4; ++sub) {
            double cb = sb[sub], ca = sa[sub], fp = 0.0, tb = 0.0, ts = 0.0;
            for (int k = 0; k < ne; ++k) {
                const ES& x = st[k];
                if (!x.act) continue;
                if (x.blot > 0) { fp += (cb*x.blot - x.bnot)*cs - x.blot*hc; tb += x.blot; }
                if (x.slot > 0) { fp += (x.snot - ca*x.slot)*cs - x.slot*hc; ts += x.slot; }
            }
            eq = bal + fp;
            double um = std::max(tb, ts)*cs*0.5*(cb+ca)/lev;
            if (eq > pk) pk = eq;
            if (pk > 0) mdd = std::max(mdd, (pk - eq)/pk*100.0);
            if (eq <= 0.0 || (um > 0.0 && eq <= 0.50*um)) { res.blown = 1; eq = 0.0; break; }

            for (int k = 0; k < ne; ++k) {
                ES& x = st[k]; if (!x.act) continue;
                if (x.blot > 0 || x.slot > 0) {
                    double p = (x.blot > 0 ? ((cb*x.blot - x.bnot)*cs - x.blot*hc) : 0.0) +
                               (x.slot > 0 ? ((x.snot - ca*x.slot)*cs - x.slot*hc) : 0.0);
                    if (p - x.rcm + x.rsw >= x.tgt) { close_e(k, cb, ca); continue; }
                }
                int g = 0;
                while (x.act && ca >= x.nb && x.bl < 40 && ++g < 20) {
                    double fill = ((sub == 0 && ca > x.nb) ? ca : x.nb) + slp_e;
                    if (x.bl == 0 && x.sl == 0 && tilt[k] && x.tdir > 0) {
                        x.rlot = rlot17(x.rlot * pc.tilt_mult);
                        x.tgt = std::max(5.0*(x.rlot/0.01), pc.target_val * b.atr_d1 * x.rlot * cs);
                    }
                    x.bl++; double lot = rlot17(x.rlot * std::pow(2.0, x.bl - 1));
                    bal -= lot*hc; x.rcm += lot*hc; x.blot += lot; x.bnot += fill*lot;
                    x.boff += x.step * std::pow(pc.step_mult, x.bl - 1); x.nb = x.ctr + x.boff;
                    double p = (cb*x.blot - x.bnot)*cs - x.blot*hc + (x.slot > 0 ? ((x.snot - ca*x.slot)*cs - x.slot*hc) : 0.0);
                    if (p - x.rcm + x.rsw >= x.tgt) { close_e(k, cb, ca); break; }
                }
                g = 0;
                while (x.act && cb <= x.ns && x.sl < 40 && ++g < 20) {
                    double fill = ((sub == 0 && cb < x.ns) ? cb : x.ns) - slp_e;
                    if (x.bl == 0 && x.sl == 0 && tilt[k] && x.tdir < 0) {
                        x.rlot = rlot17(x.rlot * pc.tilt_mult);
                        x.tgt = std::max(5.0*(x.rlot/0.01), pc.target_val * b.atr_d1 * x.rlot * cs);
                    }
                    x.sl++; double lot = rlot17(x.rlot * std::pow(2.0, x.sl - 1));
                    bal -= lot*hc; x.rcm += lot*hc; x.slot += lot; x.snot += fill*lot;
                    x.soff += x.step * std::pow(pc.step_mult, x.sl - 1); x.ns = x.ctr - x.soff;
                    double p = (x.blot > 0 ? ((cb*x.blot - x.bnot)*cs - x.blot*hc) : 0.0) + (x.snot - ca*x.slot)*cs - x.slot*hc;
                    if (p - x.rcm + x.rsw >= x.tgt) { close_e(k, cb, ca); break; }
                }
            }
        }
        if (res.blown) break;
    }
    double yrs = static_cast<double>(G_PTS.back() - G_PTS.front()) / (365.25 * 86400.0);
    res.final_eq = res.blown ? 0.0 : eq;
    res.cagr = (!res.blown && eq > 0) ? ((std::pow(eq / init_b, 1.0 / yrs) - 1.0) * 100.0) : -100.0;
    res.m1_dd = res.blown ? 100.0 : mdd;
    res.calmar = (!res.blown && mdd > 0.01) ? (res.cagr / mdd) : -99.0;
    double sh = 0.0;
    if (!res.blown && dret.size() > 30) {
        double m = 0; for (double r : dret) m += r; m /= dret.size();
        double v = 0; for (double r : dret) { double d = r - m; v += d*d; }
        double sd = std::sqrt(v / dret.size());
        if (sd > 1e-12) sh = (m / sd) * std::sqrt(252.0);
    }
    res.sharpe = sh;
    return res;
}

void run_plateau_batch(const PlateauCfg* cfgs, PlateauRes* outs, int32_t count) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < count; ++i) outs[i] = eval_plateau_one(cfgs[i]);
}

// =========================================================================
// PART B: DXY MACRO COMPASS + EXACT DAILY TIMESTAMPS/LIVE/VAULT CURVE ENGINE
// =========================================================================
struct alignas(64) MBar17 {
    float bo, bh, bl, bc, ao, ah, al, ac, atr_d1, atr_h1;
    int32_t day_idx, ts_rel;
    uint8_t is_rollover, utc_hour, utc_wd, _p;
};
struct MCtx17 {
    float hi[4], lo[4], ema20, d20_hi, d20_lo;
};
struct AStore17 {
    int64_t n_bars = 0, ts0 = 0;
    double median_spread = 0.0;
    std::vector<int64_t> ts_sec;
    std::vector<MBar17> bars;
    std::vector<MCtx17> ctx;
};

static constexpr int MAX_A17 = 11;
static constexpr int MAX_E17 = 16;
static AStore17 G_M17[MAX_A17];

int load_multi_s17(int slot, const char* path, double spread_mult) {
    if (slot < 0 || slot >= MAX_A17) return -9;
    FILE* f = std::fopen(path, "rb");
    if (!f) return -1;
    int64_t hdr[3];
    if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    AStore17& A = G_M17[slot];
    A.n_bars = hdr[0];
    A.ts_sec.resize(n);
    std::vector<int32_t> day_idx(n), is_roll(n);
    std::vector<double> bo(n), bh(n), bl(n), bc(n), ao(n), ah(n), al(n), ac(n), atr_d1(n), atr_h1_in(n);
    bool ok = true;
    ok &= (std::fread(A.ts_sec.data(), sizeof(int64_t), n, f) == n);
    ok &= (std::fread(day_idx.data(), sizeof(int32_t), n, f) == n);
    ok &= (std::fread(is_roll.data(), sizeof(int32_t), n, f) == n);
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
    A.ts0 = A.ts_sec[0]; A.bars.resize(n); A.ctx.resize(n);

    double rhi[128], rlo[128]; int rlen = 0, rpos = 0; const int dlens[4] = {24, 36, 48, 72};
    double drhi[32], drlo[32]; int dlen = 0, dpos = 0;
    int64_t cur_hb = A.ts_sec[0] / 3600;
    double h_hi = 0.5*(bh[0]+ah[0]), h_lo = 0.5*(bl[0]+al[0]), h_cl = 0.5*(bc[0]+ac[0]);
    double prev_hcl = 0.5*(bo[0]+ao[0]), h_atr = h_hi - h_lo; int h_cnt = 0;
    int32_t cur_d = day_idx[0]; double d_hi = h_hi, d_lo = h_lo, d_cl = h_cl, ema20 = d_cl;
    float c_hi[4], c_lo[4], cd20h = static_cast<float>(d_hi), cd20l = static_cast<float>(d_lo);
    for (int k = 0; k < 4; ++k) { c_hi[k] = cd20h; c_lo[k] = cd20l; }
    std::vector<double> sp; sp.reserve(n/60+10);
    const double a20 = 2.0 / 21.0;

    for (size_t i = 0; i < n; ++i) {
        if (i % 60 == 0) sp.push_back(ao[i] - bo[i]);
        double mh = 0.5*(bh[i]+ah[i]), ml = 0.5*(bl[i]+al[i]), mc = 0.5*(bc[i]+ac[i]);
        if (day_idx[i] != cur_d) {
            ema20 += a20*(d_cl - ema20);
            drhi[dpos] = d_hi; drlo[dpos] = d_lo; dpos = (dpos+1)&31; if (dlen < 32) dlen++;
            int l20 = std::min(dlen, 20); double mx = -1e18, mn = 1e18;
            for (int j = 1; j <= l20; ++j) { int idx = (dpos-j)&31; if (drhi[idx]>mx) mx=drhi[idx]; if (drlo[idx]<mn) mn=drlo[idx]; }
            cd20h = static_cast<float>(mx); cd20l = static_cast<float>(mn);
            cur_d = day_idx[i]; d_hi = mh; d_lo = ml; d_cl = mc;
        } else { if (mh > d_hi) d_hi = mh; if (ml < d_lo) d_lo = ml; d_cl = mc; }

        int64_t hb = A.ts_sec[i] / 3600;
        if (hb != cur_hb) {
            double tr = std::max(h_hi-h_lo, std::max(std::abs(h_hi-prev_hcl), std::abs(h_lo-prev_hcl)));
            h_cnt++;
            h_atr = (h_cnt <= 14) ? (((h_cnt-1)*h_atr + tr)/h_cnt) : (h_atr*(13.0/14.0) + tr*(1.0/14.0));
            rhi[rpos] = h_hi; rlo[rpos] = h_lo; rpos = (rpos+1)&127; if (rlen < 128) rlen++;
            for (int k = 0; k < 4; ++k) {
                int L = std::min(rlen, dlens[k]); double mx = -1e18, mn = 1e18;
                for (int j = 1; j <= L; ++j) { int idx = (rpos-j)&127; if (rhi[idx]>mx) mx=rhi[idx]; if (rlo[idx]<mn) mn=rlo[idx]; }
                c_hi[k] = static_cast<float>(mx); c_lo[k] = static_cast<float>(mn);
            }
            prev_hcl = h_cl; cur_hb = hb; h_hi = mh; h_lo = ml; h_cl = mc;
        } else { if (mh > h_hi) h_hi = mh; if (ml < h_lo) h_lo = ml; h_cl = mc; }

        MBar17& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]);
        b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]);
        b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(atr_d1[i]); b.atr_h1 = static_cast<float>(h_atr > 0 ? h_atr : atr_d1[i]*0.2);
        b.day_idx = day_idx[i]; b.ts_rel = static_cast<int32_t>(A.ts_sec[i] - A.ts0);
        b.is_rollover = static_cast<uint8_t>(is_roll[i]);
        b.utc_hour = static_cast<uint8_t>((A.ts_sec[i]%86400)/3600);
        b.utc_wd = static_cast<uint8_t>(((A.ts_sec[i]/86400)+3)%7);

        MCtx17& c = A.ctx[i];
        for (int k = 0; k < 4; ++k) { c.hi[k] = c_hi[k]; c.lo[k] = c_lo[k]; }
        c.ema20 = static_cast<float>(ema20); c.d20_hi = cd20h; c.d20_lo = cd20l;
    }
    std::nth_element(sp.begin(), sp.begin()+sp.size()/2, sp.end());
    A.median_spread = std::max(1e-7, sp[sp.size()/2]);
    return 0;
}

struct MEng17 {
    int32_t asset_slot, engine_type, anchor_mode, step_from_channel;
    int32_t first_half, tilt_mode, is_jpy_quote, dxy_sign; // tilt_mode: 0=Off, 1=SelfEMA20, 2=DXY_Compass(dxy_sign: -1 for XAU/EUR/GBP/NZD, +1 for USDJPY)
    double base_lot, step_val, step_mult, lot_mult, target_val, tilt_lot_mult;
    double contract_size, min_step_floor, slippage_entry, slippage_close, comm_per_lot, swap_long, swap_short;
    double cta_risk_pct, cta_sl_atr;
};

struct MPortCfg17 {
    int32_t n_engines, dxy_slot, _p1, _p2;
    int64_t start_ts;
    double initial_balance, leverage, stopout_level, comp_unit_usd, max_comp_mult, skim_pct;
    MEng17 eng[MAX_E17];
};

struct MPortRes17 {
    int32_t blown, rounds_closed, cta_trades, n_daily;
    double final_live, vault_usd, total_wealth, cagr, m1_dd, daily_dd, calmar, sharpe;
};

void run_multi_s17(const MPortCfg17* pcfg, MPortRes17* out_res, int64_t* out_ts, double* out_live, double* out_vault, int32_t max_pts) {
    const MPortCfg17& cfg = *pcfg;
    MPortRes17 res; std::memset(&res, 0, sizeof(res));
    const int ne = std::max(1, std::min(MAX_E17, cfg.n_engines));
    bool used[MAX_A17] = {false}; int alist[MAX_A17], na = 0;
    for (int e = 0; e < ne; ++e) { int s = cfg.eng[e].asset_slot; if (!used[s]) { used[s] = true; alist[na++] = s; } }
    if (cfg.dxy_slot >= 0 && cfg.dxy_slot < MAX_A17 && !used[cfg.dxy_slot]) { used[cfg.dxy_slot] = true; alist[na++] = cfg.dxy_slot; }

    size_t pos[MAX_A17] = {0}; double lb[MAX_A17] = {0}, la[MAX_A17] = {0};
    int dxy_dir = 0; // +1 if DXY >= EMA20, -1 if DXY < EMA20
    for (int i = 0; i < na; ++i) {
        int s = alist[i];
        auto it = std::lower_bound(G_M17[s].ts_sec.begin(), G_M17[s].ts_sec.end(), cfg.start_ts);
        pos[s] = static_cast<size_t>(it - G_M17[s].ts_sec.begin());
        if (pos[s] < static_cast<size_t>(G_M17[s].n_bars)) { lb[s] = G_M17[s].bars[pos[s]].bo; la[s] = G_M17[s].bars[pos[s]].ao; }
    }

    struct St {
        bool act = false; double ctr = 0, step = 0, tgt = 0, rlot = 0.01;
        int bl = 0, sl = 0, tdir = 0;
        double blot = 0, slot = 0, bnot = 0, snot = 0, rsw = 0, rcm = 0;
        double nb = 1e18, ns = -1e18, boff = 0, soff = 0;
        int cdir = 0; double clot = 0, cent = 0, csl = 0, cpk = 0; int32_t cexd = -999999;
    } st[MAX_E17];

    double bal = cfg.initial_balance, eq = bal, pk = bal, mdd = 0.0, vault = 0.0, hwm = bal;
    int64_t t_first = 0, t_last = cfg.start_ts, cur_day = cfg.start_ts / 86400, last_skim = cfg.start_ts;
    std::vector<int64_t> d_ts; std::vector<double> d_live, d_vlt;
    d_ts.reserve(4000); d_live.reserve(4000); d_vlt.reserve(4000);

    auto close_g = [&](int e, double cb, double ca) {
        St& x = st[e]; const MEng17& es = cfg.eng[e]; double hc = 0.5*es.comm_per_lot;
        double ecb = cb - es.slippage_close, eca = ca + es.slippage_close;
        double bp = x.blot > 0 ? pnl17(ecb*x.blot - x.bnot, ecb, es.contract_size, es.is_jpy_quote) : 0.0;
        double sp = x.slot > 0 ? pnl17(x.snot - eca*x.slot, eca, es.contract_size, es.is_jpy_quote) : 0.0;
        double real = bp + sp - (x.blot + x.slot)*hc;
        double rnet = real - x.rcm + x.rsw;
        double cap = x.tgt - pnl17(es.slippage_close*(x.blot + x.slot), 0.5*(cb+ca), es.contract_size, es.is_jpy_quote);
        if (rnet > cap) real -= (rnet - cap);
        bal += real; res.rounds_closed++;
        x.act = false; x.bl = x.sl = 0; x.blot = x.slot = x.bnot = x.snot = x.rsw = x.rcm = 0.0;
    };
    auto close_c = [&](int e, double pxr, int32_t di) {
        St& x = st[e]; const MEng17& es = cfg.eng[e];
        double px = x.cdir > 0 ? (pxr - es.slippage_close) : (pxr + es.slippage_close);
        double gp = x.cdir > 0 ? pnl17((px - x.cent)*x.clot, px, es.contract_size, es.is_jpy_quote)
                               : pnl17((x.cent - px)*x.clot, px, es.contract_size, es.is_jpy_quote);
        bal += gp - 0.5*es.comm_per_lot*x.clot;
        res.cta_trades++; x.cdir = 0; x.clot = x.cent = x.csl = x.cpk = 0.0; x.cexd = di;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (pos[s] < static_cast<size_t>(G_M17[s].n_bars)) {
                int64_t ts = G_M17[s].ts_sec[pos[s]];
                if (ts < t_now) t_now = ts;
            }
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_day = t_now / 86400; last_skim = t_now; }
        t_last = t_now;

        int64_t nd = t_now / 86400;
        if (nd != cur_day) {
            d_ts.push_back(cur_day * 86400); d_live.push_back(eq); d_vlt.push_back(vault);
            cur_day = nd;
            if (cfg.skim_pct > 0.0 && (t_now - last_skim) >= 90 * 86400) {
                double se = std::min(bal, eq);
                if (se > hwm) {
                    double bk = (se - hwm) * cfg.skim_pct;
                    bal -= bk; eq -= bk; vault += bk; pk = std::max(eq, pk - bk);
                    hwm = std::max(cfg.initial_balance, bal);
                }
                last_skim = t_now;
            }
        }

        bool adv[MAX_A17] = {false}; const MBar17* bp[MAX_A17] = {nullptr}; size_t bidx[MAX_A17] = {0};
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (pos[s] < static_cast<size_t>(G_M17[s].n_bars) && G_M17[s].ts_sec[pos[s]] == t_now) {
                adv[s] = true; bidx[s] = pos[s]; bp[s] = &G_M17[s].bars[pos[s]]; pos[s]++;
            }
        }
        if (cfg.dxy_slot >= 0 && adv[cfg.dxy_slot]) {
            double dm = 0.5*(bp[cfg.dxy_slot]->bo + bp[cfg.dxy_slot]->ao);
            dxy_dir = (dm >= G_M17[cfg.dxy_slot].ctx[bidx[cfg.dxy_slot]].ema20) ? 1 : -1;
        }

        for (int e = 0; e < ne; ++e) {
            const MEng17& es = cfg.eng[e]; int s = es.asset_slot; if (!adv[s]) continue;
            const MBar17& b = *bp[s]; St& x = st[e];
            if (b.is_rollover > 0) {
                double mo = 0.5*(b.bo+b.ao), sw = 0.0;
                if (es.engine_type == 0 && x.act && (x.blot > 0 || x.slot > 0)) {
                    if (x.blot > 0 && es.swap_long != 0) sw -= (es.is_jpy_quote ? x.blot*es.contract_size : x.blot*es.contract_size*mo)*(es.swap_long/365.0)*b.is_rollover;
                    if (x.slot > 0 && es.swap_short != 0) sw -= (es.is_jpy_quote ? x.slot*es.contract_size : x.slot*es.contract_size*mo)*(es.swap_short/365.0)*b.is_rollover;
                    bal += sw; x.rsw += sw;
                } else if (es.engine_type == 1 && x.cdir != 0) {
                    if (x.cdir > 0 && es.swap_long != 0) sw -= (es.is_jpy_quote ? x.clot*es.contract_size : x.clot*es.contract_size*mo)*(es.swap_long/365.0)*b.is_rollover;
                    if (x.cdir < 0 && es.swap_short != 0) sw -= (es.is_jpy_quote ? x.clot*es.contract_size : x.clot*es.contract_size*mo)*(es.swap_short/365.0)*b.is_rollover;
                    bal += sw;
                }
            }
            if (es.engine_type == 0 && !x.act && b.utc_hour >= 1 && b.utc_hour < 20 &&
                (b.ao - b.bo) <= 2.0*G_M17[s].median_spread && b.atr_d1 > 0 && (b.atr_h1/b.atr_d1) <= 0.25) {
                double mid = 0.5*(b.bo+b.ao); const MCtx17& cx = G_M17[s].ctx[bidx[s]];
                double ee = std::min(bal, eq);
                double cm = cfg.comp_unit_usd > 0 ? std::min(cfg.max_comp_mult, std::max(1.0, std::floor(ee / cfg.comp_unit_usd))) : 1.0;
                x.rlot = rlot17(es.base_lot * cm);
                x.step = std::max(es.min_step_floor, b.atr_d1 * es.step_val);
                x.ctr = mid;
                if (es.tilt_mode == 1) x.tdir = (mid >= cx.ema20) ? 1 : -1;
                else if (es.tilt_mode == 2) x.tdir = (dxy_dir != 0) ? (dxy_dir * es.dxy_sign) : ((mid >= cx.ema20) ? 1 : -1);
                else x.tdir = 0;

                double bf = es.first_half ? 0.5*x.step : x.step, sf = bf;
                if (es.anchor_mode >= 1 && es.anchor_mode <= 4) {
                    int ai = es.anchor_mode - 1;
                    double pad = std::max(es.min_step_floor*0.5, b.atr_d1*0.20);
                    double bt = std::max(static_cast<double>(cx.hi[ai]), static_cast<double>(b.ao)+pad);
                    double s_t = std::min(static_cast<double>(cx.lo[ai]), static_cast<double>(b.bo)-pad);
                    if (es.step_from_channel) x.step = std::max(es.min_step_floor, std::min(b.atr_d1*1.40, std::max(b.atr_d1*0.50, bt-s_t)));
                    x.ctr = 0.5*(bt+s_t); bf = bt - x.ctr; sf = x.ctr - s_t;
                }
                x.tgt = std::max(5.0*(x.rlot/0.01), es.target_val * pnl17(b.atr_d1*x.rlot, mid, es.contract_size, es.is_jpy_quote));
                x.act = true; x.bl = x.sl = 0; x.blot = x.slot = x.bnot = x.snot = x.rsw = x.rcm = 0.0;
                x.boff = bf; x.soff = sf; x.nb = x.ctr + bf; x.ns = x.ctr - sf;
            }
        }

        bool work = false;
        for (int e = 0; e < ne; ++e) {
            const MEng17& es = cfg.eng[e]; int s = es.asset_slot; const St& x = st[e];
            if (es.engine_type == 0) { if (x.act && (x.blot>0 || x.slot>0 || (adv[s] && (bp[s]->ah>=x.nb || bp[s]->bl<=x.ns)))) { work = true; break; } }
            else { if (x.cdir!=0 || (adv[s] && (bp[s]->ah>G_M17[s].ctx[bidx[s]].d20_hi || bp[s]->bl<G_M17[s].ctx[bidx[s]].d20_lo))) { work = true; break; } }
        }
        if (!work) {
            for (int i = 0; i < na; ++i) { int s = alist[i]; if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; } }
            eq = bal; continue;
        }

        double sb[MAX_A17][4], sa[MAX_A17][4];
        for (int i = 0; i < na; ++i) {
            int s = alist[i];
            if (adv[s]) {
                const MBar17& b = *bp[s]; bool bull = (b.bc >= b.bo);
                sb[s][0]=b.bo; sb[s][1]=bull?b.bl:b.bh; sb[s][2]=bull?b.bh:b.bl; sb[s][3]=b.bc;
                sa[s][0]=b.ao; sa[s][1]=bull?b.al:b.ah; sa[s][2]=bull?b.ah:b.al; sa[s][3]=b.ac;
            } else { for (int k=0;k<4;++k){ sb[s][k]=lb[s]; sa[s][k]=la[s]; } }
        }

        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0, ab[MAX_A17]={0}, as_[MAX_A17]={0};
            for (int e = 0; e < ne; ++e) {
                const MEng17& es = cfg.eng[e]; int s = es.asset_slot; const St& x = st[e]; double hc = 0.5*es.comm_per_lot;
                double cb = sb[s][sub], ca = sa[s][sub];
                if (es.engine_type == 0) {
                    if (!x.act) continue;
                    if (x.blot>0) { fp += pnl17(cb*x.blot-x.bnot, cb, es.contract_size, es.is_jpy_quote) - x.blot*hc; ab[s]+=x.blot; }
                    if (x.slot>0) { fp += pnl17(x.snot-ca*x.slot, ca, es.contract_size, es.is_jpy_quote) - x.slot*hc; as_[s]+=x.slot; }
                } else {
                    if (x.cdir>0) { fp += pnl17((cb-x.cent)*x.clot, cb, es.contract_size, es.is_jpy_quote) - x.clot*hc; ab[s]+=x.clot; }
                    else if (x.cdir<0) { fp += pnl17((x.cent-ca)*x.clot, ca, es.contract_size, es.is_jpy_quote) - x.clot*hc; as_[s]+=x.clot; }
                }
            }
            double um = 0.0;
            for (int i = 0; i < na; ++i) {
                int s = alist[i]; double mxl = std::max(ab[s], as_[s]);
                if (mxl > 0) for (int e = 0; e < ne; ++e) if (cfg.eng[e].asset_slot == s) { um += mrg17(mxl, 0.5*(sb[s][sub]+sa[s][sub]), cfg.eng[e].contract_size, cfg.leverage, cfg.eng[e].is_jpy_quote); break; }
            }
            eq = bal + fp;
            if (eq > pk) pk = eq;
            if (pk > 0) mdd = std::max(mdd, (pk - eq)/pk*100.0);
            if (eq <= 0.0 || (um > 0.0 && eq <= cfg.stopout_level*um)) { res.blown = 1; eq = 0.0; break; }

            for (int e = 0; e < ne; ++e) {
                const MEng17& es = cfg.eng[e]; int s = es.asset_slot; if (!adv[s]) continue;
                St& x = st[e]; const MBar17& b = *bp[s]; const MCtx17& cx = G_M17[s].ctx[bidx[s]];
                double cb = sb[s][sub], ca = sa[s][sub], hc = 0.5*es.comm_per_lot;
                if (es.engine_type == 0) {
                    if (!x.act) continue;
                    if (x.blot>0 || x.slot>0) {
                        double p = (x.blot>0 ? pnl17(cb*x.blot-x.bnot, cb, es.contract_size, es.is_jpy_quote)-x.blot*hc : 0.0) +
                                   (x.slot>0 ? pnl17(x.snot-ca*x.slot, ca, es.contract_size, es.is_jpy_quote)-x.slot*hc : 0.0);
                        if (p - x.rcm + x.rsw >= x.tgt) { close_g(e, cb, ca); continue; }
                    }
                    int g = 0;
                    while (x.act && ca >= x.nb && x.bl < 40 && ++g < 20) {
                        double fill = ((sub==0 && ca>x.nb) ? ca : x.nb) + es.slippage_entry;
                        if (x.bl==0 && x.sl==0 && es.tilt_mode>0 && x.tdir>0) {
                            x.rlot = rlot17(x.rlot * es.tilt_lot_mult);
                            x.tgt = std::max(5.0*(x.rlot/0.01), es.target_val * pnl17(b.atr_d1*x.rlot, fill, es.contract_size, es.is_jpy_quote));
                        }
                        x.bl++; double lot = rlot17(x.rlot * std::pow(es.lot_mult, x.bl-1));
                        bal -= lot*hc; x.rcm += lot*hc; x.blot += lot; x.bnot += fill*lot;
                        x.boff += x.step * std::pow(es.step_mult, x.bl-1); x.nb = x.ctr + x.boff;
                        double p = pnl17(cb*x.blot-x.bnot, cb, es.contract_size, es.is_jpy_quote)-x.blot*hc +
                                   (x.slot>0 ? pnl17(x.snot-ca*x.slot, ca, es.contract_size, es.is_jpy_quote)-x.slot*hc : 0.0);
                        if (p - x.rcm + x.rsw >= x.tgt) { close_g(e, cb, ca); break; }
                    }
                    g = 0;
                    while (x.act && cb <= x.ns && x.sl < 40 && ++g < 20) {
                        double fill = ((sub==0 && cb<x.ns) ? cb : x.ns) - es.slippage_entry;
                        if (x.bl==0 && x.sl==0 && es.tilt_mode>0 && x.tdir<0) {
                            x.rlot = rlot17(x.rlot * es.tilt_lot_mult);
                            x.tgt = std::max(5.0*(x.rlot/0.01), es.target_val * pnl17(b.atr_d1*x.rlot, fill, es.contract_size, es.is_jpy_quote));
                        }
                        x.sl++; double lot = rlot17(x.rlot * std::pow(es.lot_mult, x.sl-1));
                        bal -= lot*hc; x.rcm += lot*hc; x.slot += lot; x.snot += fill*lot;
                        x.soff += x.step * std::pow(es.step_mult, x.sl-1); x.ns = x.ctr - x.soff;
                        double p = (x.blot>0 ? pnl17(cb*x.blot-x.bnot, cb, es.contract_size, es.is_jpy_quote)-x.blot*hc : 0.0) +
                                   pnl17(x.snot-ca*x.slot, ca, es.contract_size, es.is_jpy_quote)-x.slot*hc;
                        if (p - x.rcm + x.rsw >= x.tgt) { close_g(e, cb, ca); break; }
                    }
                } else {
                    double atr = std::max(es.min_step_floor, static_cast<double>(b.atr_d1));
                    if (x.cdir > 0) {
                        if (cb > x.cpk) { x.cpk = cb; double nsl = x.cpk - es.cta_sl_atr*atr; if (nsl > x.csl) x.csl = nsl; }
                        if (cb <= x.csl) close_c(e, sub==0 && cb<x.csl ? cb : x.csl, b.day_idx);
                    } else if (x.cdir < 0) {
                        if (ca < x.cpk) { x.cpk = ca; double nsl = x.cpk + es.cta_sl_atr*atr; if (nsl < x.csl) x.csl = nsl; }
                        if (ca >= x.csl) close_c(e, sub==0 && ca>x.csl ? ca : x.csl, b.day_idx);
                    } else if (b.day_idx > x.cexd && b.utc_hour >= 1 && b.utc_hour < 20 && cx.d20_hi > cx.d20_lo) {
                        double sld = es.cta_sl_atr*atr;
                        double ru = (cfg.comp_unit_usd > 0 ? std::min(bal, eq) : cfg.initial_balance) * es.cta_risk_pct;
                        double r1 = pnl17(sld, 0.5*(cb+ca), es.contract_size, es.is_jpy_quote);
                        if (r1 > 1e-6) {
                            if (ca > cx.d20_hi) {
                                x.clot = rlot17(ru/r1, 5.0); x.cent = ((sub==0 && ca>cx.d20_hi) ? ca : cx.d20_hi) + es.slippage_entry;
                                x.cdir = 1; x.cpk = x.cent; x.csl = x.cent - sld; bal -= x.clot*hc;
                            } else if (cb < cx.d20_lo) {
                                x.clot = rlot17(ru/r1, 5.0); x.cent = ((sub==0 && cb<cx.d20_lo) ? cb : cx.d20_lo) - es.slippage_entry;
                                x.cdir = -1; x.cpk = x.cent; x.csl = x.cent + sld; bal -= x.clot*hc;
                            }
                        }
                    }
                }
            }
        }
        if (res.blown) break;
        for (int i = 0; i < na; ++i) { int s = alist[i]; if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; } }
    }

    d_ts.push_back(t_last); d_live.push_back(eq); d_vlt.push_back(vault);
    double dpk = cfg.initial_balance, dmdd = 0.0, pw = cfg.initial_balance;
    std::vector<double> dr; dr.reserve(d_ts.size());
    for (size_t i = 0; i < d_ts.size(); ++i) {
        double w = d_live[i] + d_vlt[i];
        if (w > dpk) dpk = w;
        if (dpk > 0) dmdd = std::max(dmdd, (dpk - w)/dpk*100.0);
        if (pw > 1e-6) dr.push_back((w - pw)/pw);
        pw = w;
    }
    double sh = 0.0;
    if (dr.size() > 30) {
        double m = 0; for (double r : dr) m += r; m /= dr.size();
        double v = 0; for (double r : dr) { double d = r - m; v += d*d; }
        double sd = std::sqrt(v / dr.size());
        if (sd > 1e-12) sh = (m / sd) * std::sqrt(252.0);
    }
    int32_t np = std::min(max_pts, static_cast<int32_t>(d_ts.size()));
    if (out_ts && out_live && out_vault && np > 0) {
        std::memcpy(out_ts, d_ts.data(), sizeof(int64_t)*np);
        std::memcpy(out_live, d_live.data(), sizeof(double)*np);
        std::memcpy(out_vault, d_vlt.data(), sizeof(double)*np);
    }
    double yrs = static_cast<double>(t_last - t_first) / (365.25 * 86400.0);
    double tot = eq + vault;
    double cagr = (tot > 0 && yrs > 0.05) ? ((std::pow(tot / cfg.initial_balance, 1.0/yrs) - 1.0)*100.0) : -100.0;
    res.n_daily = np; res.final_live = eq; res.vault_usd = vault; res.total_wealth = tot;
    res.cagr = cagr; res.m1_dd = res.blown ? 100.0 : mdd; res.daily_dd = dmdd;
    res.calmar = (!res.blown && res.m1_dd > 0.01) ? (cagr / res.m1_dd) : -99.0;
    res.sharpe = sh;
    *out_res = res;
}

} // extern "C"
