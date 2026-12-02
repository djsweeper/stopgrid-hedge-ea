import os
import json
import time
import itertools
import numpy as np
import pandas as pd
from run_exp3_cross_asset import prep_symbol
from stage9a_forensics_and_filters import FilterEngine, mc20_eval

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


def main():
    new5 = [
        ("DOLLARIDXUSD", dict(contract_size=1000.0, is_jpy_quote=0, min_step_floor=0.05, base_lot=0.03, swap_long_annual=0.025, swap_short_annual=0.025, slippage_entry=0.02, slippage_close=0.01)),
        ("AUDUSD",       dict(contract_size=100000.0, is_jpy_quote=0, min_step_floor=0.0005, base_lot=0.03, swap_long_annual=0.020, swap_short_annual=0.020, slippage_entry=0.00015, slippage_close=0.00008)),
        ("USDCAD",       dict(contract_size=100000.0, is_jpy_quote=1, min_step_floor=0.0005, base_lot=0.03, swap_long_annual=0.020, swap_short_annual=0.020, slippage_entry=0.00015, slippage_close=0.00008)),
        ("USDCHF",       dict(contract_size=100000.0, is_jpy_quote=1, min_step_floor=0.0005, base_lot=0.03, swap_long_annual=0.020, swap_short_annual=0.020, slippage_entry=0.00015, slippage_close=0.00008)),
        ("NZDUSD",       dict(contract_size=100000.0, is_jpy_quote=0, min_step_floor=0.0005, base_lot=0.03, swap_long_annual=0.020, swap_short_annual=0.020, slippage_entry=0.00015, slippage_close=0.00008)),
    ]

    # 128-config Slippage-Aware grid per asset (fast & focused!)
    grid = list(itertools.product(
        [0.60, 0.95, 1.40, 2.10],  # step_val (D1 ATR)
        [1, 0],                     # first_half
        [1.00, 1.20],               # step_mult
        [1.50, 2.00],               # lot_mult
        [0.60, 1.15],               # DynATR target
        [0, 6],                     # decay_orders
    ))  # 128 configs

    guard = dict(session_start_h=1, session_end_h=20, max_spread_mult=2.0, max_h1_d1_ratio=0.25)
    eng = None
    results = {}

    for sym, aspec in new5:
        bp, mp = prep_symbol(sym)
        if eng is None:
            eng = FilterEngine(bp, mp)
        else:
            eng.load(bp, mp)

        t0 = time.time()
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
        print(f"\n=== {sym} (medSp={eng.med_spread:.5f}, {time.time()-t0:.1f}s) | Survived IS+OOS+Full WITH REAL SLIPPAGE: {len(cands)}/{len(grid)} ===", flush=True)

        best = None
        for _, sv, fh, sm, lm, tv, dec in cands[:4]:
            kw = dict(first_half=fh, step_val=sv, step_mult=sm, lot_mult=lm, target_mode=1, target_val=tv, decay_orders=dec, **aspec, **guard)
            m = mc20_eval(eng, kw, f"{sym[:6]} s={sv} fh={fh} sm={sm} lm={lm} tv={tv} d={dec}")
            m["params"] = dict(first_half=fh, step_val=sv, step_mult=sm, lot_mult=lm, target_val=tv, decay_orders=dec)
            if best is None or (m["mc_tot"], m["med_cal"]) > (best["mc_tot"], best["med_cal"]):
                best = m
        results[sym] = best

    with open(os.path.join(RESULTS_DIR, "stage9b_new5_slip_tuned.json"), "w") as f:
        json.dump(results, f, indent=2, default=str)
    print("\nSaved results/stage9b_new5_slip_tuned.json!")


if __name__ == "__main__":
    main()
