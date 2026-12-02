import os
import time
import itertools
import numpy as np
import pandas as pd
from engine_wrapper import GridEngine

RESULTS_DIR = "/home/antigravity/xauusd_grid_martingale/results"
STEP_MODE_NAMES = {0: "Fixed_$", 1: "Pct_%", 2: "D1_ATR"}


def build_fine_buyonly_grid():
    """
    Fine-grained Buy-Only Grid Martingale optimization for heatmap & plateau stability analysis.
    """
    grids = {
        2: [0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0],     # D1 ATR (11)
        1: [0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0],     # Pct % (11)
        0: [10.0, 15.0, 20.0, 30.0, 40.0, 50.0, 75.0, 100.0, 150.0],       # Fixed $ (9)
    }
    lot_mults = [1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 2.0]          # 10
    step_mults = [1.0, 1.1, 1.2, 1.3]                                       # 4
    tp_ratios = [0.3, 0.5, 0.75, 1.0]                                       # 4

    rows = []
    # For D1_ATR and Pct_%: full 11 * 10 * 4 * 4 = 1,760 each -> 3,520? Let's use 3 step_mults & 3 tp_ratios = 990 each
    for sm in (2, 1):
        for sv, lm, stpm, tpr in itertools.product(
            grids[sm], lot_mults, [1.0, 1.15, 1.3], [0.35, 0.60, 0.85]
        ):
            rows.append((sm, sv, stpm, lm, tpr, 0, 0, 0.0))

    # Fixed $: 9 * 10 * 2 * 2 = 360
    for sv, lm, stpm, tpr in itertools.product(
        grids[0], lot_mults, [1.0, 1.2], [0.35, 0.75]
    ):
        rows.append((0, sv, stpm, lm, tpr, 0, 0, 0.0))

    # Also test protective SL on top D1_ATR & Pct_% BuyOnly combos (PerBasketSL 20%, 35% & MaxLvlHardSL 8, 10)
    for sm, svals in [(2, [1.0, 1.5, 2.0, 2.5, 3.5]), (1, [1.0, 1.5, 2.0, 3.0])]:
        for sv, lm, stpm, tpr in itertools.product(svals, [1.2, 1.4, 1.6, 1.8, 2.0], [1.0, 1.2], [0.50, 0.80]):
            rows.append((sm, sv, stpm, lm, tpr, 2, 0, 0.25))
            rows.append((sm, sv, stpm, lm, tpr, 2, 0, 0.40))
            rows.append((sm, sv, stpm, lm, tpr, 3, 8, 0.0))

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
                dir_mode=1,  # BuyOnly
                step_mode=sm,
                step_val=sv,
                step_mult=stpm,
                lot_mult=lm,
                tp_ratio=tpr,
                sl_mode=slm,
                max_levels=ml,
                sl_pct=slp,
                tp_mode=0,
                cooldown_bars=1440,
                swap_long_annual=swap_l,
                swap_short_annual=swap_s,
            )
            for (sm, sv, stpm, lm, tpr, slm, ml, slp) in chunk
        ]
        all_res.extend(eng.run_batch(cfgs))
    dt = time.time() - t0
    surv = sum(1 for r in all_res if r["blown"] == 0)
    print(f"[{label}] {n:,} sims in {dt:.1f}s | Survived: {surv:,} ({surv/n*100:.1f}%)", flush=True)
    return all_res


def compute_plateau_scores(df):
    """
    For each No-SL BuyOnly config, compute neighborhood stability across adjacent (step_val, lot_mult)
    for the same (step_mode, step_mult, tp_ratio):
      - nb_surv_rate: fraction of 3x3 neighbors surviving IS, OOS, and Full
      - nb_mean_calmar: mean Full Calmar across 3x3 neighbors (blown = 0.0)
      - nb_min_calmar: worst Full Calmar in 3x3 neighborhood
    """
    nosl = df[df["sl_mode"] == 0].copy()
    nb_surv = np.full(len(df), np.nan)
    nb_mean_cal = np.full(len(df), np.nan)
    nb_min_cal = np.full(len(df), np.nan)

    for (sm, stpm, tpr), g in nosl.groupby(["step_mode", "step_mult", "tp_ratio"]):
        svals = sorted(g["step_val"].unique())
        lvals = sorted(g["lot_mult"].unique())
        s_idx = {v: i for i, v in enumerate(svals)}
        l_idx = {v: i for i, v in enumerate(lvals)}
        lookup = {}
        for idx, row in g.iterrows():
            lookup[(s_idx[row["step_val"]], l_idx[row["lot_mult"]])] = row

        for idx, row in g.iterrows():
            si = s_idx[row["step_val"]]
            li = l_idx[row["lot_mult"]]
            cals = []
            survs = []
            for ds in (-1, 0, 1):
                for dl in (-1, 0, 1):
                    key = (si + ds, li + dl)
                    if key in lookup:
                        r = lookup[key]
                        ok = (r["is_blown"] == 0) and (r["oos_blown"] == 0) and (r["full_blown"] == 0)
                        survs.append(1.0 if ok else 0.0)
                        cals.append(r["full_calmar"] if ok else 0.0)
            nb_surv[idx] = np.mean(survs)
            nb_mean_cal[idx] = np.mean(cals)
            nb_min_cal[idx] = np.min(cals)

    df["nb_surv_rate"] = nb_surv
    df["nb_mean_calmar"] = nb_mean_cal
    df["nb_min_calmar"] = nb_min_cal
    return df


def main():
    eng = GridEngine()
    rows = build_fine_buyonly_grid()
    print(f"Stage 3B Fine BuyOnly + Plateau Grid: {len(rows):,} configs", flush=True)

    res_is = run_eval(eng, rows, 0, eng.oos_start_idx, 0.045, 0.005, "BuyOnly IS StdSwap")
    res_oos = run_eval(eng, rows, eng.oos_start_idx, eng.n_bars, 0.045, 0.005, "BuyOnly OOS StdSwap")
    res_full = run_eval(eng, rows, 0, eng.n_bars, 0.045, 0.005, "BuyOnly FULL StdSwap")
    res_sf = run_eval(eng, rows, 0, eng.n_bars, 0.0, 0.0, "BuyOnly FULL SwapFree")

    records = []
    for i, (sm, sv, stpm, lm, tpr, slm, ml, slp) in enumerate(rows):
        ri, ro, rf, rsf = res_is[i], res_oos[i], res_full[i], res_sf[i]
        records.append(
            {
                "step_mode": STEP_MODE_NAMES[sm],
                "step_val": sv,
                "step_mult": stpm,
                "lot_mult": lm,
                "tp_ratio": tpr,
                "sl_mode": slm,
                "max_levels": ml,
                "sl_pct": slp,
                "full_blown": rf["blown"],
                "full_ret_pct": rf["total_return_pct"],
                "full_cagr_pct": rf["cagr_pct"],
                "full_dd_pct": rf["max_dd_pct"],
                "full_dd_usd": rf["max_dd_usd"],
                "full_calmar": rf["calmar"],
                "full_sharpe": rf["daily_sharpe"],
                "full_sortino": rf["daily_sortino"],
                "full_comm": rf["total_comm"],
                "full_swap": rf["total_swap"],
                "full_gross_pnl": rf["gross_trading_pnl"],
                "full_baskets": rf["total_baskets_closed"],
                "full_trades": rf["total_trades"],
                "full_sl_triggers": rf["sl_triggers"],
                "full_max_lvl": rf["max_level_buy"],
                "full_max_lots": rf["max_open_lots"],
                "full_max_stuck_d": rf["max_stuck_days"],
                "full_min_ml_pct": rf["min_margin_level_pct"],
                "is_blown": ri["blown"],
                "is_cagr_pct": ri["cagr_pct"],
                "is_dd_pct": ri["max_dd_pct"],
                "is_calmar": ri["calmar"],
                "oos_blown": ro["blown"],
                "oos_cagr_pct": ro["cagr_pct"],
                "oos_dd_pct": ro["max_dd_pct"],
                "oos_calmar": ro["calmar"],
                "sf_blown": rsf["blown"],
                "sf_cagr_pct": rsf["cagr_pct"],
                "sf_dd_pct": rsf["max_dd_pct"],
                "sf_calmar": rsf["calmar"],
                "sf_sharpe": rsf["daily_sharpe"],
            }
        )

    df = pd.DataFrame(records)
    df = compute_plateau_scores(df)
    out_path = os.path.join(RESULTS_DIR, "stage3b_buyonly_fine.parquet")
    df.to_parquet(out_path, index=False)
    print(f"\nSaved {out_path} ({len(df):,} rows)")

    cols = [
        "step_mode", "step_val", "step_mult", "lot_mult", "tp_ratio",
        "full_cagr_pct", "full_dd_pct", "full_calmar", "full_sharpe",
        "nb_surv_rate", "nb_mean_calmar", "is_cagr_pct", "oos_cagr_pct",
        "full_max_lvl", "full_max_lots", "sf_cagr_pct", "sf_calmar"
    ]
    print("\n=== TOP 15 BUY-ONLY PLATEAU-STABLE WINNERS (100% 3x3 Neighbor Survival, Ranked by Plateau Calmar) ===")
    stable = df[
        (df["sl_mode"] == 0)
        & (df["is_blown"] == 0)
        & (df["oos_blown"] == 0)
        & (df["full_blown"] == 0)
        & (df["nb_surv_rate"] >= 0.99)
    ]
    print(stable.sort_values("nb_mean_calmar", ascending=False)[cols].head(15).to_string(index=False))

    print("\n=== TOP 10 BUY-ONLY WITH DD <= 30% (100% Neighbor Survival) ===")
    lowdd = stable[stable["full_dd_pct"] <= 30.0]
    print(lowdd.sort_values("full_calmar", ascending=False)[cols].head(10).to_string(index=False))

    print("\n=== TOP 10 BUY-ONLY WITH PROTECTIVE SL (Survive IS+OOS+Full) ===")
    with_sl = df[(df["sl_mode"] > 0) & (df["is_blown"] == 0) & (df["oos_blown"] == 0) & (df["full_blown"] == 0)]
    sl_cols = [
        "step_mode", "step_val", "step_mult", "lot_mult", "tp_ratio", "sl_mode", "max_levels", "sl_pct",
        "full_cagr_pct", "full_dd_pct", "full_calmar", "full_sharpe", "full_sl_triggers", "is_cagr_pct", "oos_cagr_pct"
    ]
    print(with_sl.sort_values("full_calmar", ascending=False)[sl_cols].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
