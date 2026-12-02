import os
import time
import itertools
import numpy as np
import pandas as pd
from engine_wrapper import GridEngine

RESULTS_DIR = "/home/antigravity/xauusd_grid_martingale/results"
STEP_MODE_NAMES = {0: "Fixed_$", 1: "Pct_%", 2: "D1_ATR", 3: "H1_ATR"}
SL_MODE_NAMES = {
    0: "NoSL_CapLvl",
    1: "AcctEquitySL",
    2: "PerBasketSL",
    3: "MaxLvlHardSL",
}
TP_MODE_NAMES = {0: "BasketTP", 1: "IndivGridTP"}


def build_stage2_configs():
    """
    Compare Risk Management mechanisms on Dual Grid across Fixed $, Pct %, and D1 ATR:
    - sl_mode=0 with max_levels cap (6, 8, 10) [stop adding layers, wait out]
    - sl_mode=1 Account Equity DD SL (20%, 35%, 50%)
    - sl_mode=2 Per-Basket Loss Cap (10%, 20%, 30%, 40%)
    - sl_mode=3 Max-Level Hard SL (5, 7, 9 levels -> cut if +1 step past max)
    - Also test tp_mode=1 (Individual Grid TP) vs tp_mode=0 (Basket TP)
    """
    step_grids = {
        0: [15.0, 30.0, 50.0, 80.0],       # Fixed $
        1: [0.75, 1.5, 2.5, 4.0],          # Pct %
        2: [0.75, 1.5, 2.5, 4.0],          # D1 ATR
    }
    lot_mults = [1.0, 1.25, 1.5, 1.75, 2.0]
    step_mults = [1.0, 1.2]
    tp_ratios = [0.25, 0.50, 0.85]

    rows = []
    # 12 * 2 * 5 * 3 = 360 base combos * 13 risk variants = 4,680? Trim to ~3,600:
    # (dir_mode, step_mode, step_val, step_mult, lot_mult, tp_ratio, sl_mode, max_levels, sl_pct, tp_mode)
    for sm, svals in step_grids.items():
        for sv, stpm, lm, tpr in itertools.product(svals, step_mults, lot_mults, tp_ratios):
            # 1. NoSL + MaxLevels Cap
            for ml in [6, 8, 10]:
                rows.append((0, sm, sv, stpm, lm, tpr, 0, ml, 0.0, 0))
            # 2. Account Equity DD SL
            for slp in [0.20, 0.35]:
                rows.append((0, sm, sv, stpm, lm, tpr, 1, 0, slp, 0))
            # 3. Per-Basket Loss Cap
            for slp in [0.10, 0.20, 0.35]:
                rows.append((0, sm, sv, stpm, lm, tpr, 2, 0, slp, 0))
            # 4. Max-Level Hard Stop
            for ml in [5, 7, 9]:
                rows.append((0, sm, sv, stpm, lm, tpr, 3, ml, 0.0, 0))

    # 5. Individual Grid TP comparison (12 * 4 * 2 * 3 = 288)
    for sm, svals in step_grids.items():
        for sv in svals:
            for lm in [1.0, 1.25, 1.5, 1.8]:
                for tpr in [0.5, 1.0]:
                    rows.append((0, sm, sv, 1.0, lm, tpr, 0, 0, 0.0, 1))
                    rows.append((0, sm, sv, 1.0, lm, tpr, 0, 8, 0.0, 1))
                    rows.append((0, sm, sv, 1.0, lm, tpr, 2, 0, 0.20, 1))
    return rows


def run_period_chunked(eng, rows, start_idx, end_idx, label, chunk_size=600):
    t0 = time.time()
    all_res = []
    n = len(rows)
    for c0 in range(0, n, chunk_size):
        chunk = rows[c0 : c0 + chunk_size]
        cfgs = [
            eng.make_config(
                start_idx=start_idx,
                end_idx=end_idx,
                dir_mode=dm,
                step_mode=sm,
                step_val=sv,
                step_mult=stpm,
                lot_mult=lm,
                tp_ratio=tpr,
                sl_mode=slm,
                max_levels=ml,
                sl_pct=slp,
                tp_mode=tpm,
                cooldown_bars=1440,
            )
            for (dm, sm, sv, stpm, lm, tpr, slm, ml, slp, tpm) in chunk
        ]
        all_res.extend(eng.run_batch(cfgs))
    dt = time.time() - t0
    surv = sum(1 for r in all_res if r["blown"] == 0)
    prof = sum(1 for r in all_res if r["blown"] == 0 and r["total_return_pct"] > 0)
    print(
        f"[{label}] {n:,} sims in {dt:.1f}s ({dt/n*1000:.1f} ms/sim) | Survived: {surv:,} | Profitable: {prof:,}",
        flush=True,
    )
    return all_res


def main():
    eng = GridEngine()
    rows = build_stage2_configs()
    print(f"Stage 2 total configs: {len(rows):,}", flush=True)

    res_is = run_period_chunked(eng, rows, 0, eng.oos_start_idx, "S2 IS 2016-2023")
    res_oos = run_period_chunked(eng, rows, eng.oos_start_idx, eng.n_bars, "S2 OOS 2024-2026")
    res_full = run_period_chunked(eng, rows, 0, eng.n_bars, "S2 FULL 2016-2026")

    records = []
    for i, (dm, sm, sv, stpm, lm, tpr, slm, ml, slp, tpm) in enumerate(rows):
        ri, ro, rf = res_is[i], res_oos[i], res_full[i]
        records.append(
            {
                "step_mode": STEP_MODE_NAMES[sm],
                "step_val": sv,
                "step_mult": stpm,
                "lot_mult": lm,
                "tp_ratio": tpr,
                "sl_mode": SL_MODE_NAMES[slm],
                "max_levels": ml,
                "sl_pct": slp,
                "tp_mode": TP_MODE_NAMES[tpm],
                "full_blown": rf["blown"],
                "full_ret_pct": rf["total_return_pct"],
                "full_cagr_pct": rf["cagr_pct"],
                "full_dd_pct": rf["max_dd_pct"],
                "full_calmar": rf["calmar"],
                "full_sharpe": rf["daily_sharpe"],
                "full_sl_triggers": rf["sl_triggers"],
                "full_baskets": rf["total_baskets_closed"],
                "full_swap": rf["total_swap"],
                "full_comm": rf["total_comm"],
                "full_max_lvl_buy": rf["max_level_buy"],
                "full_max_lvl_sell": rf["max_level_sell"],
                "full_max_lots": rf["max_open_lots"],
                "is_blown": ri["blown"],
                "is_cagr_pct": ri["cagr_pct"],
                "is_dd_pct": ri["max_dd_pct"],
                "is_calmar": ri["calmar"],
                "oos_blown": ro["blown"],
                "oos_cagr_pct": ro["cagr_pct"],
                "oos_dd_pct": ro["max_dd_pct"],
                "oos_calmar": ro["calmar"],
            }
        )

    df = pd.DataFrame(records)
    out_path = os.path.join(RESULTS_DIR, "stage2_risk_sweep.parquet")
    df.to_parquet(out_path, index=False)
    print(f"\nSaved {out_path} ({len(df):,} rows)")

    print("\n=== STAGE 2 SUMMARY BY SL_MODE & TP_MODE ===")
    for (tpm, slm), g in df.groupby(["tp_mode", "sl_mode"]):
        ok = g[(g["is_blown"] == 0) & (g["oos_blown"] == 0) & (g["full_blown"] == 0)]
        prof = ok[(ok["full_cagr_pct"] > 0) & (ok["is_cagr_pct"] > 0) & (ok["oos_cagr_pct"] > 0)]
        best = prof.sort_values("full_calmar", ascending=False).head(1)
        if len(best):
            b = best.iloc[0]
            bstr = f"{b['step_mode']} s={b['step_val']} sm={b['step_mult']} lm={b['lot_mult']} tp={b['tp_ratio']} ml={b['max_levels']} slp={b['sl_pct']} -> CAGR={b['full_cagr_pct']:.2f}% DD={b['full_dd_pct']:.1f}% Calmar={b['full_calmar']:.3f} (IS={b['is_cagr_pct']:.1f}%, OOS={b['oos_cagr_pct']:.1f}%)"
        else:
            bstr = "NONE"
        print(f"{tpm:12s} | {slm:14s} | n={len(g):4d} | survAll={len(ok):4d} ({len(ok)/len(g)*100:4.1f}%) | profAll={len(prof):4d} | Best: {bstr}")

    print("\n=== TOP 20 STAGE 2 CONFIGS (Survive IS+OOS+Full, Profitable in BOTH IS & OOS) ===")
    good = df[
        (df["is_blown"] == 0)
        & (df["oos_blown"] == 0)
        & (df["full_blown"] == 0)
        & (df["is_cagr_pct"] > 0)
        & (df["oos_cagr_pct"] > 0)
    ]
    cols = [
        "tp_mode", "sl_mode", "step_mode", "step_val", "step_mult", "lot_mult", "tp_ratio",
        "max_levels", "sl_pct", "full_cagr_pct", "full_dd_pct", "full_calmar", "full_sharpe",
        "is_cagr_pct", "oos_cagr_pct", "full_sl_triggers", "full_swap"
    ]
    print(good.sort_values("full_calmar", ascending=False)[cols].head(20).to_string(index=False))


if __name__ == "__main__":
    main()
