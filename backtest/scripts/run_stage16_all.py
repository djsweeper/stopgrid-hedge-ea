import ctypes
import datetime
import json
import os
import time
import numpy as np

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
LIB_PATH = os.path.join(BASE_DIR, "libstage16.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")

MAX_ENGINES16 = 16


class PortEngSpec16(ctypes.Structure):
    _fields_ = [
        ("asset_slot", ctypes.c_int32),
        ("engine_type", ctypes.c_int32),       # 0=StopGridHedge, 1=CTA_TrendBreakout
        ("anchor_mode", ctypes.c_int32),       # 0=Classic ATR, 1=Don24h, 2=Don36h, 3=Don48h, 4=Don72h
        ("step_from_channel", ctypes.c_int32),
        ("first_half", ctypes.c_int32),
        ("tilt_mode", ctypes.c_int32),
        ("is_jpy_quote", ctypes.c_int32),
        ("vol_inv_mode", ctypes.c_int32),
        ("asym_tp_mode", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
        ("base_lot", ctypes.c_double),
        ("step_val", ctypes.c_double),
        ("step_mult", ctypes.c_double),
        ("lot_mult", ctypes.c_double),
        ("target_val", ctypes.c_double),
        ("tilt_lot_mult", ctypes.c_double),
        ("contract_size", ctypes.c_double),
        ("min_step_floor", ctypes.c_double),
        ("slippage_entry", ctypes.c_double),
        ("slippage_close", ctypes.c_double),
        ("comm_per_lot", ctypes.c_double),
        ("swap_long_annual", ctypes.c_double),
        ("swap_short_annual", ctypes.c_double),
        ("vol_inv_min", ctypes.c_double),
        ("vol_inv_max", ctypes.c_double),
        ("asym_with_mult", ctypes.c_double),
        ("asym_counter_mult", ctypes.c_double),
        ("cta_risk_pct", ctypes.c_double),
        ("cta_sl_atr", ctypes.c_double),
        ("cta_use_d10_exit", ctypes.c_double),
        ("cta_max_lot", ctypes.c_double),
    ]


class PortConfig16(ctypes.Structure):
    _fields_ = [
        ("n_engines", ctypes.c_int32),
        ("session_start_h", ctypes.c_int32),
        ("session_end_h", ctypes.c_int32),
        ("friday_cutoff_h", ctypes.c_int32),
        ("start_ts", ctypes.c_int64),
        ("rng_seed", ctypes.c_uint64),
        ("initial_balance", ctypes.c_double),
        ("leverage", ctypes.c_double),
        ("stopout_level", ctypes.c_double),
        ("max_spread_mult", ctypes.c_double),
        ("max_h1_d1_ratio", ctypes.c_double),
        ("comp_unit_usd", ctypes.c_double),
        ("max_comp_mult", ctypes.c_double),
        ("skim_pct", ctypes.c_double),
        ("dyn_lev_drop", ctypes.c_double),
        ("slip_spike_prob", ctypes.c_double),
        ("slip_spike_mult", ctypes.c_double),
        ("eng", PortEngSpec16 * MAX_ENGINES16),
    ]


class PortResult16(ctypes.Structure):
    _fields_ = [
        ("blown", ctypes.c_int32),
        ("rounds_closed", ctypes.c_int32),
        ("cta_trades", ctypes.c_int32),
        ("skim_events", ctypes.c_int32),
        ("n_daily_pts", ctypes.c_int32),
        ("dyn_lev_hits", ctypes.c_int32),
        ("blown_ts", ctypes.c_int64),
        ("final_live_equity", ctypes.c_double),
        ("vault_banked_usd", ctypes.c_double),
        ("total_wealth_usd", ctypes.c_double),
        ("cagr_total_pct", ctypes.c_double),
        ("m1_max_dd_pct", ctypes.c_double),
        ("m1_max_dd_usd", ctypes.c_double),
        ("daily_max_dd_pct", ctypes.c_double),
        ("calmar_m1", ctypes.c_double),
        ("daily_sharpe", ctypes.c_double),
        ("max_margin_used", ctypes.c_double),
        ("total_comm", ctypes.c_double),
        ("total_swap", ctypes.c_double),
        ("cta_net_pnl", ctypes.c_double),
    ]


def mk16(**kw):
    d = dict(
        asset_slot=0, engine_type=0, anchor_mode=0, step_from_channel=0, first_half=1,
        tilt_mode=0, is_jpy_quote=0, vol_inv_mode=0, asym_tp_mode=0, _pad=0,
        base_lot=0.01, step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60, tilt_lot_mult=2.0,
        contract_size=100.0, min_step_floor=1.0, slippage_entry=0.25, slippage_close=0.12,
        comm_per_lot=7.0, swap_long_annual=0.045, swap_short_annual=0.005,
        vol_inv_min=0.50, vol_inv_max=1.50, asym_with_mult=1.33, asym_counter_mult=0.75,
        cta_risk_pct=0.005, cta_sl_atr=2.5, cta_use_d10_exit=1.0, cta_max_lot=5.0,
    )
    d.update(kw)
    return PortEngSpec16(**d)


EMPTY16 = mk16()


def mod_engs(engines, **chg):
    out = []
    for e in engines:
        d = {f[0]: getattr(e, f[0]) for f in PortEngSpec16._fields_}
        for k, v in chg.items():
            if k == "slip_mult":
                d["slippage_entry"] *= v
                d["slippage_close"] *= v
            else:
                d[k] = v
        out.append(PortEngSpec16(**d))
    return out


class Stage16Engine:
    def __init__(self):
        self.lib = ctypes.CDLL(LIB_PATH)
        self.lib.load_asset_s16.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double]
        self.lib.load_asset_s16.restype = ctypes.c_int
        self.lib.run_s16_portfolio.argtypes = [
            ctypes.POINTER(PortConfig16),
            ctypes.POINTER(PortResult16),
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_int32,
        ]
        self.buf = (ctypes.c_double * 5000)()

    def load(self, slot, bin_path, spread_mult=1.0):
        rc = self.lib.load_asset_s16(int(slot), bin_path.encode("utf-8"), float(spread_mult))
        if rc != 0:
            raise RuntimeError(f"load_asset_s16 slot={slot} failed rc={rc}")

    def run(self, engines, return_curve=False, **kw):
        assert 1 <= len(engines) <= MAX_ENGINES16
        arr = (PortEngSpec16 * MAX_ENGINES16)(*(list(engines) + [EMPTY16] * (MAX_ENGINES16 - len(engines))))
        d = dict(
            n_engines=len(engines),
            session_start_h=1,
            session_end_h=20,
            friday_cutoff_h=-1,
            start_ts=1480291200,  # 2016-11-28
            rng_seed=42,
            initial_balance=10000.0,
            leverage=500.0,
            stopout_level=0.50,
            max_spread_mult=2.0,
            max_h1_d1_ratio=0.25,
            comp_unit_usd=0.0,
            max_comp_mult=25.0,
            skim_pct=0.0,
            dyn_lev_drop=0.0,
            slip_spike_prob=0.0,
            slip_spike_mult=4.0,
            eng=arr,
        )
        d.update(kw)
        cfg = PortConfig16(**d)
        res = PortResult16()
        ptr = self.buf if return_curve else None
        mxp = 5000 if return_curve else 0
        self.lib.run_s16_portfolio(ctypes.byref(cfg), ctypes.byref(res), ptr, mxp)
        out = {k: getattr(res, k) for k, _ in PortResult16._fields_}
        if return_curve:
            curve = np.array(self.buf[: out["n_daily_pts"]], dtype=np.float64)
            return out, curve
        return out


def block_bootstrap_risk(daily_wealth, horizons_yrs=(1, 3, 5), n_paths=10000, mean_block=20, seed=123):
    # Stationary block bootstrap (Politis & Romano 1994) on exact daily wealth returns
    w = np.asarray(daily_wealth, dtype=np.float64)
    w = w[w > 1.0]
    rets = np.diff(w) / w[:-1]
    # Keep trading days (non-zero or active market days; drop pure weekend flat zeros if any)
    rets = rets[np.isfinite(rets)]
    n = len(rets)
    rng = np.random.default_rng(seed)
    p_new = 1.0 / mean_block
    max_days = max(horizons_yrs) * 252

    # Generate stationary bootstrap indices in vectorized batches
    paths_dd = {y: np.zeros(n_paths, dtype=np.float64) for y in horizons_yrs}
    paths_end = {y: np.zeros(n_paths, dtype=np.float64) for y in horizons_yrs}

    batch = 2000
    for b0 in range(0, n_paths, batch):
        bs = min(batch, n_paths - b0)
        idx = np.empty((bs, max_days), dtype=np.int32)
        idx[:, 0] = rng.integers(0, n, size=bs)
        jumps = rng.random((bs, max_days - 1)) < p_new
        rand_starts = rng.integers(0, n, size=(bs, max_days - 1))
        for t in range(1, max_days):
            idx[:, t] = np.where(jumps[:, t - 1], rand_starts[:, t - 1], (idx[:, t - 1] + 1) % n)
        sim_r = rets[idx]
        eq = np.cumprod(1.0 + sim_r, axis=1)
        eq = np.concatenate([np.ones((bs, 1)), eq], axis=1)
        for y in horizons_yrs:
            h = y * 252
            sub = eq[:, : h + 1]
            pk = np.maximum.accumulate(sub, axis=1)
            dd = np.max((pk - sub) / np.maximum(pk, 1e-9), axis=1) * 100.0
            paths_dd[y][b0 : b0 + bs] = dd
            paths_end[y][b0 : b0 + bs] = sub[:, -1] * 10000.0

    summary = {}
    for y in horizons_yrs:
        ends = paths_end[y]
        dds = paths_dd[y]
        summary[f"{y}Y"] = {
            "p_profit_pct": round(float(np.mean(ends > 10000.0) * 100.0), 1),
            "p_dd30_pct": round(float(np.mean(dds >= 30.0) * 100.0), 1),
            "p_dd50_pct": round(float(np.mean(dds >= 50.0) * 100.0), 1),
            "p05_usd": round(float(np.percentile(ends, 5)), 0),
            "p50_usd": round(float(np.percentile(ends, 50)), 0),
            "p95_usd": round(float(np.percentile(ends, 95)), 0),
            "med_dd_pct": round(float(np.median(dds)), 1),
            "p95_dd_pct": round(float(np.percentile(dds, 95)), 1),
        }
    return summary


def fmt_row(label, r, is_cent=False):
    div = 100.0 if is_cent else 1.0
    st = "BLOWN" if r["blown"] else "OK   "
    bdt = ""
    if r["blown"] and r["blown_ts"] > 0:
        bdt = f"({datetime.datetime.fromtimestamp(r['blown_ts'], datetime.timezone.utc).strftime('%Y-%m')})"
    live = r["final_live_equity"] / div
    vlt = r["vault_banked_usd"] / div
    tot = r["total_wealth_usd"] / div
    cta_s = f" CTA=${r['cta_net_pnl']/div:+7.0f}({r['cta_trades']:3d})" if r["cta_trades"] > 0 else ""
    if is_cent:
        return (
            f"{label:48s} | {st}{bdt:9s} | Live=${live:7.2f} Vault=${vlt:6.2f} Tot=${tot:7.2f} | "
            f"CAGR={r['cagr_total_pct']:+6.2f}% | M1DD={r['m1_max_dd_pct']:5.1f}% (Day={r['daily_max_dd_pct']:4.1f}%) | "
            f"Cal={r['calmar_m1']:5.2f} Sh={r['daily_sharpe']:4.2f}"
        )
    return (
        f"{label:48s} | {st}{bdt:9s} | Tot=${tot:8.0f} (Vlt=${vlt:6.0f}) | "
        f"CAGR={r['cagr_total_pct']:+6.2f}% | M1DD={r['m1_max_dd_pct']:5.1f}% (Day={r['daily_max_dd_pct']:4.1f}%) | "
        f"Cal={r['calmar_m1']:5.2f} Sh={r['daily_sharpe']:4.2f}{cta_s}"
    )


def main():
    t0 = time.time()
    eng = Stage16Engine()
    out = {"16a_cta_overlay": [], "16b_vol_asym": [], "16c_cent_rocket": [], "16d_nightmare": [], "16d_bootstrap": {}}

    print("Loading 7 Standard assets (1x spread) into Stage 16 Engine...", flush=True)
    STD_FILES = [
        (0, os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")),
        (1, os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin")),
        (2, os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin")),
        (3, os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin")),
        (4, os.path.join(CROSS_DIR, "EURUSD_m1_prepped.bin")),
        (5, os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin")),
        (7, os.path.join(CROSS_DIR, "NZDUSD_m1_prepped.bin")),
    ]
    for slot, path in STD_FILES:
        eng.load(slot, path, 1.0)
    print(f"Loaded in {time.time()-t0:.1f}s!\n", flush=True)

    # --- Base StopGridHedge Engines ---
    e_xau_d24 = mk16(asset_slot=0, anchor_mode=1, step_from_channel=1, first_half=1, base_lot=0.01)
    e_xau_d48t = mk16(asset_slot=0, anchor_mode=3, step_from_channel=1, first_half=1, tilt_mode=1, tilt_lot_mult=2.0, base_lot=0.01)
    e_xau_aw90 = mk16(asset_slot=0, anchor_mode=0, step_from_channel=0, first_half=1, step_val=0.90, base_lot=0.01)
    e_wti = mk16(asset_slot=1, anchor_mode=0, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.5, target_val=1.10, base_lot=0.01,
                 contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025, swap_long_annual=0.04, swap_short_annual=0.01)
    e_brt = mk16(asset_slot=2, anchor_mode=0, first_half=0, step_val=0.90, step_mult=1.2, lot_mult=2.5, target_val=0.60, base_lot=0.01,
                 contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025, swap_long_annual=0.04, swap_short_annual=0.01)
    e_jpy = mk16(asset_slot=3, anchor_mode=0, first_half=0, is_jpy_quote=1, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03,
                 contract_size=100000.0, min_step_floor=0.05, slippage_entry=0.02, slippage_close=0.01, swap_long_annual=0.02, swap_short_annual=0.02)
    e_gbp_d48 = mk16(asset_slot=5, anchor_mode=3, step_from_channel=1, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.5, target_val=0.60, base_lot=0.03,
                     contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00020, slippage_close=0.00010, swap_long_annual=0.02, swap_short_annual=0.02)
    e_nzd_d48 = mk16(asset_slot=7, anchor_mode=3, step_from_channel=1, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60, base_lot=0.04,
                     contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00018, slippage_close=0.00009, swap_long_annual=0.02, swap_short_annual=0.02)

    P_XAU_DUAL = [e_xau_d24, e_xau_d48t]
    P5 = [e_xau_d24, e_xau_d48t, e_wti, e_brt, e_jpy]
    P6 = [e_xau_d24, e_xau_d48t, e_xau_aw90, e_wti, e_brt, e_jpy]
    P8 = [e_xau_d24, e_xau_d48t, e_xau_aw90, e_wti, e_brt, e_jpy, e_gbp_d48, e_nzd_d48]

    def mk_cta_basket(risk_pct=0.005, sl_atr=2.5, use_d10=1.0):
        return [
            mk16(asset_slot=0, engine_type=1, contract_size=100.0, min_step_floor=1.0, slippage_entry=0.25, slippage_close=0.12,
                 swap_long_annual=0.045, swap_short_annual=0.005, cta_risk_pct=risk_pct, cta_sl_atr=sl_atr, cta_use_d10_exit=use_d10),
            mk16(asset_slot=1, engine_type=1, contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025,
                 swap_long_annual=0.04, swap_short_annual=0.01, cta_risk_pct=risk_pct, cta_sl_atr=sl_atr, cta_use_d10_exit=use_d10),
            mk16(asset_slot=2, engine_type=1, contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025,
                 swap_long_annual=0.04, swap_short_annual=0.01, cta_risk_pct=risk_pct, cta_sl_atr=sl_atr, cta_use_d10_exit=use_d10),
            mk16(asset_slot=3, engine_type=1, is_jpy_quote=1, contract_size=100000.0, min_step_floor=0.05, slippage_entry=0.02, slippage_close=0.01,
                 swap_long_annual=0.02, swap_short_annual=0.02, cta_risk_pct=risk_pct, cta_sl_atr=sl_atr, cta_use_d10_exit=use_d10),
            mk16(asset_slot=4, engine_type=1, contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00015, slippage_close=0.00008,
                 swap_long_annual=0.02, swap_short_annual=0.02, cta_risk_pct=risk_pct, cta_sl_atr=sl_atr, cta_use_d10_exit=use_d10),
        ]

    # =========================================================================
    # EXP 16A: ORTHOGONAL CTA CRISIS-ALPHA TREND-FOLLOWING OVERLAY
    # =========================================================================
    print("========================================================================================================================")
    print("EXP 16A: ORTHOGONAL CTA CRISIS-ALPHA TREND-FOLLOWING (20D DONCHIAN BREAKOUT, ZERO MARTINGALE) + STOP-GRID HEDGE")
    print("========================================================================================================================", flush=True)

    cta_tests = [
        ("Baseline: 6-Eng Static 1x (Sanity Check)", P6, {}),
        ("CTA-5 Solo (0.5% risk, 2.5ATR+10D exit)", mk_cta_basket(0.005, 2.5, 1.0), {}),
        ("CTA-5 Solo (1.0% risk, 2.5ATR+10D exit)", mk_cta_basket(0.010, 2.5, 1.0), {}),
        ("CTA-5 Solo (1.0% risk, 3.0ATR Trail Only)", mk_cta_basket(0.010, 3.0, 0.0), {}),
        ("HYBRID: 6-Eng Static 1x + CTA-5 (0.5%, Trail)", P6 + mk_cta_basket(0.005, 3.0, 0.0), {}),
        ("HYBRID: 6-Eng Static 1x + CTA-5 (1.0%, Trail)", P6 + mk_cta_basket(0.010, 3.0, 0.0), {}),
        ("HYBRID: 6-Eng Static 1x + CTA-5 (1.0%, +10D)", P6 + mk_cta_basket(0.010, 2.5, 1.0), {}),
        ("HYBRID: 8-Eng SUPER 1x + CTA-5 (0.5%, Trail)", P8 + mk_cta_basket(0.005, 3.0, 0.0), {}),
        ("HYBRID: 8-Eng SUPER 1x + CTA-5 (1.0%, Trail)", P8 + mk_cta_basket(0.010, 3.0, 0.0), {}),
        ("HYBRID: 6-Eng Comp 1.0x + CTA-5 (0.5%, Trail)", P6 + mk_cta_basket(0.005, 3.0, 0.0), {"comp_unit_usd": 10000.0}),
        ("HYBRID: 6-Eng Comp 1.0x + CTA-5 (1.0%, Trail)", P6 + mk_cta_basket(0.010, 3.0, 0.0), {"comp_unit_usd": 10000.0}),
        ("HYBRID: 6-Eng Comp 1.5x + CTA-5 (0.5%, Trail)", P6 + mk_cta_basket(0.005, 3.0, 0.0), {"comp_unit_usd": 6667.0}),
        ("HYBRID: 6-Eng Comp 1.5x + CTA-5 (1.0%, Trail)", P6 + mk_cta_basket(0.010, 3.0, 0.0), {"comp_unit_usd": 6667.0}),
        ("HYBRID: 6-Eng Comp 2.0x + CTA-5 (1.0%, Trail)", P6 + mk_cta_basket(0.010, 3.0, 0.0), {"comp_unit_usd": 5000.0}),
        ("HYBRID: 6-Eng Comp 1.5x + CTA 0.5% + Vault 30%", P6 + mk_cta_basket(0.005, 3.0, 0.0), {"comp_unit_usd": 6667.0, "skim_pct": 0.30}),
    ]
    for lbl, engs, kw in cta_tests:
        r = eng.run(engs, **kw)
        print(fmt_row(lbl, r), flush=True)
        out["16a_cta_overlay"].append({"label": lbl, **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}})

    # =========================================================================
    # EXP 16B: VOLATILITY-INVERSE SIZING & ASYMMETRIC TP
    # =========================================================================
    print("\n========================================================================================================================")
    print("EXP 16B: VOLATILITY-INVERSE LOT SIZING (0.5x..1.5x) & ASYMMETRIC TP (0.80/0.45 ATR)")
    print("========================================================================================================================", flush=True)

    vi_asym_tests = [
        ("XAU Dual Static 1x (Base)", P_XAU_DUAL, {}),
        ("XAU Dual Static 1x + VolInv(0.5-1.5)", mod_engs(P_XAU_DUAL, vol_inv_mode=1), {}),
        ("XAU Dual Static 1x + AsymTP(0.80/0.45)", mod_engs(P_XAU_DUAL, asym_tp_mode=1), {}),
        ("XAU Dual Static 1x + VolInv + AsymTP", mod_engs(P_XAU_DUAL, vol_inv_mode=1, asym_tp_mode=1), {}),
        ("XAU Dual Comp 2.0x (Base)", P_XAU_DUAL, {"comp_unit_usd": 5000.0}),
        ("XAU Dual Comp 2.0x + VolInv(0.5-1.5)", mod_engs(P_XAU_DUAL, vol_inv_mode=1), {"comp_unit_usd": 5000.0}),
        ("XAU Dual Comp 2.0x + AsymTP(0.80/0.45)", mod_engs(P_XAU_DUAL, asym_tp_mode=1), {"comp_unit_usd": 5000.0}),
        ("6-Eng Static 1x + VolInv(0.5-1.5)", mod_engs(P6, vol_inv_mode=1), {}),
        ("6-Eng Static 1x + AsymTP(0.80/0.45)", mod_engs(P6, asym_tp_mode=1), {}),
        ("6-Eng Static 1x + VolInv + AsymTP", mod_engs(P6, vol_inv_mode=1, asym_tp_mode=1), {}),
        ("6-Eng Comp 1.5x + VolInv(0.5-1.5)", mod_engs(P6, vol_inv_mode=1), {"comp_unit_usd": 6667.0}),
        ("6-Eng Comp 1.5x + AsymTP(0.80/0.45)", mod_engs(P6, asym_tp_mode=1), {"comp_unit_usd": 6667.0}),
        ("6-Eng Comp 1.5x + VolInv + AsymTP", mod_engs(P6, vol_inv_mode=1, asym_tp_mode=1), {"comp_unit_usd": 6667.0}),
        ("6-Eng Comp 2.0x + VolInv(0.5-1.5) [Rescue?]", mod_engs(P6, vol_inv_mode=1), {"comp_unit_usd": 5000.0}),
        ("6-Eng Comp 2.0x + VolInv(0.5-1.0, ShrinkOnly)", mod_engs(P6, vol_inv_mode=1, vol_inv_min=0.50, vol_inv_max=1.00), {"comp_unit_usd": 5000.0}),
        ("5-Eng Comp 1.5x + VolInv(0.5-1.0, ShrinkOnly)", mod_engs(P5, vol_inv_mode=1, vol_inv_min=0.50, vol_inv_max=1.00), {"comp_unit_usd": 6667.0}),
        ("8-Eng SUPER Comp 1.0x ($10k/unit, Base)", P8, {"comp_unit_usd": 10000.0}),
        ("8-Eng SUPER Comp 1.5x + VolInv(0.5-1.0)", mod_engs(P8, vol_inv_mode=1, vol_inv_min=0.50, vol_inv_max=1.00), {"comp_unit_usd": 6667.0}),
    ]
    for lbl, engs, kw in vi_asym_tests:
        r = eng.run(engs, **kw)
        print(fmt_row(lbl, r), flush=True)
        out["16b_vol_asym"].append({"label": lbl, **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}})

    # =========================================================================
    # EXP 16D: BROKER NIGHTMARE TORTURE TEST + 10,000-PATH BLOCK BOOTSTRAP
    # (Run BEFORE reloading spreads for Cent 16C!)
    # =========================================================================
    print("\n========================================================================================================================")
    print("EXP 16D: BROKER NIGHTMARE TORTURE TEST (DYNAMIC LEV 1:500->1:50 FRI/NEWS + 4x SLIP SPIKES + 2x SLIP)")
    print("========================================================================================================================", flush=True)

    nightmare_targets = [
        ("8-Eng SUPER Static 1x", P8, {}),
        ("6-Eng Static 1x", P6, {}),
        ("6-Eng Comp 1.0x ($10k/unit)", P6, {"comp_unit_usd": 10000.0}),
        ("6-Eng Comp 1.5x ($6.67k/unit)", P6, {"comp_unit_usd": 6667.0}),
        ("6-Eng Comp 1.5x + Vault 30%", P6, {"comp_unit_usd": 6667.0, "skim_pct": 0.30}),
        ("XAU Dual Comp 2.0x ($5k/unit)", P_XAU_DUAL, {"comp_unit_usd": 5000.0}),
        ("HYBRID 6-Eng Comp 1.5x + CTA 0.5%", P6 + mk_cta_basket(0.005, 3.0, 0.0), {"comp_unit_usd": 6667.0}),
    ]

    for name, engs, bkw in nightmare_targets:
        # 1) Baseline + Daily Curve for 10,000-path Block Bootstrap
        r0, curve = eng.run(engs, return_curve=True, **bkw)
        # 2) Dynamic Leverage Drop 1:500 -> 1:50 on Friday night & News Spikes
        r_dlev = eng.run(engs, dyn_lev_drop=50.0, **bkw)
        # 3) Fixed Low Leverage 1:100
        r_l100 = eng.run(engs, leverage=100.0, **bkw)
        # 4) Random 4x Slippage Spikes (15% prob, 5 seeds -> median/worst)
        r_spks = [eng.run(engs, slip_spike_prob=0.15, slip_spike_mult=4.0, rng_seed=100 + sd, **bkw) for sd in range(5)]
        spk_ok = sum(1 for x in r_spks if not x["blown"])
        spk_med_tot = float(np.median([x["total_wealth_usd"] for x in r_spks]))
        spk_max_dd = float(np.max([x["m1_max_dd_pct"] for x in r_spks]))
        # 5) FULL NIGHTMARE: 1:50 DynLev + 2x Base Slip + 15% 4x Spikes
        r_full = eng.run(mod_engs(engs, slip_mult=2.0), dyn_lev_drop=50.0, slip_spike_prob=0.15, slip_spike_mult=4.0, rng_seed=777, **bkw)

        dlev_s = "BLOWN" if r_dlev["blown"] else f"OK({r_dlev['m1_max_dd_pct']:.1f}%)"
        l100_s = "BLOWN" if r_l100["blown"] else "OK"
        full_s = "BLOWN" if r_full["blown"] else f"${r_full['total_wealth_usd']:.0f}({r_full['m1_max_dd_pct']:.1f}%)"
        print(
            f"{name:34s} | Base=${r0['total_wealth_usd']:7.0f} DD={r0['m1_max_dd_pct']:4.1f}% | "
            f"Dyn1:50={dlev_s:10s} | "
            f"Lev1:100={l100_s:5s} | "
            f"4xSpk={spk_ok}/5(${spk_med_tot:7.0f},WDD={spk_max_dd:4.1f}%) | "
            f"FULL={full_s}",
            flush=True,
        )
        out["16d_nightmare"].append({
            "name": name,
            "base_tot": round(r0["total_wealth_usd"], 0), "base_dd": round(r0["m1_max_dd_pct"], 1),
            "dyn50_blown": r_dlev["blown"], "dyn50_dd": round(r_dlev["m1_max_dd_pct"], 1), "dyn50_hits": r_dlev["dyn_lev_hits"],
            "lev100_blown": r_l100["blown"],
            "spk_ok": spk_ok, "spk_med_tot": round(spk_med_tot, 0), "spk_max_dd": round(spk_max_dd, 1),
            "full_blown": r_full["blown"], "full_tot": round(r_full["total_wealth_usd"], 0), "full_dd": round(r_full["m1_max_dd_pct"], 1),
        })
        if not r0["blown"]:
            out["16d_bootstrap"][name] = block_bootstrap_risk(curve)

    print("\n--- 10,000-PATH STATIONARY BLOCK-BOOTSTRAP FUTURE RISK (Mean Block = 20 Days, Start = $10,000) ---")
    for name, bs in out["16d_bootstrap"].items():
        y1, y3, y5 = bs["1Y"], bs["3Y"], bs["5Y"]
        print(
            f"{name:34s} | 1Y: P(+)={y1['p_profit_pct']:5.1f}% Med=${y1['p50_usd']:6.0f} DD>30={y1['p_dd30_pct']:4.1f}% | "
            f"3Y: P(+)={y3['p_profit_pct']:5.1f}% Med=${y3['p50_usd']:7.0f} (5%:${y3['p05_usd']:6.0f}) DD>50={y3['p_dd50_pct']:4.1f}% | "
            f"5Y: P(+)={y5['p_profit_pct']:5.1f}% Med=${y5['p50_usd']:7.0f} (95%:${y5['p95_usd']:8.0f})",
            flush=True,
        )

    # =========================================================================
    # EXP 16C: CENT $100 ROCKET LAB (TRUE M1 INTRADAY, Sp=2.0x, $0 COMM, SWAP-FREE GOLD)
    # =========================================================================
    print("\n========================================================================================================================")
    print("EXP 16C: CENT $100 ROCKET LAB (10,000 USC | TRUE M1 INTRADAY | Sp=2.0x | $0 COMM | SWAP-FREE GOLD | NO OIL!)")
    print("========================================================================================================================", flush=True)

    CENT_FILES = [
        (0, os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")),
        (3, os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin")),
        (5, os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin")),
        (7, os.path.join(CROSS_DIR, "NZDUSD_m1_prepped.bin")),
    ]
    for slot, path in CENT_FILES:
        eng.load(slot, path, 2.0)

    c_xau_d24 = mk16(asset_slot=0, anchor_mode=1, step_from_channel=1, first_half=1, base_lot=0.01,
                     comm_per_lot=0.0, swap_long_annual=0.0, swap_short_annual=0.0, slippage_entry=0.15, slippage_close=0.08)
    c_xau_d48t = mk16(asset_slot=0, anchor_mode=3, step_from_channel=1, first_half=1, tilt_mode=1, tilt_lot_mult=2.0, base_lot=0.01,
                      comm_per_lot=0.0, swap_long_annual=0.0, swap_short_annual=0.0, slippage_entry=0.15, slippage_close=0.08)
    c_jpy = mk16(asset_slot=3, anchor_mode=0, first_half=0, is_jpy_quote=1, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03,
                 contract_size=100000.0, min_step_floor=0.05, comm_per_lot=0.0, slippage_entry=0.015, slippage_close=0.008, swap_long_annual=0.02, swap_short_annual=0.02)
    c_gbp = mk16(asset_slot=5, anchor_mode=3, step_from_channel=1, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.5, target_val=0.60, base_lot=0.03,
                 contract_size=100000.0, min_step_floor=0.0005, comm_per_lot=0.0, slippage_entry=0.00015, slippage_close=0.00008, swap_long_annual=0.02, swap_short_annual=0.02)
    c_nzd = mk16(asset_slot=7, anchor_mode=3, step_from_channel=1, first_half=1, step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60, base_lot=0.04,
                 contract_size=100000.0, min_step_floor=0.0005, comm_per_lot=0.0, slippage_entry=0.00015, slippage_close=0.00008, swap_long_annual=0.02, swap_short_annual=0.02)

    C_DUAL = [c_xau_d24, c_xau_d48t]
    C_SOLO = [c_xau_d48t]
    C_3ENG = [c_xau_d24, c_xau_d48t, c_jpy]
    C_5FX = [c_xau_d24, c_xau_d48t, c_jpy, c_gbp, c_nzd]

    cent_tests = [
        ("Cent $100: XAUc Dual Static 1x", C_DUAL, {}),
        ("Cent $100: XAUc Dual Comp 1.0x ($100/unit)", C_DUAL, {"comp_unit_usd": 10000.0}),
        ("Cent $100: XAUc Dual Comp 1.5x ($67/unit)", C_DUAL, {"comp_unit_usd": 6667.0}),
        ("Cent $100: XAUc Dual Comp 2.0x ($50/unit)", C_DUAL, {"comp_unit_usd": 5000.0}),
        ("Cent $100: XAUc Dual Comp 2.0x + Vault 30%", C_DUAL, {"comp_unit_usd": 5000.0, "skim_pct": 0.30}),
        ("Cent $100: XAUc Solo 120 Comp 2.0x ($50/unit)", C_SOLO, {"comp_unit_usd": 5000.0}),
        ("Cent $100: 3-Eng (XAUc+JPYc) Static 1x", C_3ENG, {}),
        ("Cent $100: 3-Eng (XAUc+JPYc) Comp 1.5x", C_3ENG, {"comp_unit_usd": 6667.0}),
        ("Cent $100: 3-Eng (XAUc+JPYc) Comp 2.0x + Vlt30%", C_3ENG, {"comp_unit_usd": 5000.0, "skim_pct": 0.30}),
        ("Cent $100: 5-Eng FX-Only Static 1x", C_5FX, {}),
        ("Cent $100: 5-Eng FX-Only Comp 1.0x ($100/unit)", C_5FX, {"comp_unit_usd": 10000.0}),
        ("Cent $100: 5-Eng FX-Only Comp 1.5x ($67/unit)", C_5FX, {"comp_unit_usd": 6667.0}),
        ("Cent $100: 5-Eng FX-Only Comp 1.5x + Vault 30%", C_5FX, {"comp_unit_usd": 6667.0, "skim_pct": 0.30}),
        ("Cent $100: 5-Eng FX-Only Comp 2.0x + Vault 30%", C_5FX, {"comp_unit_usd": 5000.0, "skim_pct": 0.30}),
    ]
    for lbl, engs, kw in cent_tests:
        r = eng.run(engs, **kw)
        print(fmt_row(lbl, r, is_cent=True), flush=True)
        out["16c_cent_rocket"].append({"label": lbl, **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}})

    out_path = os.path.join(RESULTS_DIR, "stage16_all_results.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved ALL Stage 16 results to {out_path} in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
