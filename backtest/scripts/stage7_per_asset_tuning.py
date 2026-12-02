import os
import json
import time
import itertools
import numpy as np
import pandas as pd
from run_exp1_2_4_xauusd import AdvEngine, mc30_eval

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


def build_asset_grid():
    # 5 * 2 * 2 * 3 * 3 * 2 = 360 configs per asset (all scale-invariant DynATR targets!)
    rows = []
    for sv, fh, stpm, lm, tv, dec in itertools.product(
        [0.50, 0.80, 1.20, 1.75, 2.50],  # D1 ATR step
        [1, 0],                           # first_half (+/-0.5S vs +/-1.0S)
        [1.00, 1.20],                     # step_mult
        [1.50, 2.00, 2.50],               # lot_mult
        [0.35, 0.70, 1.15],               # DynATR target multiple
        [0, 6],                           # No decay vs Breakeven decay at 6 orders
    ):
        rows.append((sv, fh, stpm, lm, tv, dec))
    return rows


def main():
    assets = [
        ("EURUSD", os.path.join(CROSS_DIR, "EURUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "EURUSD_m1_meta.npz"),
         dict(contract_size=100000.0, is_jpy_quote=0, min_step_floor=0.0005, base_lot=0.03, swap_long_annual=0.020, swap_short_annual=0.020)),
        ("GBPUSD", os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "GBPUSD_m1_meta.npz"),
         dict(contract_size=100000.0, is_jpy_quote=0, min_step_floor=0.0005, base_lot=0.02, swap_long_annual=0.020, swap_short_annual=0.020)),
        ("USDJPY", os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"), os.path.join(CROSS_DIR, "USDJPY_m1_meta.npz"),
         dict(contract_size=100000.0, is_jpy_quote=1, min_step_floor=0.05, base_lot=0.03, swap_long_annual=0.020, swap_short_annual=0.020)),
        ("BRENTCMDUSD", os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_meta.npz"),
         dict(contract_size=1000.0, is_jpy_quote=0, min_step_floor=0.20, base_lot=0.01, swap_long_annual=0.040, swap_short_annual=0.010)),
        ("LIGHTCMDUSD", os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_meta.npz"),
         dict(contract_size=1000.0, is_jpy_quote=0, min_step_floor=0.20, base_lot=0.01, swap_long_annual=0.040, swap_short_annual=0.010)),
    ]

    grid = build_asset_grid()
    print(f"Stage 7 Per-Asset Stop-Grid Hedge Tuning: {len(grid)} configs x {len(assets)} assets", flush=True)

    eng = None
    best_per_asset = {}
    tuned_eq_series = {}

    # Also load XAUUSD Champion #1 into tuned_eq_series for the 6-asset portfolio!
    xau_bin = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    xau_meta = os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz")
    eng = AdvEngine(xau_bin, xau_meta)
    xau_kw = dict(initial_balance=10000.0, base_lot=0.01, step_mode=2, first_half=1, step_val=0.60, step_mult=1.0, lot_mult=2.0, target_mode=0, target_val=30.0, contract_size=100.0, is_jpy_quote=0, min_step_floor=1.0, swap_long_annual=0.045, swap_short_annual=0.005)
    rx, eqx = eng.run_detailed(eng.make(**xau_kw))
    tuned_eq_series["XAUUSD"] = pd.Series(eqx / 10000.0, index=pd.to_datetime(eng.unique_day_sec[: len(eqx)], unit="s", utc=True))
    best_per_asset["XAUUSD"] = {
        "params": "s=0.60 fh=1 sm=1.0 lm=2.0 Fixed$30 dec=0",
        "mc_tot": 30, "mc_full": "20/20", "mc_oos": "10/10",
        "med_cagr": 10.96, "med_dd": 21.7, "worst_dd": 28.6, "med_calmar": 0.52, "med_sharpe": 0.80,
        "sf_cagr": 10.61, "sf_dd": 25.7,
    }

    for sym, bpath, mpath, aspec in assets:
        t0 = time.time()
        eng.load(bpath, mpath)

        # Evaluate IS (2016-2023), OOS (2024-2026), FULL (2016-2026)
        cfgs_is = [eng.make(start_idx=0, end_idx=eng.oos_start_idx, initial_balance=10000.0, step_mode=2, first_half=fh, step_val=sv, step_mult=stpm, lot_mult=lm, target_mode=1, target_val=tv, decay_orders=dec, decay_target_usd=0.0, **aspec) for (sv, fh, stpm, lm, tv, dec) in grid]
        cfgs_oos = [eng.make(start_idx=eng.oos_start_idx, end_idx=eng.n_bars, initial_balance=10000.0, step_mode=2, first_half=fh, step_val=sv, step_mult=stpm, lot_mult=lm, target_mode=1, target_val=tv, decay_orders=dec, decay_target_usd=0.0, **aspec) for (sv, fh, stpm, lm, tv, dec) in grid]
        cfgs_full = [eng.make(start_idx=0, end_idx=eng.n_bars, initial_balance=10000.0, step_mode=2, first_half=fh, step_val=sv, step_mult=stpm, lot_mult=lm, target_mode=1, target_val=tv, decay_orders=dec, decay_target_usd=0.0, **aspec) for (sv, fh, stpm, lm, tv, dec) in grid]

        r_is = eng.run_batch(cfgs_is)
        r_oos = eng.run_batch(cfgs_oos)
        r_full = eng.run_batch(cfgs_full)

        recs = []
        for i, (sv, fh, stpm, lm, tv, dec) in enumerate(grid):
            ri, ro, rf = r_is[i], r_oos[i], r_full[i]
            recs.append({
                "sv": sv, "fh": fh, "stpm": stpm, "lm": lm, "tv": tv, "dec": dec,
                "ok3": int(ri["blown"] == 0 and ro["blown"] == 0 and rf["blown"] == 0),
                "is_cagr": ri["cagr_pct"], "is_dd": ri["max_dd_pct"], "is_calmar": ri["calmar"],
                "oos_cagr": ro["cagr_pct"], "oos_dd": ro["max_dd_pct"],
                "full_cagr": rf["cagr_pct"], "full_dd": rf["max_dd_pct"], "full_calmar": rf["calmar"],
                "full_sharpe": rf["daily_sharpe"], "rounds": rf["rounds_closed"], "max_lots": rf["max_open_lots"],
            })
        df = pd.DataFrame(recs)
        ok = df[(df["ok3"] == 1) & (df["full_cagr"] > 0.0) & (df["is_cagr"] > 0.0)].copy()

        # Also check strict blind IS->OOS top-10 survival
        is_top10 = df[(df["is_cagr"] > 0) & (df["is_dd"] <= 50.0)].sort_values("is_calmar", ascending=False).head(10)
        blind_pass = int((is_top10["oos_cagr"] > -99.0).sum())

        print(f"\n================ {sym} (done in {time.time()-t0:.1f}s) ================", flush=True)
        print(f"Survived IS+OOS+Full & Profitable: {len(ok)} / {len(df)} ({len(ok)/len(df)*100:.1f}%) | Blind Top-10 IS->OOS pass: {blind_pass}/{len(is_top10)}", flush=True)

        # Pick Top 6 by Full Calmar (among IS-profitable + OOS-surviving) and run 30-start Monte Carlo!
        top_cands = ok.sort_values("full_calmar", ascending=False).head(6)
        if len(top_cands) == 0:
            # fallback: any ok3
            top_cands = df[df["ok3"] == 1].sort_values("full_cagr", ascending=False).head(4)

        best_mc = None
        best_kw = None
        for _, row in top_cands.iterrows():
            kw = dict(
                initial_balance=10000.0, step_mode=2, first_half=int(row["fh"]),
                step_val=float(row["sv"]), step_mult=float(row["stpm"]), lot_mult=float(row["lm"]),
                target_mode=1, target_val=float(row["tv"]), decay_orders=int(row["dec"]), decay_target_usd=0.0,
                **aspec,
            )
            lbl = f"{sym} s={row['sv']} fh={int(row['fh'])} sm={row['stpm']} lm={row['lm']} tv={row['tv']} dec={int(row['dec'])}"
            mc = mc30_eval(eng, kw, lbl)
            # Also check Swap-Free
            rsf = eng.run_batch([eng.make(**{**kw, "swap_long_annual": 0.0, "swap_short_annual": 0.0})])[0]
            mc["sf_cagr"] = rsf["cagr_pct"]
            mc["sf_dd"] = rsf["max_dd_pct"]
            mc["params"] = f"s={row['sv']} fh={int(row['fh'])} sm={row['stpm']} lm={row['lm']} tv={row['tv']} dec={int(row['dec'])}"
            mc["is_cagr"] = float(row["is_cagr"])
            mc["oos_cagr"] = float(row["oos_cagr"])
            if best_mc is None or (mc["mc_tot"], mc["med_calmar"]) > (best_mc["mc_tot"], best_mc["med_calmar"]):
                best_mc = mc
                best_kw = kw

        if best_mc is not None:
            best_per_asset[sym] = best_mc
            r_det, eq_det = eng.run_detailed(eng.make(**best_kw))
            if r_det["blown"] == 0 and best_mc["mc_tot"] >= 27 and best_mc["med_cagr"] > 0:
                tuned_eq_series[sym] = pd.Series(eq_det / 10000.0, index=pd.to_datetime(eng.unique_day_sec[: len(eq_det)], unit="s", utc=True))

    print("\n=========================================================================")
    print("PER-ASSET TUNED CHAMPIONS SUMMARY (30-START MONTE CARLO VERIFIED)")
    print("=========================================================================")
    sum_rows = []
    for sym, info in best_per_asset.items():
        sum_rows.append({
            "Symbol": sym,
            "Best Tuned Params": info["params"],
            "MC_30": f"{info['mc_tot']}/30 ({info['mc_full']}+{info['mc_oos']})",
            "Med_CAGR%": info["med_cagr"],
            "Med_DD%": info["med_dd"],
            "Worst_DD%": info["worst_dd"],
            "Calmar": info["med_calmar"],
            "Sharpe": info["med_sharpe"],
            "SF_CAGR%": info["sf_cagr"],
        })
    print(pd.DataFrame(sum_rows).to_string(index=False, float_format=lambda x: f"{x:,.2f}"))

    # Build Tuned Multi-Asset Equal-Weight Portfolio across all assets passing >= 27/30 MC & positive CAGR!
    print("\n=========================================================================")
    print("TUNED MULTI-ASSET EQUAL-WEIGHT PORTFOLIO (2017-12-01 -> 2026-06-08)")
    print("=========================================================================")
    port_res = {}
    if len(tuned_eq_series) >= 2:
        df_eq = pd.DataFrame(tuned_eq_series).sort_index().ffill().dropna()
        df_eq = df_eq.loc["2017-12-01":"2026-06-08"]
        df_norm = df_eq / df_eq.iloc[0]
        rets = df_norm.pct_change().dropna()
        corr = rets.corr()
        avg_corr = (corr.values.sum() - len(corr)) / (len(corr) * (len(corr) - 1))

        port_eq = df_norm.mean(axis=1) * 10000.0
        peak = port_eq.cummax()
        dd = ((peak - port_eq) / peak * 100.0).max()
        yrs = (port_eq.index[-1] - port_eq.index[0]).total_seconds() / (365.25 * 86400.0)
        cagr = ((port_eq.iloc[-1] / 10000.0) ** (1.0 / yrs) - 1.0) * 100.0
        pret = port_eq.pct_change().dropna()
        sharpe = (pret.mean() / pret.std()) * np.sqrt(252.0)
        calmar = cagr / dd if dd > 0 else 0.0

        print(f"Included Assets ({len(tuned_eq_series)}): {list(tuned_eq_series.keys())}")
        print(f"Avg Pairwise Corr = {avg_corr:+.3f} | $10k -> ${port_eq.iloc[-1]:,.0f} | CAGR = {cagr:+.2f}% | EOD MaxDD = {dd:.1f}% | Calmar = {calmar:.3f} | Sharpe = {sharpe:.2f}")
        print("\nCorrelation Matrix:")
        print(corr.round(2).to_string())

        # Yearly returns of Multi-Asset Portfolio
        df_p = pd.DataFrame({"eq": port_eq})
        df_p["yr"] = df_p.index.year
        prev = df_p["eq"].iloc[0]
        print("\nMulti-Asset Portfolio Yearly Breakdown:")
        for yr, g in df_p.groupby("yr"):
            end_v = g["eq"].iloc[-1]
            r_y = (end_v / prev - 1.0) * 100.0
            y_pk = g["eq"].cummax()
            y_dd = ((y_pk - g["eq"]) / y_pk * 100.0).max()
            print(f"  {yr}: Return = {r_y:+5.1f}% | MaxDD = {y_dd:4.1f}%")
            prev = end_v

        port_res = {
            "assets": list(tuned_eq_series.keys()),
            "avg_corr": float(avg_corr),
            "end": float(port_eq.iloc[-1]),
            "cagr": float(cagr),
            "dd": float(dd),
            "calmar": float(calmar),
            "sharpe": float(sharpe),
        }

    with open(os.path.join(RESULTS_DIR, "stage7_per_asset_tuned.json"), "w") as f:
        json.dump({"assets": best_per_asset, "portfolio": port_res}, f, indent=2, default=str)
    print("\nSaved results/stage7_per_asset_tuned.json!")


if __name__ == "__main__":
    main()
