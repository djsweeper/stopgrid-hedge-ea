import ctypes
import os
import json
import time
import numpy as np
import pandas as pd

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
LIB_PATH = os.path.join(BASE_DIR, "libadv_engine.so")
BIN_PATH = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
META_PATH = os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


class AdvConfig(ctypes.Structure):
    _fields_ = [
        ("start_idx", ctypes.c_int32),
        ("end_idx", ctypes.c_int32),
        ("step_mode", ctypes.c_int32),
        ("first_half", ctypes.c_int32),
        ("target_mode", ctypes.c_int32),
        ("decay_orders", ctypes.c_int32),
        ("n_instances", ctypes.c_int32),
        ("stagger_bars", ctypes.c_int32),
        ("enable_buyonly", ctypes.c_int32),
        ("monthly_withdraw", ctypes.c_int32),
        ("is_jpy_quote", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
        ("initial_balance", ctypes.c_double),
        ("base_lot", ctypes.c_double),
        ("step_val", ctypes.c_double),
        ("step_mult", ctypes.c_double),
        ("lot_mult", ctypes.c_double),
        ("target_val", ctypes.c_double),
        ("decay_target_usd", ctypes.c_double),
        ("slippage_entry", ctypes.c_double),
        ("slippage_close", ctypes.c_double),
        ("ratchet_step_usd", ctypes.c_double),
        ("ratchet_max_mult", ctypes.c_double),
        ("bo_base_lot", ctypes.c_double),
        ("bo_step_atr", ctypes.c_double),
        ("bo_step_mult", ctypes.c_double),
        ("bo_lot_mult", ctypes.c_double),
        ("bo_tp_ratio", ctypes.c_double),
        ("contract_size", ctypes.c_double),
        ("min_step_floor", ctypes.c_double),
        ("leverage", ctypes.c_double),
        ("stopout_level", ctypes.c_double),
        ("comm_per_lot", ctypes.c_double),
        ("swap_long_annual", ctypes.c_double),
        ("swap_short_annual", ctypes.c_double),
    ]


class AdvResult(ctypes.Structure):
    _fields_ = [
        ("blown", ctypes.c_int32),
        ("blown_bar", ctypes.c_int32),
        ("blown_ts", ctypes.c_int64),
        ("final_balance", ctypes.c_double),
        ("final_equity", ctypes.c_double),
        ("total_withdrawn", ctypes.c_double),
        ("total_wealth", ctypes.c_double),
        ("total_return_pct", ctypes.c_double),
        ("cagr_pct", ctypes.c_double),
        ("max_dd_pct", ctypes.c_double),
        ("max_dd_usd", ctypes.c_double),
        ("calmar", ctypes.c_double),
        ("daily_sharpe", ctypes.c_double),
        ("total_comm", ctypes.c_double),
        ("total_swap", ctypes.c_double),
        ("total_slippage_cost", ctypes.c_double),
        ("rounds_closed", ctypes.c_int32),
        ("bo_baskets_closed", ctypes.c_int32),
        ("max_orders_round", ctypes.c_int32),
        ("max_open_lots", ctypes.c_double),
        ("max_round_days", ctypes.c_double),
        ("avg_round_min", ctypes.c_double),
        ("min_margin_level_pct", ctypes.c_double),
        ("payback_days", ctypes.c_int32),
    ]


class AdvEngine:
    def __init__(self, bin_path=BIN_PATH, meta_path=META_PATH):
        self.lib = ctypes.CDLL(LIB_PATH)
        self.lib.load_data.argtypes = [ctypes.c_char_p]
        self.lib.load_data.restype = ctypes.c_int
        self.lib.run_adv_batch.argtypes = [ctypes.POINTER(AdvConfig), ctypes.POINTER(AdvResult), ctypes.c_int32]
        self.lib.run_adv_detailed.argtypes = [
            ctypes.POINTER(AdvConfig), ctypes.POINTER(AdvResult),
            ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int32),
        ]
        self.load(bin_path, meta_path)

    def load(self, bin_path, meta_path):
        rc = self.lib.load_data(bin_path.encode("utf-8"))
        if rc != 0:
            raise RuntimeError(f"load_data failed {rc} on {bin_path}")
        meta = np.load(meta_path)
        self.n_bars = int(meta["n_bars"])
        self.n_days = int(meta["n_days"])
        self.oos_start_idx = int(meta["oos_start_idx"])
        self.unique_day_sec = meta["unique_day_sec"]

    def make(self, **kw):
        defaults = dict(
            start_idx=0, end_idx=self.n_bars, step_mode=2, first_half=1, target_mode=0,
            decay_orders=0, n_instances=1, stagger_bars=0, enable_buyonly=0,
            monthly_withdraw=0, is_jpy_quote=0, _pad=0,
            initial_balance=10000.0, base_lot=0.01, step_val=0.60, step_mult=1.0,
            lot_mult=2.0, target_val=30.0, decay_target_usd=0.0,
            slippage_entry=0.0, slippage_close=0.0,
            ratchet_step_usd=0.0, ratchet_max_mult=5.0,
            bo_base_lot=0.01, bo_step_atr=0.75, bo_step_mult=1.15, bo_lot_mult=2.0, bo_tp_ratio=0.35,
            contract_size=100.0, min_step_floor=1.0, leverage=500.0, stopout_level=0.50,
            comm_per_lot=7.0, swap_long_annual=0.045, swap_short_annual=0.005,
        )
        defaults.update(kw)
        return AdvConfig(**defaults)

    @staticmethod
    def _d(r):
        return {k: getattr(r, k) for k, _ in AdvResult._fields_}

    def run_batch(self, cfgs):
        n = len(cfgs)
        ac = (AdvConfig * n)(*cfgs)
        ar = (AdvResult * n)()
        self.lib.run_adv_batch(ac, ar, n)
        return [self._d(ar[i]) for i in range(n)]

    def run_detailed(self, cfg):
        r = AdvResult()
        eq = np.zeros(self.n_days + 5, dtype=np.float64)
        nd = ctypes.c_int32(0)
        self.lib.run_adv_detailed(ctypes.byref(cfg), ctypes.byref(r), eq.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), ctypes.byref(nd))
        return self._d(r), eq[: int(nd.value)].copy()


def mc30_eval(eng, base_kw, label=""):
    full_starts = [k * 4320 + (k * 137) % 1440 for k in range(20)]
    oos_starts = [eng.oos_start_idx + k * 4320 + (k * 193) % 1440 for k in range(10)]
    rf = eng.run_batch([eng.make(**{**base_kw, "start_idx": st}) for st in full_starts])
    ro = eng.run_batch([eng.make(**{**base_kw, "start_idx": st}) for st in oos_starts])
    f_ok = [r for r in rf if r["blown"] == 0]
    o_ok = [r for r in ro if r["blown"] == 0]
    res = {
        "label": label,
        "mc_full": f"{len(f_ok)}/20",
        "mc_oos": f"{len(o_ok)}/10",
        "mc_tot": len(f_ok) + len(o_ok),
        "med_cagr": float(np.median([r["cagr_pct"] for r in f_ok])) if f_ok else -100.0,
        "med_dd": float(np.median([r["max_dd_pct"] for r in f_ok])) if f_ok else 100.0,
        "worst_dd": float(np.max([r["max_dd_pct"] for r in f_ok])) if f_ok else 100.0,
        "med_calmar": float(np.median([r["calmar"] for r in f_ok])) if f_ok else -99.0,
        "med_sharpe": float(np.median([r["daily_sharpe"] for r in f_ok])) if f_ok else 0.0,
        "med_max_d": float(np.median([r["max_round_days"] for r in f_ok])) if f_ok else 0.0,
        "med_slip": float(np.median([r["total_slippage_cost"] for r in f_ok])) if f_ok else 0.0,
        "min_ml": float(np.min([r["min_margin_level_pct"] for r in f_ok])) if f_ok else 0.0,
    }
    print(f"{label:48s} | MC={res['mc_full']:5s}+{res['mc_oos']:5s} ({res['mc_tot']:2d}/30) | CAGR={res['med_cagr']:+6.2f}% | DD={res['med_dd']:5.1f}% (W:{res['worst_dd']:5.1f}%) | Cal={res['med_calmar']:5.2f} | Sh={res['med_sharpe']:4.2f} | MaxStuck={res['med_max_d']:5.1f}d | Slip=${res['med_slip']:,.0f}")
    return res


def main():
    eng = AdvEngine()
    out_summary = {}

    print("=================================================================")
    print("EXP 1A: SLIPPAGE STRESS TEST ON STOP-GRID HEDGE #1 (30-START MC)")
    print("=================================================================")
    exp1a = []
    for slip in [0.0, 0.25, 0.50, 1.00, 1.50, 2.00]:
        exp1a.append(mc30_eval(
            eng,
            dict(step_val=0.60, step_mult=1.0, lot_mult=2.0, target_mode=0, target_val=30.0, slippage_entry=slip, slippage_close=slip * 0.5),
            f"Hedge#1 ($30) Slip Entry=${slip:.2f} / Exit=${slip*0.5:.2f}",
        ))
    for slip in [0.0, 0.50, 1.00, 2.00]:
        exp1a.append(mc30_eval(
            eng,
            dict(step_val=0.60, step_mult=1.0, lot_mult=2.0, target_mode=1, target_val=0.70, slippage_entry=slip, slippage_close=slip * 0.5),
            f"Hedge#2 (DynATR 0.7x) Slip=${slip:.2f}/${slip*0.5:.2f}",
        ))
    out_summary["exp1a_slippage"] = exp1a

    print("\n=================================================================")
    print("EXP 1B: TRUE SINGLE-ACCOUNT SHARED-MARGIN M1 INTRA-BAR COMBO")
    print("=================================================================")
    exp1b = []
    combos = [
        ("Shared $10k: BuyOnly-A + Hedge#1 (Slip $0)", dict(initial_balance=10000.0, enable_buyonly=1, bo_step_atr=4.0, bo_tp_ratio=0.60, step_val=0.60, lot_mult=2.0, target_val=30.0)),
        ("Shared $10k: BuyOnly-A + Hedge#1 (Slip $0.50)", dict(initial_balance=10000.0, enable_buyonly=1, bo_step_atr=4.0, bo_tp_ratio=0.60, step_val=0.60, lot_mult=2.0, target_val=30.0, slippage_entry=0.50, slippage_close=0.25)),
        ("Shared $10k: BuyOnly-C + Hedge#1 (Slip $0)", dict(initial_balance=10000.0, enable_buyonly=1, bo_step_atr=0.75, bo_tp_ratio=0.35, step_val=0.60, lot_mult=2.0, target_val=30.0)),
        ("Shared $15k: BuyOnly-C + Hedge#1 (Slip $0)", dict(initial_balance=15000.0, enable_buyonly=1, bo_step_atr=0.75, bo_tp_ratio=0.35, step_val=0.60, lot_mult=2.0, target_val=30.0)),
        ("Shared $20k: BuyOnly-C + Hedge#1 (Slip $0)", dict(initial_balance=20000.0, enable_buyonly=1, bo_step_atr=0.75, bo_tp_ratio=0.35, step_val=0.60, lot_mult=2.0, target_val=30.0)),
        ("Shared $20k: BuyOnly-C + Hedge#1 (Slip $0.50)", dict(initial_balance=20000.0, enable_buyonly=1, bo_step_atr=0.75, bo_tp_ratio=0.35, step_val=0.60, lot_mult=2.0, target_val=30.0, slippage_entry=0.50, slippage_close=0.25)),
    ]
    for lbl, kw in combos:
        exp1b.append(mc30_eval(eng, kw, lbl))
    out_summary["exp1b_shared_account"] = exp1b

    print("\n=================================================================")
    print("EXP 2A: ADAPTIVE TARGET DECAY (BREAKEVEN / $5 ESCAPE ON DEEP ROUNDS)")
    print("=================================================================")
    exp2a = []
    for d_ord, d_tgt in [(0, 30.0), (5, 5.0), (5, 0.0), (6, 5.0), (6, 0.0), (7, 0.0), (8, 0.0)]:
        exp2a.append(mc30_eval(
            eng,
            dict(step_val=0.60, step_mult=1.0, lot_mult=2.0, target_mode=0, target_val=30.0, decay_orders=d_ord, decay_target_usd=d_tgt),
            f"Hedge#1 ($30) Decay@{d_ord}ord -> ${d_tgt:.0f}",
        ))
    # Also test Target Decay on DynATR 0.70x
    for d_ord, d_tgt in [(0, 0.0), (5, 0.0), (6, 0.0), (7, 0.0)]:
        exp2a.append(mc30_eval(
            eng,
            dict(step_val=0.60, step_mult=1.0, lot_mult=2.0, target_mode=1, target_val=0.70, decay_orders=d_ord, decay_target_usd=d_tgt),
            f"Hedge#2 (DynATR) Decay@{d_ord}ord -> ${d_tgt:.0f}",
        ))
    out_summary["exp2a_target_decay"] = exp2a

    print("\n=================================================================")
    print("EXP 2B: MULTI-INSTANCE STAGGERED STOP-GRID HEDGE (2, 3, 4 PARALLEL)")
    print("=================================================================")
    exp2b = []
    for n_i, stag_h, cap in [(1, 0, 10000.0), (2, 12, 10000.0), (3, 8, 10000.0), (3, 24, 10000.0), (2, 12, 20000.0), (3, 8, 20000.0), (4, 6, 20000.0)]:
        exp2b.append(mc30_eval(
            eng,
            dict(initial_balance=cap, step_val=0.60, step_mult=1.0, lot_mult=2.0, target_mode=0, target_val=30.0, n_instances=n_i, stagger_bars=stag_h * 60),
            f"{n_i}x Stagger({stag_h}h) Hedge#1 on ${int(cap):,}",
        ))
    # Also 3x Stagger on Ultra-Safe $5 (1.50x ATR, sm=1.25, lm=2.5) on $10k!
    for n_i, stag_h in [(1, 0), (2, 12), (3, 8), (4, 6)]:
        exp2b.append(mc30_eval(
            eng,
            dict(initial_balance=10000.0, step_val=1.50, step_mult=1.25, lot_mult=2.5, target_mode=0, target_val=5.0, n_instances=n_i, stagger_bars=stag_h * 60),
            f"{n_i}x Stagger({stag_h}h) Safe$5 on $10,000",
        ))
    out_summary["exp2b_multi_instance"] = exp2b

    print("\n=================================================================")
    print("EXP 4: PROFIT-LOCK RATCHET COMPOUNDING vs MONTHLY WITHDRAWAL")
    print("=================================================================")
    exp4 = []
    # 4a. Baseline Fixed Lot
    exp4.append(mc30_eval(eng, dict(step_val=0.60, lot_mult=2.0, target_val=30.0), "Fixed 0.01 lot (Baseline)"))
    # 4b. Profit-Lock Ratchet (step up +0.01 lot per $10k / $15k / $20k / $25k balance when flat!)
    for rstep in [10000.0, 12500.0, 15000.0, 20000.0]:
        exp4.append(mc30_eval(
            eng,
            dict(step_val=0.60, lot_mult=2.0, target_val=30.0, ratchet_step_usd=rstep, ratchet_max_mult=10.0),
            f"Ratchet +0.01 lot / ${int(rstep):,} Bal (Hedge#1)",
        ))
    # 4c. Monthly Profit Withdrawal (withdraw excess > $10k when flat every 30 days)
    for lbl, kw in [
        ("Monthly Withdraw: Hedge#1 ($30) on $10k", dict(step_val=0.60, lot_mult=2.0, target_val=30.0, monthly_withdraw=1)),
        ("Monthly Withdraw: 2x Stagger Hedge#1 on $10k", dict(step_val=0.60, lot_mult=2.0, target_val=30.0, n_instances=2, stagger_bars=720, monthly_withdraw=1)),
        ("Monthly Withdraw: Shared $20k BuyC + Hedge#1", dict(initial_balance=20000.0, enable_buyonly=1, bo_step_atr=0.75, bo_tp_ratio=0.35, step_val=0.60, lot_mult=2.0, target_val=30.0, monthly_withdraw=1)),
    ]:
        r = eng.run_batch([eng.make(**kw)])[0]
        print(f"{lbl:48s} | blown={r['blown']} | FinalEq=${r['final_equity']:,.0f} | Withdrawn=${r['total_withdrawn']:,.0f} | TotalWealth=${r['total_wealth']:,.0f} | CAGR={r['cagr_pct']:+.2f}% | MaxDD={r['max_dd_pct']:.1f}% | Payback={r['payback_days']}d ({r['payback_days']/365.25:.1f}y)")
        exp4.append({"label": lbl, **r})
    out_summary["exp4_compounding_withdraw"] = exp4

    with open(os.path.join(RESULTS_DIR, "exp1_2_4_summary.json"), "w") as f:
        json.dump(out_summary, f, indent=2, default=str)
    print("\nSaved results/exp1_2_4_summary.json!")


if __name__ == "__main__":
    main()
