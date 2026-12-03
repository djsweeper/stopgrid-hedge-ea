import ctypes
import json
import os
import time
import numpy as np
from run_stage16_all import PortEngSpec16, PortConfig16, PortResult16, EMPTY16, mk16, MAX_ENGINES16

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


class AuditCfg20(ctypes.Structure):
    _fields_ = [
        ("don_days", ctypes.c_int32), ("prop_mode", ctypes.c_int32),
        ("start_ts", ctypes.c_int64), ("end_ts", ctypes.c_int64),
        ("risk_pct", ctypes.c_double), ("trail_atr", ctypes.c_double),
        ("slip_mult", ctypes.c_double), ("comm_mult", ctypes.c_double), ("max_days", ctypes.c_double),
    ]


class AuditRes20(ctypes.Structure):
    _fields_ = [
        ("outcome", ctypes.c_int32), ("days_used", ctypes.c_int32), ("trades", ctypes.c_int32), ("wins", ctypes.c_int32),
        ("cagr", ctypes.c_double), ("max_dd", ctypes.c_double), ("sharpe", ctypes.c_double), ("pf", ctypes.c_double),
    ]


class FundedCfg22(ctypes.Structure):
    _fields_ = [
        ("n_assets", ctypes.c_int32), ("don_days", ctypes.c_int32), ("pyr_max", ctypes.c_int32), ("_pad", ctypes.c_int32),
        ("risk_pct", ctypes.c_double), ("trail_atr", ctypes.c_double),
        ("pyr_step_atr", ctypes.c_double), ("pyr_scale", ctypes.c_double),
        ("horizon_days", ctypes.c_double), ("buffer_usd", ctypes.c_double), ("daily_cap_pct", ctypes.c_double),
    ]


class FundedRes22(ctypes.Structure):
    _fields_ = [
        ("breached", ctypes.c_int32), ("days_alive", ctypes.c_int32), ("n_payouts", ctypes.c_int32), ("_pad", ctypes.c_int32),
        ("trader_cash_usd", ctypes.c_double), ("final_eq", ctypes.c_double), ("max_dd_pct", ctypes.c_double),
    ]


def run_prop_batch(lib20, starts, don=55, trail=3.0, risk=0.015, slp=1.0, cm=1.0, md=365.0):
    cfgs = [AuditCfg20(don, 1, int(s), 0, risk, trail, slp, cm, md) for s in starts]
    ac = (AuditCfg20 * len(cfgs))(*cfgs)
    ar = (AuditRes20 * len(cfgs))()
    lib20.run_s20_batch(ac, ar, len(cfgs))
    np_ = sum(1 for r in ar if r.outcome == 1)
    nfd = sum(1 for r in ar if r.outcome == 2)
    nft = sum(1 for r in ar if r.outcome == 3)
    nto = sum(1 for r in ar if r.outcome == 0)
    med = int(np.median([r.days_used for r in ar if r.outcome == 1])) if np_ else 0
    ev = 100.0 * np_ / max(1, np_ + nfd + nft)
    return dict(
        n=len(starts), pass_pct=round(100.0 * np_ / len(starts), 1),
        fd_pct=round(100.0 * nfd / len(starts), 1), ft_pct=round(100.0 * nft / len(starts), 1),
        to_pct=round(100.0 * nto / len(starts), 1), ev_pass_pct=round(ev, 1), med_days=med,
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

    out = {"22a_plateau": [], "22a_walkforward": {}, "22a_stress": {}, "22b_funded": [], "22c_hybrid_m1": []}

    # =========================================================================
    # EXP 22A: TURTLE 55D 4-WAY INSTITUTIONAL AUDIT (via libstage20.so)
    # =========================================================================
    lib20 = ctypes.CDLL(os.path.join(BASE_DIR, "libstage20.so"))
    lib20.load_s20.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_double, ctypes.c_double,
                               ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double]
    lib20.run_s20_batch.argtypes = [ctypes.POINTER(AuditCfg20), ctypes.POINTER(AuditRes20), ctypes.c_int32]

    assert lib20.load_s20(0, xau_p.encode(), 0, 100.0, 1.0, 0.25, 0.12, 7.0, 0.045, 0.005) == 0
    assert lib20.load_s20(1, wti_p.encode(), 0, 1000.0, 0.20, 0.05, 0.025, 7.0, 0.04, 0.01) == 0
    assert lib20.load_s20(2, brt_p.encode(), 0, 1000.0, 0.20, 0.05, 0.025, 7.0, 0.04, 0.01) == 0

    print("================================================================================================================")
    print("EXP 22A-1: TURTLE SYSTEM 2 2D PARAMETER PLATEAU (DONCHIAN 30D..80D x TRAIL 2.0..4.5 ATR | 1.0% RISK | 2018-2026)")
    print("================================================================================================================", flush=True)
    dons = [30, 40, 50, 55, 65, 80]
    trails = [2.0, 2.5, 3.0, 3.5, 4.0, 4.5]
    t_2018 = 1514764800
    t_2022 = 1640995200
    t_2025 = 1735689600
    cfgs = [AuditCfg20(d, 0, t_2018, 0, 0.010, tr, 1.0, 1.0, 0.0) for d in dons for tr in trails]
    ac = (AuditCfg20 * len(cfgs))(*cfgs)
    ar = (AuditRes20 * len(cfgs))()
    lib20.run_s20_batch(ac, ar, len(cfgs))
    n_pos = sum(1 for r in ar if r.cagr > 0 and r.pf > 1.0)
    n_sh80 = sum(1 for r in ar if r.sharpe >= 0.80)
    print(f"Profitable Cells: {n_pos}/{len(cfgs)} ({100*n_pos/len(cfgs):.1f}%) | Sharpe>=0.80: {n_sh80}/{len(cfgs)}")
    print("DonD \\ Trail | " + " | ".join(f"{tr:9.1f}" for tr in trails) + "  (Sh / PF)")
    idx = 0
    for d in dons:
        cells = []
        for tr in trails:
            r = ar[idx]; idx += 1
            cells.append(f"{r.sharpe:4.2f}/{r.pf:4.2f}")
            out["22a_plateau"].append(dict(don=d, trail=tr, cagr=round(r.cagr, 2), dd=round(r.max_dd, 1),
                                           sh=round(r.sharpe, 2), pf=round(r.pf, 2), trades=r.trades))
        print(f"   {d:3d}D      | " + " | ".join(cells), flush=True)

    print("\n================================================================================================================")
    print("EXP 22A-2: WALK-FORWARD (HALF 1: 2018-2021 vs HALF 2: 2022-2026) — TURTLE 55D vs OLD 20D")
    print("================================================================================================================", flush=True)
    wf_cfgs = [
        AuditCfg20(55, 0, t_2018, t_2022, 0.010, 3.0, 1.0, 1.0, 0.0),
        AuditCfg20(55, 0, t_2022, 0,      0.010, 3.0, 1.0, 1.0, 0.0),
        AuditCfg20(55, 0, t_2018, 0,      0.010, 3.0, 1.0, 1.0, 0.0),
    ]
    wac = (AuditCfg20 * 3)(*wf_cfgs); war = (AuditRes20 * 3)()
    lib20.run_s20_batch(wac, war, 3)
    for lbl, r in zip(["Half 1 (2018-2021)", "Half 2 (2022-2026)", "Full   (2018-2026)"], war):
        print(f"  55D {lbl:20s} | CAGR={r.cagr:+5.2f}% | DD={r.max_dd:4.1f}% | Sh={r.sharpe:4.2f} | PF={r.pf:4.2f} | N={r.trades}", flush=True)
        out["22a_walkforward"][lbl] = dict(cagr=round(r.cagr, 2), dd=round(r.max_dd, 1), sh=round(r.sharpe, 2), pf=round(r.pf, 2), trades=r.trades)

    starts_h1 = np.linspace(t_2018, t_2022 - 365 * 86400, 100, dtype=np.int64)
    starts_h2 = np.linspace(t_2022, t_2025, 100, dtype=np.int64)
    starts_all = np.linspace(t_2018, t_2025, 300, dtype=np.int64)
    p_h1 = run_prop_batch(lib20, starts_h1, don=55, trail=3.0, risk=0.015)
    p_h2 = run_prop_batch(lib20, starts_h2, don=55, trail=3.0, risk=0.015)
    print(f"  FTMO Ph1 55D Half 1 (2018-2021): PASS={p_h1['pass_pct']:5.1f}% FD={p_h1['fd_pct']:4.1f}% FT={p_h1['ft_pct']:4.1f}% EvPass={p_h1['ev_pass_pct']:5.1f}% Med={p_h1['med_days']}d")
    print(f"  FTMO Ph1 55D Half 2 (2022-2026): PASS={p_h2['pass_pct']:5.1f}% FD={p_h2['fd_pct']:4.1f}% FT={p_h2['ft_pct']:4.1f}% EvPass={p_h2['ev_pass_pct']:5.1f}% Med={p_h2['med_days']}d", flush=True)
    out["22a_walkforward"]["ftmo_h1"] = p_h1
    out["22a_walkforward"]["ftmo_h2"] = p_h2

    print("\n================================================================================================================")
    print("EXP 22A-3 & 4: EXECUTION TORTURE (2x/3x SLIP + $10 COMM) & MIRRORED -78% BEAR GOLD CRASH ON TURTLE 55D")
    print("================================================================================================================", flush=True)
    for lbl, slp, cm in [("1x Slip + $7 Comm (Real)", 1.0, 1.0), ("2x Slip + $10 Comm", 2.0, 10.0 / 7.0), ("3x Slip + $10 Comm (Extreme)", 3.0, 10.0 / 7.0)]:
        r = run_prop_batch(lib20, starts_all, don=55, trail=3.0, risk=0.015, slp=slp, cm=cm)
        print(f"  55D {lbl:30s} | PASS={r['pass_pct']:5.1f}% FD={r['fd_pct']:4.1f}% FT={r['ft_pct']:4.1f}% EvPass={r['ev_pass_pct']:5.1f}% Med={r['med_days']}d", flush=True)
        out["22a_stress"][lbl] = r

    # Mirror Bear Gold (-78% crash!)
    assert lib20.load_s20(0, xau_p.encode(), 1, 100.0, 1.0, 0.25, 0.12, 7.0, 0.045, 0.005) == 0
    assert lib20.load_s20(1, wti_p.encode(), 1, 1000.0, 0.20, 0.05, 0.025, 7.0, 0.04, 0.01) == 0
    assert lib20.load_s20(2, brt_p.encode(), 1, 1000.0, 0.20, 0.05, 0.025, 7.0, 0.04, 0.01) == 0
    bc = (AuditCfg20 * 1)(AuditCfg20(55, 0, t_2018, 0, 0.010, 3.0, 1.0, 1.0, 0.0))
    br = (AuditRes20 * 1)()
    lib20.run_s20_batch(bc, br, 1)
    pb = run_prop_batch(lib20, starts_all, don=55, trail=3.0, risk=0.015)
    print(f"  55D MIRRORED -78% BEAR GOLD FULL   | CAGR={br[0].cagr:+5.2f}% DD={br[0].max_dd:4.1f}% Sh={br[0].sharpe:4.2f} PF={br[0].pf:4.2f} N={br[0].trades}")
    print(f"  55D MIRRORED -78% BEAR GOLD FTMO   | PASS={pb['pass_pct']:5.1f}% FD={pb['fd_pct']:4.1f}% FT={pb['ft_pct']:4.1f}% EvPass={pb['ev_pass_pct']:5.1f}% Med={pb['med_days']}d", flush=True)
    out["22a_stress"]["bear_full"] = dict(cagr=round(br[0].cagr, 2), dd=round(br[0].max_dd, 1), sh=round(br[0].sharpe, 2), pf=round(br[0].pf, 2))
    out["22a_stress"]["bear_ftmo"] = pb

    # =========================================================================
    # EXP 22B: FTMO FUNDED $100k 2-YEAR MONTHLY PAYOUT SIMULATOR (TURTLE 55D vs 20D vs 40D+PYR)
    # =========================================================================
    print("\n================================================================================================================")
    print("EXP 22B: FTMO FUNDED $100k 2-YEAR MONTHLY PAYOUT SIMULATOR (120 STARTS, 80% SPLIT, EV PER $540 FEE)")
    print("================================================================================================================", flush=True)
    lib22f = ctypes.CDLL(os.path.join(BASE_DIR, "libstage22_funded.so"))
    lib22f.load_s22_funded.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double, ctypes.c_double,
                                       ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double]
    lib22f.run_s22_funded_mc.argtypes = [ctypes.POINTER(FundedCfg22), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32, ctypes.POINTER(FundedRes22)]

    assert lib22f.load_s22_funded(0, xau_p.encode(), 100.0, 1.0, 0.25, 0.12, 7.0, 0.045, 0.005) == 0
    assert lib22f.load_s22_funded(1, wti_p.encode(), 1000.0, 0.20, 0.05, 0.025, 7.0, 0.04, 0.01) == 0
    assert lib22f.load_s22_funded(2, brt_p.encode(), 1000.0, 0.20, 0.05, 0.025, 7.0, 0.04, 0.01) == 0

    # 120 starts from 2018-01 to 2024-03 (full 2-year horizon each!)
    f_starts = np.linspace(t_2018, 1710460800, 120, dtype=np.int64)
    c_starts = (ctypes.c_int64 * len(f_starts))(*f_starts)

    # (label, don, pyr_max, risk, pstep, pscale, buf, p_funded_prob)
    funded_specs = [
        ("OLD KING: Comm-3 20D 1.25% + $2k Buf",        20, 1, 0.0125, 0.0, 0.0, 2000.0, 0.887),
        ("OLD KING: Comm-3 20D 1.50% (No Buf)",         20, 1, 0.0150, 0.0, 0.0,    0.0, 0.887),
        ("TURTLE 55D 0.75% (Ultra Safe)",               55, 1, 0.0075, 0.0, 0.0,    0.0, 0.991),
        ("TURTLE 55D 1.00% (No Buf)",                   55, 1, 0.0100, 0.0, 0.0,    0.0, 0.991),
        ("TURTLE 55D 1.25% (No Buf)",                   55, 1, 0.0125, 0.0, 0.0,    0.0, 0.991),
        ("TURTLE 55D 1.25% + $2k Buf",                  55, 1, 0.0125, 0.0, 0.0, 2000.0, 0.991),
        ("TURTLE 55D 1.50% (No Buf)",                   55, 1, 0.0150, 0.0, 0.0,    0.0, 0.991),
        ("TURTLE 55D 1.50% + $2k Buf",                  55, 1, 0.0150, 0.0, 0.0, 2000.0, 0.991),
        ("TURTLE 55D 1.75% + $2k Buf",                  55, 1, 0.0175, 0.0, 0.0, 2000.0, 0.991),
        ("TURTLE 55D 2.00% + $2k Buf",                  55, 1, 0.0200, 0.0, 0.0, 2000.0, 0.991),
        ("PYR 40D 1.00% + Pyr3(1.5,0.5x) + $2k Buf",    40, 3, 0.0100, 1.5, 0.5, 2000.0, 0.991),
        ("PYR 55D 1.25% + Pyr2(1.5,0.5x) + $2k Buf",    55, 2, 0.0125, 1.5, 0.5, 2000.0, 0.991),
    ]
    for lbl, don, pmax, rsk, pst, psc, buf, pfund in funded_specs:
        cfg = FundedCfg22(3, don, pmax, 0, rsk, 3.0, pst, psc, 730.0, buf, 2.5)
        res = (FundedRes22 * len(f_starts))()
        lib22f.run_s22_funded_mc(ctypes.byref(cfg), c_starts, len(f_starts), res)
        surv = 100.0 * sum(1 for r in res if r.breached == 0) / len(f_starts)
        fd = 100.0 * sum(1 for r in res if r.breached == 2) / len(f_starts)
        ft = 100.0 * sum(1 for r in res if r.breached == 3) / len(f_starts)
        avg_cash = float(np.mean([r.trader_cash_usd for r in res]))
        med_cash = float(np.median([r.trader_cash_usd for r in res]))
        avg_pay = float(np.mean([r.n_payouts for r in res]))
        # EV per $540 fee: P(Funded) * (avg_cash + $540 refund) - $540
        ev_net = pfund * (avg_cash + 540.0) - 540.0
        roi_pct = ev_net / 540.0 * 100.0
        print(f"  {lbl:44s} | Surv2Y={surv:5.1f}% (FD={fd:4.1f}% FT={ft:4.1f}%) | AvgCash=${avg_cash:7.0f} (Med=${med_cash:7.0f}) | Pays={avg_pay:4.1f} | EV=${ev_net:+7.0f} ({roi_pct:+5.0f}%)", flush=True)
        out["22b_funded"].append(dict(
            label=lbl, don=don, pyr_max=pmax, risk_pct=round(rsk * 100, 2), buf=buf, p_funded=pfund,
            surv2y_pct=round(surv, 1), fd_pct=round(fd, 1), ft_pct=round(ft, 1),
            avg_cash=round(avg_cash, 0), med_cash=round(med_cash, 0), avg_payouts=round(avg_pay, 1),
            ev_usd=round(ev_net, 0), roi_pct=round(roi_pct, 0),
        ))

    # =========================================================================
    # EXP 22C: PERSONAL PORTFOLIO HYBRID + TURTLE 55D ON TRUE SYNCHRONIZED M1!
    # =========================================================================
    print("\n================================================================================================================")
    print("EXP 22C: TRUE SYNCHRONIZED M1 HYBRID PERSONAL PORTFOLIO — STOPGRIDHEDGE + TURTLE 55D (2016-2026)")
    print("================================================================================================================", flush=True)
    lib22h = ctypes.CDLL(os.path.join(BASE_DIR, "libstage22_hybrid.so"))
    lib22h.load_asset_s16.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double]
    lib22h.run_s16_portfolio.argtypes = [ctypes.POINTER(PortConfig16), ctypes.POINTER(PortResult16), ctypes.POINTER(ctypes.c_double), ctypes.c_int32]

    for slot, p in [(0, xau_p), (1, wti_p), (2, brt_p), (3, jpy_p), (4, eur_p), (5, gbp_p), (7, nzd_p)]:
        assert lib22h.load_asset_s16(slot, p.encode(), 1.0) == 0

    def run_h(engines, **kw):
        arr = (PortEngSpec16 * MAX_ENGINES16)(*(list(engines) + [EMPTY16] * (MAX_ENGINES16 - len(engines))))
        d = dict(
            n_engines=len(engines), session_start_h=1, session_end_h=20, friday_cutoff_h=-1,
            start_ts=1480291200, rng_seed=42, initial_balance=10000.0, leverage=500.0, stopout_level=0.50,
            max_spread_mult=2.0, max_h1_d1_ratio=0.25, comp_unit_usd=0.0, max_comp_mult=25.0,
            skim_pct=0.0, dyn_lev_drop=0.0, slip_spike_prob=0.0, slip_spike_mult=4.0, eng=arr,
        )
        d.update(kw)
        cfg = PortConfig16(**d)
        res = PortResult16()
        lib22h.run_s16_portfolio(ctypes.byref(cfg), ctypes.byref(res), None, 0)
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

    def mk_cta(risk_pct=0.010, don_mode=55.0, n_assets=3):
        arr = [
            mk16(asset_slot=0, engine_type=1, contract_size=100.0, min_step_floor=1.0, slippage_entry=0.25, slippage_close=0.12,
                 swap_long_annual=0.045, swap_short_annual=0.005, cta_risk_pct=risk_pct, cta_sl_atr=3.0, cta_use_d10_exit=don_mode),
            mk16(asset_slot=1, engine_type=1, contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025,
                 swap_long_annual=0.04, swap_short_annual=0.01, cta_risk_pct=risk_pct, cta_sl_atr=3.0, cta_use_d10_exit=don_mode),
            mk16(asset_slot=2, engine_type=1, contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025,
                 swap_long_annual=0.04, swap_short_annual=0.01, cta_risk_pct=risk_pct, cta_sl_atr=3.0, cta_use_d10_exit=don_mode),
        ]
        if n_assets >= 5:
            arr.append(mk16(asset_slot=3, engine_type=1, is_jpy_quote=1, contract_size=100000.0, min_step_floor=0.05, slippage_entry=0.02, slippage_close=0.01,
                            swap_long_annual=0.02, swap_short_annual=0.02, cta_risk_pct=risk_pct, cta_sl_atr=3.0, cta_use_d10_exit=don_mode))
            arr.append(mk16(asset_slot=4, engine_type=1, contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00015, slippage_close=0.00008,
                            swap_long_annual=0.02, swap_short_annual=0.02, cta_risk_pct=risk_pct, cta_sl_atr=3.0, cta_use_d10_exit=don_mode))
        return arr

    hybrid_tests = [
        ("Baseline: 6-Eng Static 1x",                             P6, {}),
        ("Baseline: 8-Eng SUPER Static 1x",                       P8, {}),
        ("HYBRID: 6-Eng Static 1x + Comm-3 55D (1.0%)",           P6 + mk_cta(0.010, 55.0, 3), {}),
        ("HYBRID: 6-Eng Static 1x + Comm-3 55D (1.5%)",           P6 + mk_cta(0.015, 55.0, 3), {}),
        ("HYBRID: 8-Eng SUPER Static 1x + Comm-3 55D (1.0%)",     P8 + mk_cta(0.010, 55.0, 3), {}),
        ("HYBRID: 8-Eng SUPER Static 1x + Comm-3 55D (1.5%)",     P8 + mk_cta(0.015, 55.0, 3), {}),
        ("Baseline: 6-Eng Comp 1.0x ($10k/u)",                    P6, {"comp_unit_usd": 10000.0}),
        ("OLD HYBRID: 6-Eng Comp 1.0x + CTA-5 20D (1.0%)",        P6 + mk_cta(0.010, 0.0, 5),  {"comp_unit_usd": 10000.0}),
        ("NEW HYBRID: 6-Eng Comp 1.0x + Comm-3 55D (1.0%)",       P6 + mk_cta(0.010, 55.0, 3), {"comp_unit_usd": 10000.0}),
        ("NEW HYBRID: 6-Eng Comp 1.0x + Comm-3 55D (1.5%)",       P6 + mk_cta(0.015, 55.0, 3), {"comp_unit_usd": 10000.0}),
        ("NEW HYBRID: 6-Eng Comp 1.0x + Comm-3 55D (2.0%)",       P6 + mk_cta(0.020, 55.0, 3), {"comp_unit_usd": 10000.0}),
        ("Baseline: 8-Eng SUPER Comp 1.0x",                       P8, {"comp_unit_usd": 10000.0}),
        ("NEW HYBRID: 8-Eng SUPER Comp 1.0x + Comm-3 55D (1.0%)", P8 + mk_cta(0.010, 55.0, 3), {"comp_unit_usd": 10000.0}),
        ("NEW HYBRID: 8-Eng SUPER Comp 1.0x + Comm-3 55D (1.5%)", P8 + mk_cta(0.015, 55.0, 3), {"comp_unit_usd": 10000.0}),
        ("NEW HYBRID: 8-Eng SUPER Comp 1.0x + Comm-3 55D (2.0%)", P8 + mk_cta(0.020, 55.0, 3), {"comp_unit_usd": 10000.0}),
        ("NEW HYBRID: 6-Eng Comp 1.5x + Vault 30% + 55D (1.0%)",  P6 + mk_cta(0.010, 55.0, 3), {"comp_unit_usd": 6667.0, "skim_pct": 0.30}),
    ]
    for lbl, engs, kw in hybrid_tests:
        r = run_h(engs, **kw)
        st = "BLOWN" if r["blown"] else "OK   "
        print(f"  {lbl:55s} | {st} | Tot=${r['total_wealth_usd']:8.0f} (Vlt=${r['vault_banked_usd']:6.0f}) | CAGR={r['cagr_total_pct']:+6.2f}% | M1DD={r['m1_max_dd_pct']:5.1f}% | Cal={r['calmar_m1']:4.2f} | Sh={r['daily_sharpe']:4.2f} | CTA=${r['cta_net_pnl']:+7.0f}({r['cta_trades']:3d})", flush=True)
        out["22c_hybrid_m1"].append(dict(
            label=lbl, blown=bool(r["blown"]), tot_usd=round(r["total_wealth_usd"], 0),
            vault_usd=round(r["vault_banked_usd"], 0), cagr=round(r["cagr_total_pct"], 2),
            m1_dd=round(r["m1_max_dd_pct"], 1), calmar=round(r["calmar_m1"], 2),
            sharpe=round(r["daily_sharpe"], 2), cta_pnl=round(r["cta_net_pnl"], 0), cta_trades=r["cta_trades"],
        ))

    os.makedirs(RESULTS_DIR, exist_ok=True)
    pout = os.path.join(RESULTS_DIR, "stage22_turtle_upgrade.json")
    with open(pout, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved -> {pout} in {time.time()-t0:.1f}s!")


if __name__ == "__main__":
    main()
