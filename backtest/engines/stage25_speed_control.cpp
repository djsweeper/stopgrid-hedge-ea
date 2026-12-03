// stage25_speed_control.cpp — Stage 25: FTMO Speed-Control Lab (10-Asset Scanner + House-Money Control + H1 Donchian + Target-Proximity Tighten)
// 100% causal M1 Bid/Ask, real slippage + $7 comm + rollover swap, exact -5% Daily / -10% Total FTMO rules.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <omp.h>

static constexpr int MAX_A25 = 10;

struct Bar25 {
    float bo, bh, bl, bc, ao, ah, al, ac, atr_d1;
    float h_hi[5], h_lo[5]; // Causal completed H1 Donchian: 0=48h, 1=72h, 2=96h, 3=120h, 4=168h
    int32_t day_idx;
    uint8_t is_roll, utc_h, utc_wd, _p;
};

struct Asset25 {
    int64_t n_bars = 0;
    int32_t is_jpy = 0;
    double cs = 100.0, ms = 1.0, se = 0.25, sc = 0.12, comm = 7.0, swl = 0.045, sws = 0.005;
    std::vector<int64_t> ts;
    std::vector<Bar25> bars;
    std::vector<float> d_hi, d_lo;
    std::vector<int32_t> bar_d_pos;
};

static Asset25 G25[MAX_A25];

static inline double pnl25(double dl, double px, double cs, int jpy) { return jpy ? (dl * cs / px) : (dl * cs); }
static inline double rlot25(double x, double mx = 25.0) { return std::max(0.01, std::min(mx, std::floor(x * 100.0 + 0.5) * 0.01)); }

static inline void get_dch25(const Asset25& A, int32_t dpos, int L, double& oh, double& ol) {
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

int load_s25(int slot, const char* path, double cs, int is_jpy, double ms, double se, double sc, double cm, double swl, double sws) {
    if (slot < 0 || slot >= MAX_A25) return -9;
    FILE* f = std::fopen(path, "rb"); if (!f) return -1;
    int64_t hdr[3]; if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    Asset25& A = G25[slot];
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

    // Causal H1 Donchian ring (256 slots)
    double rhi[256], rlo[256];
    int rlen = 0, rpos = 0;
    const int h_lens[5] = {48, 72, 96, 120, 168};
    int64_t cur_hb = A.ts[0] / 3600;
    double hhi = 0.5*(bh[0]+ah[0]), hlo = 0.5*(bl[0]+al[0]);
    float cur_hh[5], cur_hl[5];
    for (int k = 0; k < 5; ++k) { cur_hh[k] = 1e18f; cur_hl[k] = -1e18f; }

    int32_t cd = di[0];
    double dhi = hhi, dlo = hlo;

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

        int64_t hb = A.ts[i] / 3600;
        if (hb != cur_hb) {
            rhi[rpos] = hhi; rlo[rpos] = hlo;
            rpos = (rpos + 1) & 255;
            if (rlen < 256) rlen++;
            for (int k = 0; k < 5; ++k) {
                if (rlen >= h_lens[k]) {
                    double mx = -1e18, mn = 1e18;
                    for (int j = 1; j <= h_lens[k]; ++j) {
                        int idx = (rpos - j) & 255;
                        if (rhi[idx] > mx) mx = rhi[idx];
                        if (rlo[idx] < mn) mn = rlo[idx];
                    }
                    cur_hh[k] = static_cast<float>(mx);
                    cur_hl[k] = static_cast<float>(mn);
                }
            }
            cur_hb = hb; hhi = mh; hlo = ml;
        } else {
            if (mh > hhi) hhi = mh;
            if (ml < hlo) hlo = ml;
        }

        Bar25& b = A.bars[i];
        b.bo = static_cast<float>(bo[i]); b.bh = static_cast<float>(bh[i]); b.bl = static_cast<float>(bl[i]); b.bc = static_cast<float>(bc[i]);
        b.ao = static_cast<float>(ao[i]); b.ah = static_cast<float>(ah[i]); b.al = static_cast<float>(al[i]); b.ac = static_cast<float>(ac[i]);
        b.atr_d1 = static_cast<float>(ad1[i]); b.day_idx = di[i]; b.is_roll = static_cast<uint8_t>(ir[i]);
        b.utc_h = static_cast<uint8_t>((A.ts[i]%86400)/3600);
        b.utc_wd = static_cast<uint8_t>(((A.ts[i]/86400)+3)%7);
        for (int k = 0; k < 5; ++k) { b.h_hi[k] = cur_hh[k]; b.h_lo[k] = cur_hl[k]; }
        A.bar_d_pos[i] = static_cast<int32_t>(A.d_hi.size()) - 1;
    }
    return 0;
}

struct SpeedCfg25 {
    int32_t n_assets;     // 1..10
    int32_t slots[MAX_A25];
    double  risks[MAX_A25];
    int32_t don_days;     // >0 = D1 Donchian days; <=0 -> use H1 index (-don_days): 0=48h,1=72h,2=96h,3=120h,4=168h
    int32_t h1_mode;      // 0 = D1 Donchian, 1 = H1 Donchian (don_days is index 0..4)
    int32_t max_conc;     // 0 = unlimited, else max simultaneous open assets!
    int32_t pyr_max;      // 1 = NoPyr, 2 = Pyr2
    double trail_atr;
    double pyr_step_atr;
    double pyr_scale;
    // Lever 2: House-Money Optimal Control
    double hm_up_pct;     // e.g. 3.0 (+3% in Ph1 -> boost risk!) ; 0 = off
    double hm_up_mult;    // e.g. 1.75
    double hm_dn_pct;     // e.g. 2.0 (-2% -> defensive cut!) ; 0 = off
    double hm_dn_mult;    // e.g. 0.50
    // Lever 3: Target-Proximity Trailing Tighten
    double prox_frac;     // e.g. 0.70 (when ret >= 70% of target -> tighten trail_atr to prox_trail_atr); 0 = off
    double prox_trail_atr;// e.g. 1.50
    double tgt_pct;       // 10.0 or 5.0
    double max_days;      // 365.0 or 180.0
    double daily_cap_pct; // 2.5 or 3.0
};

struct SpeedRes25 {
    int32_t outcome; // 1=PASS, 2=FD, 3=FT, 0=TO
    int32_t days_used;
    double max_dd;
};

static SpeedRes25 sim_one_25(const SpeedCfg25& cfg, int64_t start_ts) {
    SpeedRes25 res{0, 0, 0.0};
    int na = std::max(1, std::min(MAX_A25, cfg.n_assets));
    size_t pos[MAX_A25] = {0}; double lb[MAX_A25] = {0}, la[MAX_A25] = {0};
    for (int i = 0; i < na; ++i) {
        int s = cfg.slots[i];
        auto it = std::lower_bound(G25[s].ts.begin(), G25[s].ts.end(), start_ts);
        pos[i] = static_cast<size_t>(it - G25[s].ts.begin());
        if (pos[i] < static_cast<size_t>(G25[s].n_bars)) { lb[i] = G25[s].bars[pos[i]].bo; la[i] = G25[s].bars[pos[i]].ao; }
    }

    struct St { int dir = 0, units = 0; double lot = 0, avg_ent = 0, last_add = 0, sl = 0, pk = 0; int32_t tday = -999999; } st[MAX_A25];
    const double init_b = 100000.0, pass_eq = init_b*(1.0 + cfg.tgt_pct/100.0), fail_tot = init_b*0.90;
    double bal = init_b, eq = init_b, pk = init_b, day_eq = init_b;
    int64_t t_first = 0, cur_d = start_ts / 86400;
    bool dpaused = false;
    int open_cnt = 0;

    auto cls = [&](int i, double pxr) {
        const Asset25& A = G25[cfg.slots[i]]; St& x = st[i];
        double px = x.dir > 0 ? (pxr - A.sc) : (pxr + A.sc);
        double gp = x.dir > 0 ? pnl25((px - x.avg_ent)*x.lot, px, A.cs, A.is_jpy)
                              : pnl25((x.avg_ent - px)*x.lot, px, A.cs, A.is_jpy);
        bal += gp - 0.5 * A.comm * x.lot;
        x.dir = 0; x.units = 0; x.lot = x.avg_ent = x.last_add = x.sl = x.pk = 0.0;
        open_cnt--;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = cfg.slots[i];
            if (pos[i] < static_cast<size_t>(G25[s].n_bars) && G25[s].ts[pos[i]] < t_now) t_now = G25[s].ts[pos[i]];
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; }
        double el = static_cast<double>(t_now - t_first) / 86400.0;
        if (cfg.max_days > 0 && el >= cfg.max_days) break;
        int64_t nd = t_now / 86400;
        if (nd != cur_d) { cur_d = nd; day_eq = std::max(bal, eq); dpaused = false; }

        bool adv[MAX_A25] = {false}; const Bar25* bp[MAX_A25] = {nullptr}; size_t bi[MAX_A25] = {0};
        for (int i = 0; i < na; ++i) {
            int s = cfg.slots[i];
            if (pos[i] < static_cast<size_t>(G25[s].n_bars) && G25[s].ts[pos[i]] == t_now) {
                adv[i] = true; bi[i] = pos[i]; bp[i] = &G25[s].bars[pos[i]]; pos[i]++;
            }
        }

        double ch_hi[MAX_A25], ch_lo[MAX_A25];
        bool work = (open_cnt > 0);
        for (int i = 0; i < na; ++i) {
            if (!adv[i]) continue;
            const Bar25& b = *bp[i]; const Asset25& A = G25[cfg.slots[i]];
            if (b.is_roll > 0 && st[i].dir != 0) {
                double mo = 0.5*(b.bo + b.ao);
                bal -= (A.is_jpy ? st[i].lot*A.cs : st[i].lot*A.cs*mo) * ((st[i].dir > 0 ? A.swl : A.sws) / 365.0) * b.is_roll;
            }
            if (st[i].dir == 0 && !dpaused && (cfg.max_conc <= 0 || open_cnt < cfg.max_conc) &&
                b.day_idx > st[i].tday && b.utc_h >= 1 && b.utc_h < 20) {
                if (cfg.h1_mode) {
                    int k = std::max(0, std::min(4, cfg.don_days));
                    ch_hi[i] = b.h_hi[k]; ch_lo[i] = b.h_lo[k];
                } else {
                    get_dch25(A, A.bar_d_pos[bi[i]], cfg.don_days, ch_hi[i], ch_lo[i]);
                }
                if (ch_hi[i] > ch_lo[i] && (b.ah > ch_hi[i] || b.bl < ch_lo[i])) work = true;
            } else { ch_hi[i] = 1e18; ch_lo[i] = -1e18; }
        }
        if (!work) {
            for (int i = 0; i < na; ++i) if (adv[i]) { lb[i] = bp[i]->bc; la[i] = bp[i]->ac; }
            eq = bal;
            if (eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); break; }
            continue;
        }

        double sb[MAX_A25][4], sa[MAX_A25][4];
        for (int i = 0; i < na; ++i) {
            if (adv[i]) {
                const Bar25& b = *bp[i]; bool bull = (b.bc >= b.bo);
                sb[i][0]=b.bo; sb[i][1]=bull?b.bl:b.bh; sb[i][2]=bull?b.bh:b.bl; sb[i][3]=b.bc;
                sa[i][0]=b.ao; sa[i][1]=bull?b.al:b.ah; sa[i][2]=bull?b.ah:b.al; sa[i][3]=b.ac;
            } else { for (int k=0;k<4;++k){ sb[i][k]=lb[i]; sa[i][k]=la[i]; } }
        }

        bool done = false;
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int i = 0; i < na; ++i) {
                if (st[i].dir == 0) continue;
                const Asset25& A = G25[cfg.slots[i]];
                if (st[i].dir > 0) fp += pnl25((sb[i][sub] - st[i].avg_ent)*st[i].lot, sb[i][sub], A.cs, A.is_jpy) - 0.5*A.comm*st[i].lot;
                else fp += pnl25((st[i].avg_ent - sa[i][sub])*st[i].lot, sa[i][sub], A.cs, A.is_jpy) - 0.5*A.comm*st[i].lot;
            }
            eq = bal + fp;
            if (eq > pk) pk = eq;
            if (pk > 0) res.max_dd = std::max(res.max_dd, (pk - eq)/pk*100.0);
            double ddd = day_eq > 0 ? ((day_eq - eq)/day_eq*100.0) : 0.0;
            if (ddd >= 5.0) { res.outcome = 2; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (eq <= fail_tot) { res.outcome = 3; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (cfg.daily_cap_pct > 0 && ddd >= cfg.daily_cap_pct) dpaused = true;

            double ret_pct = (eq - init_b) / init_b * 100.0;
            // Lever 2: House-Money Risk Multiplier
            double hm_mult = 1.0;
            if (cfg.hm_up_pct > 0.0 && ret_pct >= cfg.hm_up_pct) hm_mult = cfg.hm_up_mult;
            else if (cfg.hm_dn_pct > 0.0 && ret_pct <= -cfg.hm_dn_pct) hm_mult = cfg.hm_dn_mult;
            // Lever 3: Target-Proximity Trailing Tighten
            double eff_trail = cfg.trail_atr;
            if (cfg.prox_frac > 0.0 && ret_pct >= cfg.prox_frac * cfg.tgt_pct) eff_trail = cfg.prox_trail_atr;

            for (int i = 0; i < na; ++i) {
                if (!adv[i]) continue;
                const Bar25& b = *bp[i]; const Asset25& A = G25[cfg.slots[i]]; St& x = st[i];
                double cb = sb[i][sub], ca = sa[i][sub];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                double sld = eff_trail * atr;
                double init_sld = cfg.trail_atr * atr;

                if (x.dir > 0) {
                    if (cb > x.pk) { x.pk = cb; double nsl = x.pk - sld; if (nsl > x.sl) x.sl = nsl; }
                    else if (eff_trail < cfg.trail_atr) { double nsl = cb - sld; if (nsl > x.sl) x.sl = nsl; }
                    if (cb <= x.sl) { cls(i, sub==0 && cb<x.sl ? cb : x.sl); x.tday = b.day_idx; }
                    else if (!dpaused && cfg.pyr_max > 1 && x.units < cfg.pyr_max && b.utc_h >= 1 && b.utc_h < 20) {
                        double trig = x.last_add + cfg.pyr_step_atr * atr;
                        if (ca >= trig) {
                            double r1 = pnl25(init_sld, 0.5*(cb+ca), A.cs, A.is_jpy);
                            if (r1 > 1e-6) {
                                double add_l = rlot25((init_b * cfg.risks[i] * hm_mult * cfg.pyr_scale) / r1);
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
                    else if (eff_trail < cfg.trail_atr) { double nsl = ca + sld; if (nsl < x.sl) x.sl = nsl; }
                    if (ca >= x.sl) { cls(i, sub==0 && ca>x.sl ? ca : x.sl); x.tday = b.day_idx; }
                    else if (!dpaused && cfg.pyr_max > 1 && x.units < cfg.pyr_max && b.utc_h >= 1 && b.utc_h < 20) {
                        double trig = x.last_add - cfg.pyr_step_atr * atr;
                        if (cb <= trig) {
                            double r1 = pnl25(init_sld, 0.5*(cb+ca), A.cs, A.is_jpy);
                            if (r1 > 1e-6) {
                                double add_l = rlot25((init_b * cfg.risks[i] * hm_mult * cfg.pyr_scale) / r1);
                                double fill = ((sub==0 && cb<trig)?cb:trig) - A.se;
                                x.avg_ent = (x.avg_ent * x.lot + fill * add_l) / (x.lot + add_l);
                                x.lot += add_l; x.units++; x.last_add = fill;
                                bal -= 0.5 * A.comm * add_l;
                                double nsl = ca + sld; if (nsl < x.sl) x.sl = nsl;
                            }
                        }
                    }
                } else if (!dpaused && (cfg.max_conc <= 0 || open_cnt < cfg.max_conc) &&
                           b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20 && ch_hi[i] > ch_lo[i]) {
                    double r1 = pnl25(init_sld, 0.5*(cb+ca), A.cs, A.is_jpy);
                    if (r1 > 1e-6) {
                        if (ca > ch_hi[i]) {
                            x.lot = rlot25((init_b * cfg.risks[i] * hm_mult) / r1);
                            double fill = ((sub==0 && ca>ch_hi[i])?ca:ch_hi[i]) + A.se;
                            x.dir = 1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill - init_sld;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx; open_cnt++;
                        } else if (cb < ch_lo[i]) {
                            x.lot = rlot25((init_b * cfg.risks[i] * hm_mult) / r1);
                            double fill = ((sub==0 && cb<ch_lo[i])?cb:ch_lo[i]) - A.se;
                            x.dir = -1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill + init_sld;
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

void run_s25_mc(const SpeedCfg25* cfg, const int64_t* starts, int32_t ns, SpeedRes25* outs) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < ns; ++i) outs[i] = sim_one_25(*cfg, starts[i]);
}

} // extern "C"
