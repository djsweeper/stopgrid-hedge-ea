import ctypes
import os
import time
import itertools
import numpy as np
import pandas as pd

from engine_wrapper import GridEngine
from diagnostics_utils import equity_curve_to_df, compute_yearly_breakdown, compute_monthly_stats

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
LIB_PATH = os.path.join(BASE_DIR, "libhedge_grid_engine.so")
BIN_PATH = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
META_PATH = os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


class HedgeConfig(ctypes.Structure):
    _fields_ = [
        ("start_idx", ctypes.c_int32),
        ("end_idx", ctypes.c_int32),
        ("variant", ctypes.c_int32),
        ("step_mode", ctypes.c_int32),
        ("lot_scheme", ctypes.c_int32),
        ("first_half", ctypes.c_int32),
        ("target_mode", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
        ("initial_balance", ctypes.c_double),
        ("base_lot", ctypes.c_double),
        ("step_val", ctypes.c_double),
        ("step_mult", ctypes.c_double),
        ("lot_mult", ctypes.c_double),
        ("target_val", ctypes.c_double),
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


class HedgeEngineV2:
    def __init__(self):
        self.lib = ctypes.CDLL(LIB_PATH)
        self.lib.load_data.argtypes = [ctypes.c_char_p]
        self.lib.load_data.restype = ctypes.c_int
        self.lib.run_hedge_batch.argtypes = [
            ctypes.POINTER(HedgeConfig), ctypes.POINTER(HedgeResult), ctypes.c_int32,
        ]
        self.lib.run_hedge_detailed.argtypes = [
            ctypes.POINTER(HedgeConfig), ctypes.POINTER(HedgeResult),
            ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int32),
        ]
        self.lib.run_hedge_round_log.argtypes = [
            ctypes.POINTER(HedgeConfig), ctypes.POINTER(HedgeResult),
            ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int32),
            ctypes.c_char_p,
        ]
        self.lib.run_hedge_round_log.restype = ctypes.c_int

        if self.lib.load_data(BIN_PATH.encode("utf-8")) != 0:
            raise RuntimeError("load_data failed")
        meta = np.load(META_PATH)
        self.n_bars = int(meta["n_bars"])
        self.n_days = int(meta["n_days"])
        self.oos_start_idx = int(meta["oos_start_idx"])
        self.unique_day_sec = meta["unique_day_sec"]

    def make(self, start_idx=0, end_idx=None, step_mode=2, first_half=1, target_mode=0,
             initial_balance=10000.0, base_lot=0.01, step_val=1.0, step_mult=1.0,
             lot_mult=2.0, target_val=10.0, swap_l=0.045, swap_s=0.005):
        if end_idx is None:
            end_idx = self.n_bars
        return HedgeConfig(
            start_idx=start_idx, end_idx=end_idx, variant=0, step_mode=step_mode,
            lot_scheme=0, first_half=first_half, target_mode=target_mode, _pad=0,
            initial_balance=initial_balance, base_lot=base_lot, step_val=step_val,
            step_mult=step_mult, lot_mult=lot_mult, target_val=target_val,
            leverage=500.0, stopout_level=0.50, comm_per_lot=7.0,
            swap_long_annual=swap_l, swap_short_annual=swap_s, max_lots_cap=100.0,
        )

    @staticmethod
    def _to_dict(r):
        return {
            "blown": int(r.blown),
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
            "max_b": int(r.max_buy_lvl),
            "max_s": int(r.max_sell_lvl),
            "max_ord": int(r.max_total_orders_round),
            "max_lots": float(r.max_open_lots),
            "max_rd_d": float(r.max_round_days),
            "avg_rd_min": float(r.avg_round_min),
        }

    def run_batch(self, cfgs):
        n = len(cfgs)
        ac = (HedgeConfig * n)(*cfgs)
        ar = (HedgeResult * n)()
        self.lib.run_hedge_batch(ac, ar, n)
        return [self._to_dict(ar[i]) for i in range(n)]

    def run_detailed_with_log(self, cfg, csv_path):
        res = HedgeResult()
        eq = np.zeros(self.n_days + 5, dtype=np.float64)
        nd = ctypes.c_int32(0)
        self.lib.run_hedge_round_log(
            ctypes.byref(cfg), ctypes.byref(res),
            eq.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            ctypes.byref(nd),
            csv_path.encode("utf-8"),
        )
        return self._to_dict(res), eq[: int(nd.value)].copy()


def build_finetune_grid():
    rows = []
    # (step_mode, first_half, step_val, step_mult, lot_mult, target_mode, target_val)
    # 1. D1 ATR with Fixed USD Targets ($5, $10, $15, $20, $30): 7 * 1 * 3 * 5 * 5 = 525 (focus first_half=1 which dominated!)
    for sv, stpm, lm, tv in itertools.product(
        [0.45, 0.60, 0.80, 1.00, 1.25, 1.50, 1.80],
        [1.00, 1.15, 1.25],
        [1.75, 2.00, 2.25, 2.50, 3.00],
        [5.0, 10.0, 15.0, 20.0, 30.0],
    ):
        rows.append((2, 1, sv, stpm, lm, 0, tv))

    # 2. D1 ATR with DYNAMIC ATR-SCALED Targets (0.25x, 0.40x, 0.60x, 0.85x, 1.20x D1 ATR * 0.01 lot): 7 * 2 * 3 * 5 * 5 = 1,050? Use 2 step_mults -> 700
    for sv, fh, stpm, lm, tv in itertools.product(
        [0.45, 0.60, 0.80, 1.00, 1.25, 1.50, 1.80],
        [1, 0],
        [1.00, 1.20],
        [1.75, 2.00, 2.25, 2.50, 3.00],
        [0.25, 0.45, 0.70, 1.00, 1.40],
    ):
        rows.append((2, fh, sv, stpm, lm, 1, tv))

    # 3. Pct % with Dynamic ATR-Scaled Targets & Fixed $15/$25: 5 * 2 * 4 * 4 = 160
    for sv, stpm, lm, tv in itertools.product(
        [0.60, 1.00, 1.50, 2.00, 2.50],
        [1.00, 1.20],
        [1.75, 2.00, 2.50, 3.00],
        [0.40, 0.75, 1.20],
    ):
        rows.append((1, 1, sv, stpm, lm, 1, tv))
    return rows


def main():
    eng = HedgeEngineV2()
    rows = build_finetune_grid()
    print(f"Stage 6 Fine-Tuning Stop-Grid Hedge: {len(rows):,} configs", flush=True)

    t0 = time.time()
    r_is = eng.run_batch([eng.make(0, eng.oos_start_idx, sm, fh, tm, 10000.0, 0.01, sv, stpm, lm, tv) for (sm, fh, sv, stpm, lm, tm, tv) in rows])
    print(f"[IS] {len(rows):,} in {time.time()-t0:.1f}s | Surv: {sum(r['blown']==0 for r in r_is):,}", flush=True)

    t1 = time.time()
    r_oos = eng.run_batch([eng.make(eng.oos_start_idx, eng.n_bars, sm, fh, tm, 10000.0, 0.01, sv, stpm, lm, tv) for (sm, fh, sv, stpm, lm, tm, tv) in rows])
    print(f"[OOS] {len(rows):,} in {time.time()-t1:.1f}s | Surv: {sum(r['blown']==0 for r in r_oos):,}", flush=True)

    t2 = time.time()
    r_full = eng.run_batch([eng.make(0, eng.n_bars, sm, fh, tm, 10000.0, 0.01, sv, stpm, lm, tv) for (sm, fh, sv, stpm, lm, tm, tv) in rows])
    print(f"[FULL] {len(rows):,} in {time.time()-t2:.1f}s | Surv: {sum(r['blown']==0 for r in r_full):,}", flush=True)

    SM = {0: "Fixed_$", 1: "Pct_%", 2: "D1_ATR"}
    TM = {0: "FixedUSD", 1: "DynATR"}

    recs = []
    for i, (sm, fh, sv, stpm, lm, tm, tv) in enumerate(rows):
        ri, ro, rf = r_is[i], r_oos[i], r_full[i]
        recs.append({
            "step_mode": SM[sm], "sm_id": sm, "fh": fh, "step_val": sv, "step_mult": stpm,
            "lot_mult": lm, "tgt_mode": TM[tm], "tm_id": tm, "tgt_val": tv,
            "ok3": int(ri["blown"] == 0 and ro["blown"] == 0 and rf["blown"] == 0),
            "full_cagr": rf["cagr_pct"], "full_dd": rf["max_dd_pct"], "full_dd_usd": rf["max_dd_usd"],
            "full_calmar": rf["calmar"], "full_sharpe": rf["sharpe"],
            "is_cagr": ri["cagr_pct"], "oos_cagr": ro["cagr_pct"], "oos_dd": ro["max_dd_pct"],
            "rounds": rf["rounds"], "max_b": rf["max_b"], "max_s": rf["max_s"],
            "max_lots": rf["max_lots"], "avg_min": rf["avg_rd_min"], "swap": rf["swap"],
        })
    df = pd.DataFrame(recs)
    df.to_parquet(os.path.join(RESULTS_DIR, "stage6_hedge_finetune.parquet"), index=False)

    ok = df[df["ok3"] == 1].copy()
    print(f"\nSurvived IS + OOS + FULL: {len(ok):,} / {len(df):,} ({len(ok)/len(df)*100:.1f}%)")
    for tm_name, g in ok.groupby("tgt_mode"):
        print(f"  {tm_name:10s}: {len(g):4d} survived | Top Calmar = {g['full_calmar'].max():.3f} | Top CAGR = {g['full_cagr'].max():.1f}%")

    # Select Top 24 candidates across categories for 30-Start-Offset Monte Carlo Verification!
    cands = pd.concat([
        ok[(ok["tgt_mode"] == "DynATR") & (ok["full_dd"] <= 20.0)].sort_values("full_calmar", ascending=False).head(6),
        ok[(ok["tgt_mode"] == "DynATR") & (ok["full_dd"] > 20.0)].sort_values("full_calmar", ascending=False).head(6),
        ok[(ok["tgt_mode"] == "FixedUSD") & (ok["tgt_val"] <= 10.0)].sort_values("full_calmar", ascending=False).head(6),
        ok[(ok["tgt_mode"] == "FixedUSD") & (ok["tgt_val"] >= 15.0)].sort_values("full_calmar", ascending=False).head(6),
    ]).drop_duplicates().reset_index(drop=True)

    full_starts = [k * 4320 + (k * 137) % 1440 for k in range(20)]
    oos_starts = [eng.oos_start_idx + k * 4320 + (k * 193) % 1440 for k in range(10)]

    mc_rows = []
    for _, row in cands.iterrows():
        sm_id, fh, sv, stpm, lm, tm_id, tv = int(row["sm_id"]), int(row["fh"]), float(row["step_val"]), float(row["step_mult"]), float(row["lot_mult"]), int(row["tm_id"]), float(row["tgt_val"])
        rf_mc = eng.run_batch([eng.make(st, eng.n_bars, sm_id, fh, tm_id, 10000.0, 0.01, sv, stpm, lm, tv) for st in full_starts])
        ro_mc = eng.run_batch([eng.make(st, eng.n_bars, sm_id, fh, tm_id, 10000.0, 0.01, sv, stpm, lm, tv) for st in oos_starts])
        rsf = eng.run_batch([eng.make(0, eng.n_bars, sm_id, fh, tm_id, 10000.0, 0.01, sv, stpm, lm, tv, swap_l=0.0, swap_s=0.0)])[0]
        f_ok = [r for r in rf_mc if r["blown"] == 0]
        o_ok = [r for r in ro_mc if r["blown"] == 0]
        mc_rows.append({
            "step_mode": row["step_mode"], "fh": fh, "s": sv, "sm": stpm, "lm": lm,
            "tgt_mode": row["tgt_mode"], "tv": tv,
            "MC_Full": f"{len(f_ok)}/20", "MC_OOS": f"{len(o_ok)}/10",
            "MC_All": len(f_ok) + len(o_ok),
            "Med_CAGR%": np.median([r["cagr_pct"] for r in f_ok]) if f_ok else -100.0,
            "Med_DD%": np.median([r["max_dd_pct"] for r in f_ok]) if f_ok else 100.0,
            "Worst_DD%": np.max([r["max_dd_pct"] for r in f_ok]) if f_ok else 100.0,
            "Med_Calmar": np.median([r["calmar"] for r in f_ok]) if f_ok else -99.0,
            "Med_Sharpe": np.median([r["sharpe"] for r in f_ok]) if f_ok else 0.0,
            "SF_CAGR%": rsf["cagr_pct"], "SF_DD%": rsf["max_dd_pct"],
            "Rounds": int(np.median([r["rounds"] for r in f_ok])) if f_ok else 0,
            "Avg_Min": np.median([r["avg_rd_min"] for r in f_ok]) if f_ok else 0.0,
            "Max_Lots": np.max([r["max_lots"] for r in f_ok]) if f_ok else 0.0,
        })

    mc_df = pd.DataFrame(mc_rows).sort_values(["MC_All", "Med_Calmar"], ascending=[False, False])
    mc_df.to_parquet(os.path.join(RESULTS_DIR, "stage6_mc_winners.parquet"), index=False)
    print("\n=== STAGE 6 MONTE CARLO 30-START VERIFIED WINNERS ===")
    print(mc_df.to_string(index=False, float_format=lambda x: f"{x:,.2f}"))


if __name__ == "__main__":
    main()
