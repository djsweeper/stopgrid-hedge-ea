import json
import os
import time
import numpy as np
import pandas as pd
from run_stage13_suite import Stage13Engine, EngSpec, mk_eng, mc20_eval, BASE_DIR, CROSS_DIR, RESULTS_DIR


def clone_e(base_e, **chg):
    d = {f[0]: getattr(base_e, f[0]) for f in EngSpec._fields_}
    d.update(chg)
    return EngSpec(**d)


def main():
    t0 = time.time()
    eng = Stage13Engine()
    xau_bin = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    xau_meta = os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz")

    CENT = dict(comm_per_lot=0.0, swap_long_annual=0.0, swap_short_annual=0.0, slippage_entry=0.15, slippage_close=0.08)
    REGIMES = [
        ("BULL_0x", 0, 1.0, dict(slippage_entry=0.0, slippage_close=0.0)),
        ("BULL_1x", 0, 1.0, dict(slippage_entry=0.25, slippage_close=0.12)),
        ("BEAR_1x", 1, 1.0, dict(slippage_entry=0.25, slippage_close=0.12)),
        ("CENT_1x", 0, 1.0, CENT),
        ("CENT_2x", 0, 2.0, CENT),
        ("CENT_2.5", 0, 2.5, CENT),
    ]

    e_aw90 = mk_eng(anchor_mode=0, step_from_channel=0, step_val=0.90, step_mult=1.0)
    e_d24_10 = mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.0)
    e_d24_11 = mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.1)
    e_d36_10 = mk_eng(anchor_mode=3, step_from_channel=1, step_mult=1.0)
    e_d48_10 = mk_eng(anchor_mode=4, step_from_channel=1, step_mult=1.0)
    e_d48_11 = mk_eng(anchor_mode=4, step_from_channel=1, step_mult=1.1)
    e_d24_t2 = clone_e(e_d24_10, tilt_mode=1, tilt_lot_mult=2.0)
    e_d36_t2 = clone_e(e_d36_10, tilt_mode=1, tilt_lot_mult=2.0)
    e_d48_t2 = clone_e(e_d48_10, tilt_mode=1, tilt_lot_mult=2.0)

    candidates = [
        ("Solo: Don48h(1.0) + Tilt2x", e_d48_t2, None),
        ("Solo: Don48h(1.1) UltraSafe", e_d48_11, None),
        ("Dual: Don36h(1.0) + Don48h(1.0)", e_d36_10, e_d48_10),
        ("Dual: Don24h(1.0) + Don48h(1.0)", e_d24_10, e_d48_10),
        ("Dual: Don24h(1.1) + Don48h(1.1)", e_d24_11, e_d48_11),
        ("Dual: Don36h + Don48h+Tilt2x", e_d36_10, e_d48_t2),
        ("Dual: Don24h + Don48h+Tilt2x", e_d24_10, e_d48_t2),
        ("Dual: Don36h+Tilt2x + Don48h+Tilt2x", e_d36_t2, e_d48_t2),
        ("Dual: Don24h+Tilt2x + Don48h+Tilt2x", e_d24_t2, e_d48_t2),
    ]

    out = {"14a_scorecard": {}, "14b_portfolios": {}, "curves": {}, "bear_curves": {}}
    for clbl, _, _ in candidates:
        out["14a_scorecard"][clbl] = {}

    print("========================================================================================================")
    print("EXP 14A: ULTIMATE DUAL-STRUCTURE + TRENDFIRST 2x COMBOS ACROSS ALL 6 REGIMES (120 RUNS EACH!)")
    print("========================================================================================================", flush=True)

    for rlbl, mb, spm, env in REGIMES:
        eng.load(xau_bin, xau_meta, mb, spm)
        print(f"\n--- Regime: {rlbl} (medSp=${eng.med_spread:.3f}) ---")
        for clbl, e0, e1 in candidates:
            out["14a_scorecard"][clbl][rlbl] = mc20_eval(eng, e0, e1, env, f"[{rlbl:8s}] {clbl}")

    print("\n>>> 14A GRAND 120-RUN SCORECARD <<<")
    summary_rows = []
    for clbl, _, _ in candidates:
        rm = out["14a_scorecard"][clbl]
        tot_mc = sum(v["mc_tot"] for v in rm.values())
        b1 = rm["BULL_1x"]
        br = rm["BEAR_1x"]
        c2 = rm["CENT_2x"]
        c25 = rm["CENT_2.5"]
        print(
            f"  {clbl:36s} | {tot_mc:3d}/120 | BULL1x: {b1['med_cagr']:+5.2f}% DD {b1['med_dd']:4.1f}% Sh {b1['med_sh']:.2f} | "
            f"BEAR: {br['med_cagr']:+5.2f}% DD {br['med_dd']:4.1f}% | CENT2x: {c2['med_cagr']:+5.2f}% DD {c2['med_dd']:4.1f}% Sh {c2['med_sh']:.2f} | C2.5: {c25['mc_tot']:2d}/20",
            flush=True,
        )
        summary_rows.append({
            "name": clbl, "tot_mc": tot_mc,
            "bull_cagr": b1["med_cagr"], "bull_dd": b1["med_dd"], "bull_cal": b1["med_cal"], "bull_sh": b1["med_sh"],
            "bear_cagr": br["med_cagr"], "bear_dd": br["med_dd"], "bear_mc": br["mc_tot"],
            "c2_cagr": c2["med_cagr"], "c2_dd": c2["med_dd"], "c2_cal": c2["med_cal"], "c2_sh": c2["med_sh"],
            "c25_mc": c25["mc_tot"], "c25_dd": c25["med_dd"],
        })
    out["14a_summary"] = summary_rows

    # =========================================================================
    # EXP 14B: UPGRADED MULTI-ASSET STANDARD ($10k) & CENT ($100) PORTFOLIOS + CURVES
    # =========================================================================
    print("\n========================================================================================================")
    print("EXP 14B: UPGRADED 5-ENGINE & 6-ENGINE STANDARD ($10k) & CENT ($100) PORTFOLIOS")
    print("========================================================================================================", flush=True)

    def get_dp(bp, mp, e0, e1, env, mb=0, spm=1.0):
        eng.load(bp, mp, mb, spm)
        r, eq = eng.run_detailed(eng.make(e0, e1, **env))
        dates = pd.to_datetime(eng.unique_day_sec[:len(eq)], unit="s", utc=True).normalize()
        s = pd.Series(eq, index=dates)
        return r, s, s.diff().fillna(s.iloc[0] - env.get("initial_balance", 10000.0))

    STD1 = dict(slippage_entry=0.25, slippage_close=0.12)
    _, eq_xau_old, dp_xau_old = get_dp(xau_bin, xau_meta, e_aw90, None, STD1, 0, 1.0)
    _, eq_xau_d48t, dp_xau_d48t = get_dp(xau_bin, xau_meta, e_d48_t2, None, STD1, 0, 1.0)
    _, eq_xau_d24_48t, dp_xau_d24_48t = get_dp(xau_bin, xau_meta, e_d24_10, e_d48_t2, STD1, 0, 1.0)
    _, eq_xau_d36_48t, dp_xau_d36_48t = get_dp(xau_bin, xau_meta, e_d36_10, e_d48_t2, STD1, 0, 1.0)
    _, eq_xau_d48_11, dp_xau_d48_11 = get_dp(xau_bin, xau_meta, e_d48_11, None, STD1, 0, 1.0)

    # Bear curves for Dashboard comparison!
    _, eq_bear_aw90, _ = get_dp(xau_bin, xau_meta, e_aw90, None, STD1, 1, 1.0)
    _, eq_bear_d24, _ = get_dp(xau_bin, xau_meta, e_d24_10, None, STD1, 1, 1.0)
    _, eq_bear_d48t, _ = get_dp(xau_bin, xau_meta, e_d48_t2, None, STD1, 1, 1.0)
    _, eq_bear_d24_48t, _ = get_dp(xau_bin, xau_meta, e_d24_10, e_d48_t2, STD1, 1, 1.0)

    _, _, dp_wti = get_dp(
        os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_meta.npz"),
        mk_eng(anchor_mode=0, step_from_channel=0, step_val=0.90, step_mult=1.0, lot_mult=2.5, target_val=1.10, base_lot=0.01), None,
        dict(contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025, swap_long_annual=0.04, swap_short_annual=0.01), 0, 1.0,
    )
    _, _, dp_brt = get_dp(
        os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_meta.npz"),
        mk_eng(anchor_mode=0, step_from_channel=0, first_half=0, step_val=0.90, step_mult=1.2, lot_mult=2.5, target_val=0.60, base_lot=0.01), None,
        dict(contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025, swap_long_annual=0.04, swap_short_annual=0.01), 0, 1.0,
    )
    _, _, dp_jpy = get_dp(
        os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"), os.path.join(CROSS_DIR, "USDJPY_m1_meta.npz"),
        mk_eng(anchor_mode=0, step_from_channel=0, first_half=0, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03), None,
        dict(contract_size=100000.0, is_jpy_quote=1, min_step_floor=0.05, slippage_entry=0.02, slippage_close=0.01, swap_long_annual=0.02, swap_short_annual=0.02), 0, 1.0,
    )

    # Cent Sp=2.0x streams
    _, eq_c_d48_11, dp_c_d48_11 = get_dp(xau_bin, xau_meta, e_d48_11, None, CENT, 0, 2.0)
    _, eq_c_d48t, dp_c_d48t = get_dp(xau_bin, xau_meta, e_d48_t2, None, CENT, 0, 2.0)
    _, eq_c_d24_48t, dp_c_d24_48t = get_dp(xau_bin, xau_meta, e_d24_10, e_d48_t2, CENT, 0, 2.0)
    _, eq_c_d36_48t, dp_c_d36_48t = get_dp(xau_bin, xau_meta, e_d36_10, e_d48_t2, CENT, 0, 2.0)
    _, _, dp_jpyc = get_dp(
        os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"), os.path.join(CROSS_DIR, "USDJPY_m1_meta.npz"),
        mk_eng(anchor_mode=0, step_from_channel=0, first_half=0, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03), None,
        dict(contract_size=100000.0, is_jpy_quote=1, min_step_floor=0.05, comm_per_lot=0.0, slippage_entry=0.015, slippage_close=0.008, swap_long_annual=0.02, swap_short_annual=0.02), 0, 2.0,
    )

    def pack_curve(eq_series, divisor=1.0):
        # Resample weekly (Fri) for lightweight, crisp interactive charting
        w = eq_series.resample("W-FRI").last().dropna()
        pk = w.cummax()
        dd = -((pk - w) / pk * 100.0)
        yr_end = eq_series.resample("YE").last()
        yr_ret = {}
        prev = 10000.0
        for dt, val in yr_end.items():
            if dt.year >= 2017:
                yr_ret[str(dt.year)] = round((val / prev - 1.0) * 100.0, 2)
            prev = val
        return {
            "dates": [d.strftime("%Y-%m-%d") for d in w.index],
            "eq": [round(float(v) / divisor, 2) for v in w.values],
            "dd": [round(float(v), 2) for v in dd.values],
            "yearly": yr_ret,
        }

    def eval_port(plbl, plist, scale=1.0, is_cent=False, save_key=None):
        df = pd.concat(plist, axis=1, sort=True).fillna(0.0)
        eq = 10000.0 + (df.sum(axis=1) * scale).cumsum()
        peak = eq.cummax()
        dd_p = float(((peak - eq) / peak * 100.0).max())
        dd_u = float((peak - eq).max()) / (100.0 if is_cent else 1.0)
        yrs = (eq.index[-1] - eq.index[0]).days / 365.25
        fin = float(eq.iloc[-1]) / (100.0 if is_cent else 1.0)
        cagr = ((eq.iloc[-1] / 10000.0) ** (1.0 / yrs) - 1.0) * 100.0 if eq.min() > 500.0 else -100.0
        cal = cagr / dd_p if dd_p > 0.01 and cagr > -99 else -99.0
        dr = eq.pct_change().dropna()
        sh = float((dr.mean() / dr.std()) * np.sqrt(252.0)) if dr.std() > 1e-12 else 0.0
        yr_end = eq.resample("YE").last()
        yr_r = yr_end.pct_change().dropna() * 100.0
        py = f"{int((yr_r > 0).sum())}/{len(yr_r)}"
        unit = f"$100->${fin:6.2f}" if is_cent else f"$10k->${fin:8.0f}"
        print(f"{plbl:58s} | {unit} | CAGR={cagr:+6.2f}% | DailyDD={dd_p:5.1f}% (-${dd_u:6.1f}) | Cal={cal:4.2f} | Sh={sh:4.2f} | +Yrs={py}", flush=True)
        out["14b_portfolios"][plbl] = {
            "final": round(fin, 2), "cagr": round(cagr, 2), "dd_pct": round(dd_p, 2),
            "dd_usd": round(dd_u, 2), "calmar": round(cal, 2), "sharpe": round(sh, 2),
            "pos_yrs": py, "is_cent": is_cent,
        }
        if save_key:
            out["curves"][save_key] = pack_curve(eq, 100.0 if is_cent else 1.0)

    print("\n--- Standard $10,000 Shared Portfolios (1x Real Slippage) ---")
    eval_port("OLD 4-Asset (Classic XAU + WTI + BRT + JPY) 1x", [dp_xau_old, dp_wti, dp_brt, dp_jpy], 1.0, False, "std_old4")
    eval_port("NEW 4-Asset (Don48h+Tilt2x XAU + WTI + BRT + JPY) 1x", [dp_xau_d48t, dp_wti, dp_brt, dp_jpy], 1.0, False, "std_new4")
    eval_port("NEW 5-Eng (Don24+Don48+T2 XAU + WTI + BRT + JPY) 1x", [dp_xau_d24_48t, dp_wti, dp_brt, dp_jpy], 1.0, False, "std_new5_2448")
    eval_port("NEW 5-Eng (Don36+Don48+T2 XAU + WTI + BRT + JPY) 1x", [dp_xau_d36_48t, dp_wti, dp_brt, dp_jpy], 1.0, False, "std_new5_3648")
    eval_port("NEW 6-Eng (Don24+Don48T2+AW90 + WTI + BRT + JPY) 1x", [dp_xau_d24_48t, dp_xau_old, dp_wti, dp_brt, dp_jpy], 1.0, False, "std_new6")
    eval_port("NEW 5-Eng (Don24+Don48+T2 XAU + WTI + BRT + JPY) 2x", [dp_xau_d24_48t, dp_wti, dp_brt, dp_jpy], 2.0, False, "std_new5_2x")
    eval_port("NEW 5-Eng (Don36+Don48+T2 XAU + WTI + BRT + JPY) 2x", [dp_xau_d36_48t, dp_wti, dp_brt, dp_jpy], 2.0, False, "std_new5_3648_2x")

    print("\n--- Cent $100 (10,000 USC, Sp=2.0x, $0 Comm, Swap-Free Gold) Portfolios ---")
    eval_port("Cent $100: Don48h(1.1) XAUc Solo (UltraSafe 7% DD)", [dp_c_d48_11], 1.0, True, "cent_d48_11")
    eval_port("Cent $100: Don48h+Tilt2x XAUc Solo", [dp_c_d48t], 1.0, True, "cent_d48t")
    eval_port("Cent $100: Dual(Don24+Don48T2) XAUc Solo", [dp_c_d24_48t], 1.0, True, "cent_d24_48t")
    eval_port("Cent $100: Don48h+Tilt2x XAUc + USDJPYc", [dp_c_d48t, dp_jpyc], 1.0, True, "cent_d48t_jpy")
    eval_port("Cent $100: Dual(Don24+Don48T2) XAUc + USDJPYc", [dp_c_d24_48t, dp_jpyc], 1.0, True, "cent_d24_48t_jpy")
    eval_port("Cent $100: Dual(Don36+Don48T2) XAUc + USDJPYc", [dp_c_d36_48t, dp_jpyc], 1.0, True, "cent_d36_48t_jpy")

    # Solo XAU Bull & Bear curves for Dashboard
    out["curves"]["xau_old"] = pack_curve(eq_xau_old, 1.0)
    out["curves"]["xau_d48_11"] = pack_curve(eq_xau_d48_11, 1.0)
    out["curves"]["xau_d48t"] = pack_curve(eq_xau_d48t, 1.0)
    out["curves"]["xau_d24_48t"] = pack_curve(eq_xau_d24_48t, 1.0)
    out["curves"]["xau_d36_48t"] = pack_curve(eq_xau_d36_48t, 1.0)

    out["bear_curves"]["bear_aw90"] = pack_curve(eq_bear_aw90, 1.0)
    out["bear_curves"]["bear_d24"] = pack_curve(eq_bear_d24, 1.0)
    out["bear_curves"]["bear_d48t"] = pack_curve(eq_bear_d48t, 1.0)
    out["bear_curves"]["bear_d24_48t"] = pack_curve(eq_bear_d24_48t, 1.0)

    out_path = os.path.join(RESULTS_DIR, "stage14_dashboard_data.json")
    with open(out_path, "w") as f:
        json.dump(out, f)
    print(f"\nSaved Stage 14 results & curves to {out_path} in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
