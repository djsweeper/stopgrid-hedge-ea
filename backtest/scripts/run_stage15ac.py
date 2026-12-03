import ctypes
import json
import os
import time
import numpy as np

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
LIB_PATH = os.path.join(BASE_DIR, "libstage15a.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


class EngSpec15(ctypes.Structure):
    _fields_ = [
        ("enabled", ctypes.c_int32),
        ("anchor_mode", ctypes.c_int32),
        ("step_from_channel", ctypes.c_int32),
        ("first_half", ctypes.c_int32),
        ("tilt_mode", ctypes.c_int32),
        ("session_start_h", ctypes.c_int32),
        ("session_end_h", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
        ("base_lot", ctypes.c_double),
        ("step_val", ctypes.c_double),
        ("step_mult", ctypes.c_double),
        ("lot_mult", ctypes.c_double),
        ("target_val", ctypes.c_double),
        ("ch_min_atr", ctypes.c_double),
        ("ch_max_atr", ctypes.c_double),
        ("tilt_lot_mult", ctypes.c_double),
    ]


class S15Config(ctypes.Structure):
    _fields_ = [
        ("start_idx", ctypes.c_int32),
        ("end_idx", ctypes.c_int32),
        ("is_jpy_quote", ctypes.c_int32),
        ("prop_mode", ctypes.c_int32),
        ("initial_balance", ctypes.c_double),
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
        ("prop_target_pct", ctypes.c_double),
        ("prop_daily_dd_pct", ctypes.c_double),
        ("prop_total_dd_pct", ctypes.c_double),
        ("prop_guard_daily", ctypes.c_double),
        ("prop_max_days", ctypes.c_double),
        ("eng", EngSpec15 * 2),
    ]


class S15Result(ctypes.Structure):
    _fields_ = [
        ("blown", ctypes.c_int32),
        ("rounds_closed", ctypes.c_int32),
        ("max_orders_round", ctypes.c_int32),
        ("prop_days", ctypes.c_int32),
        ("final_equity", ctypes.c_double),
        ("cagr_pct", ctypes.c_double),
        ("max_dd_pct", ctypes.c_double),
        ("max_daily_dd_pct", ctypes.c_double),
        ("calmar", ctypes.c_double),
        ("daily_sharpe", ctypes.c_double),
    ]


def mk_e15(**kw):
    d = dict(
        enabled=1, anchor_mode=4, step_from_channel=1, first_half=1, tilt_mode=0,
        session_start_h=1, session_end_h=20, _pad=0,
        base_lot=0.01, step_val=0.90, step_mult=1.0, lot_mult=2.0,
        target_val=0.60, ch_min_atr=0.50, ch_max_atr=1.40, tilt_lot_mult=2.0,
    )
    d.update(kw)
    return EngSpec15(**d)


OFF_E15 = mk_e15(enabled=0)


class Stage15AEngine:
    def __init__(self):
        self.lib = ctypes.CDLL(LIB_PATH)
        self.lib.load_data_s15a.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_double]
        self.lib.load_data_s15a.restype = ctypes.c_int
        self.lib.get_median_spread_s15a.restype = ctypes.c_double
        self.lib.run_s15a_batch.argtypes = [ctypes.POINTER(S15Config), ctypes.POINTER(S15Result), ctypes.c_int32]

    def load(self, bin_path, meta_path, mirror_bear=0, spread_mult=1.0):
        rc = self.lib.load_data_s15a(bin_path.encode("utf-8"), int(mirror_bear), float(spread_mult))
        if rc != 0:
            raise RuntimeError(f"load_data_s15a failed {rc}")
        meta = np.load(meta_path)
        self.n_bars = int(meta["n_bars"])
        self.oos_start_idx = int(meta["oos_start_idx"])
        self.med_spread = float(self.lib.get_median_spread_s15a())

    def make(self, e0, e1=None, **kw):
        d = dict(
            start_idx=0, end_idx=self.n_bars, is_jpy_quote=0, prop_mode=0,
            initial_balance=10000.0, slippage_entry=0.25, slippage_close=0.12,
            max_spread_mult=2.0, max_h1_d1_ratio=0.25,
            contract_size=100.0, min_step_floor=1.0, leverage=500.0, stopout_level=0.50,
            comm_per_lot=7.0, swap_long_annual=0.045, swap_short_annual=0.005,
            prop_target_pct=10.0, prop_daily_dd_pct=5.0, prop_total_dd_pct=10.0,
            prop_guard_daily=0.0, prop_max_days=365.0,
        )
        d.update(kw)
        arr = (EngSpec15 * 2)(e0, e1 if e1 is not None else OFF_E15)
        return S15Config(eng=arr, **d)

    def run_batch(self, cfgs):
        n = len(cfgs)
        ac = (S15Config * n)(*cfgs)
        ar = (S15Result * n)()
        self.lib.run_s15a_batch(ac, ar, n)
        return [{k: getattr(ar[i], k) for k, _ in S15Result._fields_} for i in range(n)]


def mc20_eval(eng, e0, e1, env, label):
    full_starts = [k * 5760 + (k * 137) % 1440 for k in range(12)]
    oos_starts = [eng.oos_start_idx + k * 4320 + (k * 193) % 1440 for k in range(8)]
    rf = eng.run_batch([eng.make(e0, e1, **{**env, "start_idx": st}) for st in full_starts])
    ro = eng.run_batch([eng.make(e0, e1, **{**env, "start_idx": st}) for st in oos_starts])
    f_ok = [r for r in rf if r["blown"] == 0]
    o_ok = [r for r in ro if r["blown"] == 0]
    tot = len(f_ok) + len(o_ok)
    med = lambda lst, k, d=0.0: float(np.median([r[k] for r in lst])) if lst else d
    cagr = med(f_ok, "cagr_pct", -100.0)
    dd = med(f_ok, "max_dd_pct", 100.0)
    wdd = float(np.max([r["max_dd_pct"] for r in f_ok])) if f_ok else 100.0
    cal = med(f_ok, "calmar", -99.0)
    sh = med(f_ok, "daily_sharpe", 0.0)
    rds = int(med(f_ok, "rounds_closed", 0.0))
    mo = int(med(f_ok, "max_orders_round", 0.0))
    print(f"{label:44s} | MC={len(f_ok):2d}/12+{len(o_ok):2d}/8 ({tot:2d}/20) | CAGR={cagr:+6.2f}% | DD={dd:5.1f}% (W:{wdd:5.1f}%) | Cal={cal:5.2f} | Sh={sh:4.2f} | MaxO={mo:2d} Rds={rds:4d}", flush=True)
    return {"label": label, "mc_tot": tot, "cagr": round(cagr, 2), "dd": round(dd, 1), "wdd": round(wdd, 1), "cal": round(cal, 2), "sh": round(sh, 2), "max_o": mo, "rds": rds}


def main():
    t0 = time.time()
    eng = Stage15AEngine()
    out = {"15a_cross_donchian": {}, "15c_prop_firm": []}

    # =========================================================================
    # EXP 15A: DONCHIAN 24h/36h/48h/72h + TRENDFIRST 2x ON ALL 9 OTHER ASSETS!
    # =========================================================================
    print("========================================================================================================")
    print("EXP 15A: DONCHIAN 24h/36h/48h/72h + TRENDFIRST 2x ACROSS ALL 9 OTHER ASSETS (1x REAL SLIPPAGE)")
    print("========================================================================================================", flush=True)

    # Asset specs (with realistic slippage & appropriate base lot normalized to ~$15-30/ATR)
    assets = [
        ("LIGHTCMDUSD", 1000.0, 0, 0.20, 0.01, 0.05, 0.025, 0.04, 0.01, 1.00),
        ("BRENTCMDUSD", 1000.0, 0, 0.20, 0.01, 0.05, 0.025, 0.04, 0.01, 0.70),
        ("USDJPY",      100000.0, 1, 0.05, 0.03, 0.02, 0.01, 0.02, 0.02, 0.60),
        ("EURUSD",      100000.0, 0, 0.0005, 0.03, 0.00015, 0.00008, 0.02, 0.02, 0.60),
        ("GBPUSD",      100000.0, 0, 0.0005, 0.03, 0.00020, 0.00010, 0.02, 0.02, 0.60),
        ("AUDUSD",      100000.0, 0, 0.0005, 0.04, 0.00015, 0.00008, 0.02, 0.02, 0.60),
        ("USDCAD",      100000.0, 0, 0.0005, 0.03, 0.00015, 0.00008, 0.02, 0.02, 0.60),
        ("USDCHF",      100000.0, 0, 0.0005, 0.03, 0.00015, 0.00008, 0.02, 0.02, 0.60),
        ("NZDUSD",      100000.0, 0, 0.0005, 0.04, 0.00018, 0.00009, 0.02, 0.02, 0.60),
    ]

    for sym, cs, jpy, flr, blot, slp_e, slp_c, swl, sws, tv in assets:
        bp = os.path.join(CROSS_DIR, f"{sym}_m1_prepped.bin")
        mp = os.path.join(CROSS_DIR, f"{sym}_m1_meta.npz")
        eng.load(bp, mp, 0, 1.0)
        env = dict(
            contract_size=cs, is_jpy_quote=jpy, min_step_floor=flr,
            slippage_entry=slp_e, slippage_close=slp_c,
            swap_long_annual=swl, swap_short_annual=sws,
        )
        print(f"\n--- {sym} (base_lot={blot:.2f}, slip={slp_e}/{slp_c}, medSp={eng.med_spread:.5f}) ---")
        variants = [
            ("Don24h sm=1.0 lm=2.0", mk_e15(anchor_mode=2, step_mult=1.0, lot_mult=2.0, base_lot=blot, target_val=tv)),
            ("Don36h sm=1.0 lm=2.0", mk_e15(anchor_mode=3, step_mult=1.0, lot_mult=2.0, base_lot=blot, target_val=tv)),
            ("Don48h sm=1.0 lm=2.0", mk_e15(anchor_mode=4, step_mult=1.0, lot_mult=2.0, base_lot=blot, target_val=tv)),
            ("Don48h sm=1.1 lm=2.0", mk_e15(anchor_mode=4, step_mult=1.1, lot_mult=2.0, base_lot=blot, target_val=tv)),
            ("Don72h sm=1.0 lm=2.0", mk_e15(anchor_mode=5, step_mult=1.0, lot_mult=2.0, base_lot=blot, target_val=tv)),
            ("Don48h + Tilt2x (EMA20)", mk_e15(anchor_mode=4, step_mult=1.0, lot_mult=2.0, base_lot=blot, target_val=tv, tilt_mode=1, tilt_lot_mult=2.0)),
            ("Don72h + Tilt2x (EMA20)", mk_e15(anchor_mode=5, step_mult=1.0, lot_mult=2.0, base_lot=blot, target_val=tv, tilt_mode=1, tilt_lot_mult=2.0)),
            ("Don48h sm=1.0 lm=2.5", mk_e15(anchor_mode=4, step_mult=1.0, lot_mult=2.5, base_lot=blot, target_val=tv)),
        ]
        res_list = []
        for vlbl, es in variants:
            res_list.append(mc20_eval(eng, es, None, env, f"{sym:11s} | {vlbl}"))
        out["15a_cross_donchian"][sym] = res_list

    # =========================================================================
    # EXP 15C: 1,000-RANDOM-START FTMO PROP FIRM CHALLENGE SIMULATOR (XAUUSD)
    # =========================================================================
    print("\n========================================================================================================")
    print("EXP 15C: 1,000-START FTMO PROP FIRM CHALLENGE SIMULATOR ($100,000 | +10% Tgt | -5% Daily | -10% Total)")
    print("========================================================================================================", flush=True)

    xau_bin = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    xau_meta = os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz")
    eng.load(xau_bin, xau_meta, 0, 1.0)

    # 1,000 evenly-spread start indices from bar 50,000 (early 2017) to n_bars - 350,000 (late 2025, >= ~1 year runway!)
    rng = np.random.default_rng(42)
    max_start = eng.n_bars - 300000
    starts_1000 = np.linspace(40000, max_start, 1000, dtype=int) + rng.integers(-500, 500, size=1000)
    starts_1000 = np.clip(starts_1000, 30000, max_start)

    PROP_BASE = dict(
        prop_mode=1, initial_balance=100000.0, leverage=100.0, stopout_level=0.50,
        comm_per_lot=7.0, swap_long_annual=0.045, swap_short_annual=0.005,
        slippage_entry=0.25, slippage_close=0.12, max_spread_mult=2.0, max_h1_d1_ratio=0.25,
        prop_target_pct=10.0, prop_daily_dd_pct=5.0, prop_total_dd_pct=10.0, prop_max_days=365.0,
    )

    prop_tests = [
        # UltraSafe Don48h(1.1) — M1 DD over 10 yrs is only 7.6%!
        ("Ph1(+10%) Don48h(1.1) 1x (0.10 lot, NoGuard)", mk_e15(anchor_mode=4, step_mult=1.1, base_lot=0.10), None, {"prop_guard_daily": 0.0}),
        ("Ph1(+10%) Don48h(1.1) 2x (0.20 lot, NoGuard)", mk_e15(anchor_mode=4, step_mult=1.1, base_lot=0.20), None, {"prop_guard_daily": 0.0}),
        ("Ph1(+10%) Don48h(1.1) 3x (0.30 lot, NoGuard)", mk_e15(anchor_mode=4, step_mult=1.1, base_lot=0.30), None, {"prop_guard_daily": 0.0}),
        ("Ph1(+10%) Don48h(1.1) 2x (0.20 + DailyCut -3.5%)", mk_e15(anchor_mode=4, step_mult=1.1, base_lot=0.20), None, {"prop_guard_daily": 3.5}),
        ("Ph1(+10%) Don48h(1.1) 3x (0.30 + DailyCut -3.5%)", mk_e15(anchor_mode=4, step_mult=1.1, base_lot=0.30), None, {"prop_guard_daily": 3.5}),
        # Dual Smooth Don24(1.1) + Don48(1.1)
        ("Ph1(+10%) Dual Don24+48(1.1) 1x (0.10, NoGuard)", mk_e15(anchor_mode=2, step_mult=1.1, base_lot=0.10), mk_e15(anchor_mode=4, step_mult=1.1, base_lot=0.10), {"prop_guard_daily": 0.0}),
        ("Ph1(+10%) Dual Don24+48(1.1) 2x (0.20, NoGuard)", mk_e15(anchor_mode=2, step_mult=1.1, base_lot=0.20), mk_e15(anchor_mode=4, step_mult=1.1, base_lot=0.20), {"prop_guard_daily": 0.0}),
        ("Ph1(+10%) Dual Don24+48(1.1) 2x (+DailyCut -3.5%)", mk_e15(anchor_mode=2, step_mult=1.1, base_lot=0.20), mk_e15(anchor_mode=4, step_mult=1.1, base_lot=0.20), {"prop_guard_daily": 3.5}),
        # Champ #1 Dual Don24 + Don48+Tilt2x
        ("Ph1(+10%) Champ#1 Dual24+48T2 1x (0.10, NoGuard)", mk_e15(anchor_mode=2, step_mult=1.0, base_lot=0.10), mk_e15(anchor_mode=4, step_mult=1.0, base_lot=0.10, tilt_mode=1, tilt_lot_mult=2.0), {"prop_guard_daily": 0.0}),
        ("Ph1(+10%) Champ#1 Dual24+48T2 1.5x (0.15, NoGuard)", mk_e15(anchor_mode=2, step_mult=1.0, base_lot=0.15), mk_e15(anchor_mode=4, step_mult=1.0, base_lot=0.15, tilt_mode=1, tilt_lot_mult=2.0), {"prop_guard_daily": 0.0}),
        ("Ph1(+10%) Champ#1 Dual24+48T2 2x (0.20, NoGuard)", mk_e15(anchor_mode=2, step_mult=1.0, base_lot=0.20), mk_e15(anchor_mode=4, step_mult=1.0, base_lot=0.20, tilt_mode=1, tilt_lot_mult=2.0), {"prop_guard_daily": 0.0}),
        ("Ph1(+10%) Champ#1 Dual24+48T2 2x (+DailyCut -3.5%)", mk_e15(anchor_mode=2, step_mult=1.0, base_lot=0.20), mk_e15(anchor_mode=4, step_mult=1.0, base_lot=0.20, tilt_mode=1, tilt_lot_mult=2.0), {"prop_guard_daily": 3.5}),
        # Phase 2 (+5% target) on top candidates!
        ("Ph2(+5%)  Don48h(1.1) 2x (0.20 lot, NoGuard)", mk_e15(anchor_mode=4, step_mult=1.1, base_lot=0.20), None, {"prop_target_pct": 5.0, "prop_guard_daily": 0.0}),
        ("Ph2(+5%)  Dual Don24+48(1.1) 1x (0.10, NoGuard)", mk_e15(anchor_mode=2, step_mult=1.1, base_lot=0.10), mk_e15(anchor_mode=4, step_mult=1.1, base_lot=0.10), {"prop_target_pct": 5.0, "prop_guard_daily": 0.0}),
        ("Ph2(+5%)  Champ#1 Dual24+48T2 1x (0.10, NoGuard)", mk_e15(anchor_mode=2, step_mult=1.0, base_lot=0.10), mk_e15(anchor_mode=4, step_mult=1.0, base_lot=0.10, tilt_mode=1, tilt_lot_mult=2.0), {"prop_target_pct": 5.0, "prop_guard_daily": 0.0}),
    ]

    for plbl, e0, e1, pkw in prop_tests:
        env = {**PROP_BASE, **pkw}
        cfgs = [eng.make(e0, e1, **{**env, "start_idx": int(st)}) for st in starts_1000]
        res = eng.run_batch(cfgs)
        n_pass = sum(1 for r in res if r["blown"] == 1)
        n_fd = sum(1 for r in res if r["blown"] == 2)
        n_ft = sum(1 for r in res if r["blown"] == 3)
        n_to = sum(1 for r in res if r["blown"] == 0)
        p_days = [r["prop_days"] for r in res if r["blown"] == 1]
        med_d = float(np.median(p_days)) if p_days else 0.0
        p25_d = float(np.percentile(p_days, 25)) if p_days else 0.0
        p75_d = float(np.percentile(p_days, 75)) if p_days else 0.0
        print(
            f"{plbl:52s} | PASS={n_pass/10:5.1f}% | FailDay={n_fd/10:4.1f}% FailTot={n_ft/10:4.1f}% TO={n_to/10:4.1f}% | "
            f"PassDays Med={med_d:5.0f}d (IQR {p25_d:.0f}-{p75_d:.0f}d)",
            flush=True,
        )
        out["15c_prop_firm"].append({
            "label": plbl, "pass_pct": round(n_pass / 10.0, 1),
            "fail_daily_pct": round(n_fd / 10.0, 1), "fail_total_pct": round(n_ft / 10.0, 1),
            "timeout_pct": round(n_to / 10.0, 1), "med_pass_days": round(med_d, 1),
        })

    out_path = os.path.join(RESULTS_DIR, "stage15ac_results.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved Stage 15A + 15C results to {out_path} in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
