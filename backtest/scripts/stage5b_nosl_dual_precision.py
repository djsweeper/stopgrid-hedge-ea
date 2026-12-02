import os
import time
import itertools
import numpy as np
import pandas as pd
from engine_wrapper import GridEngine

RESULTS_DIR = "/home/antigravity/xauusd_grid_martingale/results"
STEP_MODE_NAMES = {1: "Pct_%", 2: "D1_ATR"}


def build_precision_dual_nosl():
    grids = {
        1: [1.0, 1.5, 2.5, 4.0, 6.0, 8.0, 10.0, 12.0],  # Pct % (8)
        2: [1.5, 2.5, 4.0, 5.0, 6.0, 8.0, 10.0],        # D1 ATR (7)
    }
    lot_mults = [1.5, 1.7, 1.9, 2.1, 2.3, 2.6]          # 6
    step_mults = [1.0, 1.15, 1.3]                        # 3
    tp_ratios = [0.03, 0.06, 0.10, 0.16]                 # 4
    # 15 * 6 * 3 * 4 = 1,080 configs -> super fast!
    rows = []
    for sm, svals in grids.items():
        for sv, lm, stpm, tpr in itertools.product(svals, lot_mults, step_mults, tp_ratios):
            rows.append((sm, sv, stpm, lm, tpr))
    return rows


def run_eval(eng, rows, start_idx, end_idx, init_bal, swap_l, swap_s, label):
    t0 = time.time()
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
            sl_mode=0,
            max_levels=0,
            tp_mode=0,
            initial_balance=init_bal,
            swap_long_annual=swap_l,
            swap_short_annual=swap_s,
        )
        for (sm, sv, stpm, lm, tpr) in rows
    ]
    res = eng.run_batch(cfgs)
    dt = time.time() - t0
    surv = sum(1 for r in res if r["blown"] == 0)
    print(f"[{label}] {len(cfgs):,} sims in {dt:.1f}s | Survived: {surv:,} ({surv/len(cfgs)*100:.1f}%)", flush=True)
    return res


def main():
    eng = GridEngine()
    rows = build_precision_dual_nosl()
    print(f"Stage 5B Precision No-SL Dual Grid: {len(rows):,} configs", flush=True)

    # Evaluate at $10,000 AND $25,000 per 0.01 lot (StdSwap) + $25,000 SwapFree
    r10_is = run_eval(eng, rows, 0, eng.oos_start_idx, 10000.0, 0.045, 0.005, "$10k IS StdSwap")
    r10_oos = run_eval(eng, rows, eng.oos_start_idx, eng.n_bars, 10000.0, 0.045, 0.005, "$10k OOS StdSwap")
    r10_full = run_eval(eng, rows, 0, eng.n_bars, 10000.0, 0.045, 0.005, "$10k FULL StdSwap")

    r25_is = run_eval(eng, rows, 0, eng.oos_start_idx, 25000.0, 0.045, 0.005, "$25k IS StdSwap")
    r25_oos = run_eval(eng, rows, eng.oos_start_idx, eng.n_bars, 25000.0, 0.045, 0.005, "$25k OOS StdSwap")
    r25_full = run_eval(eng, rows, 0, eng.n_bars, 25000.0, 0.045, 0.005, "$25k FULL StdSwap")
    r25_sf = run_eval(eng, rows, 0, eng.n_bars, 25000.0, 0.0, 0.0, "$25k FULL SwapFree")

    recs = []
    for i, (sm, sv, stpm, lm, tpr) in enumerate(rows):
        recs.append(
            {
                "step_mode": STEP_MODE_NAMES[sm],
                "step_val": sv,
                "step_mult": stpm,
                "lot_mult": lm,
                "tp_ratio": tpr,
                # $10k
                "b10_ok_all": int(r10_is[i]["blown"] == 0 and r10_oos[i]["blown"] == 0 and r10_full[i]["blown"] == 0),
                "b10_full_blown": r10_full[i]["blown"],
                "b10_full_cagr": r10_full[i]["cagr_pct"],
                "b10_full_dd": r10_full[i]["max_dd_pct"],
                "b10_full_calmar": r10_full[i]["calmar"],
                "b10_oos_blown": r10_oos[i]["blown"],
                "b10_oos_cagr": r10_oos[i]["cagr_pct"],
                # $25k
                "b25_ok_all": int(r25_is[i]["blown"] == 0 and r25_oos[i]["blown"] == 0 and r25_full[i]["blown"] == 0),
                "b25_full_blown": r25_full[i]["blown"],
                "b25_full_cagr": r25_full[i]["cagr_pct"],
                "b25_full_dd": r25_full[i]["max_dd_pct"],
                "b25_full_dd_usd": r25_full[i]["max_dd_usd"],
                "b25_full_calmar": r25_full[i]["calmar"],
                "b25_full_sharpe": r25_full[i]["daily_sharpe"],
                "b25_is_cagr": r25_is[i]["cagr_pct"],
                "b25_oos_cagr": r25_oos[i]["cagr_pct"],
                "b25_oos_dd": r25_oos[i]["max_dd_pct"],
                "b25_max_lvl_b": r25_full[i]["max_level_buy"],
                "b25_max_lvl_s": r25_full[i]["max_level_sell"],
                "b25_max_lots": r25_full[i]["max_open_lots"],
                "b25_swap": r25_full[i]["total_swap"],
                "b25_baskets": r25_full[i]["total_baskets_closed"],
                "b25_sf_cagr": r25_sf[i]["cagr_pct"],
                "b25_sf_dd": r25_sf[i]["max_dd_pct"],
                "b25_sf_calmar": r25_sf[i]["calmar"],
            }
        )

    df = pd.DataFrame(recs)
    df.to_parquet(os.path.join(RESULTS_DIR, "stage5b_nosl_dual_precision.parquet"), index=False)

    print(f"\n=== $10,000 / 0.01 LOT: DUAL NO-SL SURVIVING ALL 3 (IS+OOS+FULL): {df['b10_ok_all'].sum()} / {len(df)} ===")
    if df["b10_ok_all"].sum() > 0:
        cols10 = ["step_mode", "step_val", "step_mult", "lot_mult", "tp_ratio", "b10_full_cagr", "b10_full_dd", "b10_full_calmar", "b10_oos_cagr", "b25_max_lvl_b", "b25_max_lvl_s", "b25_max_lots"]
        print(df[df["b10_ok_all"] == 1].sort_values("b10_full_calmar", ascending=False)[cols10].head(15).to_string(index=False))

    print(f"\n=== $10,000 / 0.01 LOT: DUAL NO-SL SURVIVING FULL 10Y: {(df['b10_full_blown']==0).sum()} / {len(df)} ===")
    cols10f = ["step_mode", "step_val", "step_mult", "lot_mult", "tp_ratio", "b10_full_cagr", "b10_full_dd", "b10_full_calmar", "b10_oos_blown", "b25_full_dd_usd", "b25_max_lvl_b", "b25_max_lvl_s", "b25_max_lots"]
    print(df[df["b10_full_blown"] == 0].sort_values("b10_full_calmar", ascending=False)[cols10f].head(15).to_string(index=False))

    print(f"\n=== $25,000 / 0.01 LOT: DUAL NO-SL SURVIVING ALL 3 (IS+OOS+FULL): {df['b25_ok_all'].sum()} / {len(df)} ===")
    cols25 = [
        "step_mode", "step_val", "step_mult", "lot_mult", "tp_ratio",
        "b25_full_cagr", "b25_full_dd", "b25_full_dd_usd", "b25_full_calmar", "b25_full_sharpe",
        "b25_is_cagr", "b25_oos_cagr", "b25_oos_dd", "b25_sf_cagr", "b25_sf_calmar",
        "b25_max_lvl_b", "b25_max_lvl_s", "b25_max_lots"
    ]
    ok25 = df[df["b25_ok_all"] == 1]
    if len(ok25):
        print(ok25.sort_values("b25_full_calmar", ascending=False)[cols25].head(20).to_string(index=False))


if __name__ == "__main__":
    main()
