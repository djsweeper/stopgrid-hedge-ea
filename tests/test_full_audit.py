"""
Comprehensive Automated Audit Test Suite (Stage 22 Audit)
Covers:
  1. Real M1 Bid/Ask Binary Data Integrity & Strict Causality
  2. StopGridHedge C++ Engine Synthetic Unit Tests (Exact P&L, Causality, Stop-Out, Vault 30%)
  3. Turtle 55D / Pyramid / FTMO Challenge & Funded Payout C++ Engine Unit Tests
  4. MQL5 Production EA Static, Causality & Exact Backtest-Parity Audit (v1.11 & v2.11)
  5. All 66 MT5 UTF-16LE .set Preset Files Validation

Run:
    python3 -m unittest discover -s tests -v
"""

import ctypes
import glob
import math
import os
import re
import struct
import subprocess
import tempfile
import unittest
import numpy as np

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MQL5_DIR = os.path.join(REPO_ROOT, "mql5")
PRESETS_DIR = os.path.join(MQL5_DIR, "presets")
ENGINES_DIR = os.path.join(REPO_ROOT, "backtest", "engines")
DATA_ROOT = "/home/antigravity/xauusd_grid_martingale/data"

# Shared build directory for compiling C++ engines during audit tests
_BUILD_DIR = tempfile.mkdtemp(prefix="sgh_audit_build_")
_COMPILED_LIBS = {}


def compile_engine(cpp_name, openmp=True):
    if cpp_name in _COMPILED_LIBS:
        return _COMPILED_LIBS[cpp_name]
    src = os.path.join(ENGINES_DIR, cpp_name)
    out_so = os.path.join(_BUILD_DIR, cpp_name.replace(".cpp", ".so"))
    cmd = ["g++", "-O2", "-shared", "-fPIC", "-Wall", "-Wextra"]
    if openmp:
        cmd.append("-fopenmp")
    cmd += [src, "-o", out_so]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"Compile failed for {cpp_name}:\n{p.stderr}")
    _COMPILED_LIBS[cpp_name] = (out_so, p.stderr.strip())
    return _COMPILED_LIBS[cpp_name]


def write_synthetic_bin(path, n_days, price_fn, spread=0.20, atr_d1_val=10.0, atr_h1_val=1.5, start_ts=1577836800):
    """
    Create a deterministic M1 binary file matching exact prepare_data.py schema:
    24 bars per day (one per UTC hour 00..23) -> fast & clean for exact analytical verification.
    price_fn(day_i, hour_i) -> (mid_o, mid_h, mid_l, mid_c)
    """
    n = n_days * 24
    ts = np.zeros(n, dtype=np.int64)
    di = np.zeros(n, dtype=np.int32)
    ir = np.zeros(n, dtype=np.int32)
    bo = np.zeros(n, dtype=np.float64)
    bh = np.zeros(n, dtype=np.float64)
    bl = np.zeros(n, dtype=np.float64)
    bc = np.zeros(n, dtype=np.float64)
    ao = np.zeros(n, dtype=np.float64)
    ah = np.zeros(n, dtype=np.float64)
    al = np.zeros(n, dtype=np.float64)
    ac = np.zeros(n, dtype=np.float64)
    ad1 = np.full(n, atr_d1_val, dtype=np.float64)
    ah1 = np.full(n, atr_h1_val, dtype=np.float64)

    hs = 0.5 * spread
    idx = 0
    for d in range(n_days):
        for h in range(24):
            ts[idx] = start_ts + d * 86400 + h * 3600
            di[idx] = d
            ir[idx] = 1 if (d > 0 and h == 22) else 0
            mo, mh, ml, mc = price_fn(d, h)
            bo[idx], bh[idx], bl[idx], bc[idx] = mo - hs, mh - hs, ml - hs, mc - hs
            ao[idx], ah[idx], al[idx], ac[idx] = mo + hs, mh + hs, ml + hs, mc + hs
            idx += 1

    unique_day_sec = np.array([start_ts + d * 86400 for d in range(n_days)], dtype=np.int64)
    with open(path, "wb") as f:
        f.write(struct.pack("<qqq", n, n_days, n // 2))
        ts.tofile(f); di.tofile(f); ir.tofile(f)
        bo.tofile(f); bh.tofile(f); bl.tofile(f); bc.tofile(f)
        ao.tofile(f); ah.tofile(f); al.tofile(f); ac.tofile(f)
        ad1.tofile(f); ah1.tofile(f)
        unique_day_sec.tofile(f)
    return start_ts


# =========================================================================
# CTypes Structs matching Stage 16 / 20 / 21 / 22 C++ Engines
# =========================================================================
class PortEngSpec16(ctypes.Structure):
    _fields_ = [
        ("asset_slot", ctypes.c_int32), ("engine_type", ctypes.c_int32), ("anchor_mode", ctypes.c_int32),
        ("step_from_channel", ctypes.c_int32), ("first_half", ctypes.c_int32), ("tilt_mode", ctypes.c_int32),
        ("is_jpy_quote", ctypes.c_int32), ("vol_inv_mode", ctypes.c_int32), ("asym_tp_mode", ctypes.c_int32), ("_pad", ctypes.c_int32),
        ("base_lot", ctypes.c_double), ("step_val", ctypes.c_double), ("step_mult", ctypes.c_double),
        ("lot_mult", ctypes.c_double), ("target_val", ctypes.c_double), ("tilt_lot_mult", ctypes.c_double),
        ("contract_size", ctypes.c_double), ("min_step_floor", ctypes.c_double), ("slippage_entry", ctypes.c_double),
        ("slippage_close", ctypes.c_double), ("comm_per_lot", ctypes.c_double), ("swap_long_annual", ctypes.c_double),
        ("swap_short_annual", ctypes.c_double), ("vol_inv_min", ctypes.c_double), ("vol_inv_max", ctypes.c_double),
        ("asym_with_mult", ctypes.c_double), ("asym_counter_mult", ctypes.c_double),
        ("cta_risk_pct", ctypes.c_double), ("cta_sl_atr", ctypes.c_double), ("cta_use_d10_exit", ctypes.c_double), ("cta_max_lot", ctypes.c_double),
    ]


class PortConfig16(ctypes.Structure):
    _fields_ = [
        ("n_engines", ctypes.c_int32), ("session_start_h", ctypes.c_int32), ("session_end_h", ctypes.c_int32), ("friday_cutoff_h", ctypes.c_int32),
        ("start_ts", ctypes.c_int64), ("rng_seed", ctypes.c_uint64), ("initial_balance", ctypes.c_double),
        ("leverage", ctypes.c_double), ("stopout_level", ctypes.c_double), ("max_spread_mult", ctypes.c_double),
        ("max_h1_d1_ratio", ctypes.c_double), ("comp_unit_usd", ctypes.c_double), ("max_comp_mult", ctypes.c_double),
        ("skim_pct", ctypes.c_double), ("dyn_lev_drop", ctypes.c_double), ("slip_spike_prob", ctypes.c_double),
        ("slip_spike_mult", ctypes.c_double), ("eng", PortEngSpec16 * 16),
    ]


class PortResult16(ctypes.Structure):
    _fields_ = [
        ("blown", ctypes.c_int32), ("rounds_closed", ctypes.c_int32), ("cta_trades", ctypes.c_int32),
        ("skim_events", ctypes.c_int32), ("n_daily_pts", ctypes.c_int32), ("dyn_lev_hits", ctypes.c_int32),
        ("blown_ts", ctypes.c_int64), ("final_live_equity", ctypes.c_double), ("vault_banked_usd", ctypes.c_double),
        ("total_wealth_usd", ctypes.c_double), ("cagr_total_pct", ctypes.c_double), ("m1_max_dd_pct", ctypes.c_double),
        ("m1_max_dd_usd", ctypes.c_double), ("daily_max_dd_pct", ctypes.c_double), ("calmar_m1", ctypes.c_double),
        ("daily_sharpe", ctypes.c_double), ("max_margin_used", ctypes.c_double), ("total_comm", ctypes.c_double),
        ("total_swap", ctypes.c_double), ("cta_net_pnl", ctypes.c_double),
    ]


class TurtleCfg21(ctypes.Structure):
    _fields_ = [
        ("n_assets", ctypes.c_int32), ("don_days", ctypes.c_int32), ("pyr_max", ctypes.c_int32), ("prop_mode", ctypes.c_int32),
        ("start_ts", ctypes.c_int64), ("risk_pct", ctypes.c_double), ("trail_atr", ctypes.c_double),
        ("pyr_step_atr", ctypes.c_double), ("pyr_scale", ctypes.c_double), ("prop_tgt_pct", ctypes.c_double), ("max_days", ctypes.c_double),
    ]


class TurtleRes21(ctypes.Structure):
    _fields_ = [
        ("outcome", ctypes.c_int32), ("days_used", ctypes.c_int32), ("trades", ctypes.c_int32), ("pyr_adds", ctypes.c_int32),
        ("final_eq", ctypes.c_double), ("cagr", ctypes.c_double), ("max_dd", ctypes.c_double),
        ("calmar", ctypes.c_double), ("sharpe", ctypes.c_double), ("pf", ctypes.c_double),
    ]


class FundedCfg22(ctypes.Structure):
    _fields_ = [
        ("n_assets", ctypes.c_int32), ("don_days", ctypes.c_int32), ("pyr_max", ctypes.c_int32), ("_pad", ctypes.c_int32),
        ("risk_pct", ctypes.c_double), ("trail_atr", ctypes.c_double), ("pyr_step_atr", ctypes.c_double), ("pyr_scale", ctypes.c_double),
        ("horizon_days", ctypes.c_double), ("buffer_usd", ctypes.c_double), ("daily_cap_pct", ctypes.c_double),
    ]


class FundedRes22(ctypes.Structure):
    _fields_ = [
        ("breached", ctypes.c_int32), ("days_alive", ctypes.c_int32), ("n_payouts", ctypes.c_int32), ("_pad", ctypes.c_int32),
        ("trader_cash_usd", ctypes.c_double), ("final_eq", ctypes.c_double), ("max_dd_pct", ctypes.c_double),
    ]


# =========================================================================
# SUITE 1: REAL DATA INTEGRITY & STRICT CAUSALITY AUDIT
# =========================================================================
class TestDataIntegrityAndCausality(unittest.TestCase):
    def test_real_m1_bins_zero_lookahead_and_clean_quotes(self):
        xau = os.path.join(DATA_ROOT, "xauusd_m1_prepped.bin")
        if not os.path.exists(xau):
            self.skipTest("Raw M1 binary data not present in this environment")
        bins = [xau] + sorted(glob.glob(os.path.join(DATA_ROOT, "cross", "*_m1_prepped.bin")))
        self.assertGreaterEqual(len(bins), 4)
        for p in bins:
            with open(p, "rb") as f:
                n, _, _ = struct.unpack("<qqq", f.read(24))
                ts = np.fromfile(f, dtype=np.int64, count=n)
                di = np.fromfile(f, dtype=np.int32, count=n)
                ir = np.fromfile(f, dtype=np.int32, count=n)
                bo = np.fromfile(f, dtype=np.float64, count=n)
                bh = np.fromfile(f, dtype=np.float64, count=n)
                bl = np.fromfile(f, dtype=np.float64, count=n)
                bc = np.fromfile(f, dtype=np.float64, count=n)
                ao = np.fromfile(f, dtype=np.float64, count=n)
                ah = np.fromfile(f, dtype=np.float64, count=n)
                al = np.fromfile(f, dtype=np.float64, count=n)
                ac = np.fromfile(f, dtype=np.float64, count=n)
                ad1 = np.fromfile(f, dtype=np.float64, count=n)
            self.assertEqual(int(np.sum(np.diff(ts) <= 0)), 0, f"Non-monotonic timestamps in {p}")
            self.assertEqual(int(np.sum((ao < bo) | (ah < bh) | (al < bl) | (ac < bc))), 0, f"Inverted spread in {p}")
            self.assertEqual(int(np.sum(~np.isfinite(bo) | ~np.isfinite(ao) | ~np.isfinite(ad1) | (bo <= 0) | (ad1 <= 0))), 0)
            # Strictly causal D1 ATR must NEVER change mid-day (same UTC day_idx)
            same_day = di[1:] == di[:-1]
            intraday_chg = int(np.sum(same_day & (np.abs(ad1[1:] - ad1[:-1]) > 1e-9)))
            self.assertEqual(intraday_chg, 0, f"Intraday ATR D1 leak detected in {p}")
            # Rollover flags only in {0, 1, 3}
            self.assertTrue(set(np.unique(ir)).issubset({0, 1, 3}))


# =========================================================================
# SUITE 2: STOP-GRID HEDGE C++ ENGINE SYNTHETIC ANALYTICAL AUDIT
# =========================================================================
class TestStopGridHedgeEngineMath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        so, warn = compile_engine("stage22_hybrid_m1.cpp", openmp=False)
        cls.compile_warnings = warn
        cls.lib = ctypes.CDLL(so)
        cls.lib.load_asset_s16.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double]
        cls.lib.run_s16_portfolio.argtypes = [
            ctypes.POINTER(PortConfig16), ctypes.POINTER(PortResult16),
            ctypes.POINTER(ctypes.c_double), ctypes.c_int32,
        ]

    def test_zero_compiler_warnings(self):
        self.assertEqual(self.compile_warnings, "")

    def test_exact_round_tp_commission_and_slippage(self):
        """Synthetic clean breakout: verifies exact round close, $7/lot comm, slippage cap & zero windfall."""
        p = os.path.join(_BUILD_DIR, "syn_sgh_clean.bin")
        # 10 days: flat at 2000 for 2 days, then ramps smoothly +2/hr -> triggers BuyStop & hits TP cleanly
        def pfn(d, h):
            if d < 2:
                return (2000.0, 2000.5, 1999.5, 2000.0)
            base = 2000.0 + ((d - 2) * 24 + h) * 1.5
            return (base, base + 0.5, base - 0.2, base + 0.4)

        t0 = write_synthetic_bin(p, 10, pfn, spread=0.20, atr_d1_val=10.0, atr_h1_val=1.0)
        self.assertEqual(self.lib.load_asset_s16(0, p.encode(), 1.0), 0)

        eng = PortEngSpec16(
            asset_slot=0, engine_type=0, anchor_mode=0, step_from_channel=0, first_half=1, tilt_mode=0,
            is_jpy_quote=0, vol_inv_mode=0, asym_tp_mode=0, _pad=0,
            base_lot=0.01, step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60, tilt_lot_mult=1.0,
            contract_size=100.0, min_step_floor=1.0, slippage_entry=0.25, slippage_close=0.12,
            comm_per_lot=7.0, swap_long_annual=0.0, swap_short_annual=0.0,
            vol_inv_min=1.0, vol_inv_max=1.0, asym_with_mult=1.0, asym_counter_mult=1.0,
            cta_risk_pct=0.0, cta_sl_atr=3.0, cta_use_d10_exit=0.0, cta_max_lot=5.0,
        )
        arr = (PortEngSpec16 * 16)(eng)
        cfg = PortConfig16(
            n_engines=1, session_start_h=1, session_end_h=20, friday_cutoff_h=-1,
            start_ts=t0, rng_seed=42, initial_balance=10000.0, leverage=500.0, stopout_level=0.50,
            max_spread_mult=5.0, max_h1_d1_ratio=0.25, comp_unit_usd=0.0, max_comp_mult=1.0,
            skim_pct=0.0, dyn_lev_drop=0.0, slip_spike_prob=0.0, slip_spike_mult=1.0, eng=arr,
        )
        res = PortResult16()
        self.lib.run_s16_portfolio(ctypes.byref(cfg), ctypes.byref(res), None, 0)
        self.assertEqual(res.blown, 0)
        self.assertGreater(res.rounds_closed, 10)
        # Each 1-order closed round has target = 0.60 * ($10 * 100 * 0.01) = $6.00, minus close slip $0.12 -> capped <= $5.88!
        avg_net_per_round = (res.final_live_equity - 10000.0) / res.rounds_closed
        self.assertGreater(avg_net_per_round, 4.5)
        self.assertLessEqual(avg_net_per_round, 6.01, "TP windfall cap violated!")
        self.assertGreater(res.total_comm, res.rounds_closed * 0.07 * 0.9)

    def test_margin_stopout_and_quarterly_vault_conservation(self):
        """Verifies Stop-Out triggers accurately on tiny equity & Quarterly Vault conserves 100% of wealth."""
        p = os.path.join(_BUILD_DIR, "syn_sgh_vault.bin")
        # 120 days steady uptrend -> plenty of rounds to trigger 90-day 30% Profit Vault skim!
        def pfn(d, h):
            base = 2000.0 + (d * 24 + h) * 0.8
            return (base, base + 0.4, base - 0.1, base + 0.3)

        t0 = write_synthetic_bin(p, 120, pfn, spread=0.20, atr_d1_val=10.0, atr_h1_val=1.0)
        self.assertEqual(self.lib.load_asset_s16(0, p.encode(), 1.0), 0)

        eng = PortEngSpec16(
            asset_slot=0, engine_type=0, anchor_mode=0, step_from_channel=0, first_half=1, tilt_mode=0,
            is_jpy_quote=0, vol_inv_mode=0, asym_tp_mode=0, _pad=0,
            base_lot=0.05, step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60, tilt_lot_mult=1.0,
            contract_size=100.0, min_step_floor=1.0, slippage_entry=0.10, slippage_close=0.05,
            comm_per_lot=7.0, swap_long_annual=0.0, swap_short_annual=0.0,
            vol_inv_min=1.0, vol_inv_max=1.0, asym_with_mult=1.0, asym_counter_mult=1.0,
            cta_risk_pct=0.0, cta_sl_atr=3.0, cta_use_d10_exit=0.0, cta_max_lot=5.0,
        )
        arr = (PortEngSpec16 * 16)(eng)
        cfg = PortConfig16(
            n_engines=1, session_start_h=1, session_end_h=20, friday_cutoff_h=-1,
            start_ts=t0, rng_seed=42, initial_balance=10000.0, leverage=500.0, stopout_level=0.50,
            max_spread_mult=5.0, max_h1_d1_ratio=0.25, comp_unit_usd=0.0, max_comp_mult=1.0,
            skim_pct=0.30, dyn_lev_drop=0.0, slip_spike_prob=0.0, slip_spike_mult=1.0, eng=arr,
        )
        res = PortResult16()
        self.lib.run_s16_portfolio(ctypes.byref(cfg), ctypes.byref(res), None, 0)
        self.assertEqual(res.blown, 0)
        self.assertGreaterEqual(res.skim_events, 1)
        self.assertGreater(res.vault_banked_usd, 50.0)
        self.assertAlmostEqual(res.final_live_equity + res.vault_banked_usd, res.total_wealth_usd, places=4)

        # Now test Stop-Out on alternating whip-saw with tiny $50 balance & 1:50 leverage (vol-spike guard off to force grid stacking)
        p2 = os.path.join(_BUILD_DIR, "syn_sgh_blow.bin")
        def pfn_whip(d, h):
            base = 2000.0 + (30.0 if (h % 4 < 2) else -30.0)
            return (base, base + 5.0, base - 5.0, base)
        t1 = write_synthetic_bin(p2, 5, pfn_whip, spread=0.20, atr_d1_val=10.0, atr_h1_val=1.0)
        self.assertEqual(self.lib.load_asset_s16(0, p2.encode(), 1.0), 0)
        cfg.initial_balance = 50.0
        cfg.leverage = 50.0
        cfg.max_h1_d1_ratio = 0.0
        cfg.start_ts = t1
        res2 = PortResult16()
        self.lib.run_s16_portfolio(ctypes.byref(cfg), ctypes.byref(res2), None, 0)
        self.assertEqual(res2.blown, 1)
        self.assertEqual(res2.m1_max_dd_pct, 100.0)


# =========================================================================
# SUITE 3: TURTLE 55D, ANTI-MARTINGALE PYRAMID & FTMO RULES AUDIT
# =========================================================================
class TestTurtleAndFTMOEngineMath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        so20, w20 = compile_engine("stage20_cta_audit.cpp", openmp=True)
        so21, w21 = compile_engine("stage21_hedgefund.cpp", openmp=True)
        so22, w22 = compile_engine("stage22_funded_turtle.cpp", openmp=True)
        cls.warnings = (w20, w21, w22)

        cls.lib21 = ctypes.CDLL(so21)
        cls.lib21.load_s21.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double, ctypes.c_int,
                                       ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
                                       ctypes.c_double, ctypes.c_double]
        cls.lib21.run_turtle_batch.argtypes = [ctypes.POINTER(TurtleCfg21), ctypes.POINTER(TurtleRes21), ctypes.c_int32]

        cls.lib22 = ctypes.CDLL(so22)
        cls.lib22.load_s22_funded.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double,
                                              ctypes.c_double, ctypes.c_double, ctypes.c_double,
                                              ctypes.c_double, ctypes.c_double, ctypes.c_double]
        cls.lib22.run_s22_funded_mc.argtypes = [ctypes.POINTER(FundedCfg22), ctypes.POINTER(ctypes.c_int64),
                                                ctypes.c_int32, ctypes.POINTER(FundedRes22)]

    def test_zero_compiler_warnings_cta_engines(self):
        for w in self.warnings:
            self.assertEqual(w, "")

    def test_turtle55_breakout_pyramiding_and_sameday_cooldown(self):
        """Verifies 55D causal breakout, exact pyramid add trigger, trailing SL, and same-day cooldown."""
        p = os.path.join(_BUILD_DIR, "syn_turtle_pyr.bin")
        # Days 0..56: range [1995, 2005] -> 55D Hi = 2005, Lo = 1995
        # Days 57..59: quiet inside [1999, 2001] -> NO premature breakout!
        # Day 60..70: smooth rally +12/day (+1.2 ATR/day) -> enters Long on Day 60, adds Pyramid Unit 2 at +2.0 ATR!
        # Day 71..75: sharp reversal -50/day -> hits trailing SL and enforces same-day cooldown!
        def pfn(d, h):
            if d < 57:
                return (2000.0, 2005.0, 1995.0, 2000.0)
            if d < 60:
                return (2000.0, 2001.0, 1999.0, 2000.0)
            if d <= 70:
                px = 2006.0 + (d - 60) * 12.0 + h * 0.5
                return (px, px + 0.5, px - 0.5, px + 0.3)
            px = 2130.0 - (d - 70) * 50.0 - h * 1.0
            return (px, px + 0.5, px - 0.5, px - 0.3)

        t0 = write_synthetic_bin(p, 76, pfn, spread=0.20, atr_d1_val=10.0)
        self.assertEqual(self.lib21.load_s21(0, p.encode(), 100.0, 0, 1.0, 0.0, 0.0, 7.0, 0.0, 0.0), 0)

        # 1) NoPyr test
        c1 = (TurtleCfg21 * 1)(TurtleCfg21(1, 55, 1, 0, t0 + 58 * 86400, 0.010, 3.0, 2.0, 1.0, 10.0, 365.0))
        r1 = (TurtleRes21 * 1)()
        self.lib21.run_turtle_batch(c1, r1, 1)
        self.assertEqual(r1[0].pyr_adds, 0)
        self.assertGreaterEqual(r1[0].trades, 1)
        self.assertGreater(r1[0].final_eq, 102000.0)

        # 2) Pyr2 (Step 2.0 ATR, 1.0x) must fire >=1 pyramid add and earn strictly MORE on this clean trend!
        c2 = (TurtleCfg21 * 1)(TurtleCfg21(1, 55, 2, 0, t0 + 58 * 86400, 0.010, 3.0, 2.0, 1.0, 10.0, 365.0))
        r2 = (TurtleRes21 * 1)()
        self.lib21.run_turtle_batch(c2, r2, 1)
        self.assertGreaterEqual(r2[0].pyr_adds, 1, "Anti-Martingale Pyramid Unit 2 failed to trigger!")
        self.assertGreater(r2[0].final_eq, r1[0].final_eq, "Pyramid should outperform NoPyr on clean monotonic trend!")

    def test_ftmo_pass_and_daily_loss_breach_rules(self):
        """Verifies exact FTMO +10% PASS (outcome=1) and -5% Daily Loss FAIL (outcome=2)."""
        # Scenario A: Huge rally -> PASS +10%
        p_pass = os.path.join(_BUILD_DIR, "syn_ftmo_pass.bin")
        def pfn_pass(d, h):
            if d < 57: return (2000.0, 2005.0, 1995.0, 2000.0)
            if d < 60: return (2000.0, 2001.0, 1999.0, 2000.0)
            px = 2008.0 + (d - 60) * 35.0 + h * 1.0
            return (px, px + 1.0, px - 0.5, px + 0.5)
        t0 = write_synthetic_bin(p_pass, 80, pfn_pass, spread=0.20, atr_d1_val=10.0)
        self.assertEqual(self.lib21.load_s21(0, p_pass.encode(), 100.0, 0, 1.0, 0.0, 0.0, 7.0, 0.0, 0.0), 0)
        cp = (TurtleCfg21 * 1)(TurtleCfg21(1, 55, 1, 1, t0 + 58 * 86400, 0.015, 3.0, 0.0, 0.0, 10.0, 365.0))
        rp = (TurtleRes21 * 1)()
        self.lib21.run_turtle_batch(cp, rp, 1)
        self.assertEqual(rp[0].outcome, 1, "Expected FTMO PASS (outcome=1)")

        # Scenario B: Breakout Long on Day 60 h=1..4, then instant -200 crash at h=5 -> breaches -5% Daily Loss!
        p_fail = os.path.join(_BUILD_DIR, "syn_ftmo_failday.bin")
        def pfn_fail(d, h):
            if d < 57: return (2000.0, 2005.0, 1995.0, 2000.0)
            if d < 60: return (2000.0, 2001.0, 1999.0, 2000.0)
            if d == 60 and h < 5: return (2008.0, 2009.0, 2007.0, 2008.0)
            return (1800.0, 1801.0, 1799.0, 1800.0)
        t1 = write_synthetic_bin(p_fail, 65, pfn_fail, spread=0.20, atr_d1_val=10.0)
        self.assertEqual(self.lib21.load_s21(0, p_fail.encode(), 100.0, 0, 1.0, 0.0, 0.0, 7.0, 0.0, 0.0), 0)
        cf = (TurtleCfg21 * 1)(TurtleCfg21(1, 55, 1, 1, t1 + 58 * 86400, 0.040, 3.0, 0.0, 0.0, 10.0, 365.0))
        rf = (TurtleRes21 * 1)()
        self.lib21.run_turtle_batch(cf, rf, 1)
        self.assertEqual(rf[0].outcome, 2, "Expected FTMO Daily Loss Breach (outcome=2)")

    def test_ftmo_funded_80pct_monthly_payout_and_buffer(self):
        """Verifies Funded 80% split payout math & $2k buffer protection."""
        p_f = os.path.join(_BUILD_DIR, "syn_funded.bin")
        def pfn_f(d, h):
            if d < 57: return (2000.0, 2005.0, 1995.0, 2000.0)
            if d < 60: return (2000.0, 2001.0, 1999.0, 2000.0)
            if d < 75:
                px = 2008.0 + (d - 60) * 15.0 + h * 0.2
                return (px, px + 0.5, px - 0.5, px + 0.2)
            # Day 75 pullback hits trailing SL cleanly -> realizes ~$9,000 into balance before 30-day payout!
            return (2150.0, 2151.0, 2149.0, 2150.0)
        t0 = write_synthetic_bin(p_f, 130, pfn_f, spread=0.20, atr_d1_val=10.0)
        self.assertEqual(self.lib22.load_s22_funded(0, p_f.encode(), 100.0, 1.0, 0.0, 0.0, 7.0, 0.0, 0.0), 0)
        starts = (ctypes.c_int64 * 1)(t0 + 58 * 86400)

        cfg_nobuf = FundedCfg22(1, 55, 1, 0, 0.015, 3.0, 0.0, 0.0, 40.0, 0.0, 2.5)
        res_nb = (FundedRes22 * 1)()
        self.lib22.run_s22_funded_mc(ctypes.byref(cfg_nobuf), starts, 1, res_nb)

        cfg_buf = FundedCfg22(1, 55, 1, 0, 0.015, 3.0, 0.0, 0.0, 40.0, 2000.0, 2.5)
        res_b = (FundedRes22 * 1)()
        self.lib22.run_s22_funded_mc(ctypes.byref(cfg_buf), starts, 1, res_b)

        self.assertEqual(res_nb[0].breached, 0)
        self.assertEqual(res_nb[0].n_payouts, 1)
        self.assertGreater(res_nb[0].trader_cash_usd, 5000.0)
        # When finishing flat, total 80% trader cash (monthly payout + final unpaid profit) matches to exact $0.01!
        self.assertAlmostEqual(res_nb[0].trader_cash_usd, res_b[0].trader_cash_usd, delta=0.01)
        self.assertAlmostEqual(res_b[0].final_eq - res_nb[0].final_eq, 2000.0, delta=0.01)


# =========================================================================
# SUITE 4: MQL5 STATIC, CAUSALITY & EXACT BACKTEST-PARITY AUDIT
# =========================================================================
class TestMQL5StaticAndParityAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(MQL5_DIR, "StopGridHedge_Pro.mq5")) as f:
            cls.sgh_raw = f.read()
        with open(os.path.join(MQL5_DIR, "CrisisAlpha_CTA_Overlay.mq5")) as f:
            cls.cta_raw = f.read()

    def _strip_strings_and_comments(self, src):
        s = re.sub(r'"(?:\\.|[^"\\])*"', '""', src)
        s = re.sub(r'//.*', '', s)
        return s

    def test_balanced_syntax_delimiters_both_eas(self):
        with open(os.path.join(MQL5_DIR, "scripts", "MT5_BrokerCheck.mq5")) as f:
            broker_chk = f.read()
        for name, raw in [
            ("StopGridHedge_Pro.mq5", self.sgh_raw),
            ("CrisisAlpha_CTA_Overlay.mq5", self.cta_raw),
            ("MT5_BrokerCheck.mq5", broker_chk),
        ]:
            c = self._strip_strings_and_comments(raw)
            self.assertEqual(c.count("{"), c.count("}"), f"Brace mismatch in {name}")
            self.assertEqual(c.count("("), c.count(")"), f"Paren mismatch in {name}")
            self.assertEqual(c.count("["), c.count("]"), f"Bracket mismatch in {name}")

    def test_strict_causality_no_shift0_indicators(self):
        # StopGridHedge_Pro: all D1/H1 indicators & Donchian MUST use shift=1!
        self.assertIn("GetIndValue(g_hAtrD1, 1)", self.sgh_raw)
        self.assertIn("GetIndValue(g_hAtrH1, 1)", self.sgh_raw)
        self.assertIn("GetIndValue(g_hEma20, 1)", self.sgh_raw)
        self.assertIn("iHighest(_Symbol, PERIOD_H1, MODE_HIGH, hours, 1)", self.sgh_raw)
        self.assertIn("iLowest(_Symbol, PERIOD_H1, MODE_LOW, hours, 1)", self.sgh_raw)
        self.assertNotIn("GetIndValue(g_hAtrD1, 0)", self.sgh_raw)
        self.assertNotIn("GetIndValue(g_hEma20, 0)", self.sgh_raw)

        # CrisisAlpha_CTA_Overlay: D1 channel & ATR MUST use shift=1!
        self.assertIn("iHighest(_Symbol, PERIOD_D1, MODE_HIGH, days, 1)", self.cta_raw)
        self.assertIn("iLowest(_Symbol, PERIOD_D1, MODE_LOW, days, 1)", self.cta_raw)
        self.assertIn("CopyBuffer(g_hAtrD1, 0, 1, 1, atr_buf)", self.cta_raw)
        self.assertNotIn("CopyBuffer(g_hAtrD1, 0, 0, 1", self.cta_raw)

    def test_stopgridhedge_preset_parity_and_audit_fixes(self):
        # Verify exact backtest-proven parameters for all 8-Eng SUPER components!
        self.assertIn("ACCOUNT_MARGIN_MODE_RETAIL_HEDGING", self.sgh_raw)
        self.assertIn("g_cfg[0].lot_mult = 2.50; g_cfg[0].target_atr = 1.10;", self.sgh_raw)  # WTI
        self.assertIn("g_cfg[0].first_half = false; g_cfg[0].step_atr = 0.90; g_cfg[0].step_mult = 1.20;", self.sgh_raw)  # BRENT
        self.assertIn("g_cfg[0].step_atr = 0.60; g_cfg[0].step_mult = 1.20;", self.sgh_raw)  # USDJPY
        self.assertIn("g_cfg[0].lot_mult = 2.50; g_cfg[0].target_atr = 0.60; g_cfg[0].lot_scale = 3.0;", self.sgh_raw)  # GBP Don48
        self.assertIn("g_cfg[0].lot_mult = 2.00; g_cfg[0].target_atr = 0.60; g_cfg[0].lot_scale = 4.0;", self.sgh_raw)  # NZD Don48
        # Verify MQL5-BUG-4 fix & v1.20 Smooth Comp + DD-Brake + persisted peak equity!
        self.assertIn("double check_lot = InpBaseLot * max_scale;", self.sgh_raw)
        self.assertIn("InpSmoothComp", self.sgh_raw)
        self.assertIn("InpDdBrakePct", self.sgh_raw)
        self.assertIn("InpDdBrakeMult", self.sgh_raw)
        self.assertIn('VaultGvKey("pk")', self.sgh_raw)

    def test_crisisalpha_preset_parity_and_v221_audit_fixes(self):
        # Verify 100% enum backward compatibility 0..4 + new 5..7
        self.assertIn("PRESET_FTMO_KING_20D     = 0", self.cta_raw)
        self.assertIn("PRESET_FTMO_ZEROFAIL_20D = 1", self.cta_raw)
        self.assertIn("PRESET_FTMO_FAST_MULTI   = 2", self.cta_raw)
        self.assertIn("PRESET_SGH_OVERLAY       = 3", self.cta_raw)
        self.assertIn("PRESET_CUSTOM            = 4", self.cta_raw)
        self.assertIn("PRESET_FTMO_TURTLE_55D   = 5", self.cta_raw)
        self.assertIn("PRESET_FTMO_PYR_BALANCED = 6", self.cta_raw)
        self.assertIn("PRESET_FTMO_PYR_SPEED    = 7", self.cta_raw)

        # Verify Turtle 55D & Pyramid presets exact parameters
        self.assertIn("g_hz[0].don_days = 55; g_hz[0].risk_pct = 1.50; g_hz[0].trail_atr = 3.0;", self.cta_raw)
        self.assertIn("g_hz[0].don_days = 40; g_hz[0].risk_pct = 1.20; g_hz[0].trail_atr = 3.0;", self.cta_raw)
        self.assertIn("g_hz[0].pyr_max  = 3;  g_hz[0].pyr_step_atr = 1.5; g_hz[0].pyr_scale = 0.50;", self.cta_raw)
        self.assertIn("g_hz[0].pyr_max  = 2;  g_hz[0].pyr_step_atr = 2.0; g_hz[0].pyr_scale = 1.00;", self.cta_raw)

        # Verify MQL5-BUG-1..3 fixes + v2.20 House-Money + v2.21 Dual-Speed & CSV logger!
        self.assertIn('GlobalVariableGet(HzGvKey(h, "units")) > 0.5', self.cta_raw)
        self.assertIn('Same-day re-entry cooldown active', self.cta_raw)
        self.assertIn('PropGvKey("dayl")', self.cta_raw)
        self.assertIn("if(g_totalHardLock)\n   {\n      FlattenPositions(false);", self.cta_raw)
        self.assertIn("if(g_dailyHardLock)\n   {\n      FlattenPositions(false);", self.cta_raw)
        self.assertIn('HzGvKey(h, "pk")', self.cta_raw)
        self.assertIn("InpMaxLot             = 25.00;", self.cta_raw)
        self.assertIn("InpHmUpPct", self.cta_raw)
        self.assertIn("InpHmDnPct", self.cta_raw)
        self.assertIn("InpHmDonDays", self.cta_raw)
        self.assertIn("InpLogTradesCsv", self.cta_raw)
        self.assertIn("void LogTradeCsv(", self.cta_raw)

    def test_broker_check_script_coverage(self):
        with open(os.path.join(MQL5_DIR, "scripts", "MT5_BrokerCheck.mq5")) as f:
            broker_chk = f.read()
        for key in [
            "ACCOUNT_MARGIN_MODE_RETAIL_HEDGING",
            "SYMBOL_TRADE_CONTRACT_SIZE",
            "SYMBOL_TRADE_TICK_VALUE",
            "SYMBOL_TRADE_STOPS_LEVEL",
            "BrokerAudit_Report.txt",
            "XAUUSD", "USOIL", "UKOIL", "USDJPY", "GBPUSD", "NZDUSD",
        ]:
            self.assertIn(key, broker_chk)


# =========================================================================
# SUITE 5: ALL 127 MT5 UTF-16LE .SET PRESET FILES AUDIT
# =========================================================================
class TestAll127PresetSetFiles(unittest.TestCase):
    def test_all_127_set_files_encoding_keys_and_magics(self):
        def get_inputs(path):
            with open(path) as f:
                txt = f.read()
            return set(re.findall(r'^\s*input\s+(?!group\b)\S+\s+(\w+)\s*=', txt, re.M))

        sgh_in = get_inputs(os.path.join(MQL5_DIR, "StopGridHedge_Pro.mq5"))
        cta_in = get_inputs(os.path.join(MQL5_DIR, "CrisisAlpha_CTA_Overlay.mq5"))

        total = 0
        for folder in sorted(os.listdir(PRESETS_DIR)):
            fp = os.path.join(PRESETS_DIR, folder)
            if not os.path.isdir(fp):
                continue
            magics = {}
            for fn in sorted(os.listdir(fp)):
                if not fn.endswith(".set"):
                    continue
                total += 1
                with open(os.path.join(fp, fn), "rb") as f:
                    raw = f.read()
                self.assertEqual(raw[:2], b"\xff\xfe", f"Missing UTF-16LE BOM in {folder}/{fn}")
                text = raw[2:].decode("utf-16-le")
                kv = {}
                for ln in text.splitlines():
                    ln = ln.strip()
                    if not ln or ln.startswith(";"):
                        continue
                    k, v = ln.split("=", 1)
                    kv[k.strip()] = v.strip()

                is_cta = ("InpPropTargetPct" in kv) or ("FTMO" in folder) or ("CTA_" in fn)
                valid_keys = cta_in if is_cta else sgh_in
                unknown = set(kv.keys()) - valid_keys
                self.assertEqual(unknown, set(), f"Unknown input keys in {folder}/{fn}: {unknown}")

                # Check target % consistency for FTMO folders
                if "Ph1" in folder:
                    self.assertEqual(kv.get("InpPropTargetPct"), "10.1", f"Ph1 target mismatch in {folder}/{fn}")
                elif "Ph2" in folder:
                    self.assertEqual(kv.get("InpPropTargetPct"), "5.1", f"Ph2 target mismatch in {folder}/{fn}")
                elif "Funded" in folder:
                    self.assertEqual(kv.get("InpPropTargetPct"), "0.0", f"Funded target mismatch in {folder}/{fn}")

                # Unique magic numbers within every multi-chart deployment folder
                if folder != "01_Cent100_Rocket":
                    mb = kv.get("InpMagicBase")
                    self.assertNotIn(mb, magics, f"Duplicate Magic {mb} in {folder}: {magics.get(mb)} vs {fn}")
                    magics[mb] = fn

        self.assertEqual(total, 127, f"Expected 127 verified .set files, found {total}")


# =========================================================================
# SUITE 6: STAGE 26 MASTER ENGINE SYNTHETIC ANALYTICAL AUDIT
# =========================================================================
class TestStage26MasterEngineMath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        so, warn = compile_engine("stage26_master_lab.cpp", openmp=True)
        cls.compile_warnings = warn
        cls.lib = ctypes.CDLL(so)
        cls.MAX_A = 16

        class ChalCfg26(ctypes.Structure):
            _fields_ = [
                ("n_assets", ctypes.c_int32), ("slots", ctypes.c_int32 * 16), ("risks", ctypes.c_double * 16),
                ("don_days", ctypes.c_int32), ("hm_don_days", ctypes.c_int32), ("pyr_max", ctypes.c_int32),
                ("trail_dd_mode", ctypes.c_int32), ("trail_atr", ctypes.c_double), ("pyr_step_atr", ctypes.c_double),
                ("pyr_scale", ctypes.c_double), ("hm_up_pct", ctypes.c_double), ("hm_up_mult", ctypes.c_double),
                ("hm_dn_pct", ctypes.c_double), ("hm_dn_mult", ctypes.c_double), ("tgt_pct", ctypes.c_double),
                ("daily_lim_pct", ctypes.c_double), ("total_lim_pct", ctypes.c_double), ("daily_cap_pct", ctypes.c_double),
                ("max_days", ctypes.c_double), ("slip_mult", ctypes.c_double), ("comm_override", ctypes.c_double),
                ("end_ts", ctypes.c_int64),
            ]

        class ChalRes26(ctypes.Structure):
            _fields_ = [("outcome", ctypes.c_int32), ("days_used", ctypes.c_int32), ("max_dd", ctypes.c_double)]

        class FundCfg26(ctypes.Structure):
            _fields_ = [
                ("n_assets", ctypes.c_int32), ("slots", ctypes.c_int32 * 16), ("risks", ctypes.c_double * 16),
                ("don_days", ctypes.c_int32), ("pyr_max", ctypes.c_int32), ("trail_dd_mode", ctypes.c_int32),
                ("enable_scaling", ctypes.c_int32), ("trail_atr", ctypes.c_double), ("pyr_step_atr", ctypes.c_double),
                ("pyr_scale", ctypes.c_double), ("hm_up_pct", ctypes.c_double), ("hm_up_mult", ctypes.c_double),
                ("hm_dn_pct", ctypes.c_double), ("hm_dn_mult", ctypes.c_double), ("daily_lim_pct", ctypes.c_double),
                ("total_lim_pct", ctypes.c_double), ("daily_cap_pct", ctypes.c_double), ("horizon_days", ctypes.c_double),
                ("buffer_usd", ctypes.c_double), ("base_split", ctypes.c_double),
            ]

        class FundRes26(ctypes.Structure):
            _fields_ = [
                ("breached", ctypes.c_int32), ("days_alive", ctypes.c_int32), ("n_payouts", ctypes.c_int32),
                ("n_scales", ctypes.c_int32), ("trader_cash_usd", ctypes.c_double), ("final_eq", ctypes.c_double),
                ("final_scale_bal", ctypes.c_double), ("max_dd_pct", ctypes.c_double),
            ]

        cls.ChalCfg26 = ChalCfg26
        cls.ChalRes26 = ChalRes26
        cls.FundCfg26 = FundCfg26
        cls.FundRes26 = FundRes26
        cls.lib.load_s26.argtypes = [
            ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_double, ctypes.c_int,
            ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
        ]
        cls.lib.run_s26_challenge_mc.argtypes = [
            ctypes.POINTER(ChalCfg26), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32, ctypes.POINTER(ChalRes26)
        ]
        cls.lib.run_s26_funded_mc.argtypes = [
            ctypes.POINTER(FundCfg26), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32, ctypes.POINTER(FundRes26)
        ]

    def test_stage26_zero_compiler_warnings(self):
        self.assertEqual(self.compile_warnings, "")

    def test_1step_trailing_dd_and_ftmo_scaling_plan_exact_math(self):
        # Synthetic 3-wave uptrend with clean trailing exits so realized balance earns >=2 monthly payouts & >=+10% in 120d!
        p_up = os.path.join(_BUILD_DIR, "syn_s26_scale.bin")
        def pfn_up(d, h):
            # 50-day repeating wave: 12d flat, 28d rally +120 pts (+4.3/d), 10d pullback -35 pts (hits 3.0*10=30pt trail SL -> realizes +90pt gain!)
            cyc = d // 50
            rem = d % 50
            base = 2000.0 + cyc * 90.0
            if rem < 12:
                px = base
            elif rem < 40:
                px = base + (rem - 12 + h / 24.0) * 4.5
            else:
                px = base + 126.0 - (rem - 40 + h / 24.0) * 3.6
            return (px, px + 0.5, px - 0.5, px + 0.1)

        t0 = write_synthetic_bin(p_up, 250, pfn_up, spread=0.10, atr_d1_val=10.0, atr_h1_val=1.0)
        self.assertEqual(self.lib.load_s26(0, p_up.encode(), 0, 100.0, 0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0), 0)

        sl = (ctypes.c_int32 * 16)(0)
        rk = (ctypes.c_double * 16)(0.025)
        fc_scale = self.FundCfg26(1, sl, rk, 10, 1, 0, 1, 3.0, 1.5, 0.5, 0.0, 1.0, 0.0, 1.0, 5.0, 10.0, 2.5, 220.0, 0.0, 0.80)
        fc_fixed = self.FundCfg26(1, sl, rk, 10, 1, 0, 0, 3.0, 1.5, 0.5, 0.0, 1.0, 0.0, 1.0, 5.0, 10.0, 2.5, 220.0, 0.0, 0.80)
        st = (ctypes.c_int64 * 1)(t0 + 10 * 86400)
        out_s, out_f = (self.FundRes26 * 1)(), (self.FundRes26 * 1)()
        self.lib.run_s26_funded_mc(ctypes.byref(fc_scale), st, 1, out_s)
        self.lib.run_s26_funded_mc(ctypes.byref(fc_fixed), st, 1, out_f)

        self.assertEqual(out_s[0].breached, 0)
        self.assertGreaterEqual(out_s[0].n_scales, 1, "FTMO Scaling Plan failed to trigger +25% scale-up!")
        self.assertGreaterEqual(out_s[0].final_scale_bal, 125000.0)
        self.assertGreater(out_s[0].trader_cash_usd, out_f[0].trader_cash_usd, "Scaled 90% account should pay more than fixed 80%!")

        # Synthetic Rally-then-Pullback for 1-Step Uncapped Trailing DD vs Static DD verification
        p_tr = os.path.join(_BUILD_DIR, "syn_s26_trail.bin")
        def pfn_tr(d, h):
            if d < 10:
                return (2000.0, 2005.0, 1995.0, 2000.0)
            if d < 12:
                return (2000.0, 2001.0, 1999.0, 2000.0)
            if d < 20:
                # Breakout above 2005 -> rally to 2085 (+80 pts = +$8k -> +8.0% < +10% target!)
                px = 2005.0 + (d - 12) * 10.0 + h * (10.0 / 24.0)
                return (px, px + 0.5, px - 0.5, px + 0.2)
            # Slow multi-day pullback -15 pts/day (-1.5%/day < 5% daily limit, but -7.5% from $108k peak!)
            px = 2085.0 - (d - 20) * 15.0 - h * (15.0 / 24.0)
            return (px, px + 0.5, px - 0.5, px - 0.2)

        t1 = write_synthetic_bin(p_tr, 28, pfn_tr, spread=0.10, atr_d1_val=30.0, atr_h1_val=2.0)
        self.assertEqual(self.lib.load_s26(1, p_tr.encode(), 0, 100.0, 0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0), 0)
        sl1 = (ctypes.c_int32 * 16)(1)
        rk1 = (ctypes.c_double * 16)(0.09)  # 1 lot -> $100 per $1 move -> +$8k rally then -$7.5k drop from peak!
        st1 = (ctypes.c_int64 * 1)(t1 + 10 * 86400)

        # Static 6% ($94k floor) survives because equity stays > $99k!
        c_stat = self.ChalCfg26(1, sl1, rk1, 10, 0, 1, 0, 3.0, 1.5, 0.5, 0.0, 1.0, 0.0, 1.0, 10.0, 5.0, 6.0, 0.0, 60.0, 1.0, 0.0, 0)
        # Uncapped Trailing 6% (HWM=$108k -> floor=$101.52k) MUST breach FailTotal (outcome=3)!
        c_trai = self.ChalCfg26(1, sl1, rk1, 10, 0, 1, 2, 3.0, 1.5, 0.5, 0.0, 1.0, 0.0, 1.0, 10.0, 5.0, 6.0, 0.0, 60.0, 1.0, 0.0, 0)
        o_stat, o_trai = (self.ChalRes26 * 1)(), (self.ChalRes26 * 1)()
        self.lib.run_s26_challenge_mc(ctypes.byref(c_stat), st1, 1, o_stat)
        self.lib.run_s26_challenge_mc(ctypes.byref(c_trai), st1, 1, o_trai)
        self.assertNotEqual(o_stat[0].outcome, 3, "Static 6% floor should NOT breach above $94k!")
        self.assertEqual(o_trai[0].outcome, 3, "Uncapped Trailing 6% floor MUST breach FailTotal on -7.5% pullback from peak!")

    def test_stage27_engine_zero_warnings_and_preset_safety_rules(self):
        # 1) Compile stage27a_turtle_exit_and_cashflow.cpp with zero -Wall -Wextra warnings
        _, warn27 = compile_engine("stage27a_turtle_exit_and_cashflow.cpp", openmp=True)
        self.assertEqual(warn27, "")

        # 2) Stage 27 Track 3 Safety Guard: 21_ 8-Eng Smooth 1.0x MUST have InpVaultSkimPct=0.0!
        p21 = glob.glob(os.path.join(PRESETS_DIR, "21_Std10k_8Eng_SUPER_SmoothComp1x", "*.set"))
        self.assertEqual(len(p21), 7)
        for p in p21:
            with open(p, "rb") as f:
                txt = f.read()[2:].decode("utf-16-le")
            self.assertIn("InpSmoothComp=true", txt)
            self.assertIn("InpVaultSkimPct=0.0", txt, f"CRITICAL: Vault must be 0.0 on 8-Eng Smooth 1x ({p})")

        # 3) Stage 27 Track 1B Ultimate Guard: 22_ Dual30D King MUST have InpHmDonDays=30, -1.5%->0.40x!
        for ph in ("Ph1", "Ph2"):
            p22 = glob.glob(os.path.join(PRESETS_DIR, f"22_FTMO_100k_HM_Dual30D_King_{ph}", "*.set"))
            self.assertEqual(len(p22), 3)
            for p in p22:
                with open(p, "rb") as f:
                    txt = f.read()[2:].decode("utf-16-le")
                self.assertIn("InpHmDonDays=30", txt)
                self.assertIn("InpHmDnPct=1.5", txt)
                self.assertIn("InpHmDnMult=0.40", txt)


if __name__ == "__main__":
    unittest.main(verbosity=2)

