import ctypes
import datetime
import json
import os
import time
import numpy as np
import pandas as pd

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
LIB_PATH = os.path.join(BASE_DIR, "libstage17bc.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")

MAX_E17 = 16


class PlateauCfg(ctypes.Structure):
    _fields_ = [
        ("e0_don_h", ctypes.c_int32), ("e0_tilt", ctypes.c_int32),
        ("e1_enabled", ctypes.c_int32), ("e1_don_h", ctypes.c_int32),
        ("e1_tilt", ctypes.c_int32), ("_pad", ctypes.c_int32),
        ("step_mult", ctypes.c_double), ("target_val", ctypes.c_double), ("tilt_mult", ctypes.c_double),
    ]


class PlateauRes(ctypes.Structure):
    _fields_ = [
        ("blown", ctypes.c_int32), ("rounds", ctypes.c_int32),
        ("final_eq", ctypes.c_double), ("cagr", ctypes.c_double),
        ("m1_dd", ctypes.c_double), ("calmar", ctypes.c_double), ("sharpe", ctypes.c_double),
    ]


class MEng17(ctypes.Structure):
    _fields_ = [
        ("asset_slot", ctypes.c_int32), ("engine_type", ctypes.c_int32),
        ("anchor_mode", ctypes.c_int32), ("step_from_channel", ctypes.c_int32),
        ("first_half", ctypes.c_int32), ("tilt_mode", ctypes.c_int32),
        ("is_jpy_quote", ctypes.c_int32), ("dxy_sign", ctypes.c_int32),
        ("base_lot", ctypes.c_double), ("step_val", ctypes.c_double),
        ("step_mult", ctypes.c_double), ("lot_mult", ctypes.c_double),
        ("target_val", ctypes.c_double), ("tilt_lot_mult", ctypes.c_double),
        ("contract_size", ctypes.c_double), ("min_step_floor", ctypes.c_double),
        ("slippage_entry", ctypes.c_double), ("slippage_close", ctypes.c_double),
        ("comm_per_lot", ctypes.c_double), ("swap_long", ctypes.c_double), ("swap_short", ctypes.c_double),
        ("cta_risk_pct", ctypes.c_double), ("cta_sl_atr", ctypes.c_double),
    ]


class MPortCfg17(ctypes.Structure):
    _fields_ = [
        ("n_engines", ctypes.c_int32), ("dxy_slot", ctypes.c_int32),
        ("_p1", ctypes.c_int32), ("_p2", ctypes.c_int32),
        ("start_ts", ctypes.c_int64),
        ("initial_balance", ctypes.c_double), ("leverage", ctypes.c_double),
        ("stopout_level", ctypes.c_double), ("comp_unit_usd", ctypes.c_double),
        ("max_comp_mult", ctypes.c_double), ("skim_pct", ctypes.c_double),
        ("eng", MEng17 * MAX_E17),
    ]


class MPortRes17(ctypes.Structure):
    _fields_ = [
        ("blown", ctypes.c_int32), ("rounds_closed", ctypes.c_int32),
        ("cta_trades", ctypes.c_int32), ("n_daily", ctypes.c_int32),
        ("final_live", ctypes.c_double), ("vault_usd", ctypes.c_double),
        ("total_wealth", ctypes.c_double), ("cagr", ctypes.c_double),
        ("m1_dd", ctypes.c_double), ("daily_dd", ctypes.c_double),
        ("calmar", ctypes.c_double), ("sharpe", ctypes.c_double),
    ]


def mk17(**kw):
    d = dict(
        asset_slot=0, engine_type=0, anchor_mode=0, step_from_channel=0,
        first_half=1, tilt_mode=0, is_jpy_quote=0, dxy_sign=-1,
        base_lot=0.01, step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60, tilt_lot_mult=2.0,
        contract_size=100.0, min_step_floor=1.0, slippage_entry=0.25, slippage_close=0.12,
        comm_per_lot=7.0, swap_long=0.045, swap_short=0.005, cta_risk_pct=0.01, cta_sl_atr=3.0,
    )
    d.update(kw)
    return MEng17(**d)


EMPTY17 = mk17()


def pack_yearly_and_weekly(ts_arr, live_arr, vlt_arr, init_bal=10000.0, div=1.0):
    dts = pd.to_datetime(ts_arr, unit="s", utc=True).normalize()
    df = pd.DataFrame({"live": live_arr / div, "vault": vlt_arr / div}, index=dts)
    df = df[~df.index.duplicated(keep="last")]
    df["tot"] = df["live"] + df["vault"]

    # Exact Year-by-Year Return & Intra-year MaxDD (2017..2026)
    yearly = {}
    prev_val = init_bal / div
    for yr in range(2017, 2027):
        sub = df[df.index.year == yr]
        if len(sub) < 10:
            continue
        end_val = float(sub["tot"].iloc[-1])
        ret_pct = (end_val / prev_val - 1.0) * 100.0
        pk = sub["tot"].cummax()
        yr_dd = float(((pk - sub["tot"]) / pk * 100.0).max())
        yearly[str(yr)] = {"ret": round(ret_pct, 2), "dd": round(yr_dd, 1), "end": round(end_val, 2)}
        prev_val = end_val

    # Weekly resampled curve for Master Dashboard v2
    w = df.resample("W-FRI").last().dropna()
    pk = w["tot"].cummax()
    dd = -((pk - w["tot"]) / pk * 100.0)
    return {
        "yearly": yearly,
        "dates": [d.strftime("%Y-%m-%d") for d in w.index],
        "live": [round(float(v), 2) for v in w["live"].values],
        "vault": [round(float(v), 2) for v in w["vault"].values],
        "tot": [round(float(v), 2) for v in w["tot"].values],
        "dd": [round(float(v), 2) for v in dd.values],
    }


def main():
    t0 = time.time()
    lib = ctypes.CDLL(LIB_PATH)
    lib.load_xau_plateau.argtypes = [ctypes.c_char_p]
    lib.load_xau_plateau.restype = ctypes.c_int
    lib.run_plateau_batch.argtypes = [ctypes.POINTER(PlateauCfg), ctypes.POINTER(PlateauRes), ctypes.c_int32]
    lib.load_multi_s17.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double]
    lib.load_multi_s17.restype = ctypes.c_int
    lib.run_multi_s17.argtypes = [
        ctypes.POINTER(MPortCfg17), ctypes.POINTER(MPortRes17),
        ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(ctypes.c_double), ctypes.c_int32,
    ]

    xau_bin = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    out = {"plateau_solo": [], "plateau_dual": [], "plateau_sm_tilt": [], "dxy_tests": [], "master_curves": {}}

    # =========================================================================
    # FRONTIER 2A: 2D PARAMETER PLATEAU / OVERFITTING STRESS CHECK (XAUUSD)
    # =========================================================================
    print("================================================================================================================")
    print("FRONTIER 2A: 2D PARAMETER PLATEAU STRESS CHECK (DONCHIAN 18h..60h x TARGET 0.45..0.75 & STEPMULT x TILTMULT)")
    print("================================================================================================================", flush=True)
    assert lib.load_xau_plateau(xau_bin.encode("utf-8")) == 0

    don_hours = [18, 24, 30, 36, 42, 48, 54, 60]
    targets = [0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75]

    # Grid 1: Solo Don(H) + Tilt 2x across 8x7 = 56 cells
    cfgs1 = [PlateauCfg(h, 1, 0, 0, 0, 0, 1.0, tv, 2.0) for h in don_hours for tv in targets]
    a1 = (PlateauCfg * len(cfgs1))(*cfgs1)
    r1 = (PlateauRes * len(cfgs1))()
    lib.run_plateau_batch(a1, r1, len(cfgs1))

    ok1 = sum(1 for x in r1 if x.blown == 0 and x.cagr > 0)
    sh1_good = sum(1 for x in r1 if x.blown == 0 and x.sharpe >= 0.60)
    print(f"Grid 1 [Solo Don(H)+Tilt2x]: Survived & Profitable = {ok1}/{len(cfgs1)} ({100*ok1/len(cfgs1):.1f}%), Sharpe>=0.60 = {sh1_good}/{len(cfgs1)}")
    hdr = "DonH \\ TP | " + " | ".join(f"{tv:5.2f}" for tv in targets)
    print(hdr)
    idx = 0
    for h in don_hours:
        row_s = []
        for tv in targets:
            x = r1[idx]; idx += 1
            out["plateau_solo"].append(dict(don_h=h, tp=tv, blown=x.blown, cagr=round(x.cagr, 2), dd=round(x.m1_dd, 1), cal=round(x.calmar, 2), sh=round(x.sharpe, 2)))
            row_s.append("BLOWN" if x.blown else f"{x.sharpe:5.2f}")
        print(f"  {h:2d}h     | " + " | ".join(row_s), flush=True)

    # Grid 2: Dual (Don24 + Don(H)+Tilt2x) across 8x7 = 56 cells
    cfgs2 = [PlateauCfg(24, 0, 1, h, 1, 0, 1.0, tv, 2.0) for h in don_hours for tv in targets]
    a2 = (PlateauCfg * len(cfgs2))(*cfgs2)
    r2 = (PlateauRes * len(cfgs2))()
    lib.run_plateau_batch(a2, r2, len(cfgs2))
    ok2 = sum(1 for x in r2 if x.blown == 0 and x.cagr > 0)
    sh2_good = sum(1 for x in r2 if x.blown == 0 and x.sharpe >= 0.65)
    print(f"\nGrid 2 [Dual Don24 + Don(H)+Tilt2x]: Survived & Profitable = {ok2}/{len(cfgs2)} ({100*ok2/len(cfgs2):.1f}%), Sharpe>=0.65 = {sh2_good}/{len(cfgs2)}")
    print(hdr)
    idx = 0
    for h in don_hours:
        row_s = []
        for tv in targets:
            x = r2[idx]; idx += 1
            out["plateau_dual"].append(dict(don_h=h, tp=tv, blown=x.blown, cagr=round(x.cagr, 2), dd=round(x.m1_dd, 1), cal=round(x.calmar, 2), sh=round(x.sharpe, 2)))
            row_s.append("BLOWN" if x.blown else f"{x.sharpe:5.2f}")
        print(f"  {h:2d}h     | " + " | ".join(row_s), flush=True)

    # Grid 3: StepMult (0.95..1.15) x TiltMult (1.50..2.50) on Champ #1 Dual (Don24 + Don48+Tilt)
    sms = [0.95, 1.00, 1.05, 1.10, 1.15]
    tms = [1.50, 1.75, 2.00, 2.25, 2.50]
    cfgs3 = [PlateauCfg(24, 0, 1, 48, 1, 0, sm, 0.60, tm) for sm in sms for tm in tms]
    a3 = (PlateauCfg * len(cfgs3))(*cfgs3)
    r3 = (PlateauRes * len(cfgs3))()
    lib.run_plateau_batch(a3, r3, len(cfgs3))
    ok3 = sum(1 for x in r3 if x.blown == 0 and x.cagr > 0)
    print(f"\nGrid 3 [Champ #1 StepMult x TiltMult]: Survived & Profitable = {ok3}/{len(cfgs3)} ({100*ok3/len(cfgs3):.1f}%)")
    print("SM \\ Tilt | " + " | ".join(f"{tm:5.2f}" for tm in tms))
    idx = 0
    for sm in sms:
        row_s = []
        for tm in tms:
            x = r3[idx]; idx += 1
            out["plateau_sm_tilt"].append(dict(sm=sm, tm=tm, blown=x.blown, cagr=round(x.cagr, 2), dd=round(x.m1_dd, 1), cal=round(x.calmar, 2), sh=round(x.sharpe, 2)))
            row_s.append("BLOWN" if x.blown else f"{x.cagr:+4.1f}%")
        print(f" {sm:4.2f}     | " + " | ".join(row_s), flush=True)

    # =========================================================================
    # FRONTIER 3: DXY MACRO REGIME COMPASS + 11TH ASSET + MASTER CURVES & YEARLY TABLES
    # =========================================================================
    print("\n================================================================================================================")
    print("FRONTIER 3 & 2B: DXY MACRO COMPASS + 11TH ASSET + EXACT YEAR-BY-YEAR (2017-2026) MASTER CURVES")
    print("================================================================================================================", flush=True)

    STD_FILES = [
        (0, xau_bin),
        (1, os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin")),
        (2, os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin")),
        (3, os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin")),
        (4, os.path.join(CROSS_DIR, "EURUSD_m1_prepped.bin")),
        (5, os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin")),
        (7, os.path.join(CROSS_DIR, "NZDUSD_m1_prepped.bin")),
        (8, os.path.join(CROSS_DIR, "DOLLARIDXUSD_m1_prepped.bin")),
    ]
    for slot, path in STD_FILES:
        assert lib.load_multi_s17(slot, path.encode("utf-8"), 1.0) == 0

    buf_ts = (ctypes.c_int64 * 5000)()
    buf_live = (ctypes.c_double * 5000)()
    buf_vlt = (ctypes.c_double * 5000)()

    def run_m(engines, dxy_slot=-1, start_ts=1480291200, comp_unit=0.0, skim=0.0):
        arr = (MEng17 * MAX_E17)(*(list(engines) + [EMPTY17] * (MAX_E17 - len(engines))))
        cfg = MPortCfg17(len(engines), dxy_slot, 0, 0, start_ts, 10000.0, 500.0, 0.50, comp_unit, 25.0, skim, arr)
        res = MPortRes17()
        lib.run_multi_s17(ctypes.byref(cfg), ctypes.byref(res), buf_ts, buf_live, buf_vlt, 5000)
        n = res.n_daily
        ts_a = np.array(buf_ts[:n], dtype=np.int64)
        lv_a = np.array(buf_live[:n], dtype=np.float64)
        vl_a = np.array(buf_vlt[:n], dtype=np.float64)
        return {k: getattr(res, k) for k, _ in MPortRes17._fields_}, ts_a, lv_a, vl_a

    # Core Standard Engines
    e_d24 = mk17(asset_slot=0, anchor_mode=1, step_from_channel=1)
    e_d48t = mk17(asset_slot=0, anchor_mode=3, step_from_channel=1, tilt_mode=1, tilt_lot_mult=2.0)
    e_d48_dxy = mk17(asset_slot=0, anchor_mode=3, step_from_channel=1, tilt_mode=2, dxy_sign=-1, tilt_lot_mult=2.0)
    e_aw90 = mk17(asset_slot=0, anchor_mode=0, step_from_channel=0, step_val=0.90)
    e_wti = mk17(asset_slot=1, anchor_mode=0, first_half=1, step_val=0.90, lot_mult=2.5, target_val=1.10, contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025, swap_long=0.04, swap_short=0.01)
    e_brt = mk17(asset_slot=2, anchor_mode=0, first_half=0, step_val=0.90, step_mult=1.2, lot_mult=2.5, target_val=0.60, contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025, swap_long=0.04, swap_short=0.01)
    e_jpy = mk17(asset_slot=3, anchor_mode=0, first_half=0, is_jpy_quote=1, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03, contract_size=100000.0, min_step_floor=0.05, slippage_entry=0.02, slippage_close=0.01, swap_long=0.02, swap_short=0.02)
    e_jpy_dxy = mk17(asset_slot=3, anchor_mode=0, first_half=0, is_jpy_quote=1, tilt_mode=2, dxy_sign=1, tilt_lot_mult=2.0, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03, contract_size=100000.0, min_step_floor=0.05, slippage_entry=0.02, slippage_close=0.01, swap_long=0.02, swap_short=0.02)
    e_gbp = mk17(asset_slot=5, anchor_mode=3, step_from_channel=1, lot_mult=2.5, base_lot=0.03, contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00020, slippage_close=0.00010, swap_long=0.02, swap_short=0.02)
    e_nzd = mk17(asset_slot=7, anchor_mode=3, step_from_channel=1, lot_mult=2.0, base_lot=0.04, contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00018, slippage_close=0.00009, swap_long=0.02, swap_short=0.02)
    e_dxy_grid = mk17(asset_slot=8, anchor_mode=3, step_from_channel=1, lot_mult=2.0, base_lot=0.01, contract_size=1000.0, min_step_floor=0.05, slippage_entry=0.03, slippage_close=0.015, swap_long=0.02, swap_short=0.02)
    e_dxy_cta = mk17(asset_slot=8, engine_type=1, contract_size=1000.0, min_step_floor=0.05, slippage_entry=0.03, slippage_close=0.015, swap_long=0.02, swap_short=0.02, cta_risk_pct=0.01, cta_sl_atr=3.0)

    cta5 = [
        mk17(asset_slot=0, engine_type=1, cta_risk_pct=0.01, cta_sl_atr=3.0),
        mk17(asset_slot=1, engine_type=1, contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025, swap_long=0.04, swap_short=0.01, cta_risk_pct=0.01, cta_sl_atr=3.0),
        mk17(asset_slot=2, engine_type=1, contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025, swap_long=0.04, swap_short=0.01, cta_risk_pct=0.01, cta_sl_atr=3.0),
        mk17(asset_slot=3, engine_type=1, is_jpy_quote=1, contract_size=100000.0, min_step_floor=0.05, slippage_entry=0.02, slippage_close=0.01, swap_long=0.02, swap_short=0.02, cta_risk_pct=0.01, cta_sl_atr=3.0),
        mk17(asset_slot=4, engine_type=1, contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00015, slippage_close=0.00008, swap_long=0.02, swap_short=0.02, cta_risk_pct=0.01, cta_sl_atr=3.0),
    ]

    # --- DXY MACRO COMPASS & 11TH ASSET BENCHMARK (Start 2018-01-01 when DXY is live!) ---
    t_dxy = 1514764800  # 2018-01-01
    print("\n--- DXY Macro Regime Compass & 11th Asset Benchmark (2018-01-01 .. 2026-11) ---")
    dxy_cases = [
        ("XAU Dual (Self EMA20 Tilt Baseline)", [e_d24, e_d48t], -1, 0.0),
        ("XAU Dual (DXY Macro Compass Tilt!)",  [e_d24, e_d48_dxy], 8, 0.0),
        ("DXY Solo (Don48h StopGridHedge)",     [e_dxy_grid], -1, 0.0),
        ("DXY Solo (CTA 20D Trail 3.0 ATR)",    [e_dxy_cta], -1, 0.0),
        ("6-Eng Static 1x (Self EMA20 Base)",   [e_d24, e_d48t, e_aw90, e_wti, e_brt, e_jpy], -1, 0.0),
        ("6-Eng Static 1x (DXY Compass XAU+JPY)", [e_d24, e_d48_dxy, e_aw90, e_wti, e_brt, e_jpy_dxy], 8, 0.0),
        ("6-Eng Comp 1.0x + CTA-5 (Base)",      [e_d24, e_d48t, e_aw90, e_wti, e_brt, e_jpy] + cta5, -1, 10000.0),
        ("6-Eng Comp 1.0x + CTA-6 (+DXY CTA!)", [e_d24, e_d48t, e_aw90, e_wti, e_brt, e_jpy] + cta5 + [e_dxy_cta], -1, 10000.0),
        ("8-Eng SUPER Static 1x (Base 2018+)",  [e_d24, e_d48t, e_aw90, e_wti, e_brt, e_jpy, e_gbp, e_nzd], -1, 0.0),
        ("9-Eng SUPER (+DXY Don48h 11th Asset)",[e_d24, e_d48t, e_aw90, e_wti, e_brt, e_jpy, e_gbp, e_nzd, e_dxy_grid], -1, 0.0),
    ]
    for lbl, engs, ds, cu in dxy_cases:
        r, _, _, _ = run_m(engs, dxy_slot=ds, start_ts=t_dxy, comp_unit=cu)
        st = "BLOWN" if r["blown"] else "OK   "
        print(f"  {lbl:42s} | {st} | Tot=${r['total_wealth']:8.0f} | CAGR={r['cagr']:+6.2f}% | M1DD={r['m1_dd']:5.1f}% | Cal={r['calmar']:5.2f} Sh={r['sharpe']:4.2f}", flush=True)
        out["dxy_tests"].append(dict(label=lbl, **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()}))

    # --- EXACT MASTER CURVES & YEAR-BY-YEAR (2017-2026) FOR DASHBOARD V2 ---
    print("\n--- Exact Year-by-Year (2017-2026) Master Portfolios (Standard $10,000, True M1) ---")
    P6 = [e_d24, e_d48t, e_aw90, e_wti, e_brt, e_jpy]
    P8 = [e_d24, e_d48t, e_aw90, e_wti, e_brt, e_jpy, e_gbp, e_nzd]
    std_master = [
        ("std_xau_dual_1x",    "XAU Dual Champ #1 (Static 1x)",          [e_d24, e_d48t], 0.0, 0.0),
        ("std_xau_dual_c2",    "XAU Dual Champ #1 (Comp 2.0x)",          [e_d24, e_d48t], 5000.0, 0.0),
        ("std_8eng_static",    "8-Eng SUPER (Static 1x)",                P8, 0.0, 0.0),
        ("std_8eng_c1",        "8-Eng SUPER (Comp 1.0x)",                P8, 10000.0, 0.0),
        ("std_6eng_c1",        "6-Eng (Comp 1.0x)",                      P6, 10000.0, 0.0),
        ("std_6eng_c1_cta",    "HYBRID 6-Eng Comp 1.0x + CTA-5 (1%)",    P6 + cta5, 10000.0, 0.0),
        ("std_6eng_c15",       "6-Eng (Comp 1.5x — Max Profit)",         P6, 6667.0, 0.0),
        ("std_6eng_c15_vlt30", "6-Eng (Comp 1.5x + Vault 30%)",          P6, 6667.0, 0.30),
    ]
    for key, lbl, engs, cu, sk in std_master:
        r, tsa, lva, vla = run_m(engs, comp_unit=cu, skim=sk)
        packed = pack_yearly_and_weekly(tsa, lva, vla, 10000.0, 1.0)
        packed["summary"] = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()}
        packed["label"] = lbl
        packed["is_cent"] = False
        out["master_curves"][key] = packed
        yr_str = " ".join(f"{yr}:{v['ret']:+5.1f}%" for yr, v in packed["yearly"].items())
        pos_y = sum(1 for v in packed["yearly"].values() if v["ret"] > 0)
        print(f"  {lbl:34s} | Tot=${r['total_wealth']:7.0f} DD={r['m1_dd']:4.1f}% Sh={r['sharpe']:.2f} (+Y={pos_y}/{len(packed['yearly'])}) | {yr_str}", flush=True)

    # Cent $100 Rocket Lab Curves (Sp=2.0x, $0 Comm, Swap-Free Gold)
    print("\n--- Exact Year-by-Year (2017-2026) Cent $100 Rocket Lab (True M1, Sp=2.0x) ---")
    assert lib.load_multi_s17(0, xau_bin.encode("utf-8"), 2.0) == 0
    assert lib.load_multi_s17(3, os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin").encode("utf-8"), 2.0) == 0
    c_d24 = mk17(asset_slot=0, anchor_mode=1, step_from_channel=1, comm_per_lot=0.0, swap_long=0.0, swap_short=0.0, slippage_entry=0.15, slippage_close=0.08)
    c_d48t = mk17(asset_slot=0, anchor_mode=3, step_from_channel=1, tilt_mode=1, tilt_lot_mult=2.0, comm_per_lot=0.0, swap_long=0.0, swap_short=0.0, slippage_entry=0.15, slippage_close=0.08)
    c_jpy = mk17(asset_slot=3, anchor_mode=0, first_half=0, is_jpy_quote=1, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03, contract_size=100000.0, min_step_floor=0.05, comm_per_lot=0.0, slippage_entry=0.015, slippage_close=0.008, swap_long=0.02, swap_short=0.02)

    cent_master = [
        ("cent_xau_1x",        "Cent $100: XAUc Dual (Static 1x)",            [c_d24, c_d48t], 0.0, 0.0),
        ("cent_xau_c2",        "Cent $100: XAUc Dual (Comp 2.0x)",            [c_d24, c_d48t], 5000.0, 0.0),
        ("cent_xau_c2_vlt30",  "Cent $100: XAUc Dual (Comp 2.0x + Vault 30%)",[c_d24, c_d48t], 5000.0, 0.30),
        ("cent_3eng_c2_vlt30", "Cent $100: 3-Eng XAUc+JPYc (Comp 2x+Vlt30%)", [c_d24, c_d48t, c_jpy], 5000.0, 0.30),
    ]
    for key, lbl, engs, cu, sk in cent_master:
        r, tsa, lva, vla = run_m(engs, comp_unit=cu, skim=sk)
        packed = pack_yearly_and_weekly(tsa, lva, vla, 10000.0, 100.0)
        packed["summary"] = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()}
        packed["label"] = lbl
        packed["is_cent"] = True
        out["master_curves"][key] = packed
        yr_str = " ".join(f"{yr}:{v['ret']:+5.1f}%" for yr, v in packed["yearly"].items())
        pos_y = sum(1 for v in packed["yearly"].values() if v["ret"] > 0)
        print(f"  {lbl:42s} | Tot=${r['total_wealth']/100:6.2f} DD={r['m1_dd']:4.1f}% Sh={r['sharpe']:.2f} (+Y={pos_y}/{len(packed['yearly'])}) | {yr_str}", flush=True)

    out_path = os.path.join(RESULTS_DIR, "stage17bc_plateau_dxy_curves.json")
    with open(out_path, "w") as f:
        json.dump(out, f)
    print(f"\nSaved Stage 17BC results & Master v2 curves to {out_path} in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
