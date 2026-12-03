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
    _fields_ = [
        ("outcome", ctypes.c_int32),
        ("days_used", ctypes.c_int32),
        ("max_dd", ctypes.c_double),
    ]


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
        ("cagr_pct", ctypes.c_double),
        ("max_dd_pct", ctypes.c_double),
        ("sharpe", ctypes.c_double),
        ("wf_h1_sharpe", ctypes.c_double),
        ("wf_h2_sharpe", ctypes.c_double),
        ("pf", ctypes.c_double),
        ("trades", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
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
    return dict(
        pass_pct=round(100.0 * np_ / len(starts), 1),
        fd=round(100.0 * nfd / len(starts), 1),
        ft=round(100.0 * nft / len(starts), 1),
        to=round(100.0 * nto / len(starts), 1),
        ev=round(ev, 1), med=med, p25=p25,
        n_fail=nfd + nft, n_tot=len(starts),
    )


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
        surv_pct=round(100.0 * surv / len(starts), 1),
        fd=round(100.0 * nfd / len(starts), 1),
        ft=round(100.0 * nft / len(starts), 1),
        avg_cash=round(float(np.mean(cash_all)), 0),
        med_cash=round(float(np.median(cash_all)), 0),
        p10_cash=round(float(np.percentile(cash_all, 10)), 0),
        p90_cash=round(float(np.percentile(cash_all, 90)), 0),
        avg_payouts=round(float(np.mean([r.n_payouts for r in out])), 1),
        avg_scales=round(float(np.mean(scales)), 2),
        avg_final_cap=round(float(np.mean(final_cap)), 0),
        avg_dd=round(float(np.mean(max_dd)), 2),
        p95_dd=round(float(np.percentile(max_dd, 95)), 2),
    )


def eval_port(lib, cfg, split_ts=1635724800):
    out = PortRes26()
    lib.run_s26_portfolio(ctypes.byref(cfg), ctypes.c_int64(split_ts), ctypes.byref(out))
    return dict(
        cagr=round(out.cagr_pct, 2),
        dd=round(out.max_dd_pct, 2),
        sharpe=round(out.sharpe, 2),
        wf_h1=round(out.wf_h1_sharpe, 2),
        wf_h2=round(out.wf_h2_sharpe, 2),
        pf=round(out.pf, 2),
        trades=int(out.trades),
    )


def main():
    t0 = time.time()
    lib = ctypes.CDLL(os.path.join(BASE_DIR, "libstage26_master.so"))
    lib.load_s26.argtypes = [
        ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_double, ctypes.c_int,
        ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
        ctypes.c_double, ctypes.c_double,
    ]
    lib.run_s26_challenge_mc.argtypes = [
        ctypes.POINTER(ChalCfg26), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32, ctypes.POINTER(ChalRes26)
    ]
    lib.run_s26_funded_mc.argtypes = [
        ctypes.POINTER(FundCfg26), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32, ctypes.POINTER(FundRes26)
    ]
    lib.run_s26_portfolio.argtypes = [
        ctypes.POINTER(ChalCfg26), ctypes.c_int64, ctypes.POINTER(PortRes26)
    ]

    # Slots 0..10: All 11 real M1 assets; Slots 11..13: Mirrored Bear (-78.4%) Comm-3
    ASSETS = [
        (0,  "XAUUSD",       os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"),    0, 100.0,    0, 1.0,    0.25,    0.12,    7.0, 0.045, 0.005),
        (1,  "WTI",          os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"),      0, 1000.0,   0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
        (2,  "BRENT",        os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"),      0, 1000.0,   0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
        (3,  "USDJPY",       os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"),           0, 100000.0, 1, 0.05,   0.02,    0.01,    7.0, 0.02,  0.02),
        (4,  "EURUSD",       os.path.join(CROSS_DIR, "EURUSD_m1_prepped.bin"),           0, 100000.0, 0, 0.0005, 0.00015, 0.00008, 7.0, 0.02,  0.02),
        (5,  "GBPUSD",       os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin"),           0, 100000.0, 0, 0.0005, 0.00020, 0.00010, 7.0, 0.02,  0.02),
        (6,  "AUDUSD",       os.path.join(CROSS_DIR, "AUDUSD_m1_prepped.bin"),           0, 100000.0, 0, 0.0005, 0.00018, 0.00009, 7.0, 0.02,  0.02),
        (7,  "NZDUSD",       os.path.join(CROSS_DIR, "NZDUSD_m1_prepped.bin"),           0, 100000.0, 0, 0.0005, 0.00018, 0.00009, 7.0, 0.02,  0.02),
        (8,  "USDCAD",       os.path.join(CROSS_DIR, "USDCAD_m1_prepped.bin"),           0, 100000.0, 0, 0.0005, 0.00018, 0.00009, 7.0, 0.02,  0.02),
        (9,  "USDCHF",       os.path.join(CROSS_DIR, "USDCHF_m1_prepped.bin"),           0, 100000.0, 0, 0.0005, 0.00018, 0.00009, 7.0, 0.02,  0.02),
        (10, "DOLLARIDXUSD", os.path.join(CROSS_DIR, "DOLLARIDXUSD_m1_prepped.bin"),     0, 1000.0,   0, 0.10,   0.03,    0.015,   7.0, 0.02,  0.02),
        # Mirror-Bear slots for Comm-3
        (11, "XAU_BEAR",     os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"),    1, 100.0,    0, 1.0,    0.25,    0.12,    7.0, 0.045, 0.005),
        (12, "WTI_BEAR",     os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"),      1, 1000.0,   0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
        (13, "BRENT_BEAR",   os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"),      1, 1000.0,   0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
    ]
    print("Loading ALL 11 real M1 assets + 3 causal Mirror-Bear crash series...", flush=True)
    for row in ASSETS:
        rc = lib.load_s26(row[0], row[2].encode(), *row[3:])
        assert rc == 0, f"Failed loading {row[1]} rc={rc}"
    print(f"Loaded 14 series in {time.time()-t0:.1f}s!\n", flush=True)

    OH3 = lambda r: [(0, r), (1, r * 0.5), (2, r * 0.5)]
    OH3_BEAR = lambda r: [(11, r), (12, r * 0.5), (13, r * 0.5)]

    starts_300 = np.linspace(1514764800, 1735689600, 300, dtype=np.int64)      # 2018-01 .. 2025-01
    starts_h1 = np.linspace(1514764800, 1609459200, 120, dtype=np.int64)       # 2018-01 .. 2021-01 (ends <= 2022-01)
    h1_end_ts = 1640995200                                                     # 2022-01-01 strict WF boundary
    starts_h2 = np.linspace(1640995200, 1735689600, 120, dtype=np.int64)       # 2022-01 .. 2025-01
    starts_fund_2y = np.linspace(1514764800, 1704067200, 120, dtype=np.int64)  # 2018-01 .. 2024-01 (2Y)
    starts_fund_3y = np.linspace(1514764800, 1672531200, 100, dtype=np.int64)  # 2018-01 .. 2023-01 (3Y)

    out_json = {}

    # =========================================================================
    # SECTION A1: Stage 25 House-Money 4-Pillar Institutional Audit
    # =========================================================================
    print("=" * 95)
    print("SECTION A1: STAGE 25 HOUSE-MONEY 4-PILLAR INSTITUTIONAL AUDIT")
    print("=" * 95)
    audit_rows = []
    for name, pyr, pstep, pscale in [
        ("HM_King (OH 55D 3.0/1.5 NoPyr)", 1, 1.2, 0.75),
        ("HM_Speed (OH 55D 3.0/1.5 +Pyr2)", 2, 1.2, 0.75),
    ]:
        # 1. Baseline Full Sample
        c1_base = mk_chal(OH3(0.030), 55, 0, pyr, 0, 3.0, pstep, pscale, (3.0, 1.75), (2.0, 0.50), tgt=10.0, md=365.0)
        c2_base = mk_chal(OH3(0.030), 55, 0, pyr, 0, 3.0, pstep, pscale, (1.5, 1.75), (2.0, 0.50), tgt=5.0,  md=180.0)
        r_full_1, r_full_2 = eval_chal(lib, c1_base, starts_300), eval_chal(lib, c2_base, starts_300)

        # 2. Walk-Forward H1 (strict end_ts) vs H2
        c1_h1 = mk_chal(OH3(0.030), 55, 0, pyr, 0, 3.0, pstep, pscale, (3.0, 1.75), (2.0, 0.50), tgt=10.0, md=365.0, end_ts=h1_end_ts)
        c2_h1 = mk_chal(OH3(0.030), 55, 0, pyr, 0, 3.0, pstep, pscale, (1.5, 1.75), (2.0, 0.50), tgt=5.0,  md=180.0, end_ts=h1_end_ts)
        r_h1_1, r_h1_2 = eval_chal(lib, c1_h1, starts_h1), eval_chal(lib, c2_h1, starts_h1)
        r_h2_1, r_h2_2 = eval_chal(lib, c1_base, starts_h2), eval_chal(lib, c2_base, starts_h2)

        # 3. 3x Slippage + $10 Comm Nightmare
        c1_3x = mk_chal(OH3(0.030), 55, 0, pyr, 0, 3.0, pstep, pscale, (3.0, 1.75), (2.0, 0.50), tgt=10.0, md=365.0, sm=3.0, comm=10.0)
        c2_3x = mk_chal(OH3(0.030), 55, 0, pyr, 0, 3.0, pstep, pscale, (1.5, 1.75), (2.0, 0.50), tgt=5.0,  md=180.0, sm=3.0, comm=10.0)
        r_3x_1, r_3x_2 = eval_chal(lib, c1_3x, starts_300), eval_chal(lib, c2_3x, starts_300)

        # 4. Causal Mirrored Bear Crash (-78.4% Gold/Oil)
        c1_br = mk_chal(OH3_BEAR(0.030), 55, 0, pyr, 0, 3.0, pstep, pscale, (3.0, 1.75), (2.0, 0.50), tgt=10.0, md=365.0)
        c2_br = mk_chal(OH3_BEAR(0.030), 55, 0, pyr, 0, 3.0, pstep, pscale, (1.5, 1.75), (2.0, 0.50), tgt=5.0,  md=180.0)
        r_br_1, r_br_2 = eval_chal(lib, c1_br, starts_300), eval_chal(lib, c2_br, starts_300)

        for tag, r1, r2 in [
            ("Full 10Y (300)", r_full_1, r_full_2),
            ("WF H1 18-21 (120)", r_h1_1, r_h1_2),
            ("WF H2 22-25 (120)", r_h2_1, r_h2_2),
            ("3x Slip+$10 Comm", r_3x_1, r_3x_2),
            ("Mirror Bear -78%", r_br_1, r_br_2),
        ]:
            comb = round(r1["ev"] * r2["ev"] / 100.0, 1)
            td = r1["med"] + r2["med"]
            print(f"{name:33s} | {tag:17s} | Ph1 Ev={r1['ev']:5.1f}% ({r1['med']:3d}d FD={r1['fd']:4.1f}% FT={r1['ft']:4.1f}%) | Ph2 Ev={r2['ev']:5.1f}% ({r2['med']:3d}d) | Comb={comb:5.1f}% | Tot={td:3d}d", flush=True)
            audit_rows.append(dict(strategy=name, test=tag, ph1=r1, ph2=r2, comb_pct=comb, tot_days=td))

    # 2D Parameter Plateau for HM_King (3x3 Boost Grid + 3x3 Defense Grid)
    print("\n--- 2D PARAMETER PLATEAU: HM_King Boost Grid (hm_up_pct x hm_up_mult) ---")
    plateau_up = []
    for up_p in [2.0, 3.0, 4.0]:
        for up_m in [1.50, 1.75, 2.00]:
            c1 = mk_chal(OH3(0.030), 55, 0, 1, 0, 3.0, hm_up=(up_p, up_m), hm_dn=(2.0, 0.50), tgt=10.0, md=365.0)
            c2 = mk_chal(OH3(0.030), 55, 0, 1, 0, 3.0, hm_up=(up_p * 0.5, up_m), hm_dn=(2.0, 0.50), tgt=5.0, md=180.0)
            r1, r2 = eval_chal(lib, c1, starts_300), eval_chal(lib, c2, starts_300)
            comb = round(r1["ev"] * r2["ev"] / 100.0, 1)
            td = r1["med"] + r2["med"]
            print(f"  Up >= +{up_p:.1f}% -> {up_m:.2f}x | Ph1 Ev={r1['ev']:5.1f}% (FD={r1['fd']:4.1f}% FT={r1['ft']:4.1f}% {r1['med']:3d}d) | Comb={comb:5.1f}% | Tot={td:3d}d", flush=True)
            plateau_up.append(dict(up_pct=up_p, up_mult=up_m, ph1=r1, ph2=r2, comb_pct=comb, tot_days=td))

    print("\n--- 2D PARAMETER PLATEAU: HM_King Defense Grid (hm_dn_pct x hm_dn_mult) ---")
    plateau_dn = []
    for dn_p in [1.5, 2.0, 3.0]:
        for dn_m in [0.40, 0.50, 0.65]:
            c1 = mk_chal(OH3(0.030), 55, 0, 1, 0, 3.0, hm_up=(3.0, 1.75), hm_dn=(dn_p, dn_m), tgt=10.0, md=365.0)
            c2 = mk_chal(OH3(0.030), 55, 0, 1, 0, 3.0, hm_up=(1.5, 1.75), hm_dn=(dn_p, dn_m), tgt=5.0, md=180.0)
            r1, r2 = eval_chal(lib, c1, starts_300), eval_chal(lib, c2, starts_300)
            comb = round(r1["ev"] * r2["ev"] / 100.0, 1)
            td = r1["med"] + r2["med"]
            print(f"  Dn <= -{dn_p:.1f}% -> {dn_m:.2f}x | Ph1 Ev={r1['ev']:5.1f}% (FD={r1['fd']:4.1f}% FT={r1['ft']:4.1f}% {r1['med']:3d}d) | Comb={comb:5.1f}% | Tot={td:3d}d", flush=True)
            plateau_dn.append(dict(dn_pct=dn_p, dn_mult=dn_m, ph1=r1, ph2=r2, comb_pct=comb, tot_days=td))

    out_json["audit_house_money"] = audit_rows
    out_json["plateau_up"] = plateau_up
    out_json["plateau_dn"] = plateau_dn

    # =========================================================================
    # SECTION A2: Dual-Speed 55D Core + 20D/30D House-Money Accelerator
    # =========================================================================
    print("\n" + "=" * 95)
    print("SECTION A2: DUAL-SPEED 55D CORE + 20D/30D HOUSE-MONEY ACCELERATOR")
    print("=" * 95)
    dual_rows = []
    for label, hmdon, pyr, up_m in [
        ("REF: HM_King (55D static)",               0,  1, 1.75),
        ("DUAL-1: 55D -> 20D when HM (+3%, 1.75x)", 20, 1, 1.75),
        ("DUAL-2: 55D -> 30D when HM (+3%, 1.75x)", 30, 1, 1.75),
        ("DUAL-3: 55D -> 20D when HM (+3%, 1.50x)", 20, 1, 1.50),
        ("DUAL-4: 55D -> 20D + Pyr2 (HM +3%, 1.75x)", 20, 2, 1.75),
        ("DUAL-5: 55D -> 10D when HM (+3%, 1.50x)", 10, 1, 1.50),
    ]:
        c1 = mk_chal(OH3(0.030), 55, hmdon, pyr, 0, 3.0, 1.2, 0.75, (3.0, up_m), (2.0, 0.50), tgt=10.0, md=365.0)
        c2 = mk_chal(OH3(0.030), 55, hmdon, pyr, 0, 3.0, 1.2, 0.75, (1.5, up_m), (2.0, 0.50), tgt=5.0,  md=180.0)
        r1, r2 = eval_chal(lib, c1, starts_300), eval_chal(lib, c2, starts_300)
        comb = round(r1["ev"] * r2["ev"] / 100.0, 1)
        td = r1["med"] + r2["med"]
        ev_usd = round((comb / 100.0) * 14774.0 - 540.0, 0)
        print(f"{label:44s} | Ph1={r1['ev']:5.1f}% ({r1['med']:3d}d FD={r1['fd']:4.1f}% FT={r1['ft']:4.1f}%) | Ph2={r2['ev']:5.1f}% ({r2['med']:3d}d) | Comb={comb:5.1f}% | Tot={td:3d}d | EV=${ev_usd:+,.0f}", flush=True)
        dual_rows.append(dict(label=label, ph1=r1, ph2=r2, comb_pct=comb, tot_days=td, ev_usd=ev_usd))
    out_json["dual_speed"] = dual_rows

    # =========================================================================
    # SECTION A3: Funded-Phase House-Money (2-Year Monthly Payout Simulator)
    # =========================================================================
    print("\n" + "=" * 95)
    print("SECTION A3: FUNDED-PHASE HOUSE-MONEY (2-YEAR MONTHLY PAYOUT SIMULATOR, 120 PATHS)")
    print("=" * 95)
    fund_hm_rows = []
    for label, r_base, hm_up, hm_dn, buf in [
        ("REF: OH 55D 2.25/1.125 (Static)",              0.0225, (0.0, 1.0),  (0.0, 1.0),  0.0),
        ("FHM-1: 2.25 + HM (+2%->1.5x / -2%->0.5x)",     0.0225, (2.0, 1.50), (2.0, 0.50), 0.0),
        ("FHM-2: 2.25 + HM (+3%->1.5x / -2%->0.5x)",     0.0225, (3.0, 1.50), (2.0, 0.50), 0.0),
        ("FHM-3: 2.25 + HM (+3%->1.75x / -2%->0.5x)",    0.0225, (3.0, 1.75), (2.0, 0.50), 0.0),
        ("FHM-4: 2.50 + HM (+2%->1.5x / -2%->0.5x)",     0.0250, (2.0, 1.50), (2.0, 0.50), 0.0),
        ("FHM-5: 2.50 + HM (+3%->1.75x / -2%->0.5x)",    0.0250, (3.0, 1.75), (2.0, 0.50), 0.0),
        ("FHM-6: 2.75 + HM (+2.5%->1.5x / -2%->0.5x)",   0.0275, (2.5, 1.50), (2.0, 0.50), 0.0),
        ("FHM-7: 3.00 + HM (+3%->1.5x / -2%->0.5x)",     0.0300, (3.0, 1.50), (2.0, 0.50), 0.0),
        ("FHM-8: 2.50 + HM (+3%->1.75x / -2%->0.5x)+$2k",0.0250, (3.0, 1.75), (2.0, 0.50), 2000.0),
    ]:
        fc = mk_fund(OH3(r_base), 55, 1, 0, 0, 3.0, hm_up=hm_up, hm_dn=hm_dn, horiz=730.0, buf=buf)
        fr = eval_fund(lib, fc, starts_fund_2y)
        # Combined EV assuming HM_King challenge (99.6% pass, $540 refund on pass)
        net_ev = round(0.996 * (fr["avg_cash"] + 540.0) - 540.0, 0)
        print(f"{label:48s} | Surv={fr['surv_pct']:5.1f}% (FD={fr['fd']:4.1f}% FT={fr['ft']:4.1f}%) | AvgCash=${fr['avg_cash']:7,.0f} (Med=${fr['med_cash']:7,.0f}) | P95DD={fr['p95_dd']:4.1f}% | EV=${net_ev:+,.0f}", flush=True)
        fund_hm_rows.append(dict(label=label, **fr, net_ev=net_ev))
    out_json["funded_house_money"] = fund_hm_rows

    # =========================================================================
    # SECTION B: Curated Comm-3 + 1 Individual Uncorrelated Asset Scan (All 11 Real M1 Assets)
    # =========================================================================
    print("\n" + "=" * 95)
    print("SECTION B: CURATED COMM-3 + 1 UNCORRELATED ASSET SCAN (ALL 8 REMAINING REAL M1 ASSETS)")
    print("=" * 95)
    asset_scan = []
    # Baseline Comm-3
    p_ref = eval_port(lib, mk_chal(OH3(0.015), 55, 0, 1, 0, 3.0))
    c1_ref = eval_chal(lib, mk_chal(OH3(0.030), 55, 0, 1, 0, 3.0, hm_up=(3.0, 1.75), hm_dn=(2.0, 0.50), tgt=10.0, md=365.0), starts_300)
    c2_ref = eval_chal(lib, mk_chal(OH3(0.030), 55, 0, 1, 0, 3.0, hm_up=(1.5, 1.75), hm_dn=(2.0, 0.50), tgt=5.0,  md=180.0), starts_300)
    comb_ref = round(c1_ref["ev"] * c2_ref["ev"] / 100.0, 1)
    print(f"{'REF: Comm-3 (XAU+WTI+BRENT)':28s} | 10Y: CAGR={p_ref['cagr']:5.2f}% DD={p_ref['dd']:4.1f}% Sh={p_ref['sharpe']:4.2f} (WF {p_ref['wf_h1']:4.2f}/{p_ref['wf_h2']:4.2f}) PF={p_ref['pf']:4.2f} | HM-FTMO: Comb={comb_ref:5.1f}% Tot={c1_ref['med']+c2_ref['med']:3d}d (FD={c1_ref['fd']:4.1f}%)", flush=True)
    asset_scan.append(dict(name="REF: Comm-3", port=p_ref, ph1=c1_ref, ph2=c2_ref, comb_pct=comb_ref, tot_days=c1_ref["med"] + c2_ref["med"]))

    for slot, sym in [(3, "USDJPY"), (10, "DOLLARIDXUSD"), (4, "EURUSD"), (5, "GBPUSD"),
                      (6, "AUDUSD"), (7, "NZDUSD"), (8, "USDCAD"), (9, "USDCHF")]:
        # Equal risk pillar (1.5% on 10Y port, 2.5% or 2.0% on HM-FTMO)
        p_cfg = mk_chal(OH3(0.015) + [(slot, 0.015)], 55, 0, 1, 0, 3.0)
        pr = eval_port(lib, p_cfg)
        c1 = eval_chal(lib, mk_chal(OH3(0.030) + [(slot, 0.020)], 55, 0, 1, 0, 3.0, hm_up=(3.0, 1.75), hm_dn=(2.0, 0.50), tgt=10.0, md=365.0), starts_300)
        c2 = eval_chal(lib, mk_chal(OH3(0.030) + [(slot, 0.020)], 55, 0, 1, 0, 3.0, hm_up=(1.5, 1.75), hm_dn=(2.0, 0.50), tgt=5.0,  md=180.0), starts_300)
        comb = round(c1["ev"] * c2["ev"] / 100.0, 1)
        td = c1["med"] + c2["med"]
        print(f"Comm-3 + {sym:19s} | 10Y: CAGR={pr['cagr']:5.2f}% DD={pr['dd']:4.1f}% Sh={pr['sharpe']:4.2f} (WF {pr['wf_h1']:4.2f}/{pr['wf_h2']:4.2f}) PF={pr['pf']:4.2f} | HM-FTMO: Comb={comb:5.1f}% Tot={td:3d}d (FD={c1['fd']:4.1f}%)", flush=True)
        asset_scan.append(dict(name=f"Comm-3 + {sym}", slot=slot, port=pr, ph1=c1, ph2=c2, comb_pct=comb, tot_days=td))

    # Also test Comm-3 + USDJPY + DXY (if macro trio works!)
    pr_u2 = eval_port(lib, mk_chal(OH3(0.015) + [(3, 0.010), (10, 0.010)], 55, 0, 1, 0, 3.0))
    c1_u2 = eval_chal(lib, mk_chal(OH3(0.030) + [(3, 0.015), (10, 0.015)], 55, 0, 1, 0, 3.0, hm_up=(3.0, 1.75), hm_dn=(2.0, 0.50), tgt=10.0, md=365.0), starts_300)
    c2_u2 = eval_chal(lib, mk_chal(OH3(0.030) + [(3, 0.015), (10, 0.015)], 55, 0, 1, 0, 3.0, hm_up=(1.5, 1.75), hm_dn=(2.0, 0.50), tgt=5.0,  md=180.0), starts_300)
    comb_u2 = round(c1_u2["ev"] * c2_u2["ev"] / 100.0, 1)
    print(f"{'Comm-3 + USDJPY + DXY':28s} | 10Y: CAGR={pr_u2['cagr']:5.2f}% DD={pr_u2['dd']:4.1f}% Sh={pr_u2['sharpe']:4.2f} (WF {pr_u2['wf_h1']:4.2f}/{pr_u2['wf_h2']:4.2f}) PF={pr_u2['pf']:4.2f} | HM-FTMO: Comb={comb_u2:5.1f}% Tot={c1_u2['med']+c2_u2['med']:3d}d (FD={c1_u2['fd']:4.1f}%)", flush=True)
    asset_scan.append(dict(name="Comm-3 + USDJPY + DXY", port=pr_u2, ph1=c1_u2, ph2=c2_u2, comb_pct=comb_u2, tot_days=c1_u2["med"] + c2_u2["med"]))
    out_json["asset_scan"] = asset_scan

    # =========================================================================
    # SECTION C1: 1-Step Prop Firm Rules vs FTMO 2-Step Swing
    # =========================================================================
    print("\n" + "=" * 95)
    print("SECTION C1: 1-STEP PROP FIRM RULES (STATIC 6% / TRAILING 6% / TRAILING 8%) vs FTMO 2-STEP")
    print("=" * 95)
    prop_cmp = []
    # Reference FTMO 2-Step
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
        fee = 500.0
        net_ev = round((cr["ev"] / 100.0) * fr["avg_cash"] - fee, 0)
        print(f"{label:42s} | Pass={cr['ev']:5.1f}% ({cr['med']:3d}d FD={cr['fd']:4.1f}% FT={cr['ft']:4.1f}%) | 2Y Surv={fr['surv_pct']:5.1f}% | Cash=${fr['avg_cash']:7,.0f} | NetEV=${net_ev:+,.0f}", flush=True)
        prop_cmp.append(dict(firm=label, chal=cr, funded=fr, net_ev=net_ev))
    out_json["prop_firm_1step_vs_2step"] = prop_cmp

    # =========================================================================
    # SECTION C2: FTMO Scaling Plan (+25% every 4m + 90% Split) over 2Y & 3Y
    # =========================================================================
    print("\n" + "=" * 95)
    print("SECTION C2: FTMO SCALING PLAN (+25% / 4M + 90% SPLIT) & MULTI-ACCOUNT ($400k MAX ALLOC)")
    print("=" * 95)
    scale_rows = []
    for label, horiz, starts_f, r_base, hm_up, hm_dn, scaling in [
        ("2Y Fixed $100k (2.25/1.125 Static)",           730.0,  starts_fund_2y, 0.0225, (0.0, 1.0),  (0.0, 1.0),  0),
        ("2Y FTMO Scaling (2.25/1.125 Static)",          730.0,  starts_fund_2y, 0.0225, (0.0, 1.0),  (0.0, 1.0),  1),
        ("2Y FTMO Scaling (2.50 + HM +3%->1.75x)",       730.0,  starts_fund_2y, 0.0250, (3.0, 1.75), (2.0, 0.50), 1),
        ("3Y Fixed $100k (2.25/1.125 Static)",           1095.0, starts_fund_3y, 0.0225, (0.0, 1.0),  (0.0, 1.0),  0),
        ("3Y FTMO Scaling (2.25/1.125 Static)",          1095.0, starts_fund_3y, 0.0225, (0.0, 1.0),  (0.0, 1.0),  1),
        ("3Y FTMO Scaling (2.50 + HM +3%->1.75x)",       1095.0, starts_fund_3y, 0.0250, (3.0, 1.75), (2.0, 0.50), 1),
        ("3Y FTMO Scaling (2.75 + HM +2.5%->1.5x)",      1095.0, starts_fund_3y, 0.0275, (2.5, 1.50), (2.0, 0.50), 1),
    ]:
        fc = mk_fund(OH3(r_base), 55, 1, 0, scaling, 3.0, hm_up=hm_up, hm_dn=hm_dn, horiz=horiz)
        fr = eval_fund(lib, fc, starts_f)
        # 4x Max Allocation ($400k initial -> scaled!)
        cash_4x = round(fr["avg_cash"] * 4.0, 0)
        print(f"{label:44s} | Surv={fr['surv_pct']:5.1f}% | Scales={fr['avg_scales']:4.2f} (EndCap=${fr['avg_final_cap']:7,.0f}) | 1-Acc=${fr['avg_cash']:7,.0f} (Med=${fr['med_cash']:7,.0f}) | 4-Acc($400k)=${cash_4x:8,.0f}", flush=True)
        scale_rows.append(dict(label=label, horizon_days=int(horiz), **fr, four_acc_cash=cash_4x))
    out_json["ftmo_scaling"] = scale_rows

    os.makedirs(RESULTS_DIR, exist_ok=True)
    out_path = os.path.join(RESULTS_DIR, "stage26_master_audit.json")
    with open(out_path, "w") as f:
        json.dump(out_json, f, indent=2)
    print(f"\nSaved {out_path} in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
