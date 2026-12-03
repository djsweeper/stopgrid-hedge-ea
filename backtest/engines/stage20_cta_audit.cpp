#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <vector>
#include <omp.h>

struct alignas(64) Bar20 {
    float bo, bh, bl, bc, ao, ah, al, ac, atr_d1;
    int32_t day_idx;
    uint8_t is_roll, utc_h, utc_wd, _p;
};

struct Asset20 {
    int64_t n_bars = 0;
    double cs = 100.0, ms = 1.0, se = 0.25, sc = 0.12, comm = 7.0, swl = 0.045, sws = 0.005;
    std::vector<int64_t> ts;
    std::vector<Bar20> bars;
    // Daily completed highs/lows indexed by bar_d_pos (the index of the last COMPLETED day before this bar!)
    std::vector<int32_t> bar_d_pos;
    std::vector<float> d_hi, d_lo;
};

static constexpr int MAX_A20 = 4;
static Asset20 G20[MAX_A20];

static inline double rlot20(double x, double mx = 25.0) { return std::max(0.01, std::min(mx, std::floor(x * 100.0 + 0.5) * 0.01)); }

extern "C" {

int load_s20(int slot, const char* path, int mirror_bear, double cs, double ms, double se, double sc, double cm, double swl, double sws) {
    if (slot < 0 || slot >= MAX_A20) return -9;
    FILE* f = std::fopen(path, "rb"); if (!f) return -1;
    int64_t hdr[3]; if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    Asset20& A = G20[slot];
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

    // Optional Mirrored Bear Market (-78.4% Gold crash: reverse time & invert OHLC!)
    if (mirror_bear) {
        std::reverse(bo.begin(), bo.end()); std::reverse(bh.begin(), bh.end());
        std::reverse(bl.begin(), bl.end()); std::reverse(bc.begin(), bc.end());
        std::reverse(ao.begin(), ao.end()); std::reverse(ah.begin(), ah.end());
        std::reverse(al.begin(), al.end()); std::reverse(ac.begin(), ac.end());
        // Compute strictly causal D1 ATR(14) on the reversed series itself (zero future ATR shift!)
        std::vector<double> rev_ad1(n, ad1.back());
        double r_atr = 0.0, prev_c = 0.5*(bo[0]+ao[0]);
        double dh = 0.5*(bh[0]+ah[0]), dl = 0.5*(bl[0]+al[0]), dc = 0.5*(bc[0]+ac[0]);
        int32_t rcd = di[0], dcnt = 0;
        for (size_t i = 0; i < n; ++i) {
            std::swap(bo[i], bc[i]);
            std::swap(ao[i], ac[i]);
            double mh = 0.5*(bh[i]+ah[i]), ml = 0.5*(bl[i]+al[i]), mc = 0.5*(bc[i]+ac[i]);
            if (di[i] != rcd) {
                double tr = std::max(dh - dl, std::max(std::abs(dh - prev_c), std::abs(dl - prev_c)));
                dcnt++;
                r_atr = (dcnt <= 14) ? (((dcnt - 1) * r_atr + tr) / dcnt) : (r_atr * (13.0/14.0) + tr * (1.0/14.0));
                prev_c = dc; rcd = di[i]; dh = mh; dl = ml; dc = mc;
            } else {
                if (mh > dh) dh = mh;
                if (ml < dl) dl = ml;
                dc = mc;
            }
            rev_ad1[i] = (r_atr > 1e-6) ? r_atr : std::max(1e-6, dh - dl);
        }
        ad1.swap(rev_ad1);
    }

    A.bars.resize(n);
    A.bar_d_pos.resize(n);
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
        Bar20& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]); b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]); b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(ad1[i]); b.day_idx = di[i]; b.is_roll = static_cast<uint8_t>(ir[i]);
        b.utc_h = static_cast<uint8_t>((A.ts[i]%86400)/3600);
        b.utc_wd = static_cast<uint8_t>(((A.ts[i]/86400)+3)%7);
        A.bar_d_pos[i] = static_cast<int32_t>(A.d_hi.size()) - 1;
    }
    return 0;
}

static inline void get_d_ch(const Asset20& A, int32_t dpos, int L, double& out_hi, double& out_lo) {
    if (dpos < 0) { out_hi = 1e18; out_lo = -1e18; return; }
    int start = std::max(0, dpos - L + 1);
    float mx = -1e18f, mn = 1e18f;
    for (int j = start; j <= dpos; ++j) {
        if (A.d_hi[j] > mx) mx = A.d_hi[j];
        if (A.d_lo[j] < mn) mn = A.d_lo[j];
    }
    out_hi = mx; out_lo = mn;
}

struct AuditCfg20 {
    int32_t don_days;
    int32_t prop_mode; // 0=Full Period Portfolio, 1=FTMO Challenge (+10% / -5% Day / -10% Tot)
    int64_t start_ts;
    int64_t end_ts;
    double risk_pct;
    double trail_atr;
    double slip_mult;
    double comm_mult;
    double max_days;
};

struct AuditRes20 {
    int32_t outcome; // prop: 1=PASS,2=FD,3=FT,0=TO; full: 0=OK
    int32_t days_used;
    int32_t trades;
    int32_t wins;
    double cagr;
    double max_dd;
    double sharpe;
    double pf;
};

static AuditRes20 run_comm3_one(const AuditCfg20& cfg) {
    AuditRes20 res; std::memset(&res, 0, sizeof(res));
    const int na = 3; // slots 0=XAU, 1=WTI, 2=BRENT
    size_t pos[3] = {0};
    double lb[3] = {0}, la[3] = {0};
    for (int s = 0; s < na; ++s) {
        auto it = std::lower_bound(G20[s].ts.begin(), G20[s].ts.end(), cfg.start_ts);
        pos[s] = static_cast<size_t>(it - G20[s].ts.begin());
        if (pos[s] < static_cast<size_t>(G20[s].n_bars)) { lb[s] = G20[s].bars[pos[s]].bo; la[s] = G20[s].bars[pos[s]].ao; }
    }

    struct St { int dir = 0; double lot = 0, ent = 0, sl = 0, pk = 0, rcm = 0, rsw = 0; int32_t tday = -999999; } st[3];
    const double init_b = 100000.0, pass_eq = 110000.0, fail_tot = 90000.0;
    double bal = init_b, eq = init_b, pk = init_b, day_eq = init_b, prev_deq = init_b;
    double gw = 0.0, gl = 0.0;
    int64_t t_first = 0, t_last = cfg.start_ts, cur_d = cfg.start_ts / 86400;
    bool dpaused = false;
    std::vector<double> dr; dr.reserve(3500);

    auto cls = [&](int s, double pxr) {
        const Asset20& A = G20[s]; St& x = st[s];
        double px = x.dir > 0 ? (pxr - A.sc*cfg.slip_mult) : (pxr + A.sc*cfg.slip_mult);
        double gp = x.dir > 0 ? (px - x.ent)*x.lot*A.cs : (x.ent - px)*x.lot*A.cs;
        double cc = 0.5*A.comm*cfg.comm_mult*x.lot;
        double real = gp - cc;
        bal += real;
        double net = real - x.rcm + x.rsw;
        res.trades++; if (net > 0) { res.wins++; gw += net; } else gl += (-net);
        x.dir = 0; x.lot = x.ent = x.sl = x.pk = x.rcm = x.rsw = 0;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int s = 0; s < na; ++s) {
            if (pos[s] < static_cast<size_t>(G20[s].n_bars)) {
                int64_t ts = G20[s].ts[pos[s]];
                if (ts < t_now) t_now = ts;
            }
        }
        if (t_now == INT64_MAX || (cfg.end_ts > 0 && t_now > cfg.end_ts)) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; }
        t_last = t_now;
        double el = static_cast<double>(t_now - t_first) / 86400.0;
        if (cfg.prop_mode && cfg.max_days > 0 && el >= cfg.max_days) break;

        int64_t nd = t_now / 86400;
        if (nd != cur_d) {
            if (prev_deq > 1.0) dr.push_back((eq - prev_deq)/prev_deq);
            prev_deq = eq; cur_d = nd; day_eq = std::max(bal, eq); dpaused = false;
        }

        bool adv[3] = {false}; const Bar20* bp[3] = {nullptr}; double ch_hi[3], ch_lo[3];
        bool work = false;
        for (int s = 0; s < na; ++s) {
            if (pos[s] < static_cast<size_t>(G20[s].n_bars) && G20[s].ts[pos[s]] == t_now) {
                adv[s] = true;
                bp[s] = &G20[s].bars[pos[s]];
                get_d_ch(G20[s], G20[s].bar_d_pos[pos[s]], cfg.don_days, ch_hi[s], ch_lo[s]);
                pos[s]++;
                const Bar20& b = *bp[s]; const Asset20& A = G20[s];
                if (b.is_roll > 0 && st[s].dir != 0) {
                    double mo = 0.5*(b.bo+b.ao);
                    double sw = -(st[s].lot*A.cs*mo*((st[s].dir>0?A.swl:A.sws)/365.0))*b.is_roll;
                    bal += sw; st[s].rsw += sw;
                }
                if (st[s].dir != 0) work = true;
                else if (!dpaused && b.day_idx > st[s].tday && b.utc_h >= 1 && b.utc_h < 20 && (b.ah > ch_hi[s] || b.bl < ch_lo[s])) work = true;
            } else if (st[s].dir != 0) work = true;
        }
        if (!work) {
            for (int s = 0; s < na; ++s) if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; }
            eq = bal;
            if (cfg.prop_mode && eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); break; }
            continue;
        }

        double sb[3][4], sa[3][4];
        for (int s = 0; s < na; ++s) {
            if (adv[s]) {
                const Bar20& b = *bp[s]; bool bull = (b.bc >= b.bo);
                sb[s][0]=b.bo; sb[s][1]=bull?b.bl:b.bh; sb[s][2]=bull?b.bh:b.bl; sb[s][3]=b.bc;
                sa[s][0]=b.ao; sa[s][1]=bull?b.al:b.ah; sa[s][2]=bull?b.ah:b.al; sa[s][3]=b.ac;
            } else { for (int k=0;k<4;++k){ sb[s][k]=lb[s]; sa[s][k]=la[s]; } }
        }

        bool done = false;
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int s = 0; s < na; ++s) {
                if (st[s].dir == 0) continue;
                const Asset20& A = G20[s];
                fp += (st[s].dir > 0 ? (sb[s][sub]-st[s].ent) : (st[s].ent-sa[s][sub]))*st[s].lot*A.cs - 0.5*A.comm*cfg.comm_mult*st[s].lot;
            }
            eq = bal + fp;
            if (eq > pk) pk = eq;
            if (pk > 0) res.max_dd = std::max(res.max_dd, (pk - eq)/pk*100.0);
            if (cfg.prop_mode) {
                double ddd = day_eq > 0 ? ((day_eq - eq)/day_eq*100.0) : 0.0;
                if (ddd >= 5.0) { res.outcome = 2; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
                if (eq <= fail_tot) { res.outcome = 3; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
                if (eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
                if (ddd >= 2.5) dpaused = true;
            }

            for (int s = 0; s < na; ++s) {
                if (!adv[s]) continue;
                const Bar20& b = *bp[s]; const Asset20& A = G20[s]; St& x = st[s];
                double cb = sb[s][sub], ca = sa[s][sub];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                if (x.dir > 0) {
                    if (cb > x.pk) { x.pk = cb; double nsl = x.pk - cfg.trail_atr*atr; if (nsl > x.sl) x.sl = nsl; }
                    if (cb <= x.sl) { cls(s, sub==0 && cb<x.sl ? cb : x.sl); x.tday = b.day_idx; }
                } else if (x.dir < 0) {
                    if (ca < x.pk) { x.pk = ca; double nsl = x.pk + cfg.trail_atr*atr; if (nsl < x.sl) x.sl = nsl; }
                    if (ca >= x.sl) { cls(s, sub==0 && ca>x.sl ? ca : x.sl); x.tday = b.day_idx; }
                } else if (!dpaused && b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20 && ch_hi[s] > ch_lo[s]) {
                    double sld = cfg.trail_atr*atr; double r1 = sld * A.cs;
                    if (r1 > 1e-6) {
                        if (ca > ch_hi[s]) {
                            x.lot = rlot20((init_b*cfg.risk_pct)/r1); x.ent = ((sub==0 && ca>ch_hi[s])?ca:ch_hi[s]) + A.se*cfg.slip_mult;
                            x.dir = 1; x.pk = x.ent; x.sl = x.ent - sld;
                            double cc = 0.5*A.comm*cfg.comm_mult*x.lot; bal -= cc; x.rcm = cc; x.rsw = 0; x.tday = b.day_idx;
                        } else if (cb < ch_lo[s]) {
                            x.lot = rlot20((init_b*cfg.risk_pct)/r1); x.ent = ((sub==0 && cb<ch_lo[s])?cb:ch_lo[s]) - A.se*cfg.slip_mult;
                            x.dir = -1; x.pk = x.ent; x.sl = x.ent + sld;
                            double cc = 0.5*A.comm*cfg.comm_mult*x.lot; bal -= cc; x.rcm = cc; x.rsw = 0; x.tday = b.day_idx;
                        }
                    }
                }
            }
        }
        if (done) break;
        for (int s = 0; s < na; ++s) if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; }
    }

    double yrs = static_cast<double>(t_last - t_first) / (365.25*86400.0);
    res.cagr = (eq > 0 && yrs > 0.1) ? ((std::pow(eq/init_b, 1.0/yrs) - 1.0)*100.0) : -100.0;
    res.pf = gl > 1e-6 ? (gw / gl) : 0.0;
    double sh = 0.0;
    if (dr.size() > 30) {
        double m = 0; for (double r : dr) m += r; m /= dr.size();
        double v = 0; for (double r : dr) { double d = r - m; v += d*d; }
        double sd = std::sqrt(v / dr.size());
        if (sd > 1e-12) sh = (m / sd) * std::sqrt(252.0);
    }
    res.sharpe = sh;
    return res;
}

void run_s20_batch(const AuditCfg20* cfgs, AuditRes20* outs, int32_t count) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < count; ++i) outs[i] = run_comm3_one(cfgs[i]);
}

} // extern "C"
