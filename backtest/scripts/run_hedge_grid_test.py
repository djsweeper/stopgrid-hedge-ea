import ctypes
import os
import time
import itertools
import numpy as np
import pandas as pd

LIB_PATH = "/home/antigravity/xauusd_grid_martingale/libhedge_grid_engine.so"
BIN_PATH = "/home/antigravity/xauusd_grid_martingale/data/xauusd_m1_prepped.bin"
META_PATH = "/home/antigravity/xauusd_grid_martingale/data/xauusd_m1_meta.npz"
RESULTS_DIR = "/home/antigravity/xauusd_grid_martingale/results"


class HedgeConfig(ctypes.Structure):
    _fields_ = [
        ("start_idx", ctypes.c_int32),
        ("end_idx", ctypes.c_int32),
        ("variant", ctypes.c_int32),
        ("step_mode", ctypes.c_int32),
        ("lot_scheme", ctypes.c_int32),
        ("first_half", ctypes.c_int32),
        ("initial_balance", ctypes.c_double),
        ("base_lot", ctypes.c_double),
        ("step_val", ctypes.c_double),
        ("step_mult", ctypes.c_double),
        ("lot_mult", ctypes.c_double),
        ("target_usd", ctypes.c_double),
        ("leverage", ctypes.c_double),
        ("stopout_level", ctypes.c_double),
        ("comm_per_lot", ctypes.c_double),
        ("swap_long_annual", ctypes.c_double),
        ("swap_short_annual", ctypes.c_double),
        ("max_lots_cap", ctypes.c_double),
    ]


class HedgeResult(ctypes.Structure):
    _fields_ = [
        ("blown", ctypes.c_int32),
        ("blown_bar", ctypes.c_int32),
        ("blown_ts", ctypes.c_int64),
        ("final_balance", ctypes.c_double),
        ("final_equity", ctypes.c_double),
        ("total_return_pct", ctypes.c_double),
        ("cagr_pct", ctypes.c_double),
        ("max_dd_pct", ctypes.c_double),
        ("max_dd_usd", ctypes.c_double),
        ("calmar", ctypes.c_double),
        ("daily_sharpe", ctypes.c_double),
        ("total_comm", ctypes.c_double),
        ("total_swap", ctypes.c_double),
        ("gross_pnl", ctypes.c_double),
        ("rounds_closed", ctypes.c_int32),
        ("total_orders", ctypes.c_int32),
        ("max_buy_lvl", ctypes.c_int32),
        ("max_sell_lvl", ctypes.c_int32),
        ("max_total_orders_round", ctypes.c_int32),
        ("max_open_lots", ctypes.c_double),
        ("max_round_days", ctypes.c_double),
        ("avg_round_min", ctypes.c_double),
        ("min_margin_level_pct", ctypes.c_double),
    ]


class HedgeEngine:
    def __init__(self):
        self.lib = ctypes.CDLL(LIB_PATH)
        self.lib.load_data.argtypes = [ctypes.c_char_p]
        self.lib.load_data.restype = ctypes.c_int
        self.lib.run_hedge_batch.argtypes = [
            ctypes.POINTER(HedgeConfig),
            ctypes.POINTER(HedgeResult),
            ctypes.c_int32,
        ]
        self.lib.run_hedge_batch.restype = None
        rc = self.lib.load_data(BIN_PATH.encode("utf-8"))
        if rc != 0:
            raise RuntimeError(f"load_data failed: {rc}")
        meta = np.load(META_PATH)
        self.n_bars = int(meta["n_bars"])
        self.oos_start_idx = int(meta["oos_start_idx"])

    def make(self, start_idx=0, end_idx=None, variant=0, step_mode=0, lot_scheme=0, first_half=1,
             initial_balance=10000.0, base_lot=0.01, step_val=5.0, step_mult=1.0, lot_mult=2.0,
             target_usd=5.0, swap_l=0.045, swap_s=0.005):
        if end_idx is None:
            end_idx = self.n_bars
        return HedgeConfig(
            start_idx=start_idx, end_idx=end_idx, variant=variant, step_mode=step_mode,
            lot_scheme=lot_scheme, first_half=first_half, initial_balance=initial_balance,
            base_lot=base_lot, step_val=step_val, step_mult=step_mult, lot_mult=lot_mult,
            target_usd=target_usd, leverage=500.0, stopout_level=0.50, comm_per_lot=7.0,
            swap_long_annual=swap_l, swap_short_annual=swap_s, max_lots_cap=100.0,
        )

    def run_batch(self, cfgs):
        n = len(cfgs)
        arr_c = (HedgeConfig * n)(*cfgs)
        arr_r = (HedgeResult * n)()
        self.lib.run_hedge_batch(arr_c, arr_r, n)
        out = []
        for i in range(n):
            r = arr_r[i]
            out.append({
                "blown": int(r.blown),
                "blown_ts": int(r.blown_ts),
                "final_equity": float(r.final_equity),
                "total_return_pct": float(r.total_return_pct),
                "cagr_pct": float(r.cagr_pct),
                "max_dd_pct": float(r.max_dd_pct),
                "max_dd_usd": float(r.max_dd_usd),
                "calmar": float(r.calmar),
                "sharpe": float(r.daily_sharpe),
                "comm": float(r.total_comm),
                "swap": float(r.total_swap),
                "rounds": int(r.rounds_closed),
                "orders": int(r.total_orders),
                "max_b": int(r.max_buy_lvl),
                "max_s": int(r.max_sell_lvl),
                "max_ord_rd": int(r.max_total_orders_round),
                "max_lots": float(r.max_open_lots),
                "max_rd_d": float(r.max_round_days),
                "avg_rd_min": float(r.avg_round_min),
            })
        return out


def build_configs():
    rows = []
    # (variant, step_mode, lot_scheme, first_half, step_val, step_mult, lot_mult, target_usd)
    # 1. Variant 0: User's Symmetric Stop-Grid Hedge
    step_grids = {
        0: [3.0, 5.0, 8.0, 12.0, 20.0, 35.0, 60.0],    # Fixed $
        1: [0.20, 0.35, 0.60, 1.00, 1.50, 2.50],       # Pct %
        2: [0.20, 0.35, 0.60, 1.00, 1.50, 2.50],       # D1 ATR
    }
    # Geometric lot scheme: 19 * 2 * 2 * 4 * 3 = 912
    for sm, svals in step_grids.items():
        for sv, fh, stpm, lm, tgt in itertools.product(
            svals, [1, 0], [1.0, 1.2], [1.5, 2.0, 2.5, 3.0], [5.0, 10.0, 25.0]
        ):
            rows.append((0, sm, 0, fh, sv, stpm, lm, tgt))

    # Linear lot scheme (0.01, 0.02, 0.03, 0.04...): 19 * 2 * 3 = 114
    for sm, svals in step_grids.items():
        for sv, fh, tgt in itertools.product(svals, [1, 0], [5.0, 10.0, 25.0]):
            rows.append((0, sm, 1, fh, sv, 1.0, 1.0, tgt))

    # 2. Variant 1: Classic 2-Line Zone Recovery comparison: 12 * 3 * 3 = 108
    zr_grids = {0: [5.0, 10.0, 20.0, 40.0], 1: [0.3, 0.6, 1.2, 2.5], 2: [0.3, 0.6, 1.2, 2.5]}
    for sm, svals in zr_grids.items():
        for sv, lm, tgt in itertools.product(svals, [1.5, 2.0, 2.5], [5.0, 10.0, 25.0]):
            rows.append((1, sm, 0, 1, sv, 1.0, lm, tgt))
    return rows


def run_eval(eng, rows, start_idx, end_idx, init_bal, swap_l, swap_s, label):
    t0 = time.time()
    cfgs = [
        eng.make(
            start_idx=start_idx, end_idx=end_idx, variant=v, step_mode=sm,
            lot_scheme=ls, first_half=fh, initial_balance=init_bal,
            step_val=sv, step_mult=stpm, lot_mult=lm, target_usd=tgt,
            swap_l=swap_l, swap_s=swap_s,
        )
        for (v, sm, ls, fh, sv, stpm, lm, tgt) in rows
    ]
    res = eng.run_batch(cfgs)
    dt = time.time() - t0
    surv = sum(1 for r in res if r["blown"] == 0)
    prof = sum(1 for r in res if r["blown"] == 0 and r["total_return_pct"] > 0)
    print(f"[{label}] {len(cfgs):,} sims in {dt:.1f}s | Survived: {surv:,} ({surv/len(cfgs)*100:.1f}%) | Profitable: {prof:,}", flush=True)
    return res


def main():
    eng = HedgeEngine()
    rows = build_configs()
    print(f"Testing User's Stop-Grid Hedge & Zone Recovery: {len(rows):,} configs", flush=True)

    r_is = run_eval(eng, rows, 0, eng.oos_start_idx, 10000.0, 0.045, 0.005, "$10k IS StdSwap")
    r_oos = run_eval(eng, rows, eng.oos_start_idx, eng.n_bars, 10000.0, 0.045, 0.005, "$10k OOS StdSwap")
    r_full = run_eval(eng, rows, 0, eng.n_bars, 10000.0, 0.045, 0.005, "$10k FULL StdSwap")
    r_sf = run_eval(eng, rows, 0, eng.n_bars, 10000.0, 0.0, 0.0, "$10k FULL SwapFree")

    SM = {0: "Fixed_$", 1: "Pct_%", 2: "D1_ATR"}
    VAR = {0: "StopGridHedge", 1: "ZoneRecovery2L"}
    LS = {0: "Geo", 1: "Lin"}

    recs = []
    for i, (v, sm, ls, fh, sv, stpm, lm, tgt) in enumerate(rows):
        ri, ro, rf, rsf = r_is[i], r_oos[i], r_full[i], r_sf[i]
        recs.append({
            "variant": VAR[v],
            "step_mode": SM[sm],
            "lot_scheme": LS[ls],
            "first_half": fh,
            "step_val": sv,
            "step_mult": stpm,
            "lot_mult": lm,
            "target_usd": tgt,
            "is_blown": ri["blown"],
            "is_cagr": ri["cagr_pct"],
            "is_dd": ri["max_dd_pct"],
            "oos_blown": ro["blown"],
            "oos_cagr": ro["cagr_pct"],
            "oos_dd": ro["max_dd_pct"],
            "full_blown": rf["blown"],
            "full_blown_ts": rf["blown_ts"],
            "full_ret": rf["total_return_pct"],
            "full_cagr": rf["cagr_pct"],
            "full_dd": rf["max_dd_pct"],
            "full_dd_usd": rf["max_dd_usd"],
            "full_calmar": rf["calmar"],
            "full_sharpe": rf["sharpe"],
            "full_rounds": rf["rounds"],
            "full_max_b": rf["max_b"],
            "full_max_s": rf["max_s"],
            "full_max_lots": rf["max_lots"],
            "full_avg_min": rf["avg_rd_min"],
            "full_max_d": rf["max_rd_d"],
            "full_comm": rf["comm"],
            "full_swap": rf["swap"],
            "sf_blown": rsf["blown"],
            "sf_cagr": rsf["cagr_pct"],
            "sf_dd": rsf["max_dd_pct"],
            "sf_calmar": rsf["calmar"],
        })

    df = pd.DataFrame(recs)
    df.to_parquet(os.path.join(RESULTS_DIR, "hedge_stopgrid_sweep.parquet"), index=False)

    print("\n=== SUMMARY BY VARIANT & STEP MODE ($10,000 / 0.01 lot) ===")
    for (v, sm), g in df.groupby(["variant", "step_mode"]):
        s_is = (g["is_blown"] == 0).mean() * 100
        s_oos = (g["oos_blown"] == 0).mean() * 100
        s_full = (g["full_blown"] == 0).mean() * 100
        s_all = ((g["is_blown"] == 0) & (g["oos_blown"] == 0) & (g["full_blown"] == 0)).sum()
        s_sf = (g["sf_blown"] == 0).mean() * 100
        best = g[g["full_blown"] == 0].sort_values("full_calmar", ascending=False).head(1)
        bstr = (
            f"s={best['step_val'].iloc[0]} fh={best['first_half'].iloc[0]} lm={best['lot_mult'].iloc[0]}({best['lot_scheme'].iloc[0]}) tgt=${best['target_usd'].iloc[0]} -> CAGR={best['full_cagr'].iloc[0]:+.1f}% DD={best['full_dd'].iloc[0]:.1f}% Cal={best['full_calmar'].iloc[0]:.2f}"
            if len(best) else "NONE"
        )
        print(f"{v:15s} | {sm:7s} | n={len(g):3d} | IS={s_is:4.1f}% | OOS={s_oos:4.1f}% | Full={s_full:4.1f}% | All3={s_all:3d} | SF_Full={s_sf:4.1f}% | Best: {bstr}")

    cols = [
        "variant", "step_mode", "lot_scheme", "first_half", "step_val", "step_mult", "lot_mult", "target_usd",
        "full_cagr", "full_dd", "full_dd_usd", "full_calmar", "full_sharpe",
        "is_cagr", "oos_cagr", "oos_dd", "full_rounds", "full_max_b", "full_max_s", "full_max_lots", "full_avg_min", "sf_cagr", "sf_calmar"
    ]
    ok3 = df[(df["is_blown"] == 0) & (df["oos_blown"] == 0) & (df["full_blown"] == 0)]
    print(f"\n=== TOP 20 SURVIVING ALL 3 (IS + OOS + FULL) AT $10,000 (n={len(ok3)}) ===")
    if len(ok3):
        print(ok3.sort_values("full_calmar", ascending=False)[cols].head(20).to_string(index=False))

    # Also check longest-surviving blown configs to see WHY & WHEN they blow up
    if len(ok3) < 10:
        print("\n=== TOP 10 SURVIVING FULL 10Y (OR LONGEST SURVIVING) ===")
        okf = df[df["full_blown"] == 0]
        if len(okf):
            print(okf.sort_values("full_calmar", ascending=False)[cols].head(10).to_string(index=False))
        else:
            df_b = df.copy()
            df_b["blown_dt"] = pd.to_datetime(df_b["full_blown_ts"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
            print(df_b.sort_values("full_blown_ts", ascending=False)[["variant","step_mode","lot_scheme","step_val","lot_mult","target_usd","blown_dt","full_rounds","full_max_b","full_max_s","full_max_lots","full_swap"]].head(15).to_string(index=False))


if __name__ == "__main__":
    main()
