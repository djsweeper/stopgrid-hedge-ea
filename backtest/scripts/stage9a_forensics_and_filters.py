import ctypes
import os
import json
import time
import itertools
import numpy as np
import pandas as pd

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
LIB_PATH = os.path.join(BASE_DIR, "libfilter_slip_engine.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


class FilterConfig(ctypes.Structure):
    _fields_ = [
        ("start_idx", ctypes.c_int32),
        ("end_idx", ctypes.c_int32),
        ("step_mode", ctypes.c_int32),
        ("first_half", ctypes.c_int32),
        ("target_mode", ctypes.c_int32),
        ("decay_orders", ctypes.c_int32),
        ("session_start_h", ctypes.c_int32),
        ("session_end_h", ctypes.c_int32),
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
        ("max_spread_mult", ctypes.c_double),
        ("max_h1_d1_ratio", ctypes.c_double),
        ("min_h1_d1_ratio", ctypes.c_double),
        ("contract_size", ctypes.c_double),
        ("min_step_floor", ctypes.c_double),
        ("leverage", ctypes.c_double),
        ("stopout_level", ctypes.c_double),
        ("comm_per_lot", ctypes.c_double),
        ("swap_long_annual", ctypes.c_double),
        ("swap_short_annual", ctypes.c_double),
    ]


class FilterResult(ctypes.Structure):
    _fields_ = [
        ("blown", ctypes.c_int32),
        ("blown_ts", ctypes.c_int64),
        ("final_equity", ctypes.c_double),
        ("total_return_pct", ctypes.c_double),
        ("cagr_pct", ctypes.c_double),
        ("max_dd_pct", ctypes.c_double),
        ("max_dd_usd", ctypes.c_double),
        ("calmar", ctypes.c_double),
        ("daily_sharpe", ctypes.c_double),
        ("total_comm", ctypes.c_double),
        ("total_swap", ctypes.c_double),
        ("total_slip", ctypes.c_double),
        ("rounds_closed", ctypes.c_int32),
        ("max_orders_round", ctypes.c_int32),
        ("max_open_lots", ctypes.c_double),
        ("max_round_days", ctypes.c_double),
        ("avg_round_min", ctypes.c_double),
    ]


class FilterEngine:
    def __init__(self, bin_path, meta_path):
        self.lib = ctypes.CDLL(LIB_PATH)
        self.lib.load_data.argtypes = [ctypes.c_char_p]
        self.lib.load_data.restype = ctypes.c_int
        self.lib.get_median_spread.restype = ctypes.c_double
        self.lib.run_filter_batch.argtypes = [ctypes.POINTER(FilterConfig), ctypes.POINTER(FilterResult), ctypes.c_int32]
        self.lib.run_filter_detailed.argtypes = [
            ctypes.POINTER(FilterConfig), ctypes.POINTER(FilterResult),
            ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int32),
        ]
        self.load(bin_path, meta_path)

    def load(self, bin_path, meta_path):
        rc = self.lib.load_data(bin_path.encode("utf-8"))
        if rc != 0:
            raise RuntimeError(f"load_data failed {rc}")
        meta = np.load(meta_path)
        self.n_bars = int(meta["n_bars"])
        self.n_days = int(meta["n_days"])
        self.oos_start_idx = int(meta["oos_start_idx"])
        self.unique_day_sec = meta["unique_day_sec"]
        self.med_spread = float(self.lib.get_median_spread())

    def make(self, **kw):
        d = dict(
            start_idx=0, end_idx=self.n_bars, step_mode=2, first_half=1, target_mode=1,
            decay_orders=0, session_start_h=-1, session_end_h=-1, is_jpy_quote=0, _pad=0,
            initial_balance=10000.0, base_lot=0.01, step_val=0.60, step_mult=1.0,
            lot_mult=2.0, target_val=0.70, decay_target_usd=0.0,
            slippage_entry=0.0, slippage_close=0.0,
            max_spread_mult=0.0, max_h1_d1_ratio=0.0, min_h1_d1_ratio=0.0,
            contract_size=100.0, min_step_floor=1.0, leverage=500.0, stopout_level=0.50,
            comm_per_lot=7.0, swap_long_annual=0.045, swap_short_annual=0.005,
        )
        d.update(kw)
        return FilterConfig(**d)

    @staticmethod
    def _d(r):
        return {k: getattr(r, k) for k, _ in FilterResult._fields_}

    def run_batch(self, cfgs):
        n = len(cfgs)
        ac = (FilterConfig * n)(*cfgs)
        ar = (FilterResult * n)()
        self.lib.run_filter_batch(ac, ar, n)
        return [self._d(ar[i]) for i in range(n)]

    def run_detailed(self, cfg):
        r = FilterResult()
        eq = np.zeros(self.n_days + 5, dtype=np.float64)
        nd = ctypes.c_int32(0)
        self.lib.run_filter_detailed(ctypes.byref(cfg), ctypes.byref(r), eq.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), ctypes.byref(nd))
        return self._d(r), eq[: int(nd.value)].copy()


def mc20_eval(eng, base_kw, label=""):
    full_starts = [k * 5760 + (k * 137) % 1440 for k in range(12)]
    oos_starts = [eng.oos_start_idx + k * 4320 + (k * 193) % 1440 for k in range(8)]
    rf = eng.run_batch([eng.make(**{**base_kw, "start_idx": st}) for st in full_starts])
    ro = eng.run_batch([eng.make(**{**base_kw, "start_idx": st}) for st in oos_starts])
    f_ok = [r for r in rf if r["blown"] == 0]
    o_ok = [r for r in ro if r["blown"] == 0]
    tot = len(f_ok) + len(o_ok)
    med_cagr = float(np.median([r["cagr_pct"] for r in f_ok])) if f_ok else -100.0
    med_dd = float(np.median([r["max_dd_pct"] for r in f_ok])) if f_ok else 100.0
    worst_dd = float(np.max([r["max_dd_pct"] for r in f_ok])) if f_ok else 100.0
    med_cal = float(np.median([r["calmar"] for r in f_ok])) if f_ok else -99.0
    med_sh = float(np.median([r["daily_sharpe"] for r in f_ok])) if f_ok else 0.0
    med_rds = int(np.median([r["rounds_closed"] for r in f_ok])) if f_ok else 0
    med_stk = float(np.median([r["max_round_days"] for r in f_ok])) if f_ok else 0.0
    print(f"{label:48s} | MC={len(f_ok):2d}/12+{len(o_ok):2d}/8 ({tot:2d}/20) | CAGR={med_cagr:+6.2f}% | DD={med_dd:5.1f}% (W:{worst_dd:5.1f}%) | Cal={med_cal:5.2f} | Sh={med_sh:4.2f} | Rds={med_rds:4d} | MaxD={med_stk:5.1f}d", flush=True)
    return {"label": label, "mc_tot": tot, "mc_full": f"{len(f_ok)}/12", "mc_oos": f"{len(o_ok)}/8", "med_cagr": med_cagr, "med_dd": med_dd, "worst_dd": worst_dd, "med_cal": med_cal, "med_sh": med_sh, "rounds": med_rds, "max_d": med_stk}


def main():
    core4 = [
        ("XAUUSD", os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"), os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz"),
         dict(contract_size=100.0, is_jpy_quote=0, min_step_floor=1.0, base_lot=0.01, swap_long_annual=0.045, swap_short_annual=0.005, slippage_entry=0.25, slippage_close=0.12),
         dict(first_half=1, step_val=0.60, step_mult=1.0, lot_mult=2.0, target_mode=0, target_val=30.0, decay_orders=0)),
        ("LIGHTCMDUSD", os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_meta.npz"),
         dict(contract_size=1000.0, is_jpy_quote=0, min_step_floor=0.20, base_lot=0.01, swap_long_annual=0.040, swap_short_annual=0.010, slippage_entry=0.05, slippage_close=0.025),
         dict(first_half=1, step_val=0.50, step_mult=1.0, lot_mult=1.5, target_mode=1, target_val=1.15, decay_orders=0)),
        ("BRENTCMDUSD", os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_meta.npz"),
         dict(contract_size=1000.0, is_jpy_quote=0, min_step_floor=0.20, base_lot=0.01, swap_long_annual=0.040, swap_short_annual=0.010, slippage_entry=0.05, slippage_close=0.025),
         dict(first_half=1, step_val=1.20, step_mult=1.0, lot_mult=1.5, target_mode=1, target_val=1.15, decay_orders=6)),
        ("USDJPY", os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"), os.path.join(CROSS_DIR, "USDJPY_m1_meta.npz"),
         dict(contract_size=100000.0, is_jpy_quote=1, min_step_floor=0.05, base_lot=0.03, swap_long_annual=0.020, swap_short_annual=0.020, slippage_entry=0.02, slippage_close=0.01),
         dict(first_half=0, step_val=0.50, step_mult=1.0, lot_mult=2.0, target_mode=1, target_val=1.15, decay_orders=6)),
    ]

    eng = FilterEngine(core4[0][1], core4[0][2])
    out = {"forensics": [], "filters": [], "slip_tuned": {}}

    print("==========================================================================")
    print("PART 1: SLIPPAGE FORENSICS — WHICH ASSET CAUSED THE 4-ASSET BLOW-UP?")
    print("==========================================================================")
    for sym, bp, mp, aspec, oldp in core4:
        eng.load(bp, mp)
        kw_noslip = {**aspec, **oldp, "slippage_entry": 0.0, "slippage_close": 0.0}
        kw_slip = {**aspec, **oldp}
        out["forensics"].append(mc20_eval(eng, kw_noslip, f"{sym:11s} OLD-Params (Slip=0, medSp={eng.med_spread:.4f})"))
        out["forensics"].append(mc20_eval(eng, kw_slip, f"{sym:11s} OLD-Params (REAL SLIP!)"))

    print("\n==========================================================================")
    print("PART 2: SESSION, SPREAD & H1-VOLATILITY FILTERS (XAUUSD & WTI, WITH SLIP)")
    print("==========================================================================")
    filter_variants = [
        ("24h No Guard (Baseline)", dict(session_start_h=-1, session_end_h=-1, max_spread_mult=0.0, max_h1_d1_ratio=0.0)),
        ("Spread Guard <= 2.0x Med", dict(session_start_h=-1, session_end_h=-1, max_spread_mult=2.0, max_h1_d1_ratio=0.0)),
        ("Avoid Rollover (01-20 UTC) + Sp<=2x", dict(session_start_h=1, session_end_h=20, max_spread_mult=2.0, max_h1_d1_ratio=0.0)),
        ("London+NY Only (07-17 UTC) + Sp<=2x", dict(session_start_h=7, session_end_h=17, max_spread_mult=2.0, max_h1_d1_ratio=0.0)),
        ("London Open (07-12 UTC) + Sp<=2x", dict(session_start_h=7, session_end_h=12, max_spread_mult=2.0, max_h1_d1_ratio=0.0)),
        ("NY Session (12-20 UTC) + Sp<=2x", dict(session_start_h=12, session_end_h=20, max_spread_mult=2.0, max_h1_d1_ratio=0.0)),
        ("Vol Spike Guard (H1/D1 <= 0.22)", dict(session_start_h=-1, session_end_h=-1, max_spread_mult=2.0, max_h1_d1_ratio=0.22)),
        ("Vol Squeeze Only (H1/D1 <= 0.16)", dict(session_start_h=-1, session_end_h=-1, max_spread_mult=2.0, max_h1_d1_ratio=0.16)),
        ("London+NY (07-17) + Sp<=2x + H1/D1<=0.22", dict(session_start_h=7, session_end_h=17, max_spread_mult=2.0, max_h1_d1_ratio=0.22)),
        ("AvoidRoll (01-20) + Sp<=2x + H1/D1<=0.20", dict(session_start_h=1, session_end_h=20, max_spread_mult=2.0, max_h1_d1_ratio=0.20)),
    ]

    for sym_idx in [0, 1]:  # XAUUSD & WTI
        sym, bp, mp, aspec, oldp = core4[sym_idx]
        eng.load(bp, mp)
        print(f"\n--- {sym} (WITH REALISTIC SLIPPAGE: entry={aspec['slippage_entry']}, close={aspec['slippage_close']}) ---")
        for flbl, fkw in filter_variants:
            out["filters"].append(mc20_eval(eng, {**aspec, **oldp, **fkw}, f"{sym[:3]} | {flbl}"))

    print("\n==========================================================================")
    print("PART 3: SLIPPAGE-AWARE RE-TUNING ON ALL 4 CORE ASSETS (SLIP BAKED IN!)")
    print("==========================================================================")
    # Focused Slippage-Aware grid: 180 configs per asset with Avoid-Rollover + Spread<=2.0x guard + Realistic Slippage!
    grid = list(itertools.product(
        [0.60, 0.90, 1.25, 1.75, 2.25],  # step_val (D1 ATR)
        [1, 0],                           # first_half
        [1.00, 1.20],                     # step_mult
        [1.50, 2.00, 2.50],               # lot_mult
        [0.50, 0.90, 1.30],               # DynATR target
        [0, 6],                           # decay_orders
    ))  # 5*2*2*3*3*2 = 360 -> trim to 180 by using [0.60, 0.90, 1.35, 2.00] & [0.60, 1.10] -> 4*2*2*3*2*2 = 192
    grid = list(itertools.product(
        [0.60, 0.90, 1.35, 2.00],
        [1, 0],
        [1.00, 1.20],
        [1.50, 2.00, 2.50],
        [0.60, 1.10],
        [0, 6],
    ))  # 192 configs -> ~30s per asset!

    for sym, bp, mp, aspec, _ in core4:
        t0 = time.time()
        eng.load(bp, mp)
        guard = dict(session_start_h=1, session_end_h=20, max_spread_mult=2.0, max_h1_d1_ratio=0.25)
        cfgs_is = [eng.make(start_idx=0, end_idx=eng.oos_start_idx, first_half=fh, step_val=sv, step_mult=sm, lot_mult=lm, target_mode=1, target_val=tv, decay_orders=dec, **aspec, **guard) for (sv, fh, sm, lm, tv, dec) in grid]
        cfgs_oos = [eng.make(start_idx=eng.oos_start_idx, end_idx=eng.n_bars, first_half=fh, step_val=sv, step_mult=sm, lot_mult=lm, target_mode=1, target_val=tv, decay_orders=dec, **aspec, **guard) for (sv, fh, sm, lm, tv, dec) in grid]
        cfgs_full = [eng.make(start_idx=0, end_idx=eng.n_bars, first_half=fh, step_val=sv, step_mult=sm, lot_mult=lm, target_mode=1, target_val=tv, decay_orders=dec, **aspec, **guard) for (sv, fh, sm, lm, tv, dec) in grid]

        r_is = eng.run_batch(cfgs_is)
        r_oos = eng.run_batch(cfgs_oos)
        r_full = eng.run_batch(cfgs_full)
        cands = []
        for i, (sv, fh, sm, lm, tv, dec) in enumerate(grid):
            if r_is[i]["blown"] == 0 and r_oos[i]["blown"] == 0 and r_full[i]["blown"] == 0 and r_full[i]["cagr_pct"] > 0:
                cands.append((r_full[i]["calmar"], sv, fh, sm, lm, tv, dec))
        cands.sort(reverse=True)
        print(f"\n--- {sym} Slippage-Aware Sweep ({time.time()-t0:.1f}s): {len(cands)}/{len(grid)} survived IS+OOS+Full WITH REAL SLIPPAGE ---", flush=True)
        best = None
        for _, sv, fh, sm, lm, tv, dec in cands[:5]:
            kw = dict(first_half=fh, step_val=sv, step_mult=sm, lot_mult=lm, target_mode=1, target_val=tv, decay_orders=dec, **aspec, **guard)
            m = mc20_eval(eng, kw, f"{sym[:5]} s={sv} fh={fh} sm={sm} lm={lm} tv={tv} d={dec}")
            m["params"] = dict(first_half=fh, step_val=sv, step_mult=sm, lot_mult=lm, target_val=tv, decay_orders=dec)
            if best is None or (m["mc_tot"], m["med_cal"]) > (best["mc_tot"], best["med_cal"]):
                best = m
        out["slip_tuned"][sym] = best

    with open(os.path.join(RESULTS_DIR, "stage9a_forensics_filters.json"), "w") as f:
        json.dump(out, f, indent=2, default=str)
    print("\nSaved results/stage9a_forensics_filters.json!")


if __name__ == "__main__":
    main()
