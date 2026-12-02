import os
import time
import itertools
import numpy as np
import pandas as pd
from engine_wrapper import GridEngine

RESULTS_DIR = "/home/antigravity/xauusd_grid_martingale/results"
STEP_MODE_NAMES = {0: "Fixed_$", 1: "Pct_%", 2: "D1_ATR"}


def build_nosl_dual_configs():
    """
    Exhaustive search for PURE NO-SL, TP-ONLY Dual Grid (Buy + Sell):
    Hypothesis: Wider step + higher lot_mult (1.5..2.8) + tight Basket TP (0.05..0.35)
    allows the Sell basket's avg entry to track close enough to escape 5%-10% pullbacks
    even during the 2024-2026 parabolic rally ($2,063 -> $5,598)!
    Also test No-SL with max_levels cap (stops adding layers, never cuts at SL, waits for TP).
    """
    step_grids = {
        2: [3.0, 5.0, 7.0, 10.0, 14.0, 20.0],          # D1 ATR
        1: [3.0, 5.0, 7.0, 10.0, 14.0, 20.0],          # Pct %
        0: [50.0, 100.0, 150.0, 250.0, 400.0, 600.0],  # Fixed $
    }
    lot_mults = [1.3, 1.6, 1.9, 2.2, 2.5, 3.0]
    step_mults = [1.0, 1.2, 1.4]
    tp_ratios = [0.05, 0.12, 0.25, 0.45]

    rows = []
    # 1. Pure unlimited-level No-SL Dual Grid: 18 * 6 * 3 * 4 = 1,296 configs
    for sm, svals in step_grids.items():
        for sv, lm, stpm, tpr in itertools.product(svals, lot_mults, step_mults, tp_ratios):
            rows.append((sm, sv, stpm, lm, tpr, 0, 0))  # max_levels=0, tp_mode=0

    # 2. Tighter step + tight TP + high lot_mult (fast escape test): 9 * 5 * 2 * 3 = 270
    tight_grids = {
        2: [1.0, 1.5, 2.0],
        1: [1.0, 1.5, 2.0],
        0: [15.0, 25.0, 35.0],
    }
    for sm, svals in tight_grids.items():
        for sv, lm, stpm, tpr in itertools.product(svals, [1.5, 1.8, 2.0, 2.3, 2.6], [1.0, 1.2], [0.05, 0.12, 0.22]):
            rows.append((sm, sv, stpm, lm, tpr, 0, 0))

    # 3. No-SL with Max-Level Cap (never realizes SL, just caps exposure at max_levels and waits for TP):
    # 12 * 5 * 2 * 3 * 2 = 720
    cap_grids = {
        2: [2.0, 4.0, 7.0, 12.0],
        1: [2.0, 4.0, 7.0, 12.0],
        0: [40.0, 80.0, 150.0, 300.0],
    }
    for sm, svals in cap_grids.items():
        for sv, lm, stpm, tpr, ml in itertools.product(
            svals, [1.3, 1.6, 2.0, 2.5], [1.0, 1.25], [0.10, 0.25, 0.50], [4, 6]
        ):
            rows.append((sm, sv, stpm, lm, tpr, ml, 0))

    # 4. Pure No-SL Individual Grid TP (each layer closes individually on TP): 9 * 4 * 2 * 2 = 144
    for sm, svals in [(2, [3.0, 6.0, 10.0]), (1, [3.0, 6.0, 10.0]), (0, [50.0, 150.0, 300.0])]:
        for sv, lm, stpm, tpr in itertools.product(svals, [1.0, 1.3, 1.6, 2.0], [1.0, 1.25], [0.25, 0.75]):
            rows.append((sm, sv, stpm, lm, tpr, 0, 1))

    return rows


def run_eval(eng, rows, start_idx, end_idx, swap_l, swap_s, label, chunk_size=500):
    t0 = time.time()
    all_res = []
    n = len(rows)
    for c0 in range(0, n, chunk_size):
        chunk = rows[c0 : c0 + chunk_size]
        cfgs = [
            eng.make_config(
                start_idx=start_idx,
                end_idx=end_idx,
                dir_mode=0,  # Dual
                step_mode=sm,
                step_val=sv,
                step_mult=stpm,
                lot_mult=lm,
                tp_ratio=tpr,
                sl_mode=0,   # STRICTLY NO SL!
                max_levels=ml,
                tp_mode=tpm,
                swap_long_annual=swap_l,
                swap_short_annual=swap_s,
            )
            for (sm, sv, stpm, lm, tpr, ml, tpm) in chunk
        ]
        all_res.extend(eng.run_batch(cfgs))
    dt = time.time() - t0
    surv = sum(1 for r in all_res if r["blown"] == 0)
    prof = sum(1 for r in all_res if r["blown"] == 0 and r["total_return_pct"] > 0)
    print(f"[{label}] {n:,} sims in {dt:.1f}s | Survived: {surv:,} ({surv/n*100:.1f}%) | Profitable: {prof:,}", flush=True)
    return all_res


def main():
    eng = GridEngine()
    rows = build_nosl_dual_configs()
    print(f"Stage 5 Pure No-SL TP-Only Dual Grid Search: {len(rows):,} configs", flush=True)

    r_is_sw = run_eval(eng, rows, 0, eng.oos_start_idx, 0.045, 0.005, "IS StdSwap")
    r_oos_sw = run_eval(eng, rows, eng.oos_start_idx, eng.n_bars, 0.045, 0.005, "OOS StdSwap")
    r_full_sw = run_eval(eng, rows, 0, eng.n_bars, 0.045, 0.005, "FULL StdSwap")
    r_full_sf = run_eval(eng, rows, 0, eng.n_bars, 0.0, 0.0, "FULL SwapFree")
    r_oos_sf = run_eval(eng, rows, eng.oos_start_idx, eng.n_bars, 0.0, 0.0, "OOS SwapFree")

    recs = []
    for i, (sm, sv, stpm, lm, tpr, ml, tpm) in enumerate(rows):
        ri, ro, rf, rsf, rosf = r_is_sw[i], r_oos_sw[i], r_full_sw[i], r_full_sf[i], r_oos_sf[i]
        recs.append(
            {
                "step_mode": STEP_MODE_NAMES[sm],
                "step_val": sv,
                "step_mult": stpm,
                "lot_mult": lm,
                "tp_ratio": tpr,
                "max_levels": ml,
                "tp_mode": "BasketTP" if tpm == 0 else "IndivTP",
                "is_blown": ri["blown"],
                "is_cagr": ri["cagr_pct"],
                "is_dd": ri["max_dd_pct"],
                "oos_blown": ro["blown"],
                "oos_cagr": ro["cagr_pct"],
                "oos_dd": ro["max_dd_pct"],
                "full_blown": rf["blown"],
                "full_cagr": rf["cagr_pct"],
                "full_dd": rf["max_dd_pct"],
                "full_calmar": rf["calmar"],
                "full_sharpe": rf["daily_sharpe"],
                "full_swap": rf["total_swap"],
                "full_baskets": rf["total_baskets_closed"],
                "full_max_lvl_b": rf["max_level_buy"],
                "full_max_lvl_s": rf["max_level_sell"],
                "full_max_lots": rf["max_open_lots"],
                "sf_full_blown": rsf["blown"],
                "sf_full_cagr": rsf["cagr_pct"],
                "sf_full_dd": rsf["max_dd_pct"],
                "sf_full_calmar": rsf["calmar"],
                "sf_oos_blown": rosf["blown"],
                "sf_oos_cagr": rosf["cagr_pct"],
            }
        )

    df = pd.DataFrame(recs)
    df.to_parquet(os.path.join(RESULTS_DIR, "stage5_nosl_dual_deep.parquet"), index=False)

    cols = [
        "tp_mode", "step_mode", "step_val", "step_mult", "lot_mult", "tp_ratio", "max_levels",
        "full_cagr", "full_dd", "full_calmar", "full_sharpe",
        "is_cagr", "oos_cagr", "oos_dd", "full_max_lvl_b", "full_max_lvl_s", "full_max_lots", "full_swap"
    ]

    ok_all = df[(df["is_blown"] == 0) & (df["oos_blown"] == 0) & (df["full_blown"] == 0)]
    print(f"\n=== DUAL NO-SL (STD SWAP) SURVIVING IS + OOS + FULL: {len(ok_all)} / {len(df)} ===")
    if len(ok_all):
        print(ok_all.sort_values("full_calmar", ascending=False)[cols].head(20).to_string(index=False))

    ok_sf = df[(df["sf_full_blown"] == 0) & (df["sf_oos_blown"] == 0)]
    cols_sf = [
        "tp_mode", "step_mode", "step_val", "step_mult", "lot_mult", "tp_ratio", "max_levels",
        "sf_full_cagr", "sf_full_dd", "sf_full_calmar", "sf_oos_cagr", "full_baskets", "full_max_lvl_b", "full_max_lvl_s", "full_max_lots"
    ]
    print(f"\n=== DUAL NO-SL (SWAP-FREE) SURVIVING FULL + OOS: {len(ok_sf)} / {len(df)} ===")
    if len(ok_sf):
        print(ok_sf.sort_values("sf_full_calmar", ascending=False)[cols_sf].head(20).to_string(index=False))

    # Also show top surviving FULL StdSwap even if standalone OOS blew up (to be 100% transparent)
    ok_full = df[df["full_blown"] == 0]
    print(f"\n=== DUAL NO-SL (STD SWAP) SURVIVING FULL 10Y ONLY: {len(ok_full)} / {len(df)} ===")
    if len(ok_full):
        print(ok_full.sort_values("full_calmar", ascending=False)[cols].head(15).to_string(index=False))


if __name__ == "__main__":
    main()
