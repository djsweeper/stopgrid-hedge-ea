#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <vector>
#include <omp.h>

struct alignas(64) Bar21 {
    float bo, bh, bl, bc, ao, ah, al, ac, atr_d1;
    int32_t day_idx;
    uint8_t is_roll, utc_h, utc_wd, _p;
};

struct Asset21 {
    int64_t n_bars = 0;
    double cs = 100.0, ms = 1.0, se = 0.25, sc = 0.12, comm = 7.0, swl = 0.045, sws = 0.005;
    int32_t jpy = 0;
    std::vector<int64_t> ts;
    std::vector<Bar21> bars;
    std::vector<int32_t> bar_d_pos;
    std::vector<float> d_hi, d_lo, d_cl;
};

static constexpr int MAX_A21 = 5;
static Asset21 G21[MAX_A21];

static inline double pnl21(double dl, double px, double cs, int jpy) { return jpy ? (dl * cs / px) : (dl * cs); }
static inline double rlot21(double x, double mx = 25.0) { return std::max(0.01, std::min(mx, std::floor(x * 100.0 + 0.5) * 0.01)); }

extern "C" {

int load_s21(int slot, const char* path, double cs, int jpy, double ms, double se, double sc, double cm, double swl, double sws) {
    if (slot < 0 || slot >= MAX_A21) return -9;
    FILE* f = std::fopen(path, "rb"); if (!f) return -1;
    int64_t hdr[3]; if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    Asset21& A = G21[slot];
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

    A.bars.resize(n); A.bar_d_pos.resize(n);
    A.d_hi.clear(); A.d_lo.clear(); A.d_cl.clear();
    A.d_hi.reserve(4000); A.d_lo.reserve(4000); A.d_cl.reserve(4000);

    int32_t cd = di[0];
    double dhi = 0.5*(bh[0]+ah[0]), dlo = 0.5*(bl[0]+al[0]), dcl = 0.5*(bc[0]+ac[0]);
    for (size_t i = 0; i < n; ++i) {
        double mh = 0.5*(bh[i]+ah[i]), ml = 0.5*(bl[i]+al[i]), mc = 0.5*(bc[i]+ac[i]);
        if (di[i] != cd) {
            A.d_hi.push_back(static_cast<float>(dhi));
            A.d_lo.push_back(static_cast<float>(dlo));
            A.d_cl.push_back(static_cast<float>(dcl));
            cd = di[i]; dhi = mh; dlo = ml; dcl = mc;
        } else {
            if (mh > dhi) dhi = mh;
            if (ml < dlo) dlo = ml;
            dcl = mc;
        }
        Bar21& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]); b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]); b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(ad1[i]); b.day_idx = di[i]; b.is_roll = static_cast<uint8_t>(ir[i]);
        b.utc_h = static_cast<uint8_t>((A.ts[i]%86400)/3600);
        b.utc_wd = static_cast<uint8_t>(((A.ts[i]/86400)+3)%7);
        A.bar_d_pos[i] = static_cast<int32_t>(A.d_hi.size()) - 1;
    }
    return 0;
}

static inline void get_ch21(const Asset21& A, int32_t dpos, int L, double& oh, double& ol) {
    if (dpos < 0) { oh = 1e18; ol = -1e18; return; }
    int st = std::max(0, dpos - L + 1);
    float mx = -1e18f, mn = 1e18f;
    for (int j = st; j <= dpos; ++j) {
        if (A.d_hi[j] > mx) mx = A.d_hi[j];
        if (A.d_lo[j] < mn) mn = A.d_lo[j];
    }
    oh = mx; ol = mn;
}

// =========================================================================
// FAMILY 1: TURTLE SYSTEM 2 (20D..80D) + ANTI-MARTINGALE PYRAMIDING!
// =========================================================================
struct TurtleCfg21 {
    int32_t n_assets;      // 3=Comm-3 (XAU,WTI,BRT), 4=Core-4 (+JPY)
    int32_t don_days;      // 20, 30, 40, 55, 65, 80
    int32_t pyr_max;       // 1=No Pyramid, 2=Max 2 units, 3=Max 3 units
    int32_t prop_mode;     // 0=Full Portfolio, 1=FTMO Challenge (+10%/-5%/-10%)
    int64_t start_ts;
    double risk_pct;       // Unit 1 risk %
    double trail_atr;      // Trailing SL in D1 ATR
    double pyr_step_atr;   // Add next unit when price moves +pyr_step_atr * D1 ATR from last add!
    double pyr_scale;      // Size multiplier for pyramid units (e.g. 0.5 or 1.0)
    double prop_tgt_pct;   // 10.0 or 5.0
    double max_days;       // 365.0 or 180.0
};

struct TurtleRes21 {
    int32_t outcome, days_used, trades, pyr_adds;
    double final_eq, cagr, max_dd, calmar, sharpe, pf;
};

static TurtleRes21 run_turtle_one(const TurtleCfg21& cfg) {
    TurtleRes21 res; std::memset(&res, 0, sizeof(res));
    const int na = std::max(1, std::min(4, cfg.n_assets));
    size_t pos[4] = {0}; double lb[4] = {0}, la[4] = {0};
    for (int s = 0; s < na; ++s) {
        auto it = std::lower_bound(G21[s].ts.begin(), G21[s].ts.end(), cfg.start_ts);
        pos[s] = static_cast<size_t>(it - G21[s].ts.begin());
        if (pos[s] < static_cast<size_t>(G21[s].n_bars)) { lb[s] = G21[s].bars[pos[s]].bo; la[s] = G21[s].bars[pos[s]].ao; }
    }
    struct St {
        int dir = 0, units = 0;
        double lots = 0, notional = 0, last_ent = 0, sl = 0, pk = 0, rcm = 0, rsw = 0;
        int32_t tday = -999999;
    } st[4];

    const double init_b = 100000.0;
    const double pass_eq = init_b * (1.0 + cfg.prop_tgt_pct / 100.0);
    const double fail_tot = init_b * 0.90;
    double bal = init_b, eq = init_b, pk = init_b, day_eq = init_b, prev_deq = init_b;
    double gw = 0.0, gl = 0.0;
    int64_t t_first = 0, t_last = cfg.start_ts, cur_d = cfg.start_ts / 86400;
    bool dpaused = false;
    std::vector<double> dr; dr.reserve(3500);

    auto cls = [&](int s, double pxr) {
        const Asset21& A = G21[s]; St& x = st[s];
        double px = x.dir > 0 ? (pxr - A.sc) : (pxr + A.sc);
        double gp = x.dir > 0 ? pnl21(px*x.lots - x.notional, px, A.cs, A.jpy)
                              : pnl21(x.notional - px*x.lots, px, A.cs, A.jpy);
        double cc = 0.5*A.comm*x.lots;
        double real = gp - cc;
        bal += real;
        double net = real - x.rcm + x.rsw;
        res.trades++; if (net > 0) { gw += net; } else gl += (-net);
        x.dir = 0; x.units = 0; x.lots = x.notional = x.last_ent = x.sl = x.pk = x.rcm = x.rsw = 0;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int s = 0; s < na; ++s) {
            if (pos[s] < static_cast<size_t>(G21[s].n_bars)) {
                int64_t ts = G21[s].ts[pos[s]];
                if (ts < t_now) t_now = ts;
            }
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; }
        t_last = t_now;
        double el = static_cast<double>(t_now - t_first) / 86400.0;
        if (cfg.prop_mode && cfg.max_days > 0 && el >= cfg.max_days) break;

        int64_t nd = t_now / 86400;
        if (nd != cur_d) {
            if (prev_deq > 1.0) dr.push_back((eq - prev_deq)/prev_deq);
            prev_deq = eq; cur_d = nd; day_eq = std::max(bal, eq); dpaused = false;
        }

        bool adv[4] = {false}; const Bar21* bp[4] = {nullptr}; double ch_hi[4], ch_lo[4];
        bool work = false;
        for (int s = 0; s < na; ++s) {
            if (pos[s] < static_cast<size_t>(G21[s].n_bars) && G21[s].ts[pos[s]] == t_now) {
                adv[s] = true; bp[s] = &G21[s].bars[pos[s]];
                get_ch21(G21[s], G21[s].bar_d_pos[pos[s]], cfg.don_days, ch_hi[s], ch_lo[s]);
                pos[s]++;
                const Bar21& b = *bp[s]; const Asset21& A = G21[s];
                if (b.is_roll > 0 && st[s].dir != 0) {
                    double mo = 0.5*(b.bo+b.ao);
                    double sw = -((A.jpy ? st[s].lots*A.cs : st[s].lots*A.cs*mo)*((st[s].dir>0?A.swl:A.sws)/365.0))*b.is_roll;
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

        double sb[4][4], sa[4][4];
        for (int s = 0; s < na; ++s) {
            if (adv[s]) {
                const Bar21& b = *bp[s]; bool bull = (b.bc >= b.bo);
                sb[s][0]=b.bo; sb[s][1]=bull?b.bl:b.bh; sb[s][2]=bull?b.bh:b.bl; sb[s][3]=b.bc;
                sa[s][0]=b.ao; sa[s][1]=bull?b.al:b.ah; sa[s][2]=bull?b.ah:b.al; sa[s][3]=b.ac;
            } else { for (int k=0;k<4;++k){ sb[s][k]=lb[s]; sa[s][k]=la[s]; } }
        }

        bool done = false;
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int s = 0; s < na; ++s) {
                if (st[s].dir == 0) continue;
                const Asset21& A = G21[s];
                fp += (st[s].dir > 0 ? pnl21(sb[s][sub]*st[s].lots - st[s].notional, sb[s][sub], A.cs, A.jpy)
                                     : pnl21(st[s].notional - sa[s][sub]*st[s].lots, sa[s][sub], A.cs, A.jpy)) - 0.5*A.comm*st[s].lots;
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
                const Bar21& b = *bp[s]; const Asset21& A = G21[s]; St& x = st[s];
                double cb = sb[s][sub], ca = sa[s][sub];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                double sld = cfg.trail_atr * atr;

                if (x.dir > 0) {
                    if (cb > x.pk) { x.pk = cb; double nsl = x.pk - sld; if (nsl > x.sl) x.sl = nsl; }
                    // Anti-Martingale Pyramiding into WINNING trend!
                    double trig_l = x.last_ent + cfg.pyr_step_atr * atr;
                    if (cfg.pyr_max > 1 && x.units < cfg.pyr_max && !dpaused && b.utc_h >= 1 && b.utc_h < 20 &&
                        ca >= trig_l) {
                        double r1 = pnl21(sld, 0.5*(cb+ca), A.cs, A.jpy);
                        if (r1 > 1e-6) {
                            double add_l = rlot21((init_b * cfg.risk_pct * cfg.pyr_scale) / r1);
                            double fill = ((sub == 0 && ca > trig_l) ? ca : trig_l) + A.se;
                            double cc = 0.5*A.comm*add_l;
                            bal -= cc; x.rcm += cc;
                            x.lots += add_l; x.notional += fill * add_l;
                            x.last_ent = fill; x.units++; res.pyr_adds++;
                            // Tighten trailing stop to protect earlier units!
                            double nsl = fill - sld; if (nsl > x.sl) x.sl = nsl;
                        }
                    }
                    if (cb <= x.sl) { cls(s, sub==0 && cb<x.sl ? cb : x.sl); x.tday = b.day_idx; }
                } else if (x.dir < 0) {
                    if (ca < x.pk) { x.pk = ca; double nsl = x.pk + sld; if (nsl < x.sl) x.sl = nsl; }
                    double trig_s = x.last_ent - cfg.pyr_step_atr * atr;
                    if (cfg.pyr_max > 1 && x.units < cfg.pyr_max && !dpaused && b.utc_h >= 1 && b.utc_h < 20 &&
                        cb <= trig_s) {
                        double r1 = pnl21(sld, 0.5*(cb+ca), A.cs, A.jpy);
                        if (r1 > 1e-6) {
                            double add_l = rlot21((init_b * cfg.risk_pct * cfg.pyr_scale) / r1);
                            double fill = ((sub == 0 && cb < trig_s) ? cb : trig_s) - A.se;
                            double cc = 0.5*A.comm*add_l;
                            bal -= cc; x.rcm += cc;
                            x.lots += add_l; x.notional += fill * add_l;
                            x.last_ent = fill; x.units++; res.pyr_adds++;
                            double nsl = fill + sld; if (nsl < x.sl) x.sl = nsl;
                        }
                    }
                    if (ca >= x.sl) { cls(s, sub==0 && ca>x.sl ? ca : x.sl); x.tday = b.day_idx; }
                } else if (!dpaused && b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20 && ch_hi[s] > ch_lo[s]) {
                    double r1 = pnl21(sld, 0.5*(cb+ca), A.cs, A.jpy);
                    if (r1 > 1e-6) {
                        if (ca > ch_hi[s]) {
                            double lot = rlot21((init_b*cfg.risk_pct)/r1);
                            double fill = ((sub==0 && ca>ch_hi[s])?ca:ch_hi[s]) + A.se;
                            x.dir = 1; x.units = 1; x.lots = lot; x.notional = fill*lot; x.last_ent = fill;
                            x.pk = fill; x.sl = fill - sld;
                            double cc = 0.5*A.comm*lot; bal -= cc; x.rcm = cc; x.rsw = 0; x.tday = b.day_idx;
                        } else if (cb < ch_lo[s]) {
                            double lot = rlot21((init_b*cfg.risk_pct)/r1);
                            double fill = ((sub==0 && cb<ch_lo[s])?cb:ch_lo[s]) - A.se;
                            x.dir = -1; x.units = 1; x.lots = lot; x.notional = fill*lot; x.last_ent = fill;
                            x.pk = fill; x.sl = fill + sld;
                            double cc = 0.5*A.comm*lot; bal -= cc; x.rcm = cc; x.rsw = 0; x.tday = b.day_idx;
                        }
                    }
                }
            }
        }
        if (done) break;
        for (int s = 0; s < na; ++s) if (adv[s]) { lb[s] = bp[s]->bc; la[s] = bp[s]->ac; }
    }

    double yrs = static_cast<double>(t_last - t_first) / (365.25*86400.0);
    res.final_eq = eq;
    res.cagr = (eq > 0 && yrs > 0.1) ? ((std::pow(eq/init_b, 1.0/yrs) - 1.0)*100.0) : -100.0;
    res.calmar = res.max_dd > 0.01 ? (res.cagr / res.max_dd) : 0.0;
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

void run_turtle_batch(const TurtleCfg21* cfgs, TurtleRes21* outs, int32_t count) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < count; ++i) outs[i] = run_turtle_one(cfgs[i]);
}

// =========================================================================
// FAMILY 2: WTI vs BRENT STATISTICAL ARBITRAGE PAIR TRADING (EXACT M1 BID/ASK!)
// Slot 1 = WTI (LIGHTCMDUSD), Slot 2 = BRENT (BRENTCMDUSD)
// =========================================================================
struct PairCfg21 {
    int32_t lookback_days;   // 10, 20, 30, 45
    int32_t max_hold_days;   // 15, 30, 0=none
    double z_entry;          // 1.5, 2.0, 2.5
    double z_exit;           // 0.0, 0.25
    double z_stop;           // 3.5, 4.0, 5.0
    double lot_each;         // e.g. 0.50 (500 barrels each leg on $100k, or 0.05 on $10k)
};

struct PairRes21 {
    int32_t trades, wins;
    double final_eq, cagr, max_dd, calmar, sharpe, pf, tot_comm, tot_swap;
};

static PairRes21 run_pair_one(const PairCfg21& cfg) {
    PairRes21 res; std::memset(&res, 0, sizeof(res));
    const Asset21& W = G21[1]; // WTI
    const Asset21& B = G21[2]; // BRENT
    int64_t t_start = 1514764800; // 2018-01-01
    size_t pw = static_cast<size_t>(std::lower_bound(W.ts.begin(), W.ts.end(), t_start) - W.ts.begin());
    size_t pb = static_cast<size_t>(std::lower_bound(B.ts.begin(), B.ts.end(), t_start) - B.ts.begin());

    double init_b = 10000.0, bal = init_b, eq = init_b, pk = init_b, mdd = 0.0;
    double gw = 0.0, gl = 0.0;
    // dir = +1: Long Brent + Short WTI (betting Brent-WTI widens back up); dir = -1: Short Brent + Long WTI
    int dir = 0;
    double ent_b = 0, ent_w = 0, rcm = 0, rsw = 0;
    int32_t ent_day = -999999;

    std::vector<double> sp_hist; sp_hist.reserve(4000);
    double mu = 0.0, sd = 1.0;
    bool stats_ready = false;

    int64_t cur_d = t_start / 86400;
    double prev_deq = init_b;
    double last_wb = 0, last_wa = 0, last_bb = 0, last_ba = 0;
    bool have_w = false, have_b = false;
    int64_t t_first = 0, t_last = t_start;
    std::vector<double> dr; dr.reserve(3500);

    auto close_pair = [&](double wb, double wa, double bb, double ba) {
        double lot = cfg.lot_each;
        double gp = 0.0;
        if (dir > 0) { // Long Brent (exit at bb), Short WTI (exit at wa)
            gp = ((bb - B.sc) - ent_b)*lot*B.cs + (ent_w - (wa + W.sc))*lot*W.cs;
        } else {       // Short Brent (exit at ba), Long WTI (exit at wb)
            gp = (ent_b - (ba + B.sc))*lot*B.cs + ((wb - W.sc) - ent_w)*lot*W.cs;
        }
        double cc = 0.5*(B.comm + W.comm)*lot;
        double real = gp - cc;
        bal += real; res.tot_comm += cc;
        double net = real - rcm + rsw;
        res.trades++; if (net > 0) { res.wins++; gw += net; } else gl += (-net);
        dir = 0; ent_b = ent_w = rcm = rsw = 0;
    };

    while (pw < static_cast<size_t>(W.n_bars) && pb < static_cast<size_t>(B.n_bars)) {
        int64_t tw = W.ts[pw], tb = B.ts[pb];
        int64_t t_now = std::min(tw, tb);
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; }
        t_last = t_now;

        int64_t nd = t_now / 86400;
        if (nd != cur_d) {
            if (have_w && have_b) {
                double sp_close = 0.5*(last_bb + last_ba) - 0.5*(last_wb + last_wa);
                sp_hist.push_back(sp_close);
                if (static_cast<int>(sp_hist.size()) >= cfg.lookback_days) {
                    int L = cfg.lookback_days;
                    int st_i = static_cast<int>(sp_hist.size()) - L;
                    double s1 = 0.0; for (int j = st_i; j < st_i + L; ++j) s1 += sp_hist[j];
                    mu = s1 / L;
                    double s2 = 0.0; for (int j = st_i; j < st_i + L; ++j) { double d = sp_hist[j] - mu; s2 += d*d; }
                    sd = std::max(0.15, std::sqrt(s2 / L)); // floor 15c prevents div-by-tiny-vol
                    stats_ready = true;
                }
            }
            if (prev_deq > 1.0) dr.push_back((eq - prev_deq)/prev_deq);
            prev_deq = eq; cur_d = nd;
        }

        bool aw = (tw == t_now), ab = (tb == t_now);
        const Bar21* bw = aw ? &W.bars[pw++] : nullptr;
        const Bar21* bb_p = ab ? &B.bars[pb++] : nullptr;
        if (aw) { last_wb = bw->bc; last_wa = bw->ac; have_w = true; }
        if (ab) { last_bb = bb_p->bc; last_ba = bb_p->ac; have_b = true; }

        if (dir != 0) {
            if (aw && bw->is_roll > 0) {
                double mo = 0.5*(bw->bo+bw->ao);
                double sw = -(cfg.lot_each*W.cs*mo*((dir < 0 ? W.swl : W.sws)/365.0))*bw->is_roll;
                bal += sw; rsw += sw; res.tot_swap += sw;
            }
            if (ab && bb_p->is_roll > 0) {
                double mo = 0.5*(bb_p->bo+bb_p->ao);
                double sw = -(cfg.lot_each*B.cs*mo*((dir > 0 ? B.swl : B.sws)/365.0))*bb_p->is_roll;
                bal += sw; rsw += sw; res.tot_swap += sw;
            }
        }

        if (!(aw && ab) || !stats_ready) continue; // Only trade when BOTH legs have exact simultaneous M1 tick!

        double wb = bw->bc, wa = bw->ac, bb = bb_p->bc, ba = bb_p->ac;
        double mid_sp = 0.5*(bb + ba) - 0.5*(wb + wa);
        double z = (mid_sp - mu) / sd;

        if (dir != 0) {
            double lot = cfg.lot_each;
            double fp = (dir > 0)
                ? ((bb - ent_b)*lot*B.cs + (ent_w - wa)*lot*W.cs)
                : ((ent_b - ba)*lot*B.cs + (wb - ent_w)*lot*W.cs);
            fp -= 0.5*(B.comm + W.comm)*lot;
            eq = bal + fp;
            if (eq > pk) pk = eq;
            if (pk > 0) mdd = std::max(mdd, (pk - eq)/pk*100.0);

            bool time_up = (cfg.max_hold_days > 0 && (static_cast<int32_t>(nd) - ent_day) >= cfg.max_hold_days);
            if (dir > 0) {
                if (z >= -cfg.z_exit || z <= -cfg.z_stop || time_up) close_pair(wb, wa, bb, ba);
            } else {
                if (z <= cfg.z_exit || z >= cfg.z_stop || time_up) close_pair(wb, wa, bb, ba);
            }
        } else {
            eq = bal;
            int uh = bw->utc_h;
            if (uh >= 7 && uh < 19) { // Liquid London+NY crude oil overlap!
                if (z >= cfg.z_entry && z < cfg.z_stop) {
                    // Brent overpriced vs WTI -> Short Brent (at bb), Long WTI (at wa)
                    dir = -1; ent_b = bb - B.se; ent_w = wa + W.se;
                    double cc = 0.5*(B.comm + W.comm)*cfg.lot_each;
                    bal -= cc; rcm = cc; rsw = 0; res.tot_comm += cc; ent_day = static_cast<int32_t>(nd);
                } else if (z <= -cfg.z_entry && z > -cfg.z_stop) {
                    // Brent underpriced vs WTI -> Long Brent (at ba), Short WTI (at wb)
                    dir = 1; ent_b = ba + B.se; ent_w = wb - W.se;
                    double cc = 0.5*(B.comm + W.comm)*cfg.lot_each;
                    bal -= cc; rcm = cc; rsw = 0; res.tot_comm += cc; ent_day = static_cast<int32_t>(nd);
                }
            }
        }
    }
    if (dir != 0) close_pair(last_wb, last_wa, last_bb, last_ba);
    eq = bal;
    double yrs = static_cast<double>(t_last - t_first) / (365.25*86400.0);
    res.final_eq = eq;
    res.cagr = (eq > 0 && yrs > 0.1) ? ((std::pow(eq/init_b, 1.0/yrs) - 1.0)*100.0) : -100.0;
    res.max_dd = mdd;
    res.calmar = mdd > 0.01 ? (res.cagr / mdd) : 0.0;
    res.pf = gl > 1e-6 ? (gw / gl) : 0.0;
    double sh = 0.0;
    if (dr.size() > 30) {
        double m = 0; for (double r : dr) m += r; m /= dr.size();
        double v = 0; for (double r : dr) { double d = r - m; v += d*d; }
        double sd_r = std::sqrt(v / dr.size());
        if (sd_r > 1e-12) sh = (m / sd_r) * std::sqrt(252.0);
    }
    res.sharpe = sh;
    return res;
}

void run_pair_batch(const PairCfg21* cfgs, PairRes21* outs, int32_t count) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < count; ++i) outs[i] = run_pair_one(cfgs[i]);
}

} // extern "C"
