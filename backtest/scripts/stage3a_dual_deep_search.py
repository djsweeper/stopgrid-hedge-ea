import os
import time
import itertools
import numpy as np
import pandas as pd
from engine_wrapper import GridEngine

RESULTS_DIR = "/home/antigravity/xauusd_grid_martingale/results"
STEP_MODE_NAMES = {0: "Fixed_$", 1: "Pct_%", 2: "D1_ATR", 3: "H1_ATR"}
SL_MODE_NAMES = {0: "NoSL", 1: "AcctEqSL", 2: "PerBasketSL", 3: "MaxLvlHardSL"}


def build_dual_deep_configs():
    rows = []
    # 1. Tight-to-wide D1_ATR and Pct_% with PerBasketSL (fine SL% 3%..25%) & MaxLvlHardSL (4..10)
    # Also test tighter steps (intraday fast-close baskets -> minimal swap!)
    d1_steps = [0.20, 0.35, 0.50, 0.75, 1.0, 1.5, 2.0, 3.0]
    pct_steps = [0.20, 0.35, 0.50, 0.75, 1.0, 1.5, 2.5]
    h1_steps = [1.5, 2.5, 4.0, 6.0, 10.0]

    lot_mults = [1.0, 1.25, 1.5, 1.75, 2.0]
    step_mults = [1.0, 1.2]
    tp_ratios = [0.25, 0.50, 0.80]

    # PerBasketSL: sl_pct in [0.05, 0.10, 0.15, 0.25]
    for sm, svals in [(2, d1_steps), (1, pct_steps), (3, h1_steps)]:
        for sv, lm, stpm, tpr in itertools.product(svals, lot_mults, step_mults, tp_ratios):
            for slp in [0.05, 0.10, 0.20]:
                rows.append((sm, sv, stpm, lm, tpr, 2, 0, slp))
            for ml in [5, 7, 9]:
                rows.append((sm, sv, stpm, lm, tpr, 3, ml, 0.0))

    # Fixed $ check for intraday tight steps ($3, $5, $8, $12, $20)
    for sv, lm, stpm, tpr in itertools.product([3.0, 5.0, 8.0, 12.0, 20.0], [1.2, 1.5, 1.8, 2.0], [1.0, 1.2], [0.3, 0.6]):
        for slp in [0.05, 0.10, 0.20]:
            rows.append((0, sv, stpm, lm, tpr, 2, 0, slp))
        for ml in [6, 8]:
            rows.append((0, sv, stpm, lm, tpr, 3, ml, 0.0))

    return rows


def run_eval(eng, rows, start_idx, end_idx, swap_l, swap_s, label, chunk_size=600):
    t0 = time.time()
    all_res = []
    n = len(rows)
    for c0 in range(0, n, chunk_size):
        chunk = rows[c0 : c0 + chunk_size]
        cfgs = [
            eng.make_config(
                start_idx=start_idx,
                end_idx=end_idx,
                dir_mode=0,
                step_mode=sm,
                step_val=sv,
                step_mult=stpm,
                lot_mult=lm,
                tp_ratio=tpr,
                sl_mode=slm,
                max_levels=ml,
                sl_pct=slp,
                tp_mode=0,
                cooldown_bars=720,  # 12h cooldown
                swap_long_annual=swap_l,
                swap_short_annual=swap_s,
            )
            for (sm, sv, stpm, lm, tpr, slm, ml, slp) in chunk
        ]
        all_res.extend(eng.run_batch(cfgs))
    dt = time.time() - t0
    surv = sum(1 for r in all_res if r["blown"] == 0)
    prof = sum(1 for r in all_res if r["blown"] == 0 and r["total_return_pct"] > 0)
    print(f"[{label}] {n:,} sims in {dt:.1f}s | Surv: {surv:,} | Prof: {prof:,}", flush=True)
    return all_res


def main():
    eng = GridEngine()
    rows = build_dual_deep_configs()
    print(f"Stage 3A Dual Grid Deep Search: {len(rows):,} configs", flush=True)

    # First run Full 10Y with Standard Swap AND Swap-Free (fast filter), then IS/OOS on survivors
    res_full_sw = run_eval(eng, rows, 0, eng.n_bars, 0.045, 0.005, "FULL StdSwap")
    res_full_sf = run_eval(eng, rows, 0, eng.n_bars, 0.0, 0.0, "FULL SwapFree")

    # Also run IS and OOS for top candidates (any that survived & had > -2% CAGR in either StdSwap or SwapFree)
    cand_idx = [
        i for i in range(len(rows))
        if (res_full_sw[i]["blown"] == 0 and res_full_sw[i]["cagr_pct"] > -2.0)
        or (res_full_sf[i]["blown"] == 0 and res_full_sf[i]["cagr_pct"] > 0.0)
    ]
    print(f"Evaluating IS & OOS on {len(cand_idx):,} surviving/promising Dual configs...", flush=True)
    cand_rows = [rows[i] for i in cand_idx]
    res_is_sw = run_eval(eng, cand_rows, 0, eng.oos_start_idx, 0.045, 0.005, "IS StdSwap") if cand_rows else []
    res_oos_sw = run_eval(eng, cand_rows, eng.oos_start_idx, eng.n_bars, 0.045, 0.005, "OOS StdSwap") if cand_rows else []
    res_is_sf = run_eval(eng, cand_rows, 0, eng.oos_start_idx, 0.0, 0.0, "IS SwapFree") if cand_rows else []
    res_oos_sf = run_eval(eng, cand_rows, eng.oos_start_idx, eng.n_bars, 0.0, 0.0, "OOS SwapFree") if cand_rows else []

    cand_map = {orig_i: pos for pos, orig_i in enumerate(cand_idx)}

    records = []
    for i, (sm, sv, stpm, lm, tpr, slm, ml, slp) in enumerate(rows):
        rw, rf = res_full_sw[i], res_full_sf[i]
        rec = {
            "step_mode": STEP_MODE_NAMES[sm],
            "step_val": sv,
            "step_mult": stpm,
            "lot_mult": lm,
            "tp_ratio": tpr,
            "sl_mode": SL_MODE_NAMES[slm],
            "max_levels": ml,
            "sl_pct": slp,
            "sw_blown": rw["blown"],
            "sw_cagr": rw["cagr_pct"],
            "sw_dd": rw["max_dd_pct"],
            "sw_calmar": rw["calmar"],
            "sw_sharpe": rw["daily_sharpe"],
            "sw_swap": rw["total_swap"],
            "sw_comm": rw["total_comm"],
            "sw_sl_n": rw["sl_triggers"],
            "sw_baskets": rw["total_baskets_closed"],
            "sf_blown": rf["blown"],
            "sf_cagr": rf["cagr_pct"],
            "sf_dd": rf["max_dd_pct"],
            "sf_calmar": rf["calmar"],
            "sf_sharpe": rf["daily_sharpe"],
            "sf_comm": rf["total_comm"],
            "sf_sl_n": rf["sl_triggers"],
            "sf_baskets": rf["total_baskets_closed"],
        }
        if i in cand_map:
            p = cand_map[i]
            rec.update({
                "sw_is_cagr": res_is_sw[p]["cagr_pct"],
                "sw_oos_cagr": res_oos_sw[p]["cagr_pct"],
                "sw_oos_dd": res_oos_sw[p]["max_dd_pct"],
                "sf_is_cagr": res_is_sf[p]["cagr_pct"],
                "sf_oos_cagr": res_oos_sf[p]["cagr_pct"],
                "sf_oos_dd": res_oos_sf[p]["max_dd_pct"],
            })
        else:
            rec.update({
                "sw_is_cagr": np.nan, "sw_oos_cagr": np.nan, "sw_oos_dd": np.nan,
                "sf_is_cagr": np.nan, "sf_oos_cagr": np.nan, "sf_oos_dd": np.nan,
            })
        records.append(rec)

    df = pd.DataFrame(records)
    df.to_parquet(os.path.join(RESULTS_DIR, "stage3a_dual_deep.parquet"), index=False)

    print("\n=== TOP 15 DUAL GRID (STANDARD SWAP) ===")
    cols_sw = ["step_mode", "step_val", "step_mult", "lot_mult", "tp_ratio", "sl_mode", "max_levels", "sl_pct", "sw_cagr", "sw_dd", "sw_calmar", "sw_is_cagr", "sw_oos_cagr", "sw_sl_n", "sw_swap"]
    print(df[df["sw_blown"] == 0].sort_values("sw_calmar", ascending=False)[cols_sw].head(15).to_string(index=False))

    print("\n=== TOP 15 DUAL GRID (SWAP-FREE) ===")
    cols_sf = ["step_mode", "step_val", "step_mult", "lot_mult", "tp_ratio", "sl_mode", "max_levels", "sl_pct", "sf_cagr", "sf_dd", "sf_calmar", "sf_sharpe", "sf_is_cagr", "sf_oos_cagr", "sf_sl_n", "sf_baskets"]
    print(df[df["sf_blown"] == 0].sort_values("sf_calmar", ascending=False)[cols_sf].head(15).to_string(index=False))


if __name__ == "__main__":
    main()
