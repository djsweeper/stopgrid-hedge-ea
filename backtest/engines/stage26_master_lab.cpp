// stage26_master_lab.cpp — Stage 26 Master Research, Audit & Scaling Engine
// 100% causal M1 Bid/Ask, real slippage + comm + rollover swap (incl. Wed triple swap).
// Covers:
//   (A) Stage 25 House-Money 4-Pillar Institutional Audit (WF H1/H2, 2D Plateau, 3x Slip+$10 Comm, Mirror-Bear)
//   (B) Dual-Speed 55D Core + 20D House-Money Accelerator
//   (C) Curated Comm-3 + 1 Uncorrelated Asset Scan (all 11 real M1 assets + 10Y Sharpe/PF/WF)
//   (D) Funded-Phase House-Money + 1-Step Prop Firm Rules (Static/Trailing DD) + FTMO Scaling Plan (+25% / 90% split)

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <omp.h>

static constexpr int MAX_A26 = 16;

struct Bar26 {
    float bo, bh, bl, bc, ao, ah, al, ac, atr_d1;
    int32_t day_idx;
    uint8_t is_roll, utc_h, utc_wd, _p;
};

struct Asset26 {
    int64_t n_bars = 0;
    int32_t is_jpy = 0;
    double cs = 100.0, ms = 1.0, se = 0.25, sc = 0.12, comm = 7.0, swl = 0.045, sws = 0.005;
    std::vector<int64_t> ts;
    std::vector<Bar26> bars;
    std::vector<float> d_hi, d_lo;
    std::vector<int32_t> bar_d_pos;
};

static Asset26 G26[MAX_A26];

static inline double pnl26(double dl, double px, double cs, int jpy) {
    return jpy ? (dl * cs / px) : (dl * cs);
}

static inline double rlot26(double x, double mx = 50.0) {
    return std::max(0.01, std::min(mx, std::floor(x * 100.0 + 0.5) * 0.01));
}

static inline void get_dch26(const Asset26& A, int32_t dpos, int L, double& oh, double& ol) {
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

int load_s26(int slot, const char* path, int mirror_bear, double cs, int is_jpy,
             double ms, double se, double sc, double cm, double swl, double sws) {
    if (slot < 0 || slot >= MAX_A26) return -9;
    FILE* f = std::fopen(path, "rb");
    if (!f) return -1;
    int64_t hdr[3];
    if (std::fread(hdr, sizeof(int64_t), 3, f) != 3) { std::fclose(f); return -2; }
    size_t n = static_cast<size_t>(hdr[0]);
    Asset26& A = G26[slot];
    A.n_bars = hdr[0]; A.cs = cs; A.is_jpy = is_jpy;
    A.ms = ms; A.se = se; A.sc = sc; A.comm = cm; A.swl = swl; A.sws = sws;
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

    // Optional causal Mirrored Bear Market (-78.4% Gold crash: reverse time + causal D1 ATR(14))
    if (mirror_bear) {
        std::reverse(bo.begin(), bo.end()); std::reverse(bh.begin(), bh.end());
        std::reverse(bl.begin(), bl.end()); std::reverse(bc.begin(), bc.end());
        std::reverse(ao.begin(), ao.end()); std::reverse(ah.begin(), ah.end());
        std::reverse(al.begin(), al.end()); std::reverse(ac.begin(), ac.end());
        std::vector<double> rev_ad1(n, ad1.back());
        double r_atr = 0.0, prev_c = 0.5 * (bo[0] + ao[0]);
        double dh = 0.5 * (bh[0] + ah[0]), dl = 0.5 * (bl[0] + al[0]), dc = 0.5 * (bc[0] + ac[0]);
        int32_t rcd = di[0], dcnt = 0;
        for (size_t i = 0; i < n; ++i) {
            std::swap(bo[i], bc[i]);
            std::swap(ao[i], ac[i]);
            double mh = 0.5 * (bh[i] + ah[i]), ml = 0.5 * (bl[i] + al[i]), mc = 0.5 * (bc[i] + ac[i]);
            if (di[i] != rcd) {
                double tr = std::max(dh - dl, std::max(std::abs(dh - prev_c), std::abs(dl - prev_c)));
                dcnt++;
                r_atr = (dcnt <= 14) ? (((dcnt - 1) * r_atr + tr) / dcnt) : (r_atr * (13.0 / 14.0) + tr * (1.0 / 14.0));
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
        Bar26& b = A.bars[i];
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
// PART 1: Challenge Simulator (FTMO 2-Step, 1-Step Static/Trailing, Audit Torture, Dual-Speed HM)
// ============================================================================
struct ChalCfg26 {
    int32_t n_assets;
    int32_t slots[MAX_A26];
    double  risks[MAX_A26];
    int32_t don_days;        // Base Donchian (e.g. 55)
    int32_t hm_don_days;     // Optional Dual-Speed Donchian when ret >= hm_up_pct (0 = same as don_days)
    int32_t pyr_max;
    int32_t trail_dd_mode;   // 0=Static total_lim, 1=Trailing HWM capped at init_b, 2=Trailing HWM uncapped
    double  trail_atr;
    double  pyr_step_atr;
    double  pyr_scale;
    double  hm_up_pct;
    double  hm_up_mult;
    double  hm_dn_pct;
    double  hm_dn_mult;
    double  tgt_pct;         // e.g. 10.0 or 5.0
    double  daily_lim_pct;   // e.g. 5.0 (FTMO) or 4.0 (1-Step)
    double  total_lim_pct;   // e.g. 10.0 (FTMO) or 6.0 / 8.0 (1-Step)
    double  daily_cap_pct;   // e.g. 2.5 or 2.0
    double  max_days;        // e.g. 365.0
    double  slip_mult;       // 1.0 normal, 3.0 torture
    double  comm_override;   // <0 uses asset default ($7), else e.g. 10.0
    int64_t end_ts;          // 0 = no hard end_ts cap, else stop at end_ts (strict WF boundary)
};

struct ChalRes26 {
    int32_t outcome;         // 1=PASS, 2=FD, 3=FT, 0=TO
    int32_t days_used;
    double  max_dd;
};

static ChalRes26 sim_chal_one(const ChalCfg26& cfg, int64_t start_ts) {
    ChalRes26 res{0, 0, 0.0};
    int na = std::max(1, std::min(MAX_A26, cfg.n_assets));
    size_t pos[MAX_A26] = {0};
    double lb[MAX_A26] = {0}, la[MAX_A26] = {0};
    for (int i = 0; i < na; ++i) {
        int s = cfg.slots[i];
        auto it = std::lower_bound(G26[s].ts.begin(), G26[s].ts.end(), start_ts);
        pos[i] = static_cast<size_t>(it - G26[s].ts.begin());
        if (pos[i] < static_cast<size_t>(G26[s].n_bars)) {
            lb[i] = G26[s].bars[pos[i]].bo;
            la[i] = G26[s].bars[pos[i]].ao;
        }
    }

    struct St { int dir = 0, units = 0; double lot = 0, avg_ent = 0, last_add = 0, sl = 0, pk = 0; int32_t tday = -999999; } st[MAX_A26];
    const double init_b = 100000.0;
    const double pass_eq = init_b * (1.0 + cfg.tgt_pct / 100.0);
    const double sm = (cfg.slip_mult > 0.0) ? cfg.slip_mult : 1.0;
    double bal = init_b, eq = init_b, pk = init_b, day_eq = init_b;
    double fail_tot = init_b * (1.0 - cfg.total_lim_pct / 100.0);
    int64_t t_first = 0, cur_d = start_ts / 86400;
    bool dpaused = false;
    int open_cnt = 0;

    auto eff_comm = [&](const Asset26& A) { return (cfg.comm_override >= 0.0) ? cfg.comm_override : A.comm; };

    auto cls = [&](int i, double pxr) {
        const Asset26& A = G26[cfg.slots[i]]; St& x = st[i];
        double px = x.dir > 0 ? (pxr - A.sc * sm) : (pxr + A.sc * sm);
        double gp = x.dir > 0 ? pnl26((px - x.avg_ent) * x.lot, px, A.cs, A.is_jpy)
                              : pnl26((x.avg_ent - px) * x.lot, px, A.cs, A.is_jpy);
        bal += gp - 0.5 * eff_comm(A) * x.lot;
        x.dir = 0; x.units = 0; x.lot = x.avg_ent = x.last_add = x.sl = x.pk = 0.0;
        open_cnt--;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = cfg.slots[i];
            if (pos[i] < static_cast<size_t>(G26[s].n_bars) && G26[s].ts[pos[i]] < t_now)
                t_now = G26[s].ts[pos[i]];
        }
        if (t_now == INT64_MAX) break;
        if (cfg.end_ts > 0 && t_now > cfg.end_ts) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; }
        double el = static_cast<double>(t_now - t_first) / 86400.0;
        if (cfg.max_days > 0 && el >= cfg.max_days) break;
        int64_t nd = t_now / 86400;
        if (nd != cur_d) { cur_d = nd; day_eq = std::max(bal, eq); dpaused = false; }

        bool adv[MAX_A26] = {false}; const Bar26* bp[MAX_A26] = {nullptr}; size_t bi[MAX_A26] = {0};
        for (int i = 0; i < na; ++i) {
            int s = cfg.slots[i];
            if (pos[i] < static_cast<size_t>(G26[s].n_bars) && G26[s].ts[pos[i]] == t_now) {
                adv[i] = true; bi[i] = pos[i]; bp[i] = &G26[s].bars[pos[i]]; pos[i]++;
            }
        }

        double ret_pre = (eq - init_b) / init_b * 100.0;
        int cur_don = (cfg.hm_don_days > 0 && cfg.hm_up_pct > 0.0 && ret_pre >= cfg.hm_up_pct) ? cfg.hm_don_days : cfg.don_days;

        double ch_hi[MAX_A26], ch_lo[MAX_A26];
        bool work = (open_cnt > 0);
        for (int i = 0; i < na; ++i) {
            if (!adv[i]) continue;
            const Bar26& b = *bp[i]; const Asset26& A = G26[cfg.slots[i]];
            if (b.is_roll > 0 && st[i].dir != 0) {
                double mo = 0.5 * (b.bo + b.ao);
                bal -= (A.is_jpy ? st[i].lot * A.cs : st[i].lot * A.cs * mo) * ((st[i].dir > 0 ? A.swl : A.sws) / 365.0) * b.is_roll;
            }
            if (st[i].dir == 0 && !dpaused && b.day_idx > st[i].tday && b.utc_h >= 1 && b.utc_h < 20) {
                get_dch26(A, A.bar_d_pos[bi[i]], cur_don, ch_hi[i], ch_lo[i]);
                if (ch_hi[i] > ch_lo[i] && (b.ah > ch_hi[i] || b.bl < ch_lo[i])) work = true;
            } else {
                ch_hi[i] = 1e18; ch_lo[i] = -1e18;
            }
        }
        if (!work) {
            for (int i = 0; i < na; ++i) if (adv[i]) { lb[i] = bp[i]->bc; la[i] = bp[i]->ac; }
            eq = bal;
            if (eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); break; }
            continue;
        }

        double sb[MAX_A26][4], sa[MAX_A26][4];
        for (int i = 0; i < na; ++i) {
            if (adv[i]) {
                const Bar26& b = *bp[i]; bool bull = (b.bc >= b.bo);
                sb[i][0] = b.bo; sb[i][1] = bull ? b.bl : b.bh; sb[i][2] = bull ? b.bh : b.bl; sb[i][3] = b.bc;
                sa[i][0] = b.ao; sa[i][1] = bull ? b.al : b.ah; sa[i][2] = bull ? b.ah : b.al; sa[i][3] = b.ac;
            } else { for (int k = 0; k < 4; ++k) { sb[i][k] = lb[i]; sa[i][k] = la[i]; } }
        }

        bool done = false;
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int i = 0; i < na; ++i) {
                if (st[i].dir == 0) continue;
                const Asset26& A = G26[cfg.slots[i]];
                if (st[i].dir > 0) fp += pnl26((sb[i][sub] - st[i].avg_ent) * st[i].lot, sb[i][sub], A.cs, A.is_jpy) - 0.5 * eff_comm(A) * st[i].lot;
                else fp += pnl26((st[i].avg_ent - sa[i][sub]) * st[i].lot, sa[i][sub], A.cs, A.is_jpy) - 0.5 * eff_comm(A) * st[i].lot;
            }
            eq = bal + fp;
            if (eq > pk) {
                pk = eq;
                if (cfg.trail_dd_mode == 1) {
                    fail_tot = std::max(fail_tot, std::min(init_b, pk * (1.0 - cfg.total_lim_pct / 100.0)));
                } else if (cfg.trail_dd_mode == 2) {
                    fail_tot = std::max(fail_tot, pk * (1.0 - cfg.total_lim_pct / 100.0));
                }
            }
            if (pk > 0) res.max_dd = std::max(res.max_dd, (pk - eq) / pk * 100.0);
            double ddd = day_eq > 0 ? ((day_eq - eq) / day_eq * 100.0) : 0.0;
            if (ddd >= cfg.daily_lim_pct) { res.outcome = 2; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (eq <= fail_tot) { res.outcome = 3; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (eq >= pass_eq) { res.outcome = 1; res.days_used = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (cfg.daily_cap_pct > 0 && ddd >= cfg.daily_cap_pct) dpaused = true;

            double ret_pct = (eq - init_b) / init_b * 100.0;
            double hm_mult = 1.0;
            if (cfg.hm_up_pct > 0.0 && ret_pct >= cfg.hm_up_pct) hm_mult = cfg.hm_up_mult;
            else if (cfg.hm_dn_pct > 0.0 && ret_pct <= -cfg.hm_dn_pct) hm_mult = cfg.hm_dn_mult;

            for (int i = 0; i < na; ++i) {
                if (!adv[i]) continue;
                const Bar26& b = *bp[i]; const Asset26& A = G26[cfg.slots[i]]; St& x = st[i];
                double cb = sb[i][sub], ca = sa[i][sub];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                double sld = cfg.trail_atr * atr;

                if (x.dir > 0) {
                    if (cb > x.pk) { x.pk = cb; double nsl = x.pk - sld; if (nsl > x.sl) x.sl = nsl; }
                    if (cb <= x.sl) { cls(i, sub == 0 && cb < x.sl ? cb : x.sl); x.tday = b.day_idx; }
                    else if (!dpaused && cfg.pyr_max > 1 && x.units < cfg.pyr_max && b.utc_h >= 1 && b.utc_h < 20) {
                        double trig = x.last_add + cfg.pyr_step_atr * atr;
                        if (ca >= trig) {
                            double r1 = pnl26(sld, 0.5 * (cb + ca), A.cs, A.is_jpy);
                            if (r1 > 1e-6) {
                                double add_l = rlot26((init_b * cfg.risks[i] * hm_mult * cfg.pyr_scale) / r1, 25.0);
                                double fill = ((sub == 0 && ca > trig) ? ca : trig) + A.se * sm;
                                x.avg_ent = (x.avg_ent * x.lot + fill * add_l) / (x.lot + add_l);
                                x.lot += add_l; x.units++; x.last_add = fill;
                                bal -= 0.5 * eff_comm(A) * add_l;
                                double nsl = cb - sld; if (nsl > x.sl) x.sl = nsl;
                            }
                        }
                    }
                } else if (x.dir < 0) {
                    if (ca < x.pk) { x.pk = ca; double nsl = x.pk + sld; if (nsl < x.sl) x.sl = nsl; }
                    if (ca >= x.sl) { cls(i, sub == 0 && ca > x.sl ? ca : x.sl); x.tday = b.day_idx; }
                    else if (!dpaused && cfg.pyr_max > 1 && x.units < cfg.pyr_max && b.utc_h >= 1 && b.utc_h < 20) {
                        double trig = x.last_add - cfg.pyr_step_atr * atr;
                        if (cb <= trig) {
                            double r1 = pnl26(sld, 0.5 * (cb + ca), A.cs, A.is_jpy);
                            if (r1 > 1e-6) {
                                double add_l = rlot26((init_b * cfg.risks[i] * hm_mult * cfg.pyr_scale) / r1, 25.0);
                                double fill = ((sub == 0 && cb < trig) ? cb : trig) - A.se * sm;
                                x.avg_ent = (x.avg_ent * x.lot + fill * add_l) / (x.lot + add_l);
                                x.lot += add_l; x.units++; x.last_add = fill;
                                bal -= 0.5 * eff_comm(A) * add_l;
                                double nsl = ca + sld; if (nsl < x.sl) x.sl = nsl;
                            }
                        }
                    }
                } else if (!dpaused && b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20 && ch_hi[i] > ch_lo[i]) {
                    double r1 = pnl26(sld, 0.5 * (cb + ca), A.cs, A.is_jpy);
                    if (r1 > 1e-6) {
                        if (ca > ch_hi[i]) {
                            x.lot = rlot26((init_b * cfg.risks[i] * hm_mult) / r1, 25.0);
                            double fill = ((sub == 0 && ca > ch_hi[i]) ? ca : ch_hi[i]) + A.se * sm;
                            x.dir = 1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill - sld;
                            bal -= 0.5 * eff_comm(A) * x.lot; x.tday = b.day_idx; open_cnt++;
                        } else if (cb < ch_lo[i]) {
                            x.lot = rlot26((init_b * cfg.risks[i] * hm_mult) / r1, 25.0);
                            double fill = ((sub == 0 && cb < ch_lo[i]) ? cb : ch_lo[i]) - A.se * sm;
                            x.dir = -1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill + sld;
                            bal -= 0.5 * eff_comm(A) * x.lot; x.tday = b.day_idx; open_cnt++;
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

void run_s26_challenge_mc(const ChalCfg26* cfg, const int64_t* starts, int32_t ns, ChalRes26* outs) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < ns; ++i) outs[i] = sim_chal_one(*cfg, starts[i]);
}

// ============================================================================
// PART 2: Funded Simulator (Supports Funded House-Money, 1-Step Trailing DD, & FTMO Scaling Plan)
// ============================================================================
struct FundCfg26 {
    int32_t n_assets;
    int32_t slots[MAX_A26];
    double  risks[MAX_A26];
    int32_t don_days;
    int32_t pyr_max;
    int32_t trail_dd_mode;   // 0=Static, 1=Trailing capped at scale_bal
    int32_t enable_scaling;  // 0=Fixed $100k (80%), 1=FTMO Scaling (+25% every 120d if +10% & >=2 payouts -> 90% split)
    double  trail_atr;
    double  pyr_step_atr;
    double  pyr_scale;
    double  hm_up_pct;       // Intra-month House-Money boost (0=off)
    double  hm_up_mult;
    double  hm_dn_pct;       // Intra-month House-Money defense (0=off)
    double  hm_dn_mult;
    double  daily_lim_pct;   // 5.0 (FTMO) or 4.0 (1-Step)
    double  total_lim_pct;   // 10.0 (FTMO) or 6.0 / 8.0 (1-Step)
    double  daily_cap_pct;   // 2.5 or 2.0
    double  horizon_days;    // 730.0 (2Y) or 1095.0 (3Y)
    double  buffer_usd;      // 0.0 or 2000.0
    double  base_split;      // 0.80
};

struct FundRes26 {
    int32_t breached;        // 0=Survived, 2=FailDaily, 3=FailTotal
    int32_t days_alive;
    int32_t n_payouts;
    int32_t n_scales;
    double  trader_cash_usd;
    double  final_eq;
    double  final_scale_bal;
    double  max_dd_pct;
};

static FundRes26 sim_fund_one(const FundCfg26& cfg, int64_t start_ts) {
    FundRes26 res; std::memset(&res, 0, sizeof(res));
    int na = std::max(1, std::min(MAX_A26, cfg.n_assets));
    size_t pos[MAX_A26] = {0};
    double lb[MAX_A26] = {0}, la[MAX_A26] = {0};
    for (int i = 0; i < na; ++i) {
        int s = cfg.slots[i];
        auto it = std::lower_bound(G26[s].ts.begin(), G26[s].ts.end(), start_ts);
        pos[i] = static_cast<size_t>(it - G26[s].ts.begin());
        if (pos[i] < static_cast<size_t>(G26[s].n_bars)) {
            lb[i] = G26[s].bars[pos[i]].bo;
            la[i] = G26[s].bars[pos[i]].ao;
        }
    }

    struct St { int dir = 0, units = 0; double lot = 0, avg_ent = 0, last_add = 0, sl = 0, pk = 0; int32_t tday = -999999; } st[MAX_A26];
    const double orig_init = 100000.0;
    double scale_bal = orig_init;
    double bal = scale_bal, eq = scale_bal, pk = scale_bal, day_eq = scale_bal;
    double fail_tot = scale_bal * (1.0 - cfg.total_lim_pct / 100.0);
    double cur_split = (cfg.base_split > 0.0) ? cfg.base_split : 0.80;

    // FTMO Scaling tracking (4-month = 120d window)
    int64_t t_first = 0, cur_d = start_ts / 86400, last_pay_ts = start_ts, last_scale_ts = start_ts;
    double cycle_gross_profit = 0.0;
    int cycle_payouts = 0;
    bool dpaused = false;
    int open_cnt = 0;

    auto cls = [&](int i, double pxr) {
        const Asset26& A = G26[cfg.slots[i]]; St& x = st[i];
        double px = x.dir > 0 ? (pxr - A.sc) : (pxr + A.sc);
        double gp = x.dir > 0 ? pnl26((px - x.avg_ent) * x.lot, px, A.cs, A.is_jpy)
                              : pnl26((x.avg_ent - px) * x.lot, px, A.cs, A.is_jpy);
        bal += gp - 0.5 * A.comm * x.lot;
        x.dir = 0; x.units = 0; x.lot = x.avg_ent = x.last_add = x.sl = x.pk = 0.0;
        open_cnt--;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = cfg.slots[i];
            if (pos[i] < static_cast<size_t>(G26[s].n_bars) && G26[s].ts[pos[i]] < t_now)
                t_now = G26[s].ts[pos[i]];
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; last_pay_ts = t_now; last_scale_ts = t_now; }
        double el = static_cast<double>(t_now - t_first) / 86400.0;
        if (el >= cfg.horizon_days) { res.days_alive = static_cast<int32_t>(el); break; }

        int64_t nd = t_now / 86400;
        if (nd != cur_d) {
            cur_d = nd;
            // Monthly 30-day Payout Cycle
            if ((t_now - last_pay_ts) >= 30 * 86400) {
                double safe_eq = std::min(bal, eq);
                double floor_keep = scale_bal + cfg.buffer_usd;
                if (safe_eq > floor_keep + 200.0) {
                    double gross_w = safe_eq - floor_keep;
                    bal -= gross_w; eq -= gross_w;
                    pk = std::max(eq, pk - gross_w);
                    res.trader_cash_usd += gross_w * cur_split;
                    res.n_payouts++;
                    cycle_gross_profit += gross_w;
                    cycle_payouts++;
                }
                last_pay_ts = t_now;
            }
            // FTMO Scaling Plan Check (every 120 days)
            if (cfg.enable_scaling && (t_now - last_scale_ts) >= 120 * 86400) {
                double net_in_cycle = cycle_gross_profit + (eq - scale_bal);
                if (net_in_cycle >= scale_bal * 0.10 && cycle_payouts >= 2 && eq >= scale_bal && scale_bal < 2000000.0) {
                    double bump = orig_init * 0.25; // +$25,000 per scale
                    scale_bal += bump;
                    bal += bump; eq += bump; pk += bump;
                    fail_tot = scale_bal * (1.0 - cfg.total_lim_pct / 100.0);
                    cur_split = 0.90;
                    res.n_scales++;
                    cycle_gross_profit = 0.0;
                    cycle_payouts = 0;
                    last_scale_ts = t_now;
                } else {
                    // Roll forward evaluation window by 30d instead of resetting all accumulated payouts harshly
                    last_scale_ts += 30 * 86400;
                }
            }
            day_eq = std::max(bal, eq);
            dpaused = false;
        }

        bool adv[MAX_A26] = {false}; const Bar26* bp[MAX_A26] = {nullptr}; size_t bi[MAX_A26] = {0};
        for (int i = 0; i < na; ++i) {
            int s = cfg.slots[i];
            if (pos[i] < static_cast<size_t>(G26[s].n_bars) && G26[s].ts[pos[i]] == t_now) {
                adv[i] = true; bi[i] = pos[i]; bp[i] = &G26[s].bars[pos[i]]; pos[i]++;
            }
        }

        double ch_hi[MAX_A26], ch_lo[MAX_A26];
        bool work = (open_cnt > 0);
        for (int i = 0; i < na; ++i) {
            if (!adv[i]) continue;
            const Bar26& b = *bp[i]; const Asset26& A = G26[cfg.slots[i]];
            if (b.is_roll > 0 && st[i].dir != 0) {
                double mo = 0.5 * (b.bo + b.ao);
                bal -= (A.is_jpy ? st[i].lot * A.cs : st[i].lot * A.cs * mo) * ((st[i].dir > 0 ? A.swl : A.sws) / 365.0) * b.is_roll;
            }
            if (st[i].dir == 0 && !dpaused && b.day_idx > st[i].tday && b.utc_h >= 1 && b.utc_h < 20) {
                get_dch26(A, A.bar_d_pos[bi[i]], cfg.don_days, ch_hi[i], ch_lo[i]);
                if (ch_hi[i] > ch_lo[i] && (b.ah > ch_hi[i] || b.bl < ch_lo[i])) work = true;
            } else { ch_hi[i] = 1e18; ch_lo[i] = -1e18; }
        }
        if (!work) {
            for (int i = 0; i < na; ++i) if (adv[i]) { lb[i] = bp[i]->bc; la[i] = bp[i]->ac; }
            eq = bal; continue;
        }

        double sb[MAX_A26][4], sa[MAX_A26][4];
        for (int i = 0; i < na; ++i) {
            if (adv[i]) {
                const Bar26& b = *bp[i]; bool bull = (b.bc >= b.bo);
                sb[i][0] = b.bo; sb[i][1] = bull ? b.bl : b.bh; sb[i][2] = bull ? b.bh : b.bl; sb[i][3] = b.bc;
                sa[i][0] = b.ao; sa[i][1] = bull ? b.al : b.ah; sa[i][2] = bull ? b.ah : b.al; sa[i][3] = b.ac;
            } else { for (int k = 0; k < 4; ++k) { sb[i][k] = lb[i]; sa[i][k] = la[i]; } }
        }

        bool done = false;
        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int i = 0; i < na; ++i) {
                if (st[i].dir == 0) continue;
                const Asset26& A = G26[cfg.slots[i]];
                if (st[i].dir > 0) fp += pnl26((sb[i][sub] - st[i].avg_ent) * st[i].lot, sb[i][sub], A.cs, A.is_jpy) - 0.5 * A.comm * st[i].lot;
                else fp += pnl26((st[i].avg_ent - sa[i][sub]) * st[i].lot, sa[i][sub], A.cs, A.is_jpy) - 0.5 * A.comm * st[i].lot;
            }
            eq = bal + fp;
            if (eq > pk) {
                pk = eq;
                if (cfg.trail_dd_mode == 1) {
                    fail_tot = std::max(fail_tot, std::min(scale_bal, pk * (1.0 - cfg.total_lim_pct / 100.0)));
                }
            }
            if (pk > 0) res.max_dd_pct = std::max(res.max_dd_pct, (pk - eq) / pk * 100.0);
            double ddd = day_eq > 0 ? ((day_eq - eq) / day_eq * 100.0) : 0.0;
            if (ddd >= cfg.daily_lim_pct) { res.breached = 2; res.days_alive = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (eq <= fail_tot) { res.breached = 3; res.days_alive = std::max(1, static_cast<int32_t>(el)); done = true; break; }
            if (cfg.daily_cap_pct > 0 && ddd >= cfg.daily_cap_pct) dpaused = true;

            double ret_pct = (eq - scale_bal) / scale_bal * 100.0;
            double hm_mult = 1.0;
            if (cfg.hm_up_pct > 0.0 && ret_pct >= cfg.hm_up_pct) hm_mult = cfg.hm_up_mult;
            else if (cfg.hm_dn_pct > 0.0 && ret_pct <= -cfg.hm_dn_pct) hm_mult = cfg.hm_dn_mult;

            double max_lot = 25.0 * (scale_bal / orig_init);

            for (int i = 0; i < na; ++i) {
                if (!adv[i]) continue;
                const Bar26& b = *bp[i]; const Asset26& A = G26[cfg.slots[i]]; St& x = st[i];
                double cb = sb[i][sub], ca = sa[i][sub];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                double sld = cfg.trail_atr * atr;

                if (x.dir > 0) {
                    if (cb > x.pk) { x.pk = cb; double nsl = x.pk - sld; if (nsl > x.sl) x.sl = nsl; }
                    if (cb <= x.sl) { cls(i, sub == 0 && cb < x.sl ? cb : x.sl); x.tday = b.day_idx; }
                    else if (!dpaused && cfg.pyr_max > 1 && x.units < cfg.pyr_max && b.utc_h >= 1 && b.utc_h < 20) {
                        double trig = x.last_add + cfg.pyr_step_atr * atr;
                        if (ca >= trig) {
                            double r1 = pnl26(sld, 0.5 * (cb + ca), A.cs, A.is_jpy);
                            if (r1 > 1e-6) {
                                double add_l = rlot26((scale_bal * cfg.risks[i] * hm_mult * cfg.pyr_scale) / r1, max_lot);
                                double fill = ((sub == 0 && ca > trig) ? ca : trig) + A.se;
                                x.avg_ent = (x.avg_ent * x.lot + fill * add_l) / (x.lot + add_l);
                                x.lot += add_l; x.units++; x.last_add = fill;
                                bal -= 0.5 * A.comm * add_l;
                                double nsl = cb - sld; if (nsl > x.sl) x.sl = nsl;
                            }
                        }
                    }
                } else if (x.dir < 0) {
                    if (ca < x.pk) { x.pk = ca; double nsl = x.pk + sld; if (nsl < x.sl) x.sl = nsl; }
                    if (ca >= x.sl) { cls(i, sub == 0 && ca > x.sl ? ca : x.sl); x.tday = b.day_idx; }
                    else if (!dpaused && cfg.pyr_max > 1 && x.units < cfg.pyr_max && b.utc_h >= 1 && b.utc_h < 20) {
                        double trig = x.last_add - cfg.pyr_step_atr * atr;
                        if (cb <= trig) {
                            double r1 = pnl26(sld, 0.5 * (cb + ca), A.cs, A.is_jpy);
                            if (r1 > 1e-6) {
                                double add_l = rlot26((scale_bal * cfg.risks[i] * hm_mult * cfg.pyr_scale) / r1, max_lot);
                                double fill = ((sub == 0 && cb < trig) ? cb : trig) - A.se;
                                x.avg_ent = (x.avg_ent * x.lot + fill * add_l) / (x.lot + add_l);
                                x.lot += add_l; x.units++; x.last_add = fill;
                                bal -= 0.5 * A.comm * add_l;
                                double nsl = ca + sld; if (nsl < x.sl) x.sl = nsl;
                            }
                        }
                    }
                } else if (!dpaused && b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20 && ch_hi[i] > ch_lo[i]) {
                    double r1 = pnl26(sld, 0.5 * (cb + ca), A.cs, A.is_jpy);
                    if (r1 > 1e-6) {
                        if (ca > ch_hi[i]) {
                            x.lot = rlot26((scale_bal * cfg.risks[i] * hm_mult) / r1, max_lot);
                            double fill = ((sub == 0 && ca > ch_hi[i]) ? ca : ch_hi[i]) + A.se;
                            x.dir = 1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill - sld;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx; open_cnt++;
                        } else if (cb < ch_lo[i]) {
                            x.lot = rlot26((scale_bal * cfg.risks[i] * hm_mult) / r1, max_lot);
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
    if (!res.breached && eq > scale_bal) res.trader_cash_usd += (eq - scale_bal) * cur_split;
    res.final_eq = eq;
    res.final_scale_bal = scale_bal;
    return res;
}

void run_s26_funded_mc(const FundCfg26* cfg, const int64_t* starts, int32_t ns, FundRes26* outs) {
    #pragma omp parallel for schedule(dynamic)
    for (int32_t i = 0; i < ns; ++i) outs[i] = sim_fund_one(*cfg, starts[i]);
}

// ============================================================================
// PART 3: Full 10Y Continuous Portfolio Backtest (Sharpe, WF H1/H2 Sharpe, PF, DD, Trades)
// ============================================================================
struct PortRes26 {
    double cagr_pct;
    double max_dd_pct;
    double sharpe;
    double wf_h1_sharpe;
    double wf_h2_sharpe;
    double pf;
    int32_t trades;
    int32_t _pad;
};

void run_s26_portfolio(const ChalCfg26* cfg, int64_t split_ts, PortRes26* out) {
    std::memset(out, 0, sizeof(*out));
    int na = std::max(1, std::min(MAX_A26, cfg->n_assets));
    size_t pos[MAX_A26] = {0};
    double lb[MAX_A26] = {0}, la[MAX_A26] = {0};
    for (int i = 0; i < na; ++i) {
        int s = cfg->slots[i];
        if (G26[s].n_bars > 0) { lb[i] = G26[s].bars[0].bo; la[i] = G26[s].bars[0].ao; }
    }
    struct St { int dir = 0, units = 0; double lot = 0, avg_ent = 0, last_add = 0, sl = 0, pk = 0; int32_t tday = -999999; } st[MAX_A26];
    const double init_b = 100000.0;
    double bal = init_b, eq = init_b, pk = init_b, prev_day_eq = init_b;
    double gross_w = 0.0, gross_l = 0.0;
    int32_t n_trades = 0;
    int64_t t_first = 0, t_last = 0, cur_d = -1;
    int open_cnt = 0;

    std::vector<double> dret_all, dret_h1, dret_h2;
    dret_all.reserve(4000); dret_h1.reserve(2000); dret_h2.reserve(2000);

    auto cls = [&](int i, double pxr) {
        const Asset26& A = G26[cfg->slots[i]]; St& x = st[i];
        double px = x.dir > 0 ? (pxr - A.sc) : (pxr + A.sc);
        double gp = x.dir > 0 ? pnl26((px - x.avg_ent) * x.lot, px, A.cs, A.is_jpy)
                              : pnl26((x.avg_ent - px) * x.lot, px, A.cs, A.is_jpy);
        double net = gp - 0.5 * A.comm * x.lot;
        bal += net;
        double tr_net = net - 0.5 * A.comm * x.lot;
        if (tr_net >= 0) gross_w += tr_net; else gross_l -= tr_net;
        n_trades++;
        x.dir = 0; x.units = 0; x.lot = x.avg_ent = x.last_add = x.sl = x.pk = 0.0;
        open_cnt--;
    };

    while (true) {
        int64_t t_now = INT64_MAX;
        for (int i = 0; i < na; ++i) {
            int s = cfg->slots[i];
            if (pos[i] < static_cast<size_t>(G26[s].n_bars) && G26[s].ts[pos[i]] < t_now)
                t_now = G26[s].ts[pos[i]];
        }
        if (t_now == INT64_MAX) break;
        if (t_first == 0) { t_first = t_now; cur_d = t_now / 86400; }
        t_last = t_now;
        int64_t nd = t_now / 86400;
        if (nd != cur_d) {
            double r = (prev_day_eq > 0) ? ((eq - prev_day_eq) / prev_day_eq) : 0.0;
            dret_all.push_back(r);
            if (t_now < split_ts) dret_h1.push_back(r); else dret_h2.push_back(r);
            prev_day_eq = eq;
            cur_d = nd;
        }

        bool adv[MAX_A26] = {false}; const Bar26* bp[MAX_A26] = {nullptr}; size_t bi[MAX_A26] = {0};
        for (int i = 0; i < na; ++i) {
            int s = cfg->slots[i];
            if (pos[i] < static_cast<size_t>(G26[s].n_bars) && G26[s].ts[pos[i]] == t_now) {
                adv[i] = true; bi[i] = pos[i]; bp[i] = &G26[s].bars[pos[i]]; pos[i]++;
            }
        }

        double ch_hi[MAX_A26], ch_lo[MAX_A26];
        bool work = (open_cnt > 0);
        for (int i = 0; i < na; ++i) {
            if (!adv[i]) continue;
            const Bar26& b = *bp[i]; const Asset26& A = G26[cfg->slots[i]];
            if (b.is_roll > 0 && st[i].dir != 0) {
                double mo = 0.5 * (b.bo + b.ao);
                bal -= (A.is_jpy ? st[i].lot * A.cs : st[i].lot * A.cs * mo) * ((st[i].dir > 0 ? A.swl : A.sws) / 365.0) * b.is_roll;
            }
            if (st[i].dir == 0 && b.day_idx > st[i].tday && b.utc_h >= 1 && b.utc_h < 20) {
                get_dch26(A, A.bar_d_pos[bi[i]], cfg->don_days, ch_hi[i], ch_lo[i]);
                if (ch_hi[i] > ch_lo[i] && (b.ah > ch_hi[i] || b.bl < ch_lo[i])) work = true;
            } else { ch_hi[i] = 1e18; ch_lo[i] = -1e18; }
        }
        if (!work) {
            for (int i = 0; i < na; ++i) if (adv[i]) { lb[i] = bp[i]->bc; la[i] = bp[i]->ac; }
            eq = bal; continue;
        }

        double sb[MAX_A26][4], sa[MAX_A26][4];
        for (int i = 0; i < na; ++i) {
            if (adv[i]) {
                const Bar26& b = *bp[i]; bool bull = (b.bc >= b.bo);
                sb[i][0] = b.bo; sb[i][1] = bull ? b.bl : b.bh; sb[i][2] = bull ? b.bh : b.bl; sb[i][3] = b.bc;
                sa[i][0] = b.ao; sa[i][1] = bull ? b.al : b.ah; sa[i][2] = bull ? b.ah : b.al; sa[i][3] = b.ac;
            } else { for (int k = 0; k < 4; ++k) { sb[i][k] = lb[i]; sa[i][k] = la[i]; } }
        }

        for (int sub = 0; sub < 4; ++sub) {
            double fp = 0.0;
            for (int i = 0; i < na; ++i) {
                if (st[i].dir == 0) continue;
                const Asset26& A = G26[cfg->slots[i]];
                if (st[i].dir > 0) fp += pnl26((sb[i][sub] - st[i].avg_ent) * st[i].lot, sb[i][sub], A.cs, A.is_jpy) - 0.5 * A.comm * st[i].lot;
                else fp += pnl26((st[i].avg_ent - sa[i][sub]) * st[i].lot, sa[i][sub], A.cs, A.is_jpy) - 0.5 * A.comm * st[i].lot;
            }
            eq = bal + fp;
            if (eq > pk) pk = eq;
            if (pk > 0) out->max_dd_pct = std::max(out->max_dd_pct, (pk - eq) / pk * 100.0);

            for (int i = 0; i < na; ++i) {
                if (!adv[i]) continue;
                const Bar26& b = *bp[i]; const Asset26& A = G26[cfg->slots[i]]; St& x = st[i];
                double cb = sb[i][sub], ca = sa[i][sub];
                double atr = std::max(A.ms, static_cast<double>(b.atr_d1));
                double sld = cfg->trail_atr * atr;
                if (x.dir > 0) {
                    if (cb > x.pk) { x.pk = cb; double nsl = x.pk - sld; if (nsl > x.sl) x.sl = nsl; }
                    if (cb <= x.sl) { cls(i, sub == 0 && cb < x.sl ? cb : x.sl); x.tday = b.day_idx; }
                } else if (x.dir < 0) {
                    if (ca < x.pk) { x.pk = ca; double nsl = x.pk + sld; if (nsl < x.sl) x.sl = nsl; }
                    if (ca >= x.sl) { cls(i, sub == 0 && ca > x.sl ? ca : x.sl); x.tday = b.day_idx; }
                } else if (b.day_idx > x.tday && b.utc_h >= 1 && b.utc_h < 20 && ch_hi[i] > ch_lo[i]) {
                    double r1 = pnl26(sld, 0.5 * (cb + ca), A.cs, A.is_jpy);
                    if (r1 > 1e-6) {
                        if (ca > ch_hi[i]) {
                            x.lot = rlot26((eq * cfg->risks[i]) / r1, 50.0);
                            double fill = ((sub == 0 && ca > ch_hi[i]) ? ca : ch_hi[i]) + A.se;
                            x.dir = 1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill - sld;
                            bal -= 0.5 * A.comm * x.lot; x.tday = b.day_idx; open_cnt++;
                        } else if (cb < ch_lo[i]) {
                            x.lot = rlot26((eq * cfg->risks[i]) / r1, 50.0);
                            double fill = ((sub == 0 && cb < ch_lo[i]) ? cb : ch_lo[i]) - A.se;
                            x.dir = -1; x.units = 1; x.avg_ent = fill; x.last_add = fill; x.pk = fill; x.sl = fill + sld;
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
        double m = 0.0;
        for (double x : v) m += x;
        m /= v.size();
        double s2 = 0.0;
        for (double x : v) s2 += (x - m) * (x - m);
        double sd = std::sqrt(s2 / (v.size() - 1));
        return (sd > 1e-12) ? (m / sd * std::sqrt(252.0)) : 0.0;
    };

    double yrs = std::max(0.5, static_cast<double>(t_last - t_first) / (365.25 * 86400.0));
    out->cagr_pct = (eq > 0) ? ((std::pow(eq / init_b, 1.0 / yrs) - 1.0) * 100.0) : -100.0;
    out->sharpe = calc_sh(dret_all);
    out->wf_h1_sharpe = calc_sh(dret_h1);
    out->wf_h2_sharpe = calc_sh(dret_h2);
    out->pf = (gross_l > 1e-6) ? (gross_w / gross_l) : 99.0;
    out->trades = n_trades;
}

} // extern "C"
