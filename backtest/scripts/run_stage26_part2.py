import ctypes
import json
import os
import time
import numpy as np

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
MAX_A26 = 16


class ChalCfg26(ctypes.Structure):
    _fields_ = [
        ("n_assets", ctypes.c_int32),
        ("slots", ctypes.c_int32 * MAX_A26),
        ("risks", ctypes.c_double * MAX_A26),
        ("don_days", ctypes.c_int32),
        ("hm_don_days", ctypes.c_int32),
        ("pyr_max", ctypes.c_int32),
        ("trail_dd_mode", ctypes.c_int32),
        ("trail_atr", ctypes.c_double),
        ("pyr_step_atr", ctypes.c_double),
        ("pyr_scale", ctypes.c_double),
        ("hm_up_pct", ctypes.c_double),
        ("hm_up_mult", ctypes.c_double),
        ("hm_dn_pct", ctypes.c_double),
        ("hm_dn_mult", ctypes.c_double),
        ("tgt_pct", ctypes.c_double),
        ("daily_lim_pct", ctypes.c_double),
        ("total_lim_pct", ctypes.c_double),
        ("daily_cap_pct", ctypes.c_double),
        ("max_days", ctypes.c_double),
        ("slip_mult", ctypes.c_double),
        ("comm_override", ctypes.c_double),
        ("end_ts", ctypes.c_int64),
    ]


class ChalRes26(ctypes.Structure):
    _fields_ = [("outcome", ctypes.c_int32), ("days_used", ctypes.c_int32), ("max_dd", ctypes.c_double)]


class FundCfg26(ctypes.Structure):
    _fields_ = [
        ("n_assets", ctypes.c_int32),
        ("slots", ctypes.c_int32 * MAX_A26),
        ("risks", ctypes.c_double * MAX_A26),
        ("don_days", ctypes.c_int32),
        ("pyr_max", ctypes.c_int32),
        ("trail_dd_mode", ctypes.c_int32),
        ("enable_scaling", ctypes.c_int32),
        ("trail_atr", ctypes.c_double),
        ("pyr_step_atr", ctypes.c_double),
        ("pyr_scale", ctypes.c_double),
        ("hm_up_pct", ctypes.c_double),
        ("hm_up_mult", ctypes.c_double),
        ("hm_dn_pct", ctypes.c_double),
        ("hm_dn_mult", ctypes.c_double),
        ("daily_lim_pct", ctypes.c_double),
        ("total_lim_pct", ctypes.c_double),
        ("daily_cap_pct", ctypes.c_double),
        ("horizon_days", ctypes.c_double),
        ("buffer_usd", ctypes.c_double),
        ("base_split", ctypes.c_double),
    ]


class FundRes26(ctypes.Structure):
    _fields_ = [
        ("breached", ctypes.c_int32),
        ("days_alive", ctypes.c_int32),
        ("n_payouts", ctypes.c_int32),
        ("n_scales", ctypes.c_int32),
        ("trader_cash_usd", ctypes.c_double),
        ("final_eq", ctypes.c_double),
        ("final_scale_bal", ctypes.c_double),
        ("max_dd_pct", ctypes.c_double),
    ]


class PortRes26(ctypes.Structure):
    _fields_ = [
        ("cagr_pct", ctypes.c_double), ("max_dd_pct", ctypes.c_double), ("sharpe", ctypes.c_double),
        ("wf_h1_sharpe", ctypes.c_double), ("wf_h2_sharpe", ctypes.c_double), ("pf", ctypes.c_double),
        ("trades", ctypes.c_int32), ("_pad", ctypes.c_int32),
    ]


def mk_chal(slot_risks, don=55, hm_don=0, pyr_max=1, trail_dd_mode=0, tr=3.0,
            pstep=1.2, pscale=0.75, hm_up=(0.0, 1.0), hm_dn=(0.0, 1.0),
            tgt=10.0, dlim=5.0, tlim=10.0, dcap=2.5, md=365.0, sm=1.0, comm=-1.0, end_ts=0):
    na = len(slot_risks)
    sl = (ctypes.c_int32 * MAX_A26)(*([x[0] for x in slot_risks] + [0] * (MAX_A26 - na)))
    rk = (ctypes.c_double * MAX_A26)(*([x[1] for x in slot_risks] + [0.0] * (MAX_A26 - na)))
    return ChalCfg26(
        na, sl, rk, don, hm_don, pyr_max, trail_dd_mode, tr, pstep, pscale,
        hm_up[0], hm_up[1], hm_dn[0], hm_dn[1], tgt, dlim, tlim, dcap, md, sm, comm, end_ts,
    )


def mk_fund(slot_risks, don=55, pyr_max=1, trail_dd_mode=0, scaling=0, tr=3.0,
            pstep=1.5, pscale=0.5, hm_up=(0.0, 1.0), hm_dn=(0.0, 1.0),
            dlim=5.0, tlim=10.0, dcap=2.5, horiz=730.0, buf=0.0, split=0.80):
    na = len(slot_risks)
    sl = (ctypes.c_int32 * MAX_A26)(*([x[0] for x in slot_risks] + [0] * (MAX_A26 - na)))
    rk = (ctypes.c_double * MAX_A26)(*([x[1] for x in slot_risks] + [0.0] * (MAX_A26 - na)))
    return FundCfg26(
        na, sl, rk, don, pyr_max, trail_dd_mode, scaling, tr, pstep, pscale,
        hm_up[0], hm_up[1], hm_dn[0], hm_dn[1], dlim, tlim, dcap, horiz, buf, split,
    )


def eval_chal(lib, cfg, starts):
    cs = (ctypes.c_int64 * len(starts))(*starts)
    out = (ChalRes26 * len(starts))()
    lib.run_s26_challenge_mc(ctypes.byref(cfg), cs, len(starts), out)
    np_ = sum(1 for r in out if r.outcome == 1)
    nfd = sum(1 for r in out if r.outcome == 2)
    nft = sum(1 for r in out if r.outcome == 3)
    nto = sum(1 for r in out if r.outcome == 0)
    med = int(np.median([r.days_used for r in out if r.outcome == 1])) if np_ else 999
    p25 = int(np.percentile([r.days_used for r in out if r.outcome == 1], 25)) if np_ else 999
    ev = 100.0 * np_ / max(1, np_ + nfd + nft)
    return dict(pass_pct=round(100.0 * np_ / len(starts), 1), fd=round(100.0 * nfd / len(starts), 1),
                ft=round(100.0 * nft / len(starts), 1), to=round(100.0 * nto / len(starts), 1),
                ev=round(ev, 1), med=med, p25=p25)


def eval_fund(lib, cfg, starts):
    cs = (ctypes.c_int64 * len(starts))(*starts)
    out = (FundRes26 * len(starts))()
    lib.run_s26_funded_mc(ctypes.byref(cfg), cs, len(starts), out)
    surv = sum(1 for r in out if r.breached == 0)
    nfd = sum(1 for r in out if r.breached == 2)
    nft = sum(1 for r in out if r.breached == 3)
    cash_all = [r.trader_cash_usd for r in out]
    scales = [r.n_scales for r in out]
    final_cap = [r.final_scale_bal for r in out]
    max_dd = [r.max_dd_pct for r in out]
    return dict(
        surv_pct=round(100.0 * surv / len(starts), 1), fd=round(100.0 * nfd / len(starts), 1),
        ft=round(100.0 * nft / len(starts), 1), avg_cash=round(float(np.mean(cash_all)), 0),
        med_cash=round(float(np.median(cash_all)), 0), p10_cash=round(float(np.percentile(cash_all, 10)), 0),
        p90_cash=round(float(np.percentile(cash_all, 90)), 0),
        avg_payouts=round(float(np.mean([r.n_payouts for r in out])), 1),
        avg_scales=round(float(np.mean(scales)), 2), avg_final_cap=round(float(np.mean(final_cap)), 0),
        avg_dd=round(float(np.mean(max_dd)), 2), p95_dd=round(float(np.percentile(max_dd, 95)), 2),
    )


def eval_port(lib, cfg, split_ts=1635724800):
    out = PortRes26()
    lib.run_s26_portfolio(ctypes.byref(cfg), ctypes.c_int64(split_ts), ctypes.byref(out))
    return dict(cagr=round(out.cagr_pct, 2), dd=round(out.max_dd_pct, 2), sharpe=round(out.sharpe, 2),
                wf_h1=round(out.wf_h1_sharpe, 2), wf_h2=round(out.wf_h2_sharpe, 2), pf=round(out.pf, 2), trades=int(out.trades))


def main():
    t0 = time.time()
    lib = ctypes.CDLL(os.path.join(BASE_DIR, "libstage26_master.so"))
    lib.load_s26.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_double, ctypes.c_int,
                             ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double]
    lib.run_s26_challenge_mc.argtypes = [ctypes.POINTER(ChalCfg26), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32, ctypes.POINTER(ChalRes26)]
    lib.run_s26_funded_mc.argtypes = [ctypes.POINTER(FundCfg26), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32, ctypes.POINTER(FundRes26)]
    lib.run_s26_portfolio.argtypes = [ctypes.POINTER(ChalCfg26), ctypes.c_int64, ctypes.POINTER(PortRes26)]

    ASSETS = [
        (0, "XAUUSD",     os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"),  0, 100.0,    0, 1.0,    0.25,    0.12,    7.0, 0.045, 0.005),
        (1, "WTI",        os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"),    0, 1000.0,   0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
        (2, "BRENT",      os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"),    0, 1000.0,   0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
        (3, "USDCAD",     os.path.join(CROSS_DIR, "USDCAD_m1_prepped.bin"),         0, 100000.0, 0, 0.0005, 0.00018, 0.00009, 7.0, 0.02,  0.02),
        (4, "USDCHF",     os.path.join(CROSS_DIR, "USDCHF_m1_prepped.bin"),         0, 100000.0, 0, 0.0005, 0.00018, 0.00009, 7.0, 0.02,  0.02),
        (5, "XAU_BEAR",   os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"),  1, 100.0,    0, 1.0,    0.25,    0.12,    7.0, 0.045, 0.005),
        (6, "WTI_BEAR",   os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"),    1, 1000.0,   0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
        (7, "BRENT_BEAR", os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"),    1, 1000.0,   0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
    ]
    for row in ASSETS:
        assert lib.load_s26(row[0], row[2].encode(), *row[3:]) == 0
    print(f"Loaded 8 series in {time.time()-t0:.1f}s!\n", flush=True)

    OH3 = lambda r: [(0, r), (1, r * 0.5), (2, r * 0.5)]
    OH3_BEAR = lambda r: [(5, r), (6, r * 0.5), (7, r * 0.5)]
    starts_300 = np.linspace(1514764800, 1735689600, 300, dtype=np.int64)
    starts_fund_2y = np.linspace(1514764800, 1704067200, 120, dtype=np.int64)
    starts_fund_3y = np.linspace(1514764800, 1672531200, 100, dtype=np.int64)

    res = {}

    # 1) Finish Section B tail (USDCAD, USDCHF) + Mirror-Bear Immortal Check
    print("=== SECTION B (REMAINING 2 ASSETS) + MIRROR-BEAR IMMORTAL CHECK ===", flush=True)
    b_tail = []
    for slot, sym in [(3, "USDCAD"), (4, "USDCHF")]:
        pr = eval_port(lib, mk_chal(OH3(0.015) + [(slot, 0.015)], 55, 0, 1, 0, 3.0))
        c1 = eval_chal(lib, mk_chal(OH3(0.030) + [(slot, 0.020)], 55, 0, 1, 0, 3.0, hm_up=(3.0, 1.75), hm_dn=(2.0, 0.50), tgt=10.0, md=365.0), starts_300)
        c2 = eval_chal(lib, mk_chal(OH3(0.030) + [(slot, 0.020)], 55, 0, 1, 0, 3.0, hm_up=(1.5, 1.75), hm_dn=(2.0, 0.50), tgt=5.0,  md=180.0), starts_300)
        comb = round(c1["ev"] * c2["ev"] / 100.0, 1)
        print(f"Comm-3 + {sym:19s} | 10Y: CAGR={pr['cagr']:5.2f}% DD={pr['dd']:4.1f}% Sh={pr['sharpe']:4.2f} (WF {pr['wf_h1']:4.2f}/{pr['wf_h2']:4.2f}) PF={pr['pf']:4.2f} | HM-FTMO: Comb={comb:5.1f}% Tot={c1['med']+c2['med']:3d}d (FD={c1['fd']:4.1f}%)", flush=True)
        b_tail.append(dict(name=f"Comm-3 + {sym}", port=pr, ph1=c1, ph2=c2, comb_pct=comb, tot_days=c1["med"] + c2["med"]))

    mb_imm_1 = eval_chal(lib, mk_chal(OH3_BEAR(0.020), 55, 0, 1, 0, 3.0, tgt=10.0, md=365.0), starts_300)
    mb_imm_2 = eval_chal(lib, mk_chal(OH3_BEAR(0.020), 55, 0, 1, 0, 3.0, tgt=5.0,  md=180.0), starts_300)
    mb_hm15_1 = eval_chal(lib, mk_chal(OH3_BEAR(0.030), 55, 0, 1, 0, 3.0, hm_up=(3.0, 1.75), hm_dn=(1.5, 0.40), tgt=10.0, md=365.0), starts_300)
    mb_hm15_2 = eval_chal(lib, mk_chal(OH3_BEAR(0.030), 55, 0, 1, 0, 3.0, hm_up=(1.5, 1.75), hm_dn=(1.5, 0.40), tgt=5.0,  md=180.0), starts_300)
    print(f"Mirror Bear (-78%) Immortal (2.0/1.0)    | Ph1 Ev={mb_imm_1['ev']:5.1f}% (FD={mb_imm_1['fd']:4.1f}% FT={mb_imm_1['ft']:4.1f}%) | Ph2 Ev={mb_imm_2['ev']:5.1f}% | Comb={mb_imm_1['ev']*mb_imm_2['ev']/100:.1f}%", flush=True)
    print(f"Mirror Bear (-78%) HM_King (-1.5%->0.4x) | Ph1 Ev={mb_hm15_1['ev']:5.1f}% (FD={mb_hm15_1['fd']:4.1f}% FT={mb_hm15_1['ft']:4.1f}%) | Ph2 Ev={mb_hm15_2['ev']:5.1f}% | Comb={mb_hm15_1['ev']*mb_hm15_2['ev']/100:.1f}%", flush=True)
    res["b_tail"] = b_tail
    res["mirror_bear_immortal"] = dict(ph1=mb_imm_1, ph2=mb_imm_2, comb_pct=round(mb_imm_1["ev"] * mb_imm_2["ev"] / 100.0, 1))
    res["mirror_bear_hm_def15"] = dict(ph1=mb_hm15_1, ph2=mb_hm15_2, comb_pct=round(mb_hm15_1["ev"] * mb_hm15_2["ev"] / 100.0, 1))

    # 2) Section C1: 1-Step Prop Firm vs FTMO 2-Step
    print("\n=== SECTION C1: 1-STEP PROP FIRM RULES vs FTMO 2-STEP SWING ===", flush=True)
    prop_cmp = []
    ftmo_f = eval_fund(lib, mk_fund(OH3(0.0225), 55, 1, 0, 0, 3.0, horiz=730.0), starts_fund_2y)
    ftmo_ev = round(0.996 * (ftmo_f["avg_cash"] + 540.0) - 540.0, 0)
    print(f"{'FTMO 2-Step Swing (HM_King -> 2.25)':42s} | Pass= 99.6% (167d) | 2Y Surv={ftmo_f['surv_pct']:5.1f}% | Cash=${ftmo_f['avg_cash']:7,.0f} | NetEV=${ftmo_ev:+,.0f}", flush=True)
    prop_cmp.append(dict(firm="FTMO 2-Step Swing (HM_King)", pass_pct=99.6, days=167, funded=ftmo_f, net_ev=ftmo_ev))

    one_step_specs = [
        ("1-Step Static 6% (2.0/1.0 +HM)",          0, 4.0, 6.0, 2.0, 0.020, (3.0, 1.50), (1.5, 0.50), 0.015),
        ("1-Step Static 6% (2.5/1.25 +HM)",         0, 4.0, 6.0, 2.0, 0.025, (3.0, 1.50), (1.5, 0.50), 0.015),
        ("1-Step Trail 6% Capped (1.75/0.875)",     1, 4.0, 6.0, 2.0, 0.0175,(0.0, 1.00), (1.5, 0.50), 0.015),
        ("1-Step Trail 6% Capped (2.0/1.0 +HM)",    1, 4.0, 6.0, 2.0, 0.020, (3.0, 1.50), (1.5, 0.50), 0.015),
        ("1-Step Trail 6% Uncapped (1.75/0.875)",   2, 4.0, 6.0, 2.0, 0.0175,(0.0, 1.00), (1.5, 0.50), 0.015),
        ("1-Step Trail 8% Capped (2.5/1.25 +HM)",   1, 4.0, 8.0, 2.0, 0.025, (3.0, 1.75), (2.0, 0.50), 0.020),
        ("1-Step Trail 8% Capped (3.0/1.5 +HM)",    1, 4.0, 8.0, 2.0, 0.030, (3.0, 1.75), (2.0, 0.50), 0.020),
    ]
    for label, tmode, dlim, tlim, dcap, r_ch, hm_u, hm_d, r_fn in one_step_specs:
        cc = mk_chal(OH3(r_ch), 55, 0, 1, tmode, 3.0, hm_up=hm_u, hm_dn=hm_d, tgt=10.0, dlim=dlim, tlim=tlim, dcap=dcap, md=365.0)
        cr = eval_chal(lib, cc, starts_300)
        fc = mk_fund(OH3(r_fn), 55, 1, 1 if tmode > 0 else 0, 0, 3.0, dlim=dlim, tlim=tlim, dcap=dcap, horiz=730.0)
        fr = eval_fund(lib, fc, starts_fund_2y)
        net_ev = round((cr["ev"] / 100.0) * fr["avg_cash"] - 500.0, 0)
        print(f"{label:42s} | Pass={cr['ev']:5.1f}% ({cr['med']:3d}d FD={cr['fd']:4.1f}% FT={cr['ft']:4.1f}%) | 2Y Surv={fr['surv_pct']:5.1f}% | Cash=${fr['avg_cash']:7,.0f} | NetEV=${net_ev:+,.0f}", flush=True)
        prop_cmp.append(dict(firm=label, chal=cr, funded=fr, net_ev=net_ev))
    res["prop_firm_1step_vs_2step"] = prop_cmp

    # 3) Section C2: FTMO Scaling Plan (+25% every 4m + 90% Split) over 2Y & 3Y
    print("\n=== SECTION C2: FTMO SCALING PLAN (+25% / 4M + 90% SPLIT) & 4-ACC ($400k MAX ALLOC) ===", flush=True)
    scale_rows = []
    for label, horiz, starts_f, r_base, scaling in [
        ("2Y Fixed $100k (2.25/1.125 Static)",       730.0,  starts_fund_2y, 0.0225, 0),
        ("2Y FTMO Scaling (2.25/1.125 Static)",      730.0,  starts_fund_2y, 0.0225, 1),
        ("2Y FTMO Scaling (2.50/1.25 Static)",       730.0,  starts_fund_2y, 0.0250, 1),
        ("3Y Fixed $100k (2.25/1.125 Static)",       1095.0, starts_fund_3y, 0.0225, 0),
        ("3Y FTMO Scaling (2.25/1.125 Static)",      1095.0, starts_fund_3y, 0.0225, 1),
        ("3Y FTMO Scaling (2.50/1.25 Static)",       1095.0, starts_fund_3y, 0.0250, 1),
    ]:
        fc = mk_fund(OH3(r_base), 55, 1, 0, scaling, 3.0, horiz=horiz)
        fr = eval_fund(lib, fc, starts_f)
        cash_4x = round(fr["avg_cash"] * 4.0, 0)
        print(f"{label:44s} | Surv={fr['surv_pct']:5.1f}% | Scales={fr['avg_scales']:4.2f} (EndCap=${fr['avg_final_cap']:7,.0f}) | 1-Acc=${fr['avg_cash']:7,.0f} (Med=${fr['med_cash']:7,.0f}) | 4-Acc($400k)=${cash_4x:8,.0f}", flush=True)
        scale_rows.append(dict(label=label, horizon_days=int(horiz), **fr, four_acc_cash=cash_4x))
    res["ftmo_scaling"] = scale_rows

    out_path = os.path.join(RESULTS_DIR, "stage26_part2.json")
    with open(out_path, "w") as f:
        json.dump(res, f, indent=2)
    print(f"\nSaved {out_path} in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
