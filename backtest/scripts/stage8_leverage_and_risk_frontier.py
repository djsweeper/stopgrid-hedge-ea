import ctypes
import os
import json
import time
import numpy as np
import pandas as pd

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
LIB_PATH = os.path.join(BASE_DIR, "libmulti_asset_engine.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


class AssetSpec(ctypes.Structure):
    _fields_ = [
        ("enabled", ctypes.c_int32),
        ("first_half", ctypes.c_int32),
        ("target_mode", ctypes.c_int32),
        ("decay_orders", ctypes.c_int32),
        ("is_jpy_quote", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
        ("base_lot", ctypes.c_double),
        ("step_val", ctypes.c_double),
        ("step_mult", ctypes.c_double),
        ("lot_mult", ctypes.c_double),
        ("target_val", ctypes.c_double),
        ("contract_size", ctypes.c_double),
        ("min_step_floor", ctypes.c_double),
        ("swap_long_annual", ctypes.c_double),
        ("swap_short_annual", ctypes.c_double),
        ("slip_entry", ctypes.c_double),
        ("slip_close", ctypes.c_double),
    ]


class MultiConfig(ctypes.Structure):
    _fields_ = [
        ("start_ts", ctypes.c_int64),
        ("end_ts", ctypes.c_int64),
        ("initial_balance", ctypes.c_double),
        ("risk_mult", ctypes.c_double),
        ("leverage", ctypes.c_double),
        ("stopout_level", ctypes.c_double),
        ("comm_per_lot", ctypes.c_double),
        ("enable_xau_buyonly", ctypes.c_int32),
        ("bo_base_lot", ctypes.c_double),
        ("ratchet_step_usd", ctypes.c_double),
        ("ratchet_max_mult", ctypes.c_double),
        ("monthly_withdraw", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
        ("specs", AssetSpec * 4),
    ]


class MultiResult(ctypes.Structure):
    _fields_ = [
        ("blown", ctypes.c_int32),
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
        ("min_margin_level_pct", ctypes.c_double),
        ("max_used_margin_usd", ctypes.c_double),
        ("total_comm", ctypes.c_double),
        ("total_swap", ctypes.c_double),
        ("total_rounds", ctypes.c_int32),
        ("payback_days", ctypes.c_int32),
    ]


class MultiEngine:
    def __init__(self):
        self.lib = ctypes.CDLL(LIB_PATH)
        self.lib.load_asset.argtypes = [ctypes.c_int, ctypes.c_char_p]
        self.lib.load_asset.restype = ctypes.c_int
        self.lib.run_multi_batch.argtypes = [ctypes.POINTER(MultiConfig), ctypes.POINTER(MultiResult), ctypes.c_int32]
        self.lib.run_multi_detailed.argtypes = [
            ctypes.POINTER(MultiConfig), ctypes.POINTER(MultiResult),
            ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(ctypes.c_int32),
        ]

        paths = [
            os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"),
            os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"),
            os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"),
            os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"),
        ]
        t0 = time.time()
        for slot, p in enumerate(paths):
            rc = self.lib.load_asset(slot, p.encode("utf-8"))
            if rc != 0:
                raise RuntimeError(f"load_asset {slot} failed: {rc}")
        print(f"Loaded all 4 M1 assets into shared C++ RAM in {time.time()-t0:.2f}s", flush=True)

    @staticmethod
    def default_specs(slip_scale=0.0):
        # Tuned 4-asset champions from Stage 7
        return (AssetSpec * 4)(
            # 0: XAUUSD (s=0.60, fh=1, sm=1.0, lm=2.0, Fixed $30, dec=0)
            AssetSpec(1, 1, 0, 0, 0, 0, 0.01, 0.60, 1.0, 2.0, 30.0, 100.0, 1.0, 0.045, 0.005, 0.25 * slip_scale, 0.12 * slip_scale),
            # 1: LIGHTCMDUSD WTI (s=0.50, fh=1, sm=1.0, lm=1.5, DynATR 1.15x, dec=0)
            AssetSpec(1, 1, 1, 0, 0, 0, 0.01, 0.50, 1.0, 1.5, 1.15, 1000.0, 0.20, 0.040, 0.010, 0.05 * slip_scale, 0.025 * slip_scale),
            # 2: BRENTCMDUSD (s=1.20, fh=1, sm=1.0, lm=1.5, DynATR 1.15x, dec=6) -> more active 30/30 Brent
            AssetSpec(1, 1, 1, 6, 0, 0, 0.01, 1.20, 1.0, 1.5, 1.15, 1000.0, 0.20, 0.040, 0.010, 0.05 * slip_scale, 0.025 * slip_scale),
            # 3: USDJPY (s=0.50, fh=0, sm=1.0, lm=2.0, DynATR 1.15x, dec=6)
            AssetSpec(1, 0, 1, 6, 1, 0, 0.03, 0.50, 1.0, 2.0, 1.15, 100000.0, 0.05, 0.020, 0.020, 0.02 * slip_scale, 0.01 * slip_scale),
        )

    def make(self, start_ts, end_ts, initial_balance=10000.0, risk_mult=1.0, enable_xau_buyonly=0,
             bo_base_lot=0.01, ratchet_step_usd=0.0, ratchet_max_mult=6.0, monthly_withdraw=0, slip_scale=0.0):
        return MultiConfig(
            start_ts=start_ts, end_ts=end_ts, initial_balance=initial_balance, risk_mult=risk_mult,
            leverage=500.0, stopout_level=0.50, comm_per_lot=7.0,
            enable_xau_buyonly=enable_xau_buyonly, bo_base_lot=bo_base_lot,
            ratchet_step_usd=ratchet_step_usd, ratchet_max_mult=ratchet_max_mult,
            monthly_withdraw=monthly_withdraw, _pad=0,
            specs=self.default_specs(slip_scale=slip_scale),
        )

    @staticmethod
    def _d(r):
        return {k: getattr(r, k) for k, _ in MultiResult._fields_}

    def run_batch(self, cfgs):
        n = len(cfgs)
        ac = (MultiConfig * n)(*cfgs)
        ar = (MultiResult * n)()
        self.lib.run_multi_batch(ac, ar, n)
        return [self._d(ar[i]) for i in range(n)]

    def run_detailed(self, cfg):
        r = MultiResult()
        eq = np.zeros(4000, dtype=np.float64)
        ts = np.zeros(4000, dtype=np.int64)
        nd = ctypes.c_int32(0)
        self.lib.run_multi_detailed(ctypes.byref(cfg), ctypes.byref(r), eq.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), ts.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)), ctypes.byref(nd))
        n = int(nd.value)
        return self._d(r), eq[:n].copy(), ts[:n].copy()


def mc20(eng, label, end_ts, full_starts, oos_starts, **kw):
    rf = eng.run_batch([eng.make(st, end_ts, **kw) for st in full_starts])
    ro = eng.run_batch([eng.make(st, end_ts, **kw) for st in oos_starts])
    f_ok = [r for r in rf if r["blown"] == 0]
    o_ok = [r for r in ro if r["blown"] == 0]
    tot = len(f_ok) + len(o_ok)
    med_cagr = float(np.median([r["cagr_pct"] for r in f_ok])) if f_ok else -100.0
    med_ret = float(np.median([r["total_return_pct"] for r in f_ok])) if f_ok else -100.0
    med_dd = float(np.median([r["max_dd_pct"] for r in f_ok])) if f_ok else 100.0
    worst_dd = float(np.max([r["max_dd_pct"] for r in f_ok])) if f_ok else 100.0
    med_cal = float(np.median([r["calmar"] for r in f_ok])) if f_ok else -99.0
    med_sh = float(np.median([r["daily_sharpe"] for r in f_ok])) if f_ok else 0.0
    min_ml = float(np.min([r["min_margin_level_pct"] for r in f_ok])) if f_ok else 0.0
    print(f"{label:48s} | MC={len(f_ok):2d}/12+{len(o_ok):2d}/8 ({tot:2d}/20) | Ret={med_ret:+7.1f}% | CAGR={med_cagr:+6.2f}% | M1_DD={med_dd:5.1f}% (W:{worst_dd:5.1f}%) | Cal={med_cal:5.2f} | Sh={med_sh:4.2f} | MinML={min_ml:6.0f}%", flush=True)
    return {
        "label": label, "mc_full": f"{len(f_ok)}/12", "mc_oos": f"{len(o_ok)}/8", "mc_tot": tot,
        "med_ret": med_ret, "med_cagr": med_cagr, "med_dd": med_dd, "worst_dd": worst_dd,
        "med_cal": med_cal, "med_sh": med_sh, "min_ml": min_ml,
    }


def main():
    eng = MultiEngine()
    t_start_base = int(pd.Timestamp("2017-12-01 01:00:00", tz="UTC").timestamp())
    t_oos_base = int(pd.Timestamp("2024-01-02 01:00:00", tz="UTC").timestamp())
    t_end = int(pd.Timestamp("2026-06-08 11:20:00", tz="UTC").timestamp())

    # 12 Full 8.5Y starts (every 4 days) + 8 Fresh OOS 2024 starts (every 4 days)
    full_starts = [t_start_base + k * 4 * 86400 + (k * 3700) % 43200 for k in range(12)]
    oos_starts = [t_oos_base + k * 4 * 86400 + (k * 5100) % 43200 for k in range(8)]

    summary = {"frontier": [], "ratchet_and_withdraw": [], "five_engine": []}

    print("\n===========================================================================")
    print("PART A: 4-ASSET SHARED-ACCOUNT RISK FRONTIER (M1-SYNCHRONIZED, 1x -> 8x)")
    print("===========================================================================")
    for mult, cap in [(1, 40000.0), (2, 20000.0), (3, 13333.0), (4, 10000.0), (5, 8000.0), (6, 6667.0), (8, 5000.0)]:
        summary["frontier"].append(mc20(eng, f"{mult}x Risk (4-Asset Shared ${int(cap):,}, Slip=0)", t_end, full_starts, oos_starts, initial_balance=cap))
    # Slippage checks at 2x ($20k) and 4x ($10k)
    summary["frontier"].append(mc20(eng, "2x Risk ($20k) + Realistic Slip (1x)", t_end, full_starts, oos_starts, initial_balance=20000.0, slip_scale=1.0))
    summary["frontier"].append(mc20(eng, "3x Risk ($13.3k) + Realistic Slip (1x)", t_end, full_starts, oos_starts, initial_balance=13333.0, slip_scale=1.0))
    summary["frontier"].append(mc20(eng, "4x Risk ($10k) + Realistic Slip (1x)", t_end, full_starts, oos_starts, initial_balance=10000.0, slip_scale=1.0))

    print("\n===========================================================================")
    print("PART B: PROFIT-LOCK RATCHET COMPOUNDING & MONTHLY WITHDRAWAL ON 4-ASSET")
    print("===========================================================================")
    for lbl, kw in [
        ("Ratchet on $10k (Step +1x per $10k Bal)", dict(initial_balance=10000.0, ratchet_step_usd=10000.0, ratchet_max_mult=8.0)),
        ("Ratchet on $10k (Step +1x per $15k Bal)", dict(initial_balance=10000.0, ratchet_step_usd=15000.0, ratchet_max_mult=8.0)),
        ("Ratchet on $13.3k (Step +1x per $13.3k Bal)", dict(initial_balance=13333.0, ratchet_step_usd=13333.0, ratchet_max_mult=8.0)),
        ("Ratchet on $20k (Step +1x per $20k Bal)", dict(initial_balance=20000.0, ratchet_step_usd=20000.0, ratchet_max_mult=8.0)),
    ]:
        summary["ratchet_and_withdraw"].append(mc20(eng, lbl, t_end, full_starts, oos_starts, **kw))

    # Monthly withdrawal runs (detailed)
    for lbl, cap in [("Monthly Withdraw: 4-Asset on $10,000 (4x)", 10000.0), ("Monthly Withdraw: 4-Asset on $13,333 (3x)", 13333.0), ("Monthly Withdraw: 4-Asset on $20,000 (2x)", 20000.0)]:
        r, _, _ = eng.run_detailed(eng.make(t_start_base, t_end, initial_balance=cap, monthly_withdraw=1))
        print(f"{lbl:48s} | blown={r['blown']} | FinalEq=${r['final_equity']:,.0f} | Withdrawn=${r['total_withdrawn']:,.0f} | Wealth=${r['total_wealth']:,.0f} | CAGR={r['cagr_pct']:+.2f}% | M1_DD={r['max_dd_pct']:.1f}% | Payback={r['payback_days']}d ({r['payback_days']/365.25:.1f}y)", flush=True)
        summary["ratchet_and_withdraw"].append({"label": lbl, **r})

    print("\n===========================================================================")
    print("PART C: 5-ENGINE ULTIMATE SHARED ACCOUNT (4-ASSET HEDGE + XAU BUY-ONLY)")
    print("===========================================================================")
    for lbl, kw in [
        ("5-Eng $10k: 4-Asset + XAU BuyOnly-A", dict(initial_balance=10000.0, enable_xau_buyonly=1, bo_base_lot=0.01)),
        ("5-Eng $10k: 4-Asset + XAU BuyOnly-C", dict(initial_balance=10000.0, enable_xau_buyonly=2, bo_base_lot=0.01)),
        ("5-Eng $15k: 4-Asset + XAU BuyOnly-C", dict(initial_balance=15000.0, enable_xau_buyonly=2, bo_base_lot=0.01)),
        ("5-Eng $20k: 4-Asset + XAU BuyOnly-C", dict(initial_balance=20000.0, enable_xau_buyonly=2, bo_base_lot=0.01)),
        ("5-Eng $15k: 4-Asset + Buy-C + Ratchet/$15k", dict(initial_balance=15000.0, enable_xau_buyonly=2, bo_base_lot=0.01, ratchet_step_usd=15000.0, ratchet_max_mult=6.0)),
    ]:
        summary["five_engine"].append(mc20(eng, lbl, t_end, full_starts, oos_starts, **kw))

    # Print exact yearly breakdown of the 2 standout configurations!
    for title, kw in [
        ("4-Asset Directionless on ONE $10,000 Account (4x Risk)", dict(initial_balance=10000.0)),
        ("4-Asset Directionless + Ratchet ($10k step) on $10,000", dict(initial_balance=10000.0, ratchet_step_usd=10000.0, ratchet_max_mult=8.0)),
        ("5-Engine Shared $15,000 (4-Asset + XAU BuyOnly-C)", dict(initial_balance=15000.0, enable_xau_buyonly=2, bo_base_lot=0.01)),
    ]:
        r, eq, ts = eng.run_detailed(eng.make(t_start_base, t_end, **kw))
        print(f"\n>>> YEARLY DETAIL: {title} (End=${r['final_equity']:,.0f}, CAGR={r['cagr_pct']:+.2f}%, M1_DD={r['max_dd_pct']:.1f}%, Calmar={r['calmar']:.2f}, Sharpe={r['daily_sharpe']:.2f})")
        df_y = pd.DataFrame({"eq": eq, "dt": pd.to_datetime(ts, unit="s", utc=True)})
        df_y["yr"] = df_y["dt"].dt.year
        prev = kw["initial_balance"]
        for yr, g in df_y.groupby("yr"):
            ev = g["eq"].iloc[-1]
            ry = (ev / prev - 1.0) * 100.0
            pk = g["eq"].cummax()
            yd = ((pk - g["eq"]) / pk * 100.0).max()
            print(f"  {yr}: {ry:+6.1f}%  (EOD DD {yd:4.1f}%)  End=${ev:,.0f}")
            prev = ev

    with open(os.path.join(RESULTS_DIR, "stage8_risk_frontier.json"), "w") as f:
        json.dump(summary, f, indent=2, default=str)
    print("\nSaved results/stage8_risk_frontier.json!")


if __name__ == "__main__":
    main()
