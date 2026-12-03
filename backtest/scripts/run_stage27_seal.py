import ctypes
import datetime
import json
import os
import time
import numpy as np
from run_stage16_all import PortEngSpec16, PortConfig16, PortResult16, EMPTY16, mk16, MAX_ENGINES16

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
MAX_A27 = 4


class Cfg27(ctypes.Structure):
    _fields_ = [
        ("n_assets", ctypes.c_int32),
        ("slots", ctypes.c_int32 * MAX_A27),
        ("risks", ctypes.c_double * MAX_A27),
        ("don_days", ctypes.c_int32),
        ("hm_don_days", ctypes.c_int32),
        ("exit_mode", ctypes.c_int32),
        ("exit_don_days", ctypes.c_int32),
        ("pyr_max", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
        ("trail_atr", ctypes.c_double),
        ("pyr_step_atr", ctypes.c_double),
        ("pyr_scale", ctypes.c_double),
        ("hm_up_pct", ctypes.c_double),
        ("hm_up_mult", ctypes.c_double),
        ("hm_dn_pct", ctypes.c_double),
        ("hm_dn_mult", ctypes.c_double),
        ("tgt_pct", ctypes.c_double),
        ("max_days", ctypes.c_double),
        ("daily_cap_pct", ctypes.c_double),
    ]


class PortRes27(ctypes.Structure):
    _fields_ = [
        ("cagr_pct", ctypes.c_double), ("max_dd_pct", ctypes.c_double), ("sharpe", ctypes.c_double),
        ("wf_h1", ctypes.c_double), ("wf_h2", ctypes.c_double), ("pf", ctypes.c_double),
        ("total_swap_usd", ctypes.c_double), ("avg_hold_days", ctypes.c_double),
        ("trades", ctypes.c_int32), ("_pad", ctypes.c_int32),
    ]


class ChalRes27(ctypes.Structure):
    _fields_ = [("outcome", ctypes.c_int32), ("days_used", ctypes.c_int32), ("max_dd", ctypes.c_double)]


class CashRes27(ctypes.Structure):
    _fields_ = [
        ("breached", ctypes.c_int32), ("n_payouts", ctypes.c_int32), ("n_scales", ctypes.c_int32),
        ("max_dry_months", ctypes.c_int32), ("total_cash_usd", ctypes.c_double),
        ("final_scale_bal", ctypes.c_double), ("monthly_cash", ctypes.c_double * 36),
    ]


def mk27(r_xau, don=55, hm_don=0, exit_mode=0, exit_don=20, pyr_max=1, tr=3.0,
         pstep=1.5, pscale=0.5, hm_up=(0.0, 1.0), hm_dn=(0.0, 1.0), tgt=10.0, md=365.0, dcap=2.5):
    sl = (ctypes.c_int32 * MAX_A27)(0, 1, 2, 0)
    rk = (ctypes.c_double * MAX_A27)(r_xau, r_xau * 0.5, r_xau * 0.5, 0.0)
    return Cfg27(
        3, sl, rk, don, hm_don, exit_mode, exit_don, pyr_max, 0,
        tr, pstep, pscale, hm_up[0], hm_up[1], hm_dn[0], hm_dn[1], tgt, md, dcap,
    )


def eval_chal(lib, cfg, starts):
    cs = (ctypes.c_int64 * len(starts))(*starts)
    out = (ChalRes27 * len(starts))()
    lib.run_s27_chal_mc(ctypes.byref(cfg), cs, len(starts), out)
    np_ = sum(1 for r in out if r.outcome == 1)
    nfd = sum(1 for r in out if r.outcome == 2)
    nft = sum(1 for r in out if r.outcome == 3)
    nto = sum(1 for r in out if r.outcome == 0)
    med = int(np.median([r.days_used for r in out if r.outcome == 1])) if np_ else 999
    p90 = int(np.percentile([r.days_used for r in out if r.outcome == 1], 90)) if np_ else 999
    ev = 100.0 * np_ / max(1, np_ + nfd + nft)
    return dict(pass_pct=round(100.0 * np_ / len(starts), 1), fd=round(100.0 * nfd / len(starts), 1),
                ft=round(100.0 * nft / len(starts), 1), to=round(100.0 * nto / len(starts), 1),
                ev=round(ev, 1), med=med, p90=p90)


def eval_cash(lib, cfg, starts, scaling=1):
    cs = (ctypes.c_int64 * len(starts))(*starts)
    out = (CashRes27 * len(starts))()
    lib.run_s27_cash_mc(ctypes.byref(cfg), cs, len(starts), int(scaling), out)
    mat = np.array([[r.monthly_cash[m] for m in range(36)] for r in out], dtype=np.float64)
    surv = np.array([1 if r.breached == 0 else 0 for r in out], dtype=np.int32)
    tot = np.array([r.total_cash_usd for r in out], dtype=np.float64)
    dry = np.array([r.max_dry_months for r in out], dtype=np.int32)
    scales = np.array([r.n_scales for r in out], dtype=np.int32)
    return mat, surv, tot, dry, scales


def summarize_desk(name, mat, surv_rate):
    # mat: (n_paths, 36) combined monthly cashflows!
    tot = mat.sum(axis=1)
    hit_mo = 100.0 * np.mean(mat > 0.0)
    drys = []
    worst_yr = []
    for row in mat:
        cd = mx = 0
        for v in row:
            if v <= 0.0:
                cd += 1
                mx = max(mx, cd)
            else:
                cd = 0
        drys.append(mx)
        # Worst 12-month rolling cashflow window
        w12 = min(row[k:k + 12].sum() for k in range(25))
        worst_yr.append(w12)
    mo_mean = float(np.mean(mat))
    mo_std = float(np.std(mat))
    cv = round(mo_std / max(1e-6, mo_mean), 2)
    d = dict(
        desk=name, surv_pct=round(surv_rate, 1),
        avg_3y=round(float(np.mean(tot)), 0), med_3y=round(float(np.median(tot)), 0),
        p10_3y=round(float(np.percentile(tot, 10)), 0), p90_3y=round(float(np.percentile(tot, 90)), 0),
        hit_mo_pct=round(float(hit_mo), 1),
        med_dry_mo=int(np.median(drys)), p90_dry_mo=int(np.percentile(drys, 90)), max_dry_mo=int(np.max(drys)),
        med_worst_12m=round(float(np.median(worst_yr)), 0), p10_worst_12m=round(float(np.percentile(worst_yr, 10)), 0),
        monthly_cv=cv,
    )
    print(f"  {name:38s} | Surv={d['surv_pct']:5.1f}% | 3Y Avg=${d['avg_3y']:7,.0f} (P10=${d['p10_3y']:6,.0f} Med=${d['med_3y']:7,.0f}) | PayMo={d['hit_mo_pct']:4.1f}% | DryMed={d['med_dry_mo']:2d}m (P90={d['p90_dry_mo']:2d}m) | W12m=${d['med_worst_12m']:6,.0f} | CV={d['monthly_cv']:4.2f}", flush=True)
    return d


def main():
    t0 = time.time()
    out_json = {}

    # =========================================================================
    # LOAD STAGE 27A ENGINE (Comm-3: XAU, WTI, BRENT -> ~4s load!)
    # =========================================================================
    lib = ctypes.CDLL(os.path.join(BASE_DIR, "libstage27a.so"))
    lib.load_s27.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double, ctypes.c_double,
                             ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double]
    lib.run_s27_portfolio.argtypes = [ctypes.POINTER(Cfg27), ctypes.c_int64, ctypes.POINTER(PortRes27)]
    lib.run_s27_chal_mc.argtypes = [ctypes.POINTER(Cfg27), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32, ctypes.POINTER(ChalRes27)]
    lib.run_s27_cash_mc.argtypes = [ctypes.POINTER(Cfg27), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32, ctypes.c_int, ctypes.POINTER(CashRes27)]

    xau_p = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    wti_p = os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin")
    brt_p = os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin")
    assert lib.load_s27(0, xau_p.encode(), 100.0,  1.0,  0.25, 0.12,  7.0, 0.045, 0.005) == 0
    assert lib.load_s27(1, wti_p.encode(), 1000.0, 0.20, 0.05, 0.025, 7.0, 0.04,  0.01)  == 0
    assert lib.load_s27(2, brt_p.encode(), 1000.0, 0.20, 0.05, 0.025, 7.0, 0.04,  0.01)  == 0
    print(f"Loaded Comm-3 in {time.time()-t0:.1f}s!\n", flush=True)

    starts_300 = np.linspace(1514764800, 1735689600, 300, dtype=np.int64)
    starts_3y = np.linspace(1514764800, 1672531200, 100, dtype=np.int64)

    # =========================================================================
    # TRACK 1A: CLASSIC TURTLE EXIT (20D/25D/30D CHANNEL) vs 3.0 ATR TRAIL vs HYBRID
    # =========================================================================
    print("=" * 112)
    print("TRACK 1A: CLASSIC TURTLE CHANNEL EXIT (20D/25D/30D) vs 3.0 ATR TRAIL vs HYBRID TIGHTER")
    print("=" * 112, flush=True)
    exit_rows = []
    for label, emode, edon in [
        ("REF: Pure 3.0 ATR Trailing Stop",            0, 0),
        ("Turtle Classic: 20D Channel Exit + 3ATR SL", 1, 20),
        ("Turtle Classic: 25D Channel Exit + 3ATR SL", 1, 25),
        ("Turtle Classic: 30D Channel Exit + 3ATR SL", 1, 30),
        ("Hybrid Tighter: max(3ATR Trail, 20D Ch)",    2, 20),
        ("Hybrid Tighter: max(3ATR Trail, 25D Ch)",    2, 25),
        ("Hybrid Tighter: max(3ATR Trail, 30D Ch)",    2, 30),
    ]:
        pr = PortRes27()
        lib.run_s27_portfolio(ctypes.byref(mk27(0.015, 55, 0, emode, edon)), ctypes.c_int64(1635724800), ctypes.byref(pr))
        c1 = eval_chal(lib, mk27(0.030, 55, 0, emode, edon, hm_up=(3.0, 1.75), hm_dn=(2.0, 0.50), tgt=10.0, md=365.0), starts_300)
        c2 = eval_chal(lib, mk27(0.030, 55, 0, emode, edon, hm_up=(1.5, 1.75), hm_dn=(2.0, 0.50), tgt=5.0,  md=180.0), starts_300)
        comb = round(c1["ev"] * c2["ev"] / 100.0, 1)
        row = dict(
            label=label, cagr=round(pr.cagr_pct, 2), dd=round(pr.max_dd_pct, 2), sharpe=round(pr.sharpe, 2),
            wf_h1=round(pr.wf_h1, 2), wf_h2=round(pr.wf_h2, 2), pf=round(pr.pf, 2),
            swap_usd=round(pr.total_swap_usd, 0), hold_d=round(pr.avg_hold_days, 1), trades=int(pr.trades),
            hm_comb=comb, hm_days=c1["med"] + c2["med"], hm_fd=c1["fd"],
        )
        print(f"  {label:42s} | Sh={row['sharpe']:4.2f} (WF {row['wf_h1']:4.2f}/{row['wf_h2']:4.2f}) PF={row['pf']:4.2f} DD={row['dd']:4.1f}% Swap=${row['swap_usd']:6,.0f} Hold={row['hold_d']:4.1f}d | HM: Comb={comb:5.1f}% Tot={row['hm_days']:3d}d FD={c1['fd']:4.1f}%", flush=True)
        exit_rows.append(row)
    out_json["track1a_turtle_exit"] = exit_rows

    # =========================================================================
    # TRACK 1B: ULTIMATE COMBO (Dual-Speed 55D->30D + Shield -1.5%->0.40x) & YEAR-BY-YEAR (2018-2025)
    # =========================================================================
    print("\n" + "=" * 112)
    print("TRACK 1B: ULTIMATE COMBO (DUAL-30D + SHIELD -1.5%->0.40x) & YEAR-BY-YEAR STRESS (2018–2025)")
    print("=" * 112, flush=True)
    combos = [
        ("19_HM_King (55D, -2.0%->0.50x)",               0,  (3.0, 1.75), (2.0, 0.50)),
        ("22_HM_Dual30D (55D->30D, -2.0%->0.50x)",       30, (3.0, 1.75), (2.0, 0.50)),
        ("ULTIMATE: Dual30D + Shield (-1.5%->0.40x)",    30, (3.0, 1.75), (1.5, 0.40)),
        ("SAFE-MAX: 55D + Shield (-1.5%->0.40x)",        0,  (3.0, 1.75), (1.5, 0.40)),
    ]
    combo_rows = []
    for lbl, hmdon, hmu, hmd in combos:
        c1 = eval_chal(lib, mk27(0.030, 55, hmdon, 0, 0, hm_up=hmu, hm_dn=hmd, tgt=10.0, md=365.0), starts_300)
        c2 = eval_chal(lib, mk27(0.030, 55, hmdon, 0, 0, hm_up=(hmu[0] * 0.5, hmu[1]), hm_dn=hmd, tgt=5.0, md=180.0), starts_300)
        comb = round(c1["ev"] * c2["ev"] / 100.0, 1)
        print(f"  {lbl:44s} | Ph1={c1['ev']:5.1f}% ({c1['med']:3d}d P90={c1['p90']:3d}d FD={c1['fd']:4.1f}% FT={c1['ft']:4.1f}%) | Ph2={c2['ev']:5.1f}% ({c2['med']:3d}d) | Comb={comb:5.1f}% | Tot={c1['med']+c2['med']:3d}d", flush=True)
        combo_rows.append(dict(label=lbl, ph1=c1, ph2=c2, comb_pct=comb, tot_days=c1["med"] + c2["med"]))

    print("\n--- YEAR-BY-YEAR BREAKDOWN (2018–2025, 36 Start Dates/Year) for ULTIMATE Dual30D + Shield -1.5%->0.40x ---", flush=True)
    yby_rows = []
    for yr in range(2018, 2026):
        ts_a = int(datetime.datetime(yr, 1, 2, tzinfo=datetime.timezone.utc).timestamp())
        ts_b = int(datetime.datetime(yr, 12, 20, tzinfo=datetime.timezone.utc).timestamp())
        ys = np.linspace(ts_a, ts_b, 36, dtype=np.int64)
        r1 = eval_chal(lib, mk27(0.030, 55, 30, 0, 0, hm_up=(3.0, 1.75), hm_dn=(1.5, 0.40), tgt=10.0, md=365.0), ys)
        r2 = eval_chal(lib, mk27(0.030, 55, 30, 0, 0, hm_up=(1.5, 1.75), hm_dn=(1.5, 0.40), tgt=5.0,  md=180.0), ys)
        comb = round(r1["ev"] * r2["ev"] / 100.0, 1)
        print(f"  Year {yr} (36 starts) | Ph1: Pass={r1['pass_pct']:5.1f}% Ev={r1['ev']:5.1f}% (Med={r1['med']:3d}d P90={r1['p90']:3d}d FD={r1['fd']:4.1f}% FT={r1['ft']:4.1f}%) | Ph2: Ev={r2['ev']:5.1f}% ({r2['med']:3d}d) | Comb={comb:5.1f}%", flush=True)
        yby_rows.append(dict(year=yr, ph1=r1, ph2=r2, comb_pct=comb))
    out_json["track1b_ultimate_combos"] = combo_rows
    out_json["track1b_year_by_year"] = yby_rows

    # =========================================================================
    # TRACK 2: 3-YEAR DRY-SPELL & DIVERSIFIED 4-ACCOUNT ($400k) CASHFLOW ANALYSIS
    # =========================================================================
    print("\n" + "=" * 112)
    print("TRACK 2: 3-YEAR (36-MONTH) DRY-SPELL & MULTI-ACCOUNT ($400k) CASHFLOW RISK (FTMO SCALING ON, 100 PATHS)")
    print("=" * 112, flush=True)
    m_55_225, s_55_225, _, _, _ = eval_cash(lib, mk27(0.0225, 55, 0, 0, 0, pyr_max=1), starts_3y, 1)
    m_55_250, s_55_250, _, _, _ = eval_cash(lib, mk27(0.0250, 55, 0, 0, 0, pyr_max=1), starts_3y, 1)
    m_40_pyr, s_40_pyr, _, _, _ = eval_cash(lib, mk27(0.0180, 40, 0, 0, 0, pyr_max=2, pstep=1.5, pscale=0.5), starts_3y, 1)
    m_20_180, s_20_180, _, _, _ = eval_cash(lib, mk27(0.0180, 20, 0, 0, 0, pyr_max=1), starts_3y, 1)

    cash_rows = []
    print("--- Single $100k Account (3-Year FTMO Scaling) ---", flush=True)
    cash_rows.append(summarize_desk("1-Acc: OH 55D (2.25/1.125)", m_55_225, 100.0 * s_55_225.mean()))
    cash_rows.append(summarize_desk("1-Acc: OH 55D (2.50/1.25)",  m_55_250, 100.0 * s_55_250.mean()))
    cash_rows.append(summarize_desk("1-Acc: OH 40D+Pyr2 (1.8/0.9)", m_40_pyr, 100.0 * s_40_pyr.mean()))
    cash_rows.append(summarize_desk("1-Acc: OH 20D (1.8/0.9)",    m_20_180, 100.0 * s_20_180.mean()))

    print("\n--- 4-Account Max Allocation ($400k -> Scaled) Desks ---", flush=True)
    cash_rows.append(summarize_desk("4-Acc A: 4x Pure 55D (2.25)", 4.0 * m_55_225, 100.0 * s_55_225.mean()))
    cash_rows.append(summarize_desk("4-Acc B: 4x Pure 55D (2.50)", 4.0 * m_55_250, 100.0 * s_55_250.mean()))
    cash_rows.append(summarize_desk("4-Acc C: 2x 55D(2.5)+1x 40D+1x 20D", 2.0 * m_55_250 + m_40_pyr + m_20_180,
                                    100.0 * (2 * s_55_250.mean() + s_40_pyr.mean() + s_20_180.mean()) / 4.0))
    cash_rows.append(summarize_desk("4-Acc D: 2x 55D(2.5)+2x 40D+Pyr2", 2.0 * m_55_250 + 2.0 * m_40_pyr,
                                    100.0 * (s_55_250.mean() + s_40_pyr.mean()) / 2.0))
    out_json["track2_cashflow_dryspell"] = cash_rows

    # =========================================================================
    # TRACK 3: SMOOTH COMP + DD-BRAKE + VAULT 30% FRONTIER (8-Eng SUPER & Cent $100)
    # =========================================================================
    print("\n" + "=" * 112)
    print("TRACK 3: PERSONAL PORTFOLIO FRONTIER (SMOOTH COMP + DD-BRAKE + VAULT 30% ON TRUE M1 BID/ASK)")
    print("=" * 112, flush=True)
    lib23s = ctypes.CDLL(os.path.join(BASE_DIR, "libstage23_smooth.so"))
    lib23s.load_asset_s16.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double]
    lib23s.run_s23_portfolio.argtypes = [
        ctypes.POINTER(PortConfig16), ctypes.c_int32, ctypes.c_double,
        ctypes.POINTER(PortResult16), ctypes.POINTER(ctypes.c_double), ctypes.c_int32,
    ]
    jpy_p = os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin")
    gbp_p = os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin")
    nzd_p = os.path.join(CROSS_DIR, "NZDUSD_m1_prepped.bin")
    for slot, p, sp in [(0, xau_p, 1.0), (1, wti_p, 1.0), (2, brt_p, 1.0), (3, jpy_p, 1.0),
                        (5, gbp_p, 1.0), (7, nzd_p, 1.0), (8, xau_p, 2.0), (9, jpy_p, 2.0)]:
        assert lib23s.load_asset_s16(slot, p.encode(), sp) == 0

    def run_s(engines, smooth=1, brake=0.0, **kw):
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
    e_gbp = mk16(asset_slot=5, anchor_mode=3, step_from_channel=1, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.5, target_val=0.60, base_lot=0.03,
                 contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00020, slippage_close=0.00010, swap_long_annual=0.02, swap_short_annual=0.02)
    e_nzd = mk16(asset_slot=7, anchor_mode=3, step_from_channel=1, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60, base_lot=0.04,
                 contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00018, slippage_close=0.00009, swap_long_annual=0.02, swap_short_annual=0.02)

    P6 = [e_xau_d24, e_xau_d48t, e_xau_aw90, e_wti, e_brt, e_jpy]
    P8 = [e_xau_d24, e_xau_d48t, e_xau_aw90, e_wti, e_brt, e_jpy, e_gbp, e_nzd]

    # Cent $100 (10,000 USC, 2x Spread, $0 Comm)
    c_xau_d24 = mk16(asset_slot=8, anchor_mode=1, step_from_channel=1, first_half=1, base_lot=0.01, comm_per_lot=0.0)
    c_xau_d48t = mk16(asset_slot=8, anchor_mode=3, step_from_channel=1, first_half=1, tilt_mode=1, tilt_lot_mult=2.0, base_lot=0.01, comm_per_lot=0.0)
    c_jpy = mk16(asset_slot=9, anchor_mode=0, first_half=0, is_jpy_quote=1, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03,
                 contract_size=100000.0, min_step_floor=0.05, slippage_entry=0.02, slippage_close=0.01, comm_per_lot=0.0, swap_long_annual=0.02, swap_short_annual=0.02)
    C2 = [c_xau_d24, c_xau_d48t]
    C3 = [c_xau_d24, c_xau_d48t, c_jpy]

    frontier_specs = [
        # 8-Eng SUPER ($10k)
        ("8-Eng SUPER | Smooth 1.0x (NoBrake, NoVault)",          P8, 1, 0.0,  {"comp_unit_usd": 10000.0, "skim_pct": 0.0}),
        ("8-Eng SUPER | Smooth 1.0x + Vault30%",                  P8, 1, 0.0,  {"comp_unit_usd": 10000.0, "skim_pct": 0.30}),
        ("8-Eng SUPER | Smooth 1.0x + Brake15% + Vault30%",       P8, 1, 15.0, {"comp_unit_usd": 10000.0, "skim_pct": 0.30}),
        ("8-Eng SUPER | Smooth 1.25x (NoBrake, NoVault)",         P8, 1, 0.0,  {"comp_unit_usd": 8000.0,  "skim_pct": 0.0}),
        ("8-Eng SUPER | Smooth 1.25x + Brake15% + Vault30%",      P8, 1, 15.0, {"comp_unit_usd": 8000.0,  "skim_pct": 0.30}),
        ("8-Eng SUPER | Smooth 1.25x + Brake20% + Vault30%",      P8, 1, 20.0, {"comp_unit_usd": 8000.0,  "skim_pct": 0.30}),
        ("8-Eng SUPER | Smooth 1.50x + Brake15% + Vault30%",      P8, 1, 15.0, {"comp_unit_usd": 6667.0,  "skim_pct": 0.30}),
        ("8-Eng SUPER | Smooth 1.50x + Brake20% + Vault30%",      P8, 1, 20.0, {"comp_unit_usd": 6667.0,  "skim_pct": 0.30}),
        # 6-Eng ($10k)
        ("6-Eng | Smooth 1.50x + Vault30% (NoBrake)",             P6, 1, 0.0,  {"comp_unit_usd": 6667.0,  "skim_pct": 0.30}),
        ("6-Eng | Smooth 1.50x + Brake15% + Vault30%",            P6, 1, 15.0, {"comp_unit_usd": 6667.0,  "skim_pct": 0.30}),
        ("6-Eng | Smooth 1.50x + Brake20% + Vault30%",            P6, 1, 20.0, {"comp_unit_usd": 6667.0,  "skim_pct": 0.30}),
        # Cent $100 (reported in real USD = USC / 100)
        ("Cent $100 XAUc Dual | Step 2.0x + Vault30% (Ref)",      C2, 0, 0.0,  {"comp_unit_usd": 5000.0,  "skim_pct": 0.30, "max_spread_mult": 3.0}),
        ("Cent $100 XAUc Dual | Smooth 2.0x + Vault30%",          C2, 1, 0.0,  {"comp_unit_usd": 5000.0,  "skim_pct": 0.30, "max_spread_mult": 3.0}),
        ("Cent $100 XAUc Dual | Smooth 2.5x + Brake15% + Vault30%",C2,1, 15.0, {"comp_unit_usd": 4000.0,  "skim_pct": 0.30, "max_spread_mult": 3.0}),
        ("Cent $100 3-Eng (+JPYc) | Step 2.0x + Vault30% (Ref)",  C3, 0, 0.0,  {"comp_unit_usd": 5000.0,  "skim_pct": 0.30, "max_spread_mult": 3.0}),
        ("Cent $100 3-Eng (+JPYc) | Smooth 2.0x + Vault30%",      C3, 1, 0.0,  {"comp_unit_usd": 5000.0,  "skim_pct": 0.30, "max_spread_mult": 3.0}),
        ("Cent $100 3-Eng (+JPYc) | Smooth 2.0x + Brake15%+Vlt30%",C3,1, 15.0, {"comp_unit_usd": 5000.0,  "skim_pct": 0.30, "max_spread_mult": 3.0}),
        ("Cent $100 3-Eng (+JPYc) | Smooth 2.5x + Brake15%+Vlt30%",C3,1, 15.0, {"comp_unit_usd": 4000.0,  "skim_pct": 0.30, "max_spread_mult": 3.0}),
    ]
    front_rows = []
    for lbl, engs, sm, brk, kw in frontier_specs:
        r = run_s(engs, sm, brk, **kw)
        is_cent = lbl.startswith("Cent")
        div = 100.0 if is_cent else 1.0
        tot = r["total_wealth_usd"] / div
        vlt = r["vault_banked_usd"] / div
        st = "BLOWN" if r["blown"] else "OK   "
        print(f"  {lbl:57s} | {st} | Tot=${tot:9,.2f} (Vlt=${vlt:7,.2f}) | CAGR={r['cagr_total_pct']:+6.2f}% | M1DD={r['m1_max_dd_pct']:5.1f}% | Cal={r['calmar_m1']:4.2f} | Sh={r['daily_sharpe']:4.2f}", flush=True)
        front_rows.append(dict(
            label=lbl, is_cent=is_cent, blown=bool(r["blown"]), tot_usd=round(tot, 2), vault_usd=round(vlt, 2),
            cagr=round(r["cagr_total_pct"], 2), m1_dd=round(r["m1_max_dd_pct"], 1),
            calmar=round(r["calmar_m1"], 2), sharpe=round(r["daily_sharpe"], 2),
        ))
    out_json["track3_personal_frontier"] = front_rows

    os.makedirs(RESULTS_DIR, exist_ok=True)
    out_p = os.path.join(RESULTS_DIR, "stage27_final_seal.json")
    with open(out_p, "w") as f:
        json.dump(out_json, f, indent=2)
    print(f"\nSaved {out_p} in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
