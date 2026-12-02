import os
import numpy as np
import pandas as pd
from run_hedge_grid_test import HedgeEngine

RESULTS_DIR = "/home/antigravity/xauusd_grid_martingale/results"
SM_REV = {"Fixed_$": 0, "Pct_%": 1, "D1_ATR": 2}
LS_REV = {"Geo": 0, "Lin": 1}


def main():
    df = pd.read_parquet(os.path.join(RESULTS_DIR, "hedge_stopgrid_sweep.parquet"))
    sg = df[(df["variant"] == "StopGridHedge") & (df["is_blown"] == 0) & (df["oos_blown"] == 0) & (df["full_blown"] == 0) & (df["sf_blown"] == 0)].copy()
    print(f"StopGridHedge surviving IS + OOS + FULL (StdSwap) + FULL (SwapFree): {len(sg)} / {len(df[df['variant']=='StopGridHedge'])}")

    cols = ["step_mode", "lot_scheme", "first_half", "step_val", "step_mult", "lot_mult", "target_usd",
            "full_cagr", "full_dd", "full_dd_usd", "full_calmar", "full_sharpe", "is_cagr", "oos_cagr",
            "full_rounds", "full_max_b", "full_max_s", "full_max_lots", "full_avg_min", "sf_cagr", "sf_dd"]

    for tgt in [5.0, 10.0, 25.0]:
        sub = sg[sg["target_usd"] == tgt].sort_values("full_calmar", ascending=False)
        print(f"\n=== TOP 8 STOP-GRID HEDGE (Target = ${tgt:.0f}, Survived IS+OOS+Full+SF, n={len(sub)}) ===")
        print(sub[cols].head(8).to_string(index=False))

    # Pick Top 18 candidates (6 each from $5, $10, $25) and run 20 Full Start-Offset + 10 OOS Start-Offset Monte Carlo!
    cands = pd.concat([
        sg[sg["target_usd"] == 5.0].sort_values("full_calmar", ascending=False).head(6),
        sg[sg["target_usd"] == 10.0].sort_values("full_calmar", ascending=False).head(6),
        sg[sg["target_usd"] == 25.0].sort_values("full_calmar", ascending=False).head(6),
    ]).reset_index(drop=True)

    eng = HedgeEngine()
    # 20 distinct start offsets in first 60 days of 2016-2017 (every ~3 days + varying minute)
    full_starts = [k * 4320 + (k * 137) % 1440 for k in range(20)]
    # 10 distinct start offsets in first 30 days of OOS 2024
    oos_starts = [eng.oos_start_idx + k * 4320 + (k * 193) % 1440 for k in range(10)]

    print("\n=== 30-START-OFFSET MONTE CARLO ROBUSTNESS TEST (20 Full 10Y + 10 Fresh OOS 2024-2026) ===")
    mc_rows = []
    for idx, row in cands.iterrows():
        sm = SM_REV[row["step_mode"]]
        ls = LS_REV[row["lot_scheme"]]
        cfgs_f = [
            eng.make(
                start_idx=st, end_idx=eng.n_bars, variant=0, step_mode=sm, lot_scheme=ls,
                first_half=int(row["first_half"]), initial_balance=10000.0,
                step_val=float(row["step_val"]), step_mult=float(row["step_mult"]),
                lot_mult=float(row["lot_mult"]), target_usd=float(row["target_usd"]),
            )
            for st in full_starts
        ]
        cfgs_o = [
            eng.make(
                start_idx=st, end_idx=eng.n_bars, variant=0, step_mode=sm, lot_scheme=ls,
                first_half=int(row["first_half"]), initial_balance=10000.0,
                step_val=float(row["step_val"]), step_mult=float(row["step_mult"]),
                lot_mult=float(row["lot_mult"]), target_usd=float(row["target_usd"]),
            )
            for st in oos_starts
        ]
        rf = eng.run_batch(cfgs_f)
        ro = eng.run_batch(cfgs_o)
        sf_ok = [r for r in rf if r["blown"] == 0]
        so_ok = [r for r in ro if r["blown"] == 0]
        mc_rows.append({
            "step_mode": row["step_mode"],
            "s": row["step_val"],
            "fh": int(row["first_half"]),
            "sm": row["step_mult"],
            "lm": f"{row['lot_mult']}({row['lot_scheme']})",
            "tgt": f"${row['target_usd']:.0f}",
            "Full_MC": f"{len(sf_ok)}/20",
            "OOS_MC": f"{len(so_ok)}/10",
            "Total_MC%": (len(sf_ok) + len(so_ok)) / 30.0 * 100.0,
            "Med_CAGR%": np.median([r["cagr_pct"] for r in sf_ok]) if sf_ok else -100.0,
            "Med_DD%": np.median([r["max_dd_pct"] for r in sf_ok]) if sf_ok else 100.0,
            "Worst_DD%": np.max([r["max_dd_pct"] for r in sf_ok]) if sf_ok else 100.0,
            "Med_Calmar": np.median([r["calmar"] for r in sf_ok]) if sf_ok else -99.0,
            "Med_Rounds": int(np.median([r["rounds"] for r in sf_ok])) if sf_ok else 0,
            "Avg_Min": np.median([r["avg_rd_min"] for r in sf_ok]) if sf_ok else 0.0,
            "Max_Lots": np.max([r["max_lots"] for r in sf_ok]) if sf_ok else 0.0,
        })

    mc_df = pd.DataFrame(mc_rows).sort_values(["Total_MC%", "Med_Calmar"], ascending=[False, False])
    print(mc_df.to_string(index=False, float_format=lambda x: f"{x:,.2f}"))


if __name__ == "__main__":
    main()
