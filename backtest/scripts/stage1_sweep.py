import os
import time
import itertools
import numpy as np
import pandas as pd
from engine_wrapper import GridEngine

RESULTS_DIR = "/home/antigravity/xauusd_grid_martingale/results"
os.makedirs(RESULTS_DIR, exist_ok=True)

STEP_MODE_NAMES = {0: "Fixed_$", 1: "Pct_%", 2: "D1_ATR", 3: "H1_ATR"}
DIR_MODE_NAMES = {0: "Dual", 1: "BuyOnly", 2: "SellOnly"}


def build_grid_params():
    step_grids_dual = {
        0: [10.0, 15.0, 25.0, 40.0, 60.0, 100.0, 150.0, 250.0],
        1: [0.5, 1.0, 1.5, 2.0, 2.5, 3.5, 5.0, 7.0],
        2: [0.75, 1.25, 1.75, 2.5, 3.5, 5.0, 7.0, 10.0],
    }
    lot_mults = [1.0, 1.15, 1.3, 1.45, 1.6, 1.8, 2.0]
    step_mults = [1.0, 1.15, 1.3, 1.5]
    tp_ratios = [0.20, 0.35, 0.50, 0.75, 1.00]

    rows = []
    # Dual grid: Fixed $, Pct %, D1 ATR (24 * 7 * 4 * 5 = 3,360)
    for sm, svals in step_grids_dual.items():
        for sv, lm, stpm, tpr in itertools.product(svals, lot_mults, step_mults, tp_ratios):
            rows.append((0, sm, sv, stpm, lm, tpr))

    # Dual grid: H1 ATR check (4 * 7 * 2 * 3 = 168)
    for sv, lm, stpm, tpr in itertools.product([8.0, 14.0, 22.0, 35.0], lot_mults, [1.0, 1.2], [0.25, 0.50, 0.80]):
        rows.append((0, 3, sv, stpm, lm, tpr))

    # Buy-only and Sell-only comparison (2 * 18 * 6 * 2 * 3 = 1,296)
    step_grids_one = {
        0: [15.0, 30.0, 50.0, 100.0, 150.0, 250.0],
        1: [0.75, 1.25, 2.0, 3.0, 4.5, 6.5],
        2: [1.0, 1.75, 2.5, 3.5, 5.0, 7.5],
    }
    for dm in (1, 2):
        for sm, svals in step_grids_one.items():
            for sv, lm, stpm, tpr in itertools.product(
                svals, [1.0, 1.2, 1.4, 1.6, 1.8, 2.0], [1.0, 1.2], [0.25, 0.50, 0.80]
            ):
                rows.append((dm, sm, sv, stpm, lm, tpr))
    return rows


def run_period_chunked(eng, param_rows, start_idx, end_idx, label, chunk_size=600):
    t0 = time.time()
    all_res = []
    n = len(param_rows)
    for c0 in range(0, n, chunk_size):
        chunk = param_rows[c0 : c0 + chunk_size]
        cfgs = [
            eng.make_config(
                start_idx=start_idx,
                end_idx=end_idx,
                dir_mode=dm,
                step_mode=sm,
                sl_mode=0,
                max_levels=0,
                tp_mode=0,
                step_val=sv,
                step_mult=stpm,
                lot_mult=lm,
                tp_ratio=tpr,
            )
            for (dm, sm, sv, stpm, lm, tpr) in chunk
        ]
        all_res.extend(eng.run_batch(cfgs))
    dt = time.time() - t0
    surv = sum(1 for r in all_res if r["blown"] == 0)
    print(
        f"[{label}] {n:,} sims done in {dt:.1f}s ({dt/n*1000:.1f} ms/sim) | Survived: {surv:,} ({surv/n*100:.1f}%)",
        flush=True,
    )
    return all_res


def main():
    eng = GridEngine()
    param_rows = build_grid_params()
    print(f"Stage 1 total parameter combinations: {len(param_rows):,}", flush=True)

    res_is = run_period_chunked(eng, param_rows, 0, eng.oos_start_idx, "IS 2016-2023")
    res_oos = run_period_chunked(eng, param_rows, eng.oos_start_idx, eng.n_bars, "OOS 2024-2026")
    res_full = run_period_chunked(eng, param_rows, 0, eng.n_bars, "FULL 2016-2026")

    records = []
    for i, (dm, sm, sv, stpm, lm, tpr) in enumerate(param_rows):
        ri, ro, rf = res_is[i], res_oos[i], res_full[i]
        records.append(
            {
                "dir_mode": DIR_MODE_NAMES[dm],
                "step_mode": STEP_MODE_NAMES[sm],
                "step_val": sv,
                "step_mult": stpm,
                "lot_mult": lm,
                "tp_ratio": tpr,
                "full_blown": rf["blown"],
                "full_blown_ts": rf["blown_ts"],
                "full_ret_pct": rf["total_return_pct"],
                "full_cagr_pct": rf["cagr_pct"],
                "full_dd_pct": rf["max_dd_pct"],
                "full_dd_usd": rf["max_dd_usd"],
                "full_calmar": rf["calmar"],
                "full_ret_dd": rf["ret_to_dd"],
                "full_sharpe": rf["daily_sharpe"],
                "full_sortino": rf["daily_sortino"],
                "full_comm": rf["total_comm"],
                "full_swap": rf["total_swap"],
                "full_gross_pnl": rf["gross_trading_pnl"],
                "full_baskets": rf["total_baskets_closed"],
                "full_trades": rf["total_trades"],
                "full_max_lvl_buy": rf["max_level_buy"],
                "full_max_lvl_sell": rf["max_level_sell"],
                "full_max_lots": rf["max_open_lots"],
                "full_max_stuck_d": rf["max_stuck_days"],
                "full_min_ml_pct": rf["min_margin_level_pct"],
                "is_blown": ri["blown"],
                "is_ret_pct": ri["total_return_pct"],
                "is_cagr_pct": ri["cagr_pct"],
                "is_dd_pct": ri["max_dd_pct"],
                "is_calmar": ri["calmar"],
                "is_sharpe": ri["daily_sharpe"],
                "oos_blown": ro["blown"],
                "oos_ret_pct": ro["total_return_pct"],
                "oos_cagr_pct": ro["cagr_pct"],
                "oos_dd_pct": ro["max_dd_pct"],
                "oos_calmar": ro["calmar"],
                "oos_sharpe": ro["daily_sharpe"],
            }
        )

    df = pd.DataFrame(records)
    out_path = os.path.join(RESULTS_DIR, "stage1_nosl_sweep.parquet")
    df.to_parquet(out_path, index=False)
    print(f"\nSaved {out_path} ({len(df):,} rows)")

    print("\n=== STAGE 1 SUMMARY (No SL): Survival & Top Calmar by Mode ===")
    summary = []
    for (dm, sm), g in df.groupby(["dir_mode", "step_mode"]):
        surv_is = g[g["is_blown"] == 0]
        surv_oos = g[g["oos_blown"] == 0]
        surv_full = g[g["full_blown"] == 0]
        best_full = surv_full.sort_values("full_calmar", ascending=False).head(1)
        best_is_top10 = surv_is.sort_values("is_calmar", ascending=False).head(10)
        oos_pass_of_top10_is = (best_is_top10["oos_blown"] == 0).sum()

        summary.append(
            {
                "dir": dm,
                "step_mode": sm,
                "n": len(g),
                "surv_IS%": round(len(surv_is) / len(g) * 100, 1),
                "surv_OOS%": round(len(surv_oos) / len(g) * 100, 1),
                "surv_Full%": round(len(surv_full) / len(g) * 100, 1),
                "top10_IS->OOS": f"{oos_pass_of_top10_is}/{len(best_is_top10)}",
                "best_calmar": round(best_full["full_calmar"].iloc[0], 3) if len(best_full) else np.nan,
                "best_cagr%": round(best_full["full_cagr_pct"].iloc[0], 2) if len(best_full) else np.nan,
                "best_dd%": round(best_full["full_dd_pct"].iloc[0], 1) if len(best_full) else np.nan,
                "best_params": (
                    f"s={best_full['step_val'].iloc[0]}, sm={best_full['step_mult'].iloc[0]}, lm={best_full['lot_mult'].iloc[0]}, tp={best_full['tp_ratio'].iloc[0]}"
                    if len(best_full)
                    else "NONE"
                ),
            }
        )
    print(pd.DataFrame(summary).to_string(index=False))

    cols = [
        "step_mode", "step_val", "step_mult", "lot_mult", "tp_ratio",
        "full_cagr_pct", "full_dd_pct", "full_calmar", "full_sharpe",
        "is_cagr_pct", "is_dd_pct", "oos_cagr_pct", "oos_dd_pct",
        "full_max_lvl_buy", "full_max_lvl_sell", "full_baskets", "full_swap"
    ]
    for dm_name in ["Dual", "BuyOnly", "SellOnly"]:
        sub = df[(df["dir_mode"] == dm_name) & (df["is_blown"] == 0) & (df["oos_blown"] == 0) & (df["full_blown"] == 0)]
        print(f"\n=== TOP 12 {dm_name.upper()} (NO SL) SURVIVING IS + OOS + FULL (n={len(sub)}) ===")
        if len(sub):
            print(sub.sort_values("full_calmar", ascending=False)[cols].head(12).to_string(index=False))
        else:
            print("NONE SURVIVED ALL 3!")


if __name__ == "__main__":
    main()
