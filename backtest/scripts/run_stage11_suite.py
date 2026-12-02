import ctypes
import json
import os
import time
import numpy as np

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
LIB_PATH = os.path.join(BASE_DIR, "libstage11_engine.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
os.makedirs(RESULTS_DIR, exist_ok=True)


class S11Config(ctypes.Structure):
    _fields_ = [
        ("start_idx", ctypes.c_int32),
        ("end_idx", ctypes.c_int32),
        ("first_half", ctypes.c_int32),
        ("target_mode", ctypes.c_int32),
        ("vol_target_mode", ctypes.c_int32),
        ("n_slots", ctypes.c_int32),
        ("stagger_mode", ctypes.c_int32),
        ("lot_ladder_mode", ctypes.c_int32),
        ("session_start_h", ctypes.c_int32),
        ("session_end_h", ctypes.c_int32),
        ("friday_cutoff_h", ctypes.c_int32),
        ("is_jpy_quote", ctypes.c_int32),
        ("initial_balance", ctypes.c_double),
        ("base_lot", ctypes.c_double),
        ("base_lot_min", ctypes.c_double),
        ("base_lot_max", ctypes.c_double),
        ("vol_risk_pct", ctypes.c_double),
        ("step_val", ctypes.c_double),
        ("step_mult", ctypes.c_double),
        ("lot_mult", ctypes.c_double),
        ("target_val", ctypes.c_double),
        ("be_dist_mult", ctypes.c_double),
        ("stagger_hours", ctypes.c_double),
        ("stagger_price_atr", ctypes.c_double),
        ("slippage_entry", ctypes.c_double),
        ("slippage_close", ctypes.c_double),
        ("max_spread_mult", ctypes.c_double),
        ("max_h1_d1_ratio", ctypes.c_double),
        ("max_squeeze_ratio", ctypes.c_double),
        ("min_er_12h", ctypes.c_double),
        ("max_er_12h", ctypes.c_double),
        ("contract_size", ctypes.c_double),
        ("min_step_floor", ctypes.c_double),
        ("leverage", ctypes.c_double),
        ("stopout_level", ctypes.c_double),
        ("comm_per_lot", ctypes.c_double),
        ("swap_long_annual", ctypes.c_double),
        ("swap_short_annual", ctypes.c_double),
    ]


class S11Result(ctypes.Structure):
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
        ("avg_base_lot", ctypes.c_double),
        ("rounds_closed", ctypes.c_int32),
        ("max_orders_round", ctypes.c_int32),
        ("max_open_lots", ctypes.c_double),
        ("max_round_days", ctypes.c_double),
        ("total_swap", ctypes.c_double),
        ("total_comm", ctypes.c_double),
    ]


class Stage11Engine:
    def __init__(self):
        self.lib = ctypes.CDLL(LIB_PATH)
        self.lib.load_data_s11.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_double]
        self.lib.load_data_s11.restype = ctypes.c_int
        self.lib.get_median_spread_s11.restype = ctypes.c_double
        self.lib.run_s11_batch.argtypes = [ctypes.POINTER(S11Config), ctypes.POINTER(S11Result), ctypes.c_int32]
        self.lib.run_s11_detailed.argtypes = [
            ctypes.POINTER(S11Config), ctypes.POINTER(S11Result),
            ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int32),
        ]

    def load(self, bin_path, meta_path, mirror_bear=0, spread_mult=1.0):
        rc = self.lib.load_data_s11(bin_path.encode("utf-8"), int(mirror_bear), float(spread_mult))
        if rc != 0:
            raise RuntimeError(f"load_data_s11 failed {rc}")
        meta = np.load(meta_path)
        self.n_bars = int(meta["n_bars"])
        self.n_days = int(meta["n_days"])
        self.oos_start_idx = int(meta["oos_start_idx"])
        self.med_spread = float(self.lib.get_median_spread_s11())

    def make(self, **kw):
        d = dict(
            start_idx=0, end_idx=self.n_bars, first_half=1, target_mode=1,
            vol_target_mode=0, n_slots=1, stagger_mode=0, lot_ladder_mode=0,
            session_start_h=1, session_end_h=20, friday_cutoff_h=-1, is_jpy_quote=0,
            initial_balance=10000.0, base_lot=0.01, base_lot_min=0.01, base_lot_max=0.25,
            vol_risk_pct=0.0040, step_val=0.90, step_mult=1.0, lot_mult=2.0,
            target_val=0.60, be_dist_mult=1.0, stagger_hours=6.0, stagger_price_atr=0.35,
            slippage_entry=0.0, slippage_close=0.0,
            max_spread_mult=2.0, max_h1_d1_ratio=0.25,
            max_squeeze_ratio=0.0, min_er_12h=0.0, max_er_12h=0.0,
            contract_size=100.0, min_step_floor=1.0, leverage=500.0, stopout_level=0.50,
            comm_per_lot=7.0, swap_long_annual=0.045, swap_short_annual=0.005,
        )
        d.update(kw)
        return S11Config(**d)

    @staticmethod
    def _d(r):
        return {k: getattr(r, k) for k, _ in S11Result._fields_}

    def run_batch(self, cfgs):
        n = len(cfgs)
        ac = (S11Config * n)(*cfgs)
        ar = (S11Result * n)()
        self.lib.run_s11_batch(ac, ar, n)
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
    med_bl = med(f_ok, "avg_base_lot", 0.01)
    med_mol = med(f_ok, "max_open_lots", 0.0)
    med_feq = med(f_ok, "final_equity", 0.0)

    print(
        f"{label:48s} | MC={len(f_ok):2d}/12+{len(o_ok):2d}/8 ({tot:2d}/20) | "
        f"CAGR={med_cagr:+6.2f}% | DD={med_dd:5.1f}% (W:{worst_dd:5.1f}%) | "
        f"Cal={med_cal:5.2f} | Sh={med_sh:4.2f} | AvgL={med_bl:.3f} MaxL={med_mol:4.2f} | Rds={med_rds:4d}",
        flush=True,
    )
    return {
        "label": label, "mc_tot": tot, "mc_full": f"{len(f_ok)}/12", "mc_oos": f"{len(o_ok)}/8",
        "med_cagr": round(med_cagr, 3), "med_dd": round(med_dd, 2), "worst_dd": round(worst_dd, 2),
        "med_cal": round(med_cal, 3), "med_sh": round(med_sh, 3),
        "avg_base_lot": round(med_bl, 4), "max_open_lots": round(med_mol, 2),
        "rounds": med_rds, "final_eq": round(med_feq, 2),
    }


def main():
    t0 = time.time()
    eng = Stage11Engine()
    xau_bin = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    xau_meta = os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz")

    out = {"exp11a_vol_target": [], "exp11b_multislot": [], "exp11c_filters_and_ladders": [], "exp11d_grand_synthesis": []}

    STD = dict(comm_per_lot=7.0, swap_long_annual=0.045, swap_short_annual=0.005)
    SLIP1 = dict(slippage_entry=0.25, slippage_close=0.12)
    CENT = dict(comm_per_lot=0.0, swap_long_annual=0.0, swap_short_annual=0.0, slippage_entry=0.15, slippage_close=0.08)

    AW90 = dict(step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60)
    UNI100 = dict(step_val=1.00, step_mult=1.1, lot_mult=2.0, target_val=0.60)

    # =========================================================================
    # EXP 11A: VOLATILITY-TARGETING DYNAMIC LOT SIZING (RISK% / D1 ATR)
    # =========================================================================
    print("========================================================================================================")
    print("EXP 11A: VOLATILITY-TARGETING DYNAMIC LOT SIZING (BULL 1x SLIP & MIRRORED BEAR -78.4% 1x SLIP)")
    print("========================================================================================================", flush=True)

    eng.load(xau_bin, xau_meta, mirror_bear=0, spread_mult=1.0)
    print("\n--- [11A-1] BULL XAUUSD (Real Slip 1x: $0.25/$0.12) | AW s=0.90 vs UNI s=1.00 sm=1.1 ---")
    out["exp11a_vol_target"].append(mc20_eval(eng, {**STD, **SLIP1, **AW90, "vol_target_mode": 0}, "BULL AW90 | Fixed 0.01 (Baseline)"))
    for rp in [0.0030, 0.0050, 0.0075, 0.0100, 0.0125]:
        out["exp11a_vol_target"].append(
            mc20_eval(eng, {**STD, **SLIP1, **AW90, "vol_target_mode": 2, "vol_risk_pct": rp}, f"BULL AW90 | StaticVol Risk={rp*100:.2f}%/ATR")
        )
    for rp in [0.0030, 0.0050, 0.0075, 0.0100, 0.0125]:
        out["exp11a_vol_target"].append(
            mc20_eval(eng, {**STD, **SLIP1, **AW90, "vol_target_mode": 1, "vol_risk_pct": rp}, f"BULL AW90 | CompVol   Risk={rp*100:.2f}%/ATR")
        )
    out["exp11a_vol_target"].append(mc20_eval(eng, {**STD, **SLIP1, **UNI100, "vol_target_mode": 0}, "BULL UNI  | Fixed 0.01 (Baseline)"))
    for rp in [0.0050, 0.0075, 0.0100]:
        out["exp11a_vol_target"].append(
            mc20_eval(eng, {**STD, **SLIP1, **UNI100, "vol_target_mode": 1, "vol_risk_pct": rp}, f"BULL UNI  | CompVol   Risk={rp*100:.2f}%/ATR")
        )

    eng.load(xau_bin, xau_meta, mirror_bear=1, spread_mult=1.0)
    print("\n--- [11A-2] BEAR GOLD -78.4% ($4,300 -> $928, Real Slip 1x) | Does Vol-Targeting slash Bear DD? ---")
    out["exp11a_vol_target"].append(mc20_eval(eng, {**STD, **SLIP1, **AW90, "vol_target_mode": 0}, "BEAR AW90 | Fixed 0.01 (Baseline)"))
    for rp in [0.0050, 0.0075, 0.0100]:
        out["exp11a_vol_target"].append(
            mc20_eval(eng, {**STD, **SLIP1, **AW90, "vol_target_mode": 1, "vol_risk_pct": rp}, f"BEAR AW90 | CompVol   Risk={rp*100:.2f}%/ATR")
        )
    out["exp11a_vol_target"].append(mc20_eval(eng, {**STD, **SLIP1, **UNI100, "vol_target_mode": 0}, "BEAR UNI  | Fixed 0.01 (Baseline)"))
    for rp in [0.0050, 0.0075, 0.0100]:
        out["exp11a_vol_target"].append(
            mc20_eval(eng, {**STD, **SLIP1, **UNI100, "vol_target_mode": 1, "vol_risk_pct": rp}, f"BEAR UNI  | CompVol   Risk={rp*100:.2f}%/ATR")
        )

    # =========================================================================
    # EXP 11B: MULTI-SLOT STAGGERED STOP-GRID (SAME SHARED ACCOUNT & MARGIN!)
    # =========================================================================
    print("\n========================================================================================================")
    print("EXP 11B: MULTI-SLOT STAGGERED STOP-GRID (1..4 SLOTS SHARING SAME $10,000 / $100 CENT MARGIN)")
    print("========================================================================================================", flush=True)

    eng.load(xau_bin, xau_meta, mirror_bear=0, spread_mult=1.0)
    print("\n--- [11B-1] BULL Standard (1x Slip) | Staggering on AW90 & UNI100 ---")
    slot_specs = [
        ("1 Slot (Baseline)", dict(n_slots=1, stagger_mode=0)),
        ("2 Slots | Time 8h", dict(n_slots=2, stagger_mode=1, stagger_hours=8.0)),
        ("2 Slots | Price 0.45 ATR", dict(n_slots=2, stagger_mode=2, stagger_price_atr=0.45)),
        ("2 Slots | Time 6h + Price 0.35 ATR", dict(n_slots=2, stagger_mode=3, stagger_hours=6.0, stagger_price_atr=0.35)),
        ("3 Slots | Time 6h", dict(n_slots=3, stagger_mode=1, stagger_hours=6.0)),
        ("3 Slots | Price 0.35 ATR", dict(n_slots=3, stagger_mode=2, stagger_price_atr=0.35)),
        ("3 Slots | Time 6h + Price 0.30 ATR", dict(n_slots=3, stagger_mode=3, stagger_hours=6.0, stagger_price_atr=0.30)),
        ("4 Slots | Time 4h + Price 0.25 ATR", dict(n_slots=4, stagger_mode=3, stagger_hours=4.0, stagger_price_atr=0.25)),
    ]
    for slbl, skw in slot_specs:
        out["exp11b_multislot"].append(mc20_eval(eng, {**STD, **SLIP1, **AW90, **skw}, f"AW90 (1x) | {slbl}"))
    for slbl, skw in [slot_specs[0], slot_specs[3], slot_specs[6], slot_specs[7]]:
        out["exp11b_multislot"].append(mc20_eval(eng, {**STD, **SLIP1, **UNI100, **skw}, f"UNI  (1x) | {slbl}"))

    print("\n--- [11B-2] CENT $100 (Sp=2.0x, $0 Comm, Swap-Free, Slip $0.15) | Multi-Slot Staggering ---")
    eng.load(xau_bin, xau_meta, mirror_bear=0, spread_mult=2.0)
    for slbl, skw in [slot_specs[0], slot_specs[3], slot_specs[6], slot_specs[7]]:
        out["exp11b_multislot"].append(mc20_eval(eng, {**CENT, **UNI100, **skw}, f"CENT UNI Sp2x | {slbl}"))
    for slbl, skw in [slot_specs[0], slot_specs[3], slot_specs[6]]:
        out["exp11b_multislot"].append(mc20_eval(eng, {**CENT, **AW90, **skw}, f"CENT AW90 Sp2x| {slbl}"))

    # =========================================================================
    # EXP 11C: VOLATILITY-SQUEEZE / ER FILTERS + SMART LOT LADDERS
    # =========================================================================
    print("\n========================================================================================================")
    print("EXP 11C: SQUEEZE / KAUFMAN ER ENTRY FILTERS & SMART LOT LADDERS (FIBONACCI / EXACT BREAKEVEN)")
    print("========================================================================================================", flush=True)

    eng.load(xau_bin, xau_meta, mirror_bear=0, spread_mult=1.0)
    print("\n--- [11C-1] Squeeze & Kaufman ER Filters on AW90 (1x Slip) ---")
    filter_specs = [
        ("No Squeeze/ER (Base)", dict(max_squeeze_ratio=0.0, min_er_12h=0.0, max_er_12h=0.0)),
        ("Squeeze 4h/D1 <= 0.60", dict(max_squeeze_ratio=0.60)),
        ("Squeeze 4h/D1 <= 0.45", dict(max_squeeze_ratio=0.45)),
        ("Squeeze 4h/D1 <= 0.35", dict(max_squeeze_ratio=0.35)),
        ("High ER >= 0.30 (Trend)", dict(min_er_12h=0.30)),
        ("Low  ER <= 0.40 (Quiet)", dict(max_er_12h=0.40)),
        ("Squeeze<=0.50 + LowER<=0.45", dict(max_squeeze_ratio=0.50, max_er_12h=0.45)),
    ]
    for flbl, fkw in filter_specs:
        out["exp11c_filters_and_ladders"].append(mc20_eval(eng, {**STD, **SLIP1, **AW90, **fkw}, f"AW90 (1x) | {flbl}"))

    print("\n--- [11C-2] Smart Lot Ladders on AW90 (0x & 1x Slip) & UNI100 (1x Slip) ---")
    ladder_specs = [
        ("Geo 2.0x (1,2,4,8,16 Base)", dict(lot_ladder_mode=0, lot_mult=2.0)),
        ("Fibonacci (1,2,3,5,8,13)", dict(lot_ladder_mode=1)),
        ("Soft-Fib  (1,1,2,3,5,8)", dict(lot_ladder_mode=2)),
        ("ExactBE-All (D=0.8x step)", dict(lot_ladder_mode=3, be_dist_mult=0.8)),
        ("ExactBE-All (D=1.0x step)", dict(lot_ladder_mode=3, be_dist_mult=1.0)),
        ("ExactBE-All (D=1.3x step)", dict(lot_ladder_mode=3, be_dist_mult=1.3)),
        ("HedgeL1+ExactBE (D=0.8x)", dict(lot_ladder_mode=4, be_dist_mult=0.8)),
        ("HedgeL1+ExactBE (D=1.0x)", dict(lot_ladder_mode=4, be_dist_mult=1.0)),
        ("HedgeL1+ExactBE (D=1.3x)", dict(lot_ladder_mode=4, be_dist_mult=1.3)),
    ]
    for llbl, lkw in ladder_specs:
        out["exp11c_filters_and_ladders"].append(mc20_eval(eng, {**STD, **AW90, **lkw}, f"AW90 (0x) | {llbl}"))
    for llbl, lkw in ladder_specs:
        out["exp11c_filters_and_ladders"].append(mc20_eval(eng, {**STD, **SLIP1, **AW90, **lkw}, f"AW90 (1x) | {llbl}"))

    # =========================================================================
    # EXP 11D: GRAND SYNTHESIS — COMBINING WINNING UPGRADES ACROSS ALL 6 REGIMES!
    # =========================================================================
    print("\n========================================================================================================")
    print("EXP 11D: GRAND SYNTHESIS — TESTING COMBINED UPGRADES ACROSS BULL, BEAR -78%, AND CENT Sp 1.0x..2.5x")
    print("========================================================================================================", flush=True)

    # Candidate combos combining Vol-Targeting + Multi-Slot Staggering (and optional Fib / ExactBE)
    synth_candidates = [
        ("Base 1-Slot AW90 (Fixed 0.01)", {**AW90, "n_slots": 1, "vol_target_mode": 0}),
        ("Base 1-Slot UNI (Fixed 0.01)", {**UNI100, "n_slots": 1, "vol_target_mode": 0}),
        ("3-Slot Staggered UNI (Fixed 0.01)", {**UNI100, "n_slots": 3, "stagger_mode": 3, "stagger_hours": 6.0, "stagger_price_atr": 0.30, "vol_target_mode": 0}),
        ("3-Slot Staggered AW90 (Fixed 0.01)", {**AW90, "n_slots": 3, "stagger_mode": 3, "stagger_hours": 6.0, "stagger_price_atr": 0.30, "vol_target_mode": 0}),
        ("3-Slot UNI + CompVol 0.30%/ATR", {**UNI100, "n_slots": 3, "stagger_mode": 3, "stagger_hours": 6.0, "stagger_price_atr": 0.30, "vol_target_mode": 1, "vol_risk_pct": 0.0030, "base_lot_max": 0.15}),
        ("3-Slot AW90 + CompVol 0.30%/ATR", {**AW90, "n_slots": 3, "stagger_mode": 3, "stagger_hours": 6.0, "stagger_price_atr": 0.30, "vol_target_mode": 1, "vol_risk_pct": 0.0030, "base_lot_max": 0.15}),
        ("2-Slot AW90 + CompVol 0.45%/ATR", {**AW90, "n_slots": 2, "stagger_mode": 3, "stagger_hours": 6.0, "stagger_price_atr": 0.35, "vol_target_mode": 1, "vol_risk_pct": 0.0045, "base_lot_max": 0.15}),
    ]

    regimes = [
        ("BULL Std 1xSlip", 0, 1.0, {**STD, **SLIP1}),
        ("BEAR -78% 1xSlip", 1, 1.0, {**STD, **SLIP1}),
        ("CENT Sp=1.0x", 0, 1.0, CENT),
        ("CENT Sp=2.0x", 0, 2.0, CENT),
        ("CENT Sp=2.5x", 0, 2.5, CENT),
    ]
    for rlbl, mb, spm, env_kw in regimes:
        eng.load(xau_bin, xau_meta, mirror_bear=mb, spread_mult=spm)
        print(f"\n--- Regime: {rlbl} (medSp=${eng.med_spread:.3f}) ---")
        for clbl, ckw in synth_candidates:
            r = mc20_eval(eng, {**env_kw, **ckw}, f"[{rlbl:15s}] {clbl}")
            r["regime"] = rlbl
            r["candidate"] = clbl
            out["exp11d_grand_synthesis"].append(r)

    out_path = os.path.join(RESULTS_DIR, "stage11_suite_results.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved Stage 11 results to {out_path} in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
