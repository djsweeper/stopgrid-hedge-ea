import ctypes
import json
import os
import time
import numpy as np

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
LIB_PATH = os.path.join(BASE_DIR, "libstage12_engine.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
os.makedirs(RESULTS_DIR, exist_ok=True)


class S12Config(ctypes.Structure):
    _fields_ = [
        ("start_idx", ctypes.c_int32),
        ("end_idx", ctypes.c_int32),
        ("first_half", ctypes.c_int32),
        ("target_mode", ctypes.c_int32),
        ("donchian_mode", ctypes.c_int32),
        ("don_step_mode", ctypes.c_int32),
        ("tilt_mode", ctypes.c_int32),
        ("tilt_ema_idx", ctypes.c_int32),
        ("monetize_mode", ctypes.c_int32),
        ("escape_mode", ctypes.c_int32),
        ("escape_be_orders", ctypes.c_int32),
        ("escape_cut_orders", ctypes.c_int32),
        ("pyramid_mode", ctypes.c_int32),
        ("session_start_h", ctypes.c_int32),
        ("session_end_h", ctypes.c_int32),
        ("is_jpy_quote", ctypes.c_int32),
        ("initial_balance", ctypes.c_double),
        ("base_lot", ctypes.c_double),
        ("step_val", ctypes.c_double),
        ("step_mult", ctypes.c_double),
        ("lot_mult", ctypes.c_double),
        ("target_val", ctypes.c_double),
        ("tilt_dist_frac", ctypes.c_double),
        ("tilt_lot_mult", ctypes.c_double),
        ("monetize_lot_mult", ctypes.c_double),
        ("monetize_tp_frac", ctypes.c_double),
        ("escape_haircut_pct", ctypes.c_double),
        ("pyr_arm_frac", ctypes.c_double),
        ("pyr_floor_frac", ctypes.c_double),
        ("pyr_target_mult", ctypes.c_double),
        ("pyr_add_mult", ctypes.c_double),
        ("slippage_entry", ctypes.c_double),
        ("slippage_close", ctypes.c_double),
        ("max_spread_mult", ctypes.c_double),
        ("max_h1_d1_ratio", ctypes.c_double),
        ("contract_size", ctypes.c_double),
        ("min_step_floor", ctypes.c_double),
        ("leverage", ctypes.c_double),
        ("stopout_level", ctypes.c_double),
        ("comm_per_lot", ctypes.c_double),
        ("swap_long_annual", ctypes.c_double),
        ("swap_short_annual", ctypes.c_double),
    ]


class S12Result(ctypes.Structure):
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
        ("avg_round_pnl", ctypes.c_double),
        ("max_round_pnl", ctypes.c_double),
        ("rounds_closed", ctypes.c_int32),
        ("max_orders_round", ctypes.c_int32),
        ("extra_events", ctypes.c_int32),
        ("extra_pnl", ctypes.c_double),
        ("max_round_days", ctypes.c_double),
        ("total_swap", ctypes.c_double),
        ("total_comm", ctypes.c_double),
    ]


class Stage12Engine:
    def __init__(self):
        self.lib = ctypes.CDLL(LIB_PATH)
        self.lib.load_data_s12.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_double]
        self.lib.load_data_s12.restype = ctypes.c_int
        self.lib.get_median_spread_s12.restype = ctypes.c_double
        self.lib.run_s12_batch.argtypes = [ctypes.POINTER(S12Config), ctypes.POINTER(S12Result), ctypes.c_int32]

    def load(self, bin_path, meta_path, mirror_bear=0, spread_mult=1.0):
        rc = self.lib.load_data_s12(bin_path.encode("utf-8"), int(mirror_bear), float(spread_mult))
        if rc != 0:
            raise RuntimeError(f"load_data_s12 failed {rc}")
        meta = np.load(meta_path)
        self.n_bars = int(meta["n_bars"])
        self.oos_start_idx = int(meta["oos_start_idx"])
        self.med_spread = float(self.lib.get_median_spread_s12())

    def make(self, **kw):
        d = dict(
            start_idx=0, end_idx=self.n_bars, first_half=1, target_mode=1,
            donchian_mode=0, don_step_mode=0, tilt_mode=0, tilt_ema_idx=1,
            monetize_mode=0, escape_mode=0, escape_be_orders=4, escape_cut_orders=6,
            pyramid_mode=0, session_start_h=1, session_end_h=20, is_jpy_quote=0,
            initial_balance=10000.0, base_lot=0.01, step_val=0.90, step_mult=1.0,
            lot_mult=2.0, target_val=0.60, tilt_dist_frac=0.30, tilt_lot_mult=2.0,
            monetize_lot_mult=1.0, monetize_tp_frac=0.35, escape_haircut_pct=0.01,
            pyr_arm_frac=0.80, pyr_floor_frac=0.40, pyr_target_mult=2.5, pyr_add_mult=1.0,
            slippage_entry=0.25, slippage_close=0.12,
            max_spread_mult=2.0, max_h1_d1_ratio=0.25,
            contract_size=100.0, min_step_floor=1.0, leverage=500.0, stopout_level=0.50,
            comm_per_lot=7.0, swap_long_annual=0.045, swap_short_annual=0.005,
        )
        d.update(kw)
        return S12Config(**d)

    @staticmethod
    def _d(r):
        return {k: getattr(r, k) for k, _ in S12Result._fields_}

    def run_batch(self, cfgs):
        n = len(cfgs)
        ac = (S12Config * n)(*cfgs)
        ar = (S12Result * n)()
        self.lib.run_s12_batch(ac, ar, n)
        return [self._d(ar[i]) for i in range(n)]


def mc20_eval(eng, base_kw, label=""):
    full_starts = [k * 5760 + (k * 137) % 1440 for k in range(12)]
    oos_starts = [eng.oos_start_idx + k * 4320 + (k * 193) % 1440 for k in range(8)]
    rf = eng.run_batch([eng.make(**{**base_kw, "start_idx": st}) for st in full_starts])
    ro = eng.run_batch([eng.make(**{**base_kw, "start_idx": st}) for st in oos_starts])
    f_ok = [r for r in rf if r["blown"] == 0]
    o_ok = [r for r in ro if r["blown"] == 0]
    tot = len(f_ok) + len(o_ok)

    def med(lst, key, default=0.0):
        return float(np.median([r[key] for r in lst])) if lst else default

    med_cagr = med(f_ok, "cagr_pct", -100.0)
    med_dd = med(f_ok, "max_dd_pct", 100.0)
    worst_dd = float(np.max([r["max_dd_pct"] for r in f_ok])) if f_ok else 100.0
    med_cal = med(f_ok, "calmar", -99.0)
    med_sh = med(f_ok, "daily_sharpe", 0.0)
    med_rds = int(med(f_ok, "rounds_closed", 0.0))
    med_ev = int(med(f_ok, "extra_events", 0.0))
    med_ep = med(f_ok, "extra_pnl", 0.0)
    med_mo = int(med(f_ok, "max_orders_round", 0.0))

    print(
        f"{label:50s} | MC={len(f_ok):2d}/12+{len(o_ok):2d}/8 ({tot:2d}/20) | "
        f"CAGR={med_cagr:+6.2f}% | DD={med_dd:5.1f}% (W:{worst_dd:5.1f}%) | "
        f"Cal={med_cal:5.2f} | Sh={med_sh:4.2f} | Rds={med_rds:4d} MaxO={med_mo:2d} | Ex={med_ev:4d}(${med_ep:+7.0f})",
        flush=True,
    )
    return {
        "label": label, "mc_tot": tot, "mc_full": f"{len(f_ok)}/12", "mc_oos": f"{len(o_ok)}/8",
        "med_cagr": round(med_cagr, 3), "med_dd": round(med_dd, 2), "worst_dd": round(worst_dd, 2),
        "med_cal": round(med_cal, 3), "med_sh": round(med_sh, 3),
        "rounds": med_rds, "max_orders": med_mo, "extra_events": med_ev, "extra_pnl": round(med_ep, 1),
    }


def main():
    t0 = time.time()
    eng = Stage12Engine()
    xau_bin = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    xau_meta = os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz")

    out = {"12a_donchian": [], "12b_trend_tilt": [], "12c_monetizer": [], "12d_layer_escape": [], "12e_pyramid": [], "12f_bear_and_cent_verify": []}

    AW90 = dict(step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60)
    CENT = dict(comm_per_lot=0.0, swap_long_annual=0.0, swap_short_annual=0.0, slippage_entry=0.15, slippage_close=0.08)

    eng.load(xau_bin, xau_meta, mirror_bear=0, spread_mult=1.0)
    print("==============================================================================================================")
    print("STAGE 12: 5 RADICAL STRUCTURAL IDEAS ON BULL XAUUSD (REAL SLIPPAGE 1x: $0.25/$0.12)")
    print("==============================================================================================================", flush=True)

    base_r = mc20_eval(eng, {**AW90}, "BASELINE: AW90 Classic (1x Slip)")

    # 12A: DONCHIAN STRUCTURAL STOP-GRID
    print("\n--- [12A] DONCHIAN STRUCTURAL STOP-GRID (Real 4h/8h/12h/24h High/Low Support & Resistance) ---")
    don_specs = [
        ("Donchian 4h  (ATR step 0.90)", dict(donchian_mode=1, don_step_mode=0)),
        ("Donchian 8h  (ATR step 0.90)", dict(donchian_mode=2, don_step_mode=0)),
        ("Donchian 12h (ATR step 0.90)", dict(donchian_mode=3, don_step_mode=0)),
        ("Donchian 24h (ATR step 0.90)", dict(donchian_mode=4, don_step_mode=0)),
        ("Donchian 4h  (Channel-Width Step)", dict(donchian_mode=1, don_step_mode=1)),
        ("Donchian 8h  (Channel-Width Step)", dict(donchian_mode=2, don_step_mode=1)),
        ("Donchian 12h (Channel-Width Step)", dict(donchian_mode=3, don_step_mode=1)),
        ("Donchian 24h (Channel-Width Step)", dict(donchian_mode=4, don_step_mode=1)),
    ]
    for lbl, kw in don_specs:
        out["12a_donchian"].append(mc20_eval(eng, {**AW90, **kw}, f"12A | {lbl}"))

    # 12B: MACRO TREND-TILTED ASYMMETRIC STOP-GRID
    print("\n--- [12B] MACRO TREND-TILTED ASYMMETRIC STOP-GRID (D1 EMA 20/50/100, Auto-Flips in Bear!) ---")
    tilt_specs = [
        ("DistTilt 30/70 (EMA20)", dict(tilt_mode=1, tilt_ema_idx=0, tilt_dist_frac=0.30)),
        ("DistTilt 30/70 (EMA50)", dict(tilt_mode=1, tilt_ema_idx=1, tilt_dist_frac=0.30)),
        ("DistTilt 30/70 (EMA100)", dict(tilt_mode=1, tilt_ema_idx=2, tilt_dist_frac=0.30)),
        ("DistTilt 20/80 (EMA50)", dict(tilt_mode=1, tilt_ema_idx=1, tilt_dist_frac=0.20)),
        ("TrendFirst 2xLot (EMA20)", dict(tilt_mode=2, tilt_ema_idx=0, tilt_lot_mult=2.0)),
        ("TrendFirst 2xLot (EMA50)", dict(tilt_mode=2, tilt_ema_idx=1, tilt_lot_mult=2.0)),
        ("TrendFirst 2xLot (EMA100)", dict(tilt_mode=2, tilt_ema_idx=2, tilt_lot_mult=2.0)),
        ("TrendFirst 3xLot (EMA50)", dict(tilt_mode=2, tilt_ema_idx=1, tilt_lot_mult=3.0)),
        ("BOTH Dist30/70 + 2xLot (EMA50)", dict(tilt_mode=3, tilt_ema_idx=1, tilt_dist_frac=0.30, tilt_lot_mult=2.0)),
    ]
    for lbl, kw in tilt_specs:
        out["12b_trend_tilt"].append(mc20_eval(eng, {**AW90, **kw}, f"12B | {lbl}"))

    # 12C: INNER-BOX HEDGE MONETIZER (PIGGY BANK SCALPER)
    print("\n--- [12C] INNER-BOX HEDGE MONETIZER (Mean-Reversion Micro-Scalp inside Locked Hedge Box) ---")
    mon_specs = [
        ("Monetizer 1xLot TP=0.30w", dict(monetize_mode=1, monetize_lot_mult=1.0, monetize_tp_frac=0.30)),
        ("Monetizer 1xLot TP=0.40w", dict(monetize_mode=1, monetize_lot_mult=1.0, monetize_tp_frac=0.40)),
        ("Monetizer 2xLot TP=0.30w", dict(monetize_mode=1, monetize_lot_mult=2.0, monetize_tp_frac=0.30)),
        ("Monetizer 2xLot TP=0.40w", dict(monetize_mode=1, monetize_lot_mult=2.0, monetize_tp_frac=0.40)),
        ("Monetizer 3xLot TP=0.35w", dict(monetize_mode=1, monetize_lot_mult=3.0, monetize_tp_frac=0.35)),
    ]
    for lbl, kw in mon_specs:
        out["12c_monetizer"].append(mc20_eval(eng, {**AW90, **kw}, f"12C | {lbl}"))

    # 12D: SMART LAYER-ESCAPE (BE & MICRO-HAIRCUT + LEVERAGE TEST!)
    print("\n--- [12D] SMART LAYER-ESCAPE (BE at Layer 4 + Micro-Haircut at Layer 6, plus 2x/3x Base Lot!) ---")
    esc_specs = [
        ("BE Escape >=4 orders (0.01 lot)", dict(escape_mode=1, escape_be_orders=4)),
        ("BE Escape >=3 orders (0.01 lot)", dict(escape_mode=1, escape_be_orders=3)),
        ("BE>=4 + Cut>=6 (-0.5% bal, 0.01)", dict(escape_mode=2, escape_be_orders=4, escape_cut_orders=6, escape_haircut_pct=0.005)),
        ("BE>=4 + Cut>=6 (-1.5% bal, 0.01)", dict(escape_mode=2, escape_be_orders=4, escape_cut_orders=6, escape_haircut_pct=0.015)),
        ("BE>=4 + Cut>=6 (-3.0% bal, 0.01)", dict(escape_mode=2, escape_be_orders=4, escape_cut_orders=6, escape_haircut_pct=0.030)),
        ("BE>=4 + Cut>=6 (-1.5%, 2x=0.02 lot!)", dict(escape_mode=2, escape_be_orders=4, escape_cut_orders=6, escape_haircut_pct=0.015, base_lot=0.02)),
        ("BE>=4 + Cut>=6 (-3.0%, 2x=0.02 lot!)", dict(escape_mode=2, escape_be_orders=4, escape_cut_orders=6, escape_haircut_pct=0.030, base_lot=0.02)),
        ("BE>=4 + Cut>=6 (-3.0%, 3x=0.03 lot!)", dict(escape_mode=2, escape_be_orders=4, escape_cut_orders=6, escape_haircut_pct=0.030, base_lot=0.03)),
        ("No Escape Baseline (2x=0.02 lot)", dict(escape_mode=0, base_lot=0.02)),
        ("No Escape Baseline (3x=0.03 lot)", dict(escape_mode=0, base_lot=0.03)),
    ]
    for lbl, kw in esc_specs:
        out["12d_layer_escape"].append(mc20_eval(eng, {**AW90, **kw}, f"12D | {lbl}"))

    # 12E: FREE-ROLL BREAKOUT PYRAMID (1-ORDER CLEAN BREAKOUTS ONLY!)
    print("\n--- [12E] FREE-ROLL BREAKOUT PYRAMID (Lock Profit Floor + Add With-Trend Lot on Clean Order #1) ---")
    pyr_specs = [
        ("Pyramid Arm=0.8 Flr=0.4 Tgt=2.0x +1L", dict(pyramid_mode=1, pyr_arm_frac=0.80, pyr_floor_frac=0.40, pyr_target_mult=2.0, pyr_add_mult=1.0)),
        ("Pyramid Arm=0.8 Flr=0.4 Tgt=3.0x +1L", dict(pyramid_mode=1, pyr_arm_frac=0.80, pyr_floor_frac=0.40, pyr_target_mult=3.0, pyr_add_mult=1.0)),
        ("Pyramid Arm=1.0 Flr=0.6 Tgt=2.5x +1L", dict(pyramid_mode=1, pyr_arm_frac=1.00, pyr_floor_frac=0.60, pyr_target_mult=2.5, pyr_add_mult=1.0)),
        ("Pyramid Arm=1.0 Flr=0.6 Tgt=3.0x +2L", dict(pyramid_mode=1, pyr_arm_frac=1.00, pyr_floor_frac=0.60, pyr_target_mult=3.0, pyr_add_mult=2.0)),
        ("Pyramid Arm=0.6 Flr=0.2 Tgt=2.5x +2L", dict(pyramid_mode=1, pyr_arm_frac=0.60, pyr_floor_frac=0.20, pyr_target_mult=2.5, pyr_add_mult=2.0)),
    ]
    for lbl, kw in pyr_specs:
        out["12e_pyramid"].append(mc20_eval(eng, {**AW90, **kw}, f"12E | {lbl}"))

    # 12F: CROSS-REGIME TORTURE VERIFICATION OF ALL WINNERS (0x Slip, BEAR -78.4% 1x Slip, CENT Sp=1.0x & 2.0x & 2.5x!)
    print("\n==============================================================================================================")
    print("EXP 12F: TORTURE-TESTING TOP STAGE 12 CANDIDATES ON BEAR -78.4%, 0x SLIP, AND CENT Sp=1.0x / 2.0x / 2.5x")
    print("==============================================================================================================", flush=True)

    # Pick top 1-2 from each category that achieved 20/20 on Bull 1x Slip (plus smart combos!)
    def best_of(lst, specs):
        best_i, best_sc = None, -1e9
        for i, r in enumerate(lst):
            if r["mc_tot"] == 20 and r["med_cal"] > best_sc:
                best_sc = r["med_cal"]
                best_i = i
        return (specs[best_i][0], specs[best_i][1]) if best_i is not None else None

    cands = [("Baseline AW90", {})]
    for tag, lst, specs in [("12A", out["12a_donchian"], don_specs),
                            ("12B", out["12b_trend_tilt"], tilt_specs),
                            ("12C", out["12c_monetizer"], mon_specs),
                            ("12D", out["12d_layer_escape"], esc_specs),
                            ("12E", out["12e_pyramid"], pyr_specs)]:
        b = best_of(lst, specs)
        if b:
            cands.append((f"{tag}: {b[0]}", b[1]))

    # Also build a combo of top 12A + 12B + 12D if available!
    bA = best_of(out["12a_donchian"], don_specs)
    bB = best_of(out["12b_trend_tilt"], tilt_specs)
    bD = best_of(out["12d_layer_escape"], esc_specs)
    bE = best_of(out["12e_pyramid"], pyr_specs)
    if bA and bB:
        cands.append(("COMBO 12A+12B", {**bA[1], **bB[1]}))
    if bA and bD:
        cands.append(("COMBO 12A+12D", {**bA[1], **bD[1]}))
    if bB and bD:
        cands.append(("COMBO 12B+12D", {**bB[1], **bD[1]}))
    if bA and bB and bD:
        cands.append(("COMBO 12A+12B+12D", {**bA[1], **bB[1], **bD[1]}))
    if bA and bE:
        cands.append(("COMBO 12A+12E", {**bA[1], **bE[1]}))

    regimes = [
        ("BULL 0xSlip", 0, 1.0, dict(slippage_entry=0.0, slippage_close=0.0)),
        ("BEAR -78% 1x", 1, 1.0, dict(slippage_entry=0.25, slippage_close=0.12)),
        ("CENT Sp=1.0x", 0, 1.0, CENT),
        ("CENT Sp=2.0x", 0, 2.0, CENT),
        ("CENT Sp=2.5x", 0, 2.5, CENT),
    ]
    for rlbl, mb, spm, env_kw in regimes:
        eng.load(xau_bin, xau_meta, mirror_bear=mb, spread_mult=spm)
        print(f"\n--- Regime: {rlbl} (medSp=${eng.med_spread:.3f}) ---")
        for clbl, ckw in cands:
            r = mc20_eval(eng, {**AW90, **ckw, **env_kw}, f"[{rlbl:12s}] {clbl}")
            r["regime"] = rlbl
            r["candidate"] = clbl
            out["12f_bear_and_cent_verify"].append(r)

    out_path = os.path.join(RESULTS_DIR, "stage12_suite_results.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved Stage 12 results to {out_path} in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
