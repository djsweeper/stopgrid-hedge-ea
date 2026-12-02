import ctypes
import json
import os
import time
import numpy as np
import pandas as pd

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
LIB_PATH = os.path.join(BASE_DIR, "libstage10_engine.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
os.makedirs(RESULTS_DIR, exist_ok=True)


class S10Config(ctypes.Structure):
    _fields_ = [
        ("start_idx", ctypes.c_int32),
        ("end_idx", ctypes.c_int32),
        ("mode", ctypes.c_int32),
        ("first_half", ctypes.c_int32),
        ("target_mode", ctypes.c_int32),
        ("trail_mode", ctypes.c_int32),
        ("decay_orders", ctypes.c_int32),
        ("session_start_h", ctypes.c_int32),
        ("session_end_h", ctypes.c_int32),
        ("friday_cutoff_h", ctypes.c_int32),
        ("is_jpy_quote", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
        ("initial_balance", ctypes.c_double),
        ("base_lot", ctypes.c_double),
        ("step_val", ctypes.c_double),
        ("step_mult", ctypes.c_double),
        ("lot_mult", ctypes.c_double),
        ("target_val", ctypes.c_double),
        ("trail_param", ctypes.c_double),
        ("decay_target_usd", ctypes.c_double),
        ("slippage_entry", ctypes.c_double),
        ("slippage_close", ctypes.c_double),
        ("max_spread_mult", ctypes.c_double),
        ("max_h1_d1_ratio", ctypes.c_double),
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


class S10Result(ctypes.Structure):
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
        ("max_round_days", ctypes.c_double),
        ("total_swap", ctypes.c_double),
        ("total_comm", ctypes.c_double),
    ]


class Stage10Engine:
    def __init__(self):
        self.lib = ctypes.CDLL(LIB_PATH)
        self.lib.load_data_ex.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_double]
        self.lib.load_data_ex.restype = ctypes.c_int
        self.lib.get_median_spread.restype = ctypes.c_double
        self.lib.run_s10_batch.argtypes = [ctypes.POINTER(S10Config), ctypes.POINTER(S10Result), ctypes.c_int32]
        self.lib.run_s10_detailed.argtypes = [
            ctypes.POINTER(S10Config), ctypes.POINTER(S10Result),
            ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int32),
        ]

    def load(self, bin_path, meta_path, mirror_bear=0, spread_mult=1.0):
        rc = self.lib.load_data_ex(bin_path.encode("utf-8"), int(mirror_bear), float(spread_mult))
        if rc != 0:
            raise RuntimeError(f"load_data_ex failed {rc}")
        meta = np.load(meta_path)
        self.n_bars = int(meta["n_bars"])
        self.n_days = int(meta["n_days"])
        self.oos_start_idx = int(meta["oos_start_idx"])
        self.unique_day_sec = meta["unique_day_sec"]
        self.med_spread = float(self.lib.get_median_spread())

    def make(self, **kw):
        d = dict(
            start_idx=0, end_idx=self.n_bars, mode=0, first_half=1, target_mode=1,
            trail_mode=0, decay_orders=0, session_start_h=-1, session_end_h=-1,
            friday_cutoff_h=-1, is_jpy_quote=0, _pad=0,
            initial_balance=10000.0, base_lot=0.01, step_val=0.90, step_mult=1.0,
            lot_mult=2.0, target_val=0.60, trail_param=0.80, decay_target_usd=0.0,
            slippage_entry=0.0, slippage_close=0.0,
            max_spread_mult=0.0, max_h1_d1_ratio=0.0,
            bo_base_lot=0.01, bo_step_atr=4.0, bo_step_mult=1.15, bo_lot_mult=2.0, bo_tp_ratio=0.60,
            contract_size=100.0, min_step_floor=1.0, leverage=500.0, stopout_level=0.50,
            comm_per_lot=7.0, swap_long_annual=0.045, swap_short_annual=0.005,
        )
        d.update(kw)
        return S10Config(**d)

    @staticmethod
    def _d(r):
        return {k: getattr(r, k) for k, _ in S10Result._fields_}

    def run_batch(self, cfgs):
        n = len(cfgs)
        ac = (S10Config * n)(*cfgs)
        ar = (S10Result * n)()
        self.lib.run_s10_batch(ac, ar, n)
        return [self._d(ar[i]) for i in range(n)]

    def run_detailed(self, cfg):
        r = S10Result()
        eq = np.zeros(self.n_days + 5, dtype=np.float64)
        nd = ctypes.c_int32(0)
        self.lib.run_s10_detailed(
            ctypes.byref(cfg), ctypes.byref(r),
            eq.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), ctypes.byref(nd),
        )
        return self._d(r), eq[: int(nd.value)].copy()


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
    med_avg_p = med(f_ok, "avg_round_pnl", 0.0)
    med_max_p = med(f_ok, "max_round_pnl", 0.0)
    med_rds = int(med(f_ok, "rounds_closed", 0.0))
    med_stk = med(f_ok, "max_round_days", 0.0)
    med_mo = int(med(f_ok, "max_orders_round", 0.0))
    med_feq = med(f_ok, "final_equity", 0.0)
    oos_cagr = med(o_ok, "cagr_pct", -100.0)
    oos_dd = med(o_ok, "max_dd_pct", 100.0)

    print(
        f"{label:48s} | MC={len(f_ok):2d}/12+{len(o_ok):2d}/8 ({tot:2d}/20) | "
        f"CAGR={med_cagr:+6.2f}% | DD={med_dd:5.1f}% (W:{worst_dd:5.1f}%) | "
        f"Cal={med_cal:5.2f} | Sh={med_sh:4.2f} | AvgP=${med_avg_p:5.1f} MaxP=${med_max_p:6.1f} | Rds={med_rds:4d}",
        flush=True,
    )
    return {
        "label": label, "mc_tot": tot, "mc_full": f"{len(f_ok)}/12", "mc_oos": f"{len(o_ok)}/8",
        "med_cagr": round(med_cagr, 3), "med_dd": round(med_dd, 2), "worst_dd": round(worst_dd, 2),
        "med_cal": round(med_cal, 3), "med_sh": round(med_sh, 3),
        "avg_round_pnl": round(med_avg_p, 2), "max_round_pnl": round(med_max_p, 2),
        "rounds": med_rds, "max_orders": med_mo, "max_days": round(med_stk, 1),
        "final_eq": round(med_feq, 2), "oos_cagr": round(oos_cagr, 2), "oos_dd": round(oos_dd, 2),
    }


def main():
    t0 = time.time()
    eng = Stage10Engine()
    all_out = {"exp10a_trailing": [], "exp10b_bear_market": [], "exp10c_cent_and_friday": [], "exp10c_cent_portfolio": {}}

    xau_bin = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    xau_meta = os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz")
    wti_bin = os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin")
    wti_meta = os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_meta.npz")
    jpy_bin = os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin")
    jpy_meta = os.path.join(CROSS_DIR, "USDJPY_m1_meta.npz")
    gbp_bin = os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin")
    gbp_meta = os.path.join(CROSS_DIR, "GBPUSD_m1_meta.npz")

    XAU_SPEC = dict(contract_size=100.0, is_jpy_quote=0, min_step_floor=1.0, base_lot=0.01,
                    comm_per_lot=7.0, swap_long_annual=0.045, swap_short_annual=0.005)
    WTI_SPEC = dict(contract_size=1000.0, is_jpy_quote=0, min_step_floor=0.20, base_lot=0.01,
                    comm_per_lot=7.0, swap_long_annual=0.040, swap_short_annual=0.010)
    JPY_SPEC = dict(contract_size=100000.0, is_jpy_quote=1, min_step_floor=0.05, base_lot=0.03,
                    comm_per_lot=7.0, swap_long_annual=0.020, swap_short_annual=0.020)
    GBP_SPEC = dict(contract_size=100000.0, is_jpy_quote=0, min_step_floor=0.0005, base_lot=0.03,
                    comm_per_lot=7.0, swap_long_annual=0.020, swap_short_annual=0.020)

    GUARDS = dict(session_start_h=1, session_end_h=20, max_spread_mult=2.0, max_h1_d1_ratio=0.25)

    XAU_H1 = dict(mode=0, first_half=1, step_val=0.60, step_mult=1.0, lot_mult=2.0, target_mode=0, target_val=30.0)
    XAU_AW = dict(mode=0, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.0, target_mode=1, target_val=0.60, **GUARDS)
    WTI_AW = dict(mode=0, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.5, target_mode=1, target_val=1.10, **GUARDS)
    JPY_AW = dict(mode=0, first_half=0, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_mode=1, target_val=0.60, **GUARDS)
    GBP_AW = dict(mode=0, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.0, target_mode=1, target_val=0.60, **GUARDS)

    BO_A = dict(bo_base_lot=0.01, bo_step_atr=4.0, bo_step_mult=1.15, bo_lot_mult=2.0, bo_tp_ratio=0.60)
    BO_C = dict(bo_base_lot=0.01, bo_step_atr=0.75, bo_step_mult=1.15, bo_lot_mult=2.0, bo_tp_ratio=0.35)

    trail_variants = [
        ("Instant TP (Base)", dict(trail_mode=0, trail_param=0.0)),
        ("Pct Lock 70%", dict(trail_mode=1, trail_param=0.70)),
        ("Pct Lock 80%", dict(trail_mode=1, trail_param=0.80)),
        ("Pct Lock 85%", dict(trail_mode=1, trail_param=0.85)),
        ("ATR Trail 0.20x", dict(trail_mode=2, trail_param=0.20)),
        ("ATR Trail 0.35x", dict(trail_mode=2, trail_param=0.35)),
        ("ATR Trail 0.50x", dict(trail_mode=2, trail_param=0.50)),
    ]

    # =========================================================================
    # EXP 10A: TRAILING PROFIT LOCK ON STOP-GRID HEDGE
    # =========================================================================
    print("=====================================================================================================")
    print("EXP 10A: TRAILING PROFIT LOCK ON STOP-GRID HEDGE (0x AND 1.0x SLIPPAGE)")
    print("=====================================================================================================", flush=True)

    eng.load(xau_bin, xau_meta, mirror_bear=0, spread_mult=1.0)
    print(f"\n--- [10A-1] XAUUSD Hedge #1 (s=0.60, Fixed $30, Slip=0) | medSp=${eng.med_spread:.3f} ---")
    for tlbl, tkw in trail_variants:
        all_out["exp10a_trailing"].append(mc20_eval(eng, {**XAU_SPEC, **XAU_H1, **tkw}, f"XAU-H1 (0x)  | {tlbl}"))

    print(f"\n--- [10A-2] XAUUSD All-Weather (s=0.90, Dyn 0.60x + Guards) | Slip=0 vs Slip=1.0x ($0.25/$0.12) ---")
    for tlbl, tkw in trail_variants:
        all_out["exp10a_trailing"].append(mc20_eval(eng, {**XAU_SPEC, **XAU_AW, **tkw}, f"XAU-AW (0x)  | {tlbl}"))
    for tlbl, tkw in trail_variants:
        all_out["exp10a_trailing"].append(mc20_eval(eng, {**XAU_SPEC, **XAU_AW, **tkw, "slippage_entry": 0.25, "slippage_close": 0.12}, f"XAU-AW (1x)  | {tlbl}"))

    eng.load(wti_bin, wti_meta, mirror_bear=0, spread_mult=1.0)
    print(f"\n--- [10A-3] WTI (LIGHTCMDUSD) All-Weather (s=0.90, lm=2.5, Dyn 1.10x) | Slip=0 vs Slip=1.0x ($0.05/$0.025) ---")
    for tlbl, tkw in trail_variants:
        all_out["exp10a_trailing"].append(mc20_eval(eng, {**WTI_SPEC, **WTI_AW, **tkw}, f"WTI-AW (0x)  | {tlbl}"))
    for tlbl, tkw in trail_variants:
        all_out["exp10a_trailing"].append(mc20_eval(eng, {**WTI_SPEC, **WTI_AW, **tkw, "slippage_entry": 0.05, "slippage_close": 0.025}, f"WTI-AW (1x)  | {tlbl}"))

    # Pick best All-Weather trailing variant (20/20 at both 0x and 1x on XAUUSD, highest Calmar)
    xau_aw_0 = {r["label"].split("| ")[1]: r for r in all_out["exp10a_trailing"] if r["label"].startswith("XAU-AW (0x)")}
    xau_aw_1 = {r["label"].split("| ")[1]: r for r in all_out["exp10a_trailing"] if r["label"].startswith("XAU-AW (1x)")}
    best_trail_lbl, best_trail_kw = "Pct Lock 80%", dict(trail_mode=1, trail_param=0.80)
    best_score = -1e9
    for tlbl, tkw in trail_variants[1:]:
        r0, r1 = xau_aw_0[tlbl], xau_aw_1[tlbl]
        if r0["mc_tot"] == 20 and r1["mc_tot"] == 20:
            sc = 0.5 * (r0["med_cal"] + r1["med_cal"])
            if sc > best_score:
                best_score = sc
                best_trail_lbl, best_trail_kw = tlbl, tkw
    print(f"\n>>> Selected Best Trailing Variant for 10B/10C: {best_trail_lbl} (avg Calmar={best_score:.3f})", flush=True)

    # =========================================================================
    # EXP 10B: MIRRORED BEAR-MARKET GOLD TEST ($4,300 -> $928 = -78.4% CRASH!)
    # =========================================================================
    print("\n=====================================================================================================")
    print("EXP 10B: REAL BULL GOLD ($1,208 -> $5,598) vs MIRRORED BEAR GOLD ($4,300 -> $928, -78.4% CRASH)")
    print("=====================================================================================================", flush=True)

    bear_tests = [
        ("Buy-Only A (Conservative 4.0x ATR)", {**XAU_SPEC, "mode": 1, **BO_A}),
        ("Buy-Only C (Growth 0.75x ATR)", {**XAU_SPEC, "mode": 1, **BO_C}),
        ("Stop-Grid Hedge #1 (s=0.60, $30, 0x)", {**XAU_SPEC, **XAU_H1}),
        ("Stop-Grid AW (s=0.90, Dyn0.60, 0x)", {**XAU_SPEC, **XAU_AW}),
        ("Stop-Grid AW (s=0.90, Dyn0.60, 1x Slip)", {**XAU_SPEC, **XAU_AW, "slippage_entry": 0.25, "slippage_close": 0.12}),
        (f"Stop-Grid AW + {best_trail_lbl} (0x)", {**XAU_SPEC, **XAU_AW, **best_trail_kw}),
        (f"Stop-Grid AW + {best_trail_lbl} (1x)", {**XAU_SPEC, **XAU_AW, **best_trail_kw, "slippage_entry": 0.25, "slippage_close": 0.12}),
        ("Dual-Engine $10k (Buy-Only A + Hedge AW)", {**XAU_SPEC, **XAU_AW, "mode": 2, **BO_A}),
    ]

    for m_flag, m_name in [(0, "BULL"), (1, "BEAR")]:
        eng.load(xau_bin, xau_meta, mirror_bear=m_flag, spread_mult=1.0)
        print(f"\n--- Regime: {m_name} GOLD (medSp=${eng.med_spread:.3f}) ---")
        for lbl, kw in bear_tests:
            r = mc20_eval(eng, kw, f"[{m_name}] {lbl}")
            r["regime"] = m_name
            r["strategy"] = lbl
            all_out["exp10b_bear_market"].append(r)

    # =========================================================================
    # EXP 10C: EXACT $100 CENT ACCOUNT (10,000 USC) REALITY + FRIDAY CUTOFF GUARD
    # =========================================================================
    print("\n=====================================================================================================")
    print("EXP 10C: EXACT $100 CENT ACCOUNT (10,000 USC) REALITY + FRIDAY CUTOFF GUARD")
    print("=====================================================================================================", flush=True)

    # Cent specs: $0 comm, Swap-Free XAUUSD, widened spread 1.0x..2.5x, mild Cent slippage ($0.15/$0.08)
    CENT_XAU = {**XAU_SPEC, "comm_per_lot": 0.0, "swap_long_annual": 0.0, "swap_short_annual": 0.0,
                "slippage_entry": 0.15, "slippage_close": 0.08}
    CENT_JPY = {**JPY_SPEC, "comm_per_lot": 0.0, "swap_long_annual": 0.020, "swap_short_annual": 0.020,
                "slippage_entry": 0.015, "slippage_close": 0.008}
    CENT_GBP = {**GBP_SPEC, "comm_per_lot": 0.0, "swap_long_annual": 0.020, "swap_short_annual": 0.020,
                "slippage_entry": 0.00015, "slippage_close": 0.00008}

    print("\n--- [10C-1] Cent Spread Stress Ladder on XAUUSDc (10,000 USC = $100, $0 Comm, Swap-Free, Slip $0.15/$0.08) ---")
    for sp_m in [1.0, 1.5, 2.0, 2.5]:
        eng.load(xau_bin, xau_meta, mirror_bear=0, spread_mult=sp_m)
        print(f"  > Spread Mult = {sp_m:.1f}x (medSp = ${eng.med_spread:.3f} = {eng.med_spread*100:.0f} pts)")
        all_out["exp10c_cent_and_friday"].append(
            mc20_eval(eng, {**CENT_XAU, **XAU_AW}, f"XAUc AW (Sp={sp_m:.1f}x)")
        )
        all_out["exp10c_cent_and_friday"].append(
            mc20_eval(eng, {**CENT_XAU, **XAU_AW, **best_trail_kw}, f"XAUc AW+Trail (Sp={sp_m:.1f}x)")
        )
        all_out["exp10c_cent_and_friday"].append(
            mc20_eval(eng, {**CENT_XAU, **XAU_H1}, f"XAUc Hedge#1 (Sp={sp_m:.1f}x)")
        )
        all_out["exp10c_cent_and_friday"].append(
            mc20_eval(eng, {**CENT_XAU, **XAU_AW, "mode": 2, **BO_A}, f"XAUc Dual BO-A+AW (Sp={sp_m:.1f}x)")
        )
        all_out["exp10c_cent_and_friday"].append(
            mc20_eval(eng, {**CENT_XAU, **XAU_AW, "mode": 2, **BO_C}, f"XAUc Dual BO-C+AW (Sp={sp_m:.1f}x)")
        )

    print("\n--- [10C-2] Friday Cutoff Guard on XAUUSDc (Sp=2.0x, $0 Comm, Swap-Free, Slip $0.15/$0.08) ---")
    eng.load(xau_bin, xau_meta, mirror_bear=0, spread_mult=2.0)
    for fh_lbl, fh_val in [("No Friday Cutoff (Off)", -1), ("Fri Cutoff >= 14:00 UTC (21:00 TH)", 14),
                           ("Fri Cutoff >= 12:00 UTC (19:00 TH)", 12), ("Fri Cutoff >= 10:00 UTC (17:00 TH)", 10)]:
        all_out["exp10c_cent_and_friday"].append(
            mc20_eval(eng, {**CENT_XAU, **XAU_AW, "friday_cutoff_h": fh_val}, f"XAUc AW  | {fh_lbl}")
        )
    for fh_lbl, fh_val in [("No Friday Cutoff (Off)", -1), ("Fri Cutoff >= 14:00 UTC", 14), ("Fri Cutoff >= 12:00 UTC", 12)]:
        all_out["exp10c_cent_and_friday"].append(
            mc20_eval(eng, {**CENT_XAU, **XAU_AW, **best_trail_kw, "friday_cutoff_h": fh_val}, f"XAUc AWT | {fh_lbl}")
        )
    for fh_lbl, fh_val in [("No Friday Cutoff (Off)", -1), ("Fri Cutoff >= 12:00 UTC", 12)]:
        all_out["exp10c_cent_and_friday"].append(
            mc20_eval(eng, {**CENT_XAU, **XAU_H1, "friday_cutoff_h": fh_val}, f"XAUc H1  | {fh_lbl}")
        )

    print("\n--- [10C-3] Other Cent-Available FX Symbols (Sp=2.0x, $0 Comm, Mild Slip) & 2-Asset $100 Cent Portfolio ---")
    eng.load(jpy_bin, jpy_meta, mirror_bear=0, spread_mult=2.0)
    all_out["exp10c_cent_and_friday"].append(mc20_eval(eng, {**CENT_JPY, **JPY_AW}, f"USDJPYc AW (Sp=2.0x, medSp={eng.med_spread:.4f})"))
    all_out["exp10c_cent_and_friday"].append(mc20_eval(eng, {**CENT_JPY, **JPY_AW, "friday_cutoff_h": 12}, "USDJPYc AW + Fri12 (Sp=2.0x)"))

    eng.load(gbp_bin, gbp_meta, mirror_bear=0, spread_mult=2.0)
    all_out["exp10c_cent_and_friday"].append(mc20_eval(eng, {**CENT_GBP, **GBP_AW}, f"GBPUSDc AW (Sp=2.0x, medSp={eng.med_spread:.5f})"))

    # Exact daily-aligned $100 Cent Portfolio (10,000 USC shared margin): XAUUSDc (AW+Trail+Fri12) + USDJPYc (AW+Fri12)
    def get_daily_pnl(bp, mp, kw, sp_m=2.0):
        eng.load(bp, mp, mirror_bear=0, spread_mult=sp_m)
        r, eq = eng.run_detailed(eng.make(**kw))
        dates = pd.to_datetime(eng.unique_day_sec[:len(eq)], unit="s", utc=True).normalize()
        s = pd.Series(eq, index=dates)
        return r, s.diff().fillna(s.iloc[0] - kw.get("initial_balance", 10000.0))

    r_xau_aw, dp_xau_aw = get_daily_pnl(xau_bin, xau_meta, {**CENT_XAU, **XAU_AW, "friday_cutoff_h": 12}, 2.0)
    r_xau_tr, dp_xau_tr = get_daily_pnl(xau_bin, xau_meta, {**CENT_XAU, **XAU_AW, **best_trail_kw, "friday_cutoff_h": 12}, 2.0)
    r_xau_dualA, dp_xau_dualA = get_daily_pnl(xau_bin, xau_meta, {**CENT_XAU, **XAU_AW, "mode": 2, **BO_A, "friday_cutoff_h": 12}, 2.0)
    r_jpy_aw, dp_jpy_aw = get_daily_pnl(jpy_bin, jpy_meta, {**CENT_JPY, **JPY_AW, "friday_cutoff_h": 12}, 2.0)

    combos = [
        ("Cent $100: XAUc AW (Fri12) Solo", [dp_xau_aw]),
        ("Cent $100: XAUc AW+Trail (Fri12) Solo", [dp_xau_tr]),
        ("Cent $100: XAUc Dual (BO-A + AW Fri12)", [dp_xau_dualA]),
        ("Cent $100: XAUc AW + USDJPYc AW (Shared 10k USC)", [dp_xau_aw, dp_jpy_aw]),
        ("Cent $100: XAUc AW+Trail + USDJPYc AW (Shared 10k USC)", [dp_xau_tr, dp_jpy_aw]),
        ("Cent $100: XAUc Dual(BO-A+AW) + USDJPYc AW (Shared 10k USC)", [dp_xau_dualA, dp_jpy_aw]),
    ]
    print("\n--- [10C-4] Shared $100 Cent Account (10,000 USC) Exact Daily Portfolio Curves (Sp=2.0x, $0 Comm, Fri12) ---")
    for clbl, plist in combos:
        df = pd.concat(plist, axis=1).fillna(0.0)
        tot_dp = df.sum(axis=1)
        eq = 10000.0 + tot_dp.cumsum()
        min_eq = float(eq.min())
        blown = min_eq <= 500.0
        peak = eq.cummax()
        dd_pct = ((peak - eq) / peak * 100.0)
        max_dd = float(dd_pct.max())
        max_dd_usd = float((peak - eq).max()) / 100.0  # convert USC -> real USD!
        years = (eq.index[-1] - eq.index[0]).days / 365.25
        final_usd = float(eq.iloc[-1]) / 100.0
        cagr = ((eq.iloc[-1] / 10000.0) ** (1.0 / years) - 1.0) * 100.0 if not blown and eq.iloc[-1] > 0 else -100.0
        calmar = cagr / max_dd if max_dd > 0.01 and not blown else -99.0
        dret = eq.pct_change().dropna()
        sharpe = float((dret.mean() / dret.std()) * np.sqrt(252.0)) if dret.std() > 1e-12 else 0.0
        # Yearly USD profit on $100 start
        yr_end = eq.resample("YE").last()
        yr_ret = yr_end.pct_change().dropna() * 100.0
        pos_yrs = int((yr_ret > 0).sum())
        tot_yrs = int(len(yr_ret))
        print(
            f"{clbl:58s} | $100->${final_usd:6.2f} | CAGR={cagr:+6.2f}% | "
            f"DailyDD={max_dd:5.1f}% (-${max_dd_usd:5.2f}) | Cal={calmar:4.2f} | Sh={sharpe:4.2f} | +Yrs={pos_yrs}/{tot_yrs}",
            flush=True,
        )
        all_out["exp10c_cent_portfolio"][clbl] = {
            "final_usd": round(final_usd, 2), "cagr_pct": round(cagr, 2),
            "daily_dd_pct": round(max_dd, 2), "max_dd_real_usd": round(max_dd_usd, 2),
            "calmar": round(calmar, 2), "sharpe": round(sharpe, 2),
            "pos_years": f"{pos_yrs}/{tot_yrs}",
        }

    out_path = os.path.join(RESULTS_DIR, "stage10_suite_results.json")
    with open(out_path, "w") as f:
        json.dump(all_out, f, indent=2)
    print(f"\nSaved all Stage 10 results to {out_path} in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
