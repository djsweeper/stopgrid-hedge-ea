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
    rows = []
    for sv, fh, stpm, lm, tv, dec in itertools.product(
        [0.50, 0.80, 1.20, 1.75, 2.50],
        [1, 0],
        [1.00, 1.20],
        [1.50, 2.00, 2.50],
        [0.35, 0.70, 1.15],
        [0, 6],
    ):
        rows.append((sv, fh, stpm, lm, tv, dec))
    return rows


def eval_portfolio(name, eq_map):
    df_eq = pd.DataFrame(eq_map).sort_index().ffill().dropna()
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

    print(f"\n=== PORTFOLIO: {name} ({len(eq_map)} assets: {list(eq_map.keys())}) ===")
    print(f"Avg Pairwise Corr = {avg_corr:+.3f} | $10k -> ${port_eq.iloc[-1]:,.0f} | CAGR = {cagr:+.2f}% | EOD MaxDD = {dd:.1f}% | Calmar = {calmar:.3f} | Sharpe = {sharpe:.2f}")
    print("Correlation Matrix:")
    print(corr.round(2).to_string())

    df_p = pd.DataFrame({"eq": port_eq})
    df_p["yr"] = df_p.index.year
    prev = df_p["eq"].iloc[0]
    print("Yearly Returns:")
    for yr, g in df_p.groupby("yr"):
        end_v = g["eq"].iloc[-1]
        r_y = (end_v / prev - 1.0) * 100.0
        y_pk = g["eq"].cummax()
        y_dd = ((y_pk - g["eq"]) / y_pk * 100.0).max()
        print(f"  {yr}: {r_y:+5.1f}% (DD {y_dd:4.1f}%)")
        prev = end_v

    return {"name": name, "assets": list(eq_map.keys()), "avg_corr": float(avg_corr), "end": float(port_eq.iloc[-1]), "cagr": float(cagr), "dd": float(dd), "calmar": float(calmar), "sharpe": float(sharpe)}


def main():
    grid = build_asset_grid()
    eng = AdvEngine(os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"), os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz"))

    # 1. Tune remaining 2 oil assets (BRENTCMDUSD, LIGHTCMDUSD)
    oil_assets = [
        ("BRENTCMDUSD", os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_meta.npz"),
         dict(contract_size=1000.0, is_jpy_quote=0, min_step_floor=0.20, base_lot=0.01, swap_long_annual=0.040, swap_short_annual=0.010)),
        ("LIGHTCMDUSD", os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_meta.npz"),
         dict(contract_size=1000.0, is_jpy_quote=0, min_step_floor=0.20, base_lot=0.01, swap_long_annual=0.040, swap_short_annual=0.010)),
    ]

    oil_best_kw = {}
    oil_best_mc = {}

    for sym, bpath, mpath, aspec in oil_assets:
        t0 = time.time()
        eng.load(bpath, mpath)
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
                "oos_cagr": ro["cagr_pct"], "full_cagr": rf["cagr_pct"], "full_dd": rf["max_dd_pct"], "full_calmar": rf["calmar"],
            })
        df = pd.DataFrame(recs)
        ok = df[(df["ok3"] == 1) & (df["full_cagr"] > 0) & (df["is_cagr"] > 0)].copy()
        is_top10 = df[(df["is_cagr"] > 0) & (df["is_dd"] <= 50.0)].sort_values("is_calmar", ascending=False).head(10)
        blind_pass = int((is_top10["oos_cagr"] > -99.0).sum())
        print(f"\n================ {sym} (done in {time.time()-t0:.1f}s) ================", flush=True)
        print(f"Survived IS+OOS+Full & Profitable: {len(ok)} / {len(df)} ({len(ok)/len(df)*100:.1f}%) | Blind Top-10 IS->OOS pass: {blind_pass}/{len(is_top10)}", flush=True)

        best_mc = None
        best_kw = None
        for _, row in ok.sort_values("full_calmar", ascending=False).head(6).iterrows():
            kw = dict(initial_balance=10000.0, step_mode=2, first_half=int(row["fh"]), step_val=float(row["sv"]), step_mult=float(row["stpm"]), lot_mult=float(row["lm"]), target_mode=1, target_val=float(row["tv"]), decay_orders=int(row["dec"]), decay_target_usd=0.0, **aspec)
            lbl = f"{sym} s={row['sv']} fh={int(row['fh'])} sm={row['stpm']} lm={row['lm']} tv={row['tv']} dec={int(row['dec'])}"
            mc = mc30_eval(eng, kw, lbl)
            rsf = eng.run_batch([eng.make(**{**kw, "swap_long_annual": 0.0, "swap_short_annual": 0.0})])[0]
            mc["sf_cagr"] = rsf["cagr_pct"]
            mc["params"] = lbl.replace(f"{sym} ", "")
            if best_mc is None or (mc["mc_tot"], mc["med_calmar"]) > (best_mc["mc_tot"], best_mc["med_calmar"]):
                best_mc = mc
                best_kw = kw
        oil_best_kw[sym] = best_kw
        oil_best_mc[sym] = best_mc

    # 2. Collect detailed daily equity curves for ALL 6 Tuned Champions!
    champions = [
        ("XAUUSD", os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"), os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz"),
         dict(initial_balance=10000.0, base_lot=0.01, step_mode=2, first_half=1, step_val=0.60, step_mult=1.0, lot_mult=2.0, target_mode=0, target_val=30.0, decay_orders=0, contract_size=100.0, is_jpy_quote=0, min_step_floor=1.0, swap_long_annual=0.045, swap_short_annual=0.005)),
        ("EURUSD", os.path.join(CROSS_DIR, "EURUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "EURUSD_m1_meta.npz"),
         dict(initial_balance=10000.0, base_lot=0.03, step_mode=2, first_half=1, step_val=0.80, step_mult=1.0, lot_mult=2.5, target_mode=1, target_val=1.15, decay_orders=0, contract_size=100000.0, is_jpy_quote=0, min_step_floor=0.0005, swap_long_annual=0.020, swap_short_annual=0.020)),
        ("GBPUSD", os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "GBPUSD_m1_meta.npz"),
         dict(initial_balance=10000.0, base_lot=0.02, step_mode=2, first_half=0, step_val=0.80, step_mult=1.0, lot_mult=2.5, target_mode=1, target_val=0.70, decay_orders=6, decay_target_usd=0.0, contract_size=100000.0, is_jpy_quote=0, min_step_floor=0.0005, swap_long_annual=0.020, swap_short_annual=0.020)),
        ("USDJPY", os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"), os.path.join(CROSS_DIR, "USDJPY_m1_meta.npz"),
         dict(initial_balance=10000.0, base_lot=0.03, step_mode=2, first_half=0, step_val=0.50, step_mult=1.0, lot_mult=2.0, target_mode=1, target_val=1.15, decay_orders=6, decay_target_usd=0.0, contract_size=100000.0, is_jpy_quote=1, min_step_floor=0.05, swap_long_annual=0.020, swap_short_annual=0.020)),
        ("BRENTCMDUSD", os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_meta.npz"), oil_best_kw["BRENTCMDUSD"]),
        ("LIGHTCMDUSD", os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_meta.npz"), oil_best_kw["LIGHTCMDUSD"]),
    ]

    eq_map = {}
    for sym, bpath, mpath, kw in champions:
        eng.load(bpath, mpath)
        r_det, eq_det = eng.run_detailed(eng.make(**kw))
        eq_map[sym] = pd.Series(eq_det / 10000.0, index=pd.to_datetime(eng.unique_day_sec[: len(eq_det)], unit="s", utc=True))

    p6 = eval_portfolio("6-Asset Tuned All-In (Equal Weight)", eq_map)
    p4 = eval_portfolio("4-Asset Top-Calmar (XAU + WTI + BRENT + USDJPY)", {k: eq_map[k] for k in ["XAUUSD", "LIGHTCMDUSD", "BRENTCMDUSD", "USDJPY"]})
    p3 = eval_portfolio("3-Asset Core (XAU + WTI + GBPUSD)", {k: eq_map[k] for k in ["XAUUSD", "LIGHTCMDUSD", "GBPUSD"]})

    with open(os.path.join(RESULTS_DIR, "stage7b_6asset_tuned.json"), "w") as f:
        json.dump({"oil_best": oil_best_mc, "portfolios": [p6, p4, p3]}, f, indent=2, default=str)
    print("\nSaved results/stage7b_6asset_tuned.json!")


if __name__ == "__main__":
    main()
