import ctypes
import json
import os
import time
import numpy as np
from run_stage16_all import PortEngSpec16, PortConfig16, PortResult16, EMPTY16, mk16, MAX_ENGINES16

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
MAX_E23 = 12


class Eng23(ctypes.Structure):
    _fields_ = [
        ("slot", ctypes.c_int32), ("don_days", ctypes.c_int32),
        ("risk_pct", ctypes.c_double), ("trail_atr", ctypes.c_double),
        ("min_vol_ratio", ctypes.c_double), ("max_vol_ratio", ctypes.c_double),
    ]


class RunCfg23(ctypes.Structure):
    _fields_ = [
        ("n_eng", ctypes.c_int32), ("mode", ctypes.c_int32),
        ("start_ts", ctypes.c_int64), ("end_ts", ctypes.c_int64),
        ("tgt_pct", ctypes.c_double), ("max_days", ctypes.c_double),
        ("buffer_usd", ctypes.c_double), ("daily_cap_pct", ctypes.c_double),
        ("eng", Eng23 * MAX_E23),
    ]


class RunRes23(ctypes.Structure):
    _fields_ = [
        ("outcome", ctypes.c_int32), ("days_used", ctypes.c_int32),
        ("trades", ctypes.c_int32), ("n_payouts", ctypes.c_int32),
        ("final_eq", ctypes.c_double), ("cagr", ctypes.c_double),
        ("max_dd", ctypes.c_double), ("calmar", ctypes.c_double),
        ("sharpe", ctypes.c_double), ("pf", ctypes.c_double),
        ("trader_cash", ctypes.c_double),
    ]


EMPTY_E23 = Eng23(0, 55, 0.0, 3.0, 0.0, 0.0)


def make_cfg23(eng_list, mode, start_ts, end_ts=0, tgt_pct=10.0, max_days=365.0, buf=0.0, dcap=2.5):
    arr = (Eng23 * MAX_E23)(*(list(eng_list) + [EMPTY_E23] * (MAX_E23 - len(eng_list))))
    return RunCfg23(len(eng_list), mode, int(start_ts), int(end_ts), float(tgt_pct), float(max_days), float(buf), float(dcap), arr)


def eval_prop(lib, eng_list, starts, tgt=10.0, md=365.0):
    cfgs = [make_cfg23(eng_list, 1, s, 0, tgt, md, 0.0, 2.5) for s in starts]
    ac = (RunCfg23 * len(cfgs))(*cfgs)
    ar = (RunRes23 * len(cfgs))()
    lib.run_s23_batch(ac, ar, len(cfgs))
    np_ = sum(1 for r in ar if r.outcome == 1)
    nfd = sum(1 for r in ar if r.outcome == 2)
    nft = sum(1 for r in ar if r.outcome == 3)
    nto = sum(1 for r in ar if r.outcome == 0)
    med = int(np.median([r.days_used for r in ar if r.outcome == 1])) if np_ else 0
    ev = 100.0 * np_ / max(1, np_ + nfd + nft)
    return dict(
        pass_pct=round(100.0 * np_ / len(starts), 1), fd=round(100.0 * nfd / len(starts), 1),
        ft=round(100.0 * nft / len(starts), 1), to=round(100.0 * nto / len(starts), 1),
        ev_pass=round(ev, 1), med_d=med,
    )


def eval_funded(lib, eng_list, starts, buf=0.0, p_funded=0.99):
    cfgs = [make_cfg23(eng_list, 2, s, 0, 0.0, 730.0, buf, 2.5) for s in starts]
    ac = (RunCfg23 * len(cfgs))(*cfgs)
    ar = (RunRes23 * len(cfgs))()
    lib.run_s23_batch(ac, ar, len(cfgs))
    surv = 100.0 * sum(1 for r in ar if r.outcome == 0) / len(starts)
    fd = 100.0 * sum(1 for r in ar if r.outcome == 2) / len(starts)
    ft = 100.0 * sum(1 for r in ar if r.outcome == 3) / len(starts)
    avg_c = float(np.mean([r.trader_cash for r in ar]))
    med_c = float(np.median([r.trader_cash for r in ar]))
    pays = float(np.mean([r.n_payouts for r in ar]))
    ev = p_funded * (avg_c + 540.0) - 540.0
    return dict(
        surv2y=round(surv, 1), fd=round(fd, 1), ft=round(ft, 1),
        avg_cash=round(avg_c, 0), med_cash=round(med_c, 0), pays=round(pays, 1),
        ev_usd=round(ev, 0), roi_pct=round(ev / 540.0 * 100.0, 0),
    )


def main():
    t0 = time.time()
    xau_p = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    wti_p = os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin")
    brt_p = os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin")
    jpy_p = os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin")
    eur_p = os.path.join(CROSS_DIR, "EURUSD_m1_prepped.bin")
    gbp_p = os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin")
    nzd_p = os.path.join(CROSS_DIR, "NZDUSD_m1_prepped.bin")

    out = {"23b_ensemble": [], "23c_corr_budget": [], "23c_vol_squeeze": [], "23a_smooth_comp": []}

    # =========================================================================
    # LOAD STAGE 23B/C CTA ALPHA ENGINE (OpenMP Parallel -> Ultra Fast!)
    # =========================================================================
    lib23 = ctypes.CDLL(os.path.join(BASE_DIR, "libstage23_cta.so"))
    lib23.load_s23.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double, ctypes.c_int,
                               ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
                               ctypes.c_double, ctypes.c_double]
    lib23.run_s23_batch.argtypes = [ctypes.POINTER(RunCfg23), ctypes.POINTER(RunRes23), ctypes.c_int32]

    assert lib23.load_s23(0, xau_p.encode(), 100.0,    0, 1.0,    0.25,    0.12,    7.0, 0.045, 0.005) == 0
    assert lib23.load_s23(1, wti_p.encode(), 1000.0,   0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01)  == 0
    assert lib23.load_s23(2, brt_p.encode(), 1000.0,   0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01)  == 0
    assert lib23.load_s23(3, jpy_p.encode(), 100000.0, 1, 0.05,   0.02,    0.01,    7.0, 0.02,  0.02)  == 0
    assert lib23.load_s23(4, eur_p.encode(), 100000.0, 0, 0.0005, 0.00015, 0.00008, 7.0, 0.02,  0.02)  == 0

    t_2018 = 1514764800
    t_2022 = 1640995200
    t_2025 = 1735689600
    starts_prop = np.linspace(t_2018, t_2025, 300, dtype=np.int64)
    starts_fund = np.linspace(t_2018, 1710460800, 120, dtype=np.int64)

    # =========================================================================
    # EXP 23B: ALL-WEATHER 20D + 55D ENSEMBLE (50/50 & 33/67)
    # =========================================================================
    print("================================================================================================================")
    print("EXP 23B: ALL-WEATHER 20D + 55D ENSEMBLE (FULL 2018-2026 + WALK-FORWARD + FTMO PH1/PH2 + FUNDED 2Y EV)")
    print("================================================================================================================", flush=True)

    ens_specs = [
        ("Baseline: Comm-3 20D Solo",
         [Eng23(s, 20, 0.010, 3.0, 0, 0) for s in (0, 1, 2)],
         [Eng23(s, 20, 0.015, 3.0, 0, 0) for s in (0, 1, 2)]),
        ("Baseline: Comm-3 55D Solo (Turtle King)",
         [Eng23(s, 55, 0.010, 3.0, 0, 0) for s in (0, 1, 2)],
         [Eng23(s, 55, 0.015, 3.0, 0, 0) for s in (0, 1, 2)]),
        ("ENSEMBLE 50/50: Comm-3 20D+55D",
         [Eng23(s, 20, 0.005, 3.0, 0, 0) for s in (0, 1, 2)] + [Eng23(s, 55, 0.005, 3.0, 0, 0) for s in (0, 1, 2)],
         [Eng23(s, 20, 0.0075, 3.0, 0, 0) for s in (0, 1, 2)] + [Eng23(s, 55, 0.0075, 3.0, 0, 0) for s in (0, 1, 2)]),
        ("ENSEMBLE 33/67: Comm-3 20D(0.5%)+55D(1.0%)",
         [Eng23(s, 20, 0.0033, 3.0, 0, 0) for s in (0, 1, 2)] + [Eng23(s, 55, 0.0067, 3.0, 0, 0) for s in (0, 1, 2)],
         [Eng23(s, 20, 0.005, 3.0, 0, 0) for s in (0, 1, 2)] + [Eng23(s, 55, 0.010, 3.0, 0, 0) for s in (0, 1, 2)]),
    ]
    for lbl, e_full, e_ftmo in ens_specs:
        fc = (RunCfg23 * 3)(
            make_cfg23(e_full, 0, t_2018, 0),
            make_cfg23(e_full, 0, t_2018, t_2022),
            make_cfg23(e_full, 0, t_2022, 0),
        )
        fr = (RunRes23 * 3)()
        lib23.run_s23_batch(fc, fr, 3)
        p1 = eval_prop(lib23, e_ftmo, starts_prop, 10.0, 365.0)
        p2 = eval_prop(lib23, e_ftmo, starts_prop, 5.0, 180.0)
        pfund = (p1["ev_pass"] / 100.0) * (p2["ev_pass"] / 100.0)
        fd_nb = eval_funded(lib23, e_ftmo, starts_fund, buf=0.0, p_funded=pfund)
        print(f"  {lbl:42s} | Full: CAGR={fr[0].cagr:+5.2f}% DD={fr[0].max_dd:4.1f}% Sh={fr[0].sharpe:4.2f} (H1={fr[1].sharpe:4.2f} H2={fr[2].sharpe:4.2f}) PF={fr[0].pf:4.2f}")
        print(f"     -> FTMO Ph1: PASS={p1['pass_pct']:5.1f}% FD={p1['fd']:4.1f}% FT={p1['ft']:4.1f}% Ev={p1['ev_pass']:5.1f}%({p1['med_d']}d) | Ph2 Ev={p2['ev_pass']:5.1f}%({p2['med_d']}d) | Funded(1.5%): Surv={fd_nb['surv2y']:5.1f}% Cash=${fd_nb['avg_cash']:.0f} EV=${fd_nb['ev_usd']:+.0f}", flush=True)
        out["23b_ensemble"].append(dict(
            label=lbl, cagr=round(fr[0].cagr, 2), dd=round(fr[0].max_dd, 1), sh=round(fr[0].sharpe, 2),
            sh_h1=round(fr[1].sharpe, 2), sh_h2=round(fr[2].sharpe, 2), pf=round(fr[0].pf, 2),
            ph1=p1, ph2=p2, p_funded_pct=round(pfund * 100.0, 1), funded_150=fd_nb,
        ))

    # =========================================================================
    # EXP 23C-1: CORRELATION-AWARE RISK BUDGETING (DE-DUPLICATING WTI+BRENT OIL!)
    # =========================================================================
    print("\n================================================================================================================")
    print("EXP 23C-1: CORRELATION-AWARE RISK BUDGETING (STOP DOUBLE-BETTING 0.95-CORRELATED WTI + BRENT OIL!)")
    print("================================================================================================================", flush=True)

    corr_specs = [
        ("Equal Comm-3 55D (1.0/1.0/1.0 | FTMO 1.5/1.5/1.5)",
         [Eng23(0, 55, 0.010, 3.0, 0, 0), Eng23(1, 55, 0.010, 3.0, 0, 0), Eng23(2, 55, 0.010, 3.0, 0, 0)],
         [Eng23(0, 55, 0.015, 3.0, 0, 0), Eng23(1, 55, 0.015, 3.0, 0, 0), Eng23(2, 55, 0.015, 3.0, 0, 0)]),
        ("Oil-Halved Comm-3 55D (1.5/0.75/0.75 | FTMO 2.25/1.125/1.125)",
         [Eng23(0, 55, 0.015, 3.0, 0, 0), Eng23(1, 55, 0.0075, 3.0, 0, 0), Eng23(2, 55, 0.0075, 3.0, 0, 0)],
         [Eng23(0, 55, 0.0225, 3.0, 0, 0), Eng23(1, 55, 0.01125, 3.0, 0, 0), Eng23(2, 55, 0.01125, 3.0, 0, 0)]),
        ("Oil-Halved Comm-3 Safe (1.5/0.75/0.75 | FTMO 2.0/1.0/1.0)",
         [Eng23(0, 55, 0.015, 3.0, 0, 0), Eng23(1, 55, 0.0075, 3.0, 0, 0), Eng23(2, 55, 0.0075, 3.0, 0, 0)],
         [Eng23(0, 55, 0.020, 3.0, 0, 0), Eng23(1, 55, 0.010, 3.0, 0, 0), Eng23(2, 55, 0.010, 3.0, 0, 0)]),
        ("Gold-Heavy Comm-3 55D (2.0/0.5/0.5 | FTMO 2.5/0.75/0.75)",
         [Eng23(0, 55, 0.020, 3.0, 0, 0), Eng23(1, 55, 0.005, 3.0, 0, 0), Eng23(2, 55, 0.005, 3.0, 0, 0)],
         [Eng23(0, 55, 0.025, 3.0, 0, 0), Eng23(1, 55, 0.0075, 3.0, 0, 0), Eng23(2, 55, 0.0075, 3.0, 0, 0)]),
        ("Oil-Halved Core-4 (+JPY) (1.25/0.625/0.625/0.75 | FTMO 1.8/0.9/0.9/1.0)",
         [Eng23(0, 55, 0.0125, 3.0, 0, 0), Eng23(1, 55, 0.00625, 3.0, 0, 0), Eng23(2, 55, 0.00625, 3.0, 0, 0), Eng23(3, 55, 0.0075, 3.0, 0, 0)],
         [Eng23(0, 55, 0.018, 3.0, 0, 0), Eng23(1, 55, 0.009, 3.0, 0, 0), Eng23(2, 55, 0.009, 3.0, 0, 0), Eng23(3, 55, 0.010, 3.0, 0, 0)]),
        ("Oil-Halved Core-5 (+JPY+EUR) (1.2/0.6/0.6/0.6/0.6 | FTMO 1.8/0.9/0.9/0.9/0.9)",
         [Eng23(0, 55, 0.012, 3.0, 0, 0), Eng23(1, 55, 0.006, 3.0, 0, 0), Eng23(2, 55, 0.006, 3.0, 0, 0), Eng23(3, 55, 0.006, 3.0, 0, 0), Eng23(4, 55, 0.006, 3.0, 0, 0)],
         [Eng23(0, 55, 0.018, 3.0, 0, 0), Eng23(1, 55, 0.009, 3.0, 0, 0), Eng23(2, 55, 0.009, 3.0, 0, 0), Eng23(3, 55, 0.009, 3.0, 0, 0), Eng23(4, 55, 0.009, 3.0, 0, 0)]),
        ("Oil-Halved 20D+55D Ensemble (XAU 1.0+1.0 / Oil 0.5+0.5 each)",
         [Eng23(0, 20, 0.0075, 3.0, 0, 0), Eng23(0, 55, 0.0075, 3.0, 0, 0), Eng23(1, 20, 0.00375, 3.0, 0, 0), Eng23(1, 55, 0.00375, 3.0, 0, 0), Eng23(2, 20, 0.00375, 3.0, 0, 0), Eng23(2, 55, 0.00375, 3.0, 0, 0)],
         [Eng23(0, 20, 0.010, 3.0, 0, 0), Eng23(0, 55, 0.010, 3.0, 0, 0), Eng23(1, 20, 0.005, 3.0, 0, 0), Eng23(1, 55, 0.005, 3.0, 0, 0), Eng23(2, 20, 0.005, 3.0, 0, 0), Eng23(2, 55, 0.005, 3.0, 0, 0)]),
    ]
    for lbl, e_full, e_ftmo in corr_specs:
        fc = (RunCfg23 * 3)(
            make_cfg23(e_full, 0, t_2018, 0),
            make_cfg23(e_full, 0, t_2018, t_2022),
            make_cfg23(e_full, 0, t_2022, 0),
        )
        fr = (RunRes23 * 3)()
        lib23.run_s23_batch(fc, fr, 3)
        p1 = eval_prop(lib23, e_ftmo, starts_prop, 10.0, 365.0)
        p2 = eval_prop(lib23, e_ftmo, starts_prop, 5.0, 180.0)
        pfund = (p1["ev_pass"] / 100.0) * (p2["ev_pass"] / 100.0)
        fd_res = eval_funded(lib23, e_ftmo, starts_fund, buf=0.0, p_funded=pfund)
        print(f"  {lbl}")
        print(f"     Full: CAGR={fr[0].cagr:+5.2f}% DD={fr[0].max_dd:4.1f}% Cal={fr[0].calmar:4.2f} Sh={fr[0].sharpe:4.2f} (H1={fr[1].sharpe:4.2f} H2={fr[2].sharpe:4.2f}) PF={fr[0].pf:4.2f}")
        print(f"     FTMO: Ph1 PASS={p1['pass_pct']:5.1f}% FD={p1['fd']:4.1f}% FT={p1['ft']:4.1f}% Ev={p1['ev_pass']:5.1f}%({p1['med_d']}d) | Ph2 Ev={p2['ev_pass']:5.1f}%({p2['med_d']}d) | Funded: Surv={fd_res['surv2y']:5.1f}% Cash=${fd_res['avg_cash']:.0f} EV=${fd_res['ev_usd']:+.0f} ({fd_res['roi_pct']:+.0f}%)", flush=True)
        out["23c_corr_budget"].append(dict(
            label=lbl, cagr=round(fr[0].cagr, 2), dd=round(fr[0].max_dd, 1), cal=round(fr[0].calmar, 2),
            sh=round(fr[0].sharpe, 2), sh_h1=round(fr[1].sharpe, 2), sh_h2=round(fr[2].sharpe, 2), pf=round(fr[0].pf, 2),
            ph1=p1, ph2=p2, p_funded_pct=round(pfund * 100.0, 1), funded=fd_res,
        ))

    # =========================================================================
    # EXP 23C-2: VOLATILITY SQUEEZE BREAKOUT FILTER (ATR14 / ATR60)
    # =========================================================================
    print("\n================================================================================================================")
    print("EXP 23C-2: VOLATILITY SQUEEZE BREAKOUT FILTER (ATR14 / ATR60) ON COMM-3 55D")
    print("================================================================================================================", flush=True)
    vol_tests = [
        ("No Vol Filter (Baseline)", 0.0, 0.0),
        ("Block Exhausted Blow-off: VolRatio <= 1.20", 0.0, 1.20),
        ("Block Exhausted Blow-off: VolRatio <= 1.40", 0.0, 1.40),
        ("Block Exhausted Blow-off: VolRatio <= 1.60", 0.0, 1.60),
        ("Block Dead Market: VolRatio >= 0.85", 0.85, 0.0),
        ("Sweet-Spot Band: 0.85 <= VolRatio <= 1.50", 0.85, 1.50),
    ]
    vcfgs = [make_cfg23([Eng23(s, 55, 0.010, 3.0, mn, mx) for s in (0, 1, 2)], 0, t_2018, 0) for _, mn, mx in vol_tests]
    vac = (RunCfg23 * len(vcfgs))(*vcfgs); var = (RunRes23 * len(vcfgs))()
    lib23.run_s23_batch(vac, var, len(vcfgs))
    for (lbl, mn, mx), r in zip(vol_tests, var):
        print(f"  {lbl:44s} | CAGR={r.cagr:+5.2f}% DD={r.max_dd:4.1f}% Cal={r.calmar:4.2f} Sh={r.sharpe:4.2f} PF={r.pf:4.2f} N={r.trades}", flush=True)
        out["23c_vol_squeeze"].append(dict(label=lbl, min_vr=mn, max_vr=mx, cagr=round(r.cagr, 2), dd=round(r.max_dd, 1),
                                           cal=round(r.calmar, 2), sh=round(r.sharpe, 2), pf=round(r.pf, 2), trades=r.trades))

    # =========================================================================
    # EXP 23A: SMOOTH CONTINUOUS COMPOUNDING + HALF-KELLY DD-BRAKE (TRUE M1!)
    # =========================================================================
    print("\n================================================================================================================")
    print("EXP 23A: SMOOTH CONTINUOUS COMPOUNDING + HALF-KELLY DD-BRAKE (ELIMINATING STAGE 22C STEP-CLIFF!)")
    print("================================================================================================================", flush=True)
    lib23s = ctypes.CDLL(os.path.join(BASE_DIR, "libstage23_smooth.so"))
    lib23s.load_asset_s16.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double]
    lib23s.run_s23_portfolio.argtypes = [
        ctypes.POINTER(PortConfig16), ctypes.c_int32, ctypes.c_double,
        ctypes.POINTER(PortResult16), ctypes.POINTER(ctypes.c_double), ctypes.c_int32,
    ]
    for slot, p in [(0, xau_p), (1, wti_p), (2, brt_p), (3, jpy_p), (5, gbp_p), (7, nzd_p)]:
        assert lib23s.load_asset_s16(slot, p.encode(), 1.0) == 0

    def run_s(engines, smooth=0, brake=0.0, **kw):
        arr = (PortEngSpec16 * MAX_ENGINES16)(*(list(engines) + [EMPTY16] * (MAX_ENGINES16 - len(engines))))
        d = dict(
            n_engines=len(engines), session_start_h=1, session_end_h=20, friday_cutoff_h=-1,
            start_ts=1480291200, rng_seed=42, initial_balance=10000.0, leverage=500.0, stopout_level=0.50,
            max_spread_mult=2.0, max_h1_d1_ratio=0.25, comp_unit_usd=10000.0, max_comp_mult=25.0,
            skim_pct=0.0, dyn_lev_drop=0.0, slip_spike_prob=0.0, slip_spike_mult=4.0, eng=arr,
        )
        d.update(kw)
        cfg = PortConfig16(**d)
        res = PortResult16()
        lib23s.run_s23_portfolio(ctypes.byref(cfg), int(smooth), float(brake), ctypes.byref(res), None, 0)
        return {k: getattr(res, k) for k, _ in PortResult16._fields_}

    e_xau_d24 = mk16(asset_slot=0, anchor_mode=1, step_from_channel=1, first_half=1, base_lot=0.01)
    e_xau_d48t = mk16(asset_slot=0, anchor_mode=3, step_from_channel=1, first_half=1, tilt_mode=1, tilt_lot_mult=2.0, base_lot=0.01)
    e_xau_aw90 = mk16(asset_slot=0, anchor_mode=0, step_from_channel=0, first_half=1, step_val=0.90, base_lot=0.01)
    e_wti = mk16(asset_slot=1, anchor_mode=0, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.5, target_val=1.10, base_lot=0.01,
                 contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025, swap_long_annual=0.04, swap_short_annual=0.01)
    e_brt = mk16(asset_slot=2, anchor_mode=0, first_half=0, step_val=0.90, step_mult=1.2, lot_mult=2.5, target_val=0.60, base_lot=0.01,
                 contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025, swap_long_annual=0.04, swap_short_annual=0.01)
    e_jpy = mk16(asset_slot=3, anchor_mode=0, first_half=0, is_jpy_quote=1, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03,
                 contract_size=100000.0, min_step_floor=0.05, slippage_entry=0.02, slippage_close=0.01, swap_long_annual=0.02, swap_short_annual=0.02)
    e_gbp_d48 = mk16(asset_slot=5, anchor_mode=3, step_from_channel=1, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.5, target_val=0.60, base_lot=0.03,
                     contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00020, slippage_close=0.00010, swap_long_annual=0.02, swap_short_annual=0.02)
    e_nzd_d48 = mk16(asset_slot=7, anchor_mode=3, step_from_channel=1, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60, base_lot=0.04,
                     contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00018, slippage_close=0.00009, swap_long_annual=0.02, swap_short_annual=0.02)

    P6 = [e_xau_d24, e_xau_d48t, e_xau_aw90, e_wti, e_brt, e_jpy]
    P8 = [e_xau_d24, e_xau_d48t, e_xau_aw90, e_wti, e_brt, e_jpy, e_gbp_d48, e_nzd_d48]

    def mk_cta55(rx, rw, rb):
        return [
            mk16(asset_slot=0, engine_type=1, contract_size=100.0, min_step_floor=1.0, slippage_entry=0.25, slippage_close=0.12,
                 swap_long_annual=0.045, swap_short_annual=0.005, cta_risk_pct=rx, cta_sl_atr=3.0, cta_use_d10_exit=55.0),
            mk16(asset_slot=1, engine_type=1, contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025,
                 swap_long_annual=0.04, swap_short_annual=0.01, cta_risk_pct=rw, cta_sl_atr=3.0, cta_use_d10_exit=55.0),
            mk16(asset_slot=2, engine_type=1, contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025,
                 swap_long_annual=0.04, swap_short_annual=0.01, cta_risk_pct=rb, cta_sl_atr=3.0, cta_use_d10_exit=55.0),
        ]

    smooth_tests = [
        ("6-Eng Comp 1.5x | Discrete (Old Baseline)",               P6, 0,  0.0, {"comp_unit_usd": 6667.0}),
        ("6-Eng Comp 1.5x | SMOOTH Continuous",                     P6, 1,  0.0, {"comp_unit_usd": 6667.0}),
        ("6-Eng Comp 1.5x | SMOOTH + DD-Brake 15%",                 P6, 1, 15.0, {"comp_unit_usd": 6667.0}),
        ("6-Eng Comp 1.5x | SMOOTH + DD-Brake 20%",                 P6, 1, 20.0, {"comp_unit_usd": 6667.0}),
        ("8-Eng SUPER Comp 1.0x | Discrete (Old Baseline)",         P8, 0,  0.0, {"comp_unit_usd": 10000.0}),
        ("8-Eng SUPER Comp 1.0x | SMOOTH Continuous",               P8, 1,  0.0, {"comp_unit_usd": 10000.0}),
        ("8-Eng SUPER Comp 1.0x | SMOOTH + DD-Brake 15%",           P8, 1, 15.0, {"comp_unit_usd": 10000.0}),
        ("HYBRID 8-Eng Comp 1.0x + 55D(1.0%) | SMOOTH",             P8 + mk_cta55(0.010, 0.010, 0.010), 1,  0.0, {"comp_unit_usd": 10000.0}),
        ("HYBRID 8-Eng Comp 1.0x + 55D(1.5%) | SMOOTH (Was 91.9%!)",P8 + mk_cta55(0.015, 0.015, 0.015), 1,  0.0, {"comp_unit_usd": 10000.0}),
        ("HYBRID 8-Eng Comp 1.0x + 55D(1.5%) | SMOOTH + Brake 15%", P8 + mk_cta55(0.015, 0.015, 0.015), 1, 15.0, {"comp_unit_usd": 10000.0}),
        ("HYBRID 8-Eng Comp 1.0x + 55D(2.0%) | SMOOTH + Brake 15%", P8 + mk_cta55(0.020, 0.020, 0.020), 1, 15.0, {"comp_unit_usd": 10000.0}),
        ("HYBRID 8-Eng + OilHalved 55D(1.5/0.75/0.75) | SMOOTH+B15",P8 + mk_cta55(0.015, 0.0075, 0.0075), 1, 15.0, {"comp_unit_usd": 10000.0}),
        ("HYBRID 6-Eng Comp 1.5x + Vault30 + 55D(1.0%) | SMOOTH+B15",P6 + mk_cta55(0.010, 0.010, 0.010), 1, 15.0, {"comp_unit_usd": 6667.0, "skim_pct": 0.30}),
    ]
    for lbl, engs, sm, brk, kw in smooth_tests:
        r = run_s(engs, sm, brk, **kw)
        st = "BLOWN" if r["blown"] else "OK   "
        print(f"  {lbl:58s} | {st} | Tot=${r['total_wealth_usd']:8.0f} (Vlt=${r['vault_banked_usd']:6.0f}) | CAGR={r['cagr_total_pct']:+6.2f}% | M1DD={r['m1_max_dd_pct']:5.1f}% | Cal={r['calmar_m1']:4.2f} | Sh={r['daily_sharpe']:4.2f}", flush=True)
        out["23a_smooth_comp"].append(dict(
            label=lbl, smooth=sm, brake=brk, blown=bool(r["blown"]), tot_usd=round(r["total_wealth_usd"], 0),
            vault_usd=round(r["vault_banked_usd"], 0), cagr=round(r["cagr_total_pct"], 2),
            m1_dd=round(r["m1_max_dd_pct"], 1), calmar=round(r["calmar_m1"], 2), sharpe=round(r["daily_sharpe"], 2),
        ))

    os.makedirs(RESULTS_DIR, exist_ok=True)
    pout = os.path.join(RESULTS_DIR, "stage23_alpha_smooth.json")
    with open(pout, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved -> {pout} in {time.time()-t0:.1f}s!")


if __name__ == "__main__":
    main()
