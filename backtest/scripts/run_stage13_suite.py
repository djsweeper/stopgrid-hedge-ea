import ctypes
import json
import os
import time
import numpy as np
import pandas as pd

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
LIB_PATH = os.path.join(BASE_DIR, "libstage13_engine.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
os.makedirs(RESULTS_DIR, exist_ok=True)


class EngSpec(ctypes.Structure):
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


class S13Config(ctypes.Structure):
    _fields_ = [
        ("start_idx", ctypes.c_int32),
        ("end_idx", ctypes.c_int32),
        ("is_jpy_quote", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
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
        ("eng", EngSpec * 2),
    ]


class S13Result(ctypes.Structure):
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
        ("rounds_closed", ctypes.c_int32),
        ("max_orders_round", ctypes.c_int32),
        ("max_open_lots", ctypes.c_double),
        ("max_round_days", ctypes.c_double),
        ("total_swap", ctypes.c_double),
        ("total_comm", ctypes.c_double),
    ]


def mk_eng(**kw):
    d = dict(
        enabled=1, anchor_mode=0, step_from_channel=1, first_half=1, tilt_mode=0,
        session_start_h=1, session_end_h=20, _pad=0,
        base_lot=0.01, step_val=0.90, step_mult=1.0, lot_mult=2.0,
        target_val=0.60, ch_min_atr=0.50, ch_max_atr=1.40, tilt_lot_mult=2.0,
    )
    d.update(kw)
    return EngSpec(**d)


OFF_ENG = mk_eng(enabled=0)


class Stage13Engine:
    def __init__(self):
        self.lib = ctypes.CDLL(LIB_PATH)
        self.lib.load_data_s13.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_double]
        self.lib.load_data_s13.restype = ctypes.c_int
        self.lib.get_median_spread_s13.restype = ctypes.c_double
        self.lib.run_s13_batch.argtypes = [ctypes.POINTER(S13Config), ctypes.POINTER(S13Result), ctypes.c_int32]
        self.lib.run_s13_detailed.argtypes = [
            ctypes.POINTER(S13Config), ctypes.POINTER(S13Result),
            ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int32),
        ]

    def load(self, bin_path, meta_path, mirror_bear=0, spread_mult=1.0):
        rc = self.lib.load_data_s13(bin_path.encode("utf-8"), int(mirror_bear), float(spread_mult))
        if rc != 0:
            raise RuntimeError(f"load_data_s13 failed {rc}")
        meta = np.load(meta_path)
        self.n_bars = int(meta["n_bars"])
        self.n_days = int(meta["n_days"])
        self.oos_start_idx = int(meta["oos_start_idx"])
        self.unique_day_sec = meta["unique_day_sec"]
        self.med_spread = float(self.lib.get_median_spread_s13())

    def make(self, e0, e1=None, **kw):
        d = dict(
            start_idx=0, end_idx=self.n_bars, is_jpy_quote=0, _pad=0,
            initial_balance=10000.0, slippage_entry=0.25, slippage_close=0.12,
            max_spread_mult=2.0, max_h1_d1_ratio=0.25,
            contract_size=100.0, min_step_floor=1.0, leverage=500.0, stopout_level=0.50,
            comm_per_lot=7.0, swap_long_annual=0.045, swap_short_annual=0.005,
        )
        d.update(kw)
        arr = (EngSpec * 2)(e0, e1 if e1 is not None else OFF_ENG)
        return S13Config(eng=arr, **d)

    @staticmethod
    def _d(r):
        return {k: getattr(r, k) for k, _ in S13Result._fields_}

    def run_batch(self, cfgs):
        n = len(cfgs)
        ac = (S13Config * n)(*cfgs)
        ar = (S13Result * n)()
        self.lib.run_s13_batch(ac, ar, n)
        return [self._d(ar[i]) for i in range(n)]

    def run_detailed(self, cfg):
        r = S13Result()
        eq = np.zeros(self.n_days + 5, dtype=np.float64)
        nd = ctypes.c_int32(0)
        self.lib.run_s13_detailed(
            ctypes.byref(cfg), ctypes.byref(r),
            eq.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), ctypes.byref(nd),
        )
        return self._d(r), eq[: int(nd.value)].copy()


def mc20_eval(eng, e0, e1=None, env_kw=None, label="", quiet=False):
    env_kw = env_kw or {}
    full_starts = [k * 5760 + (k * 137) % 1440 for k in range(12)]
    oos_starts = [eng.oos_start_idx + k * 4320 + (k * 193) % 1440 for k in range(8)]
    rf = eng.run_batch([eng.make(e0, e1, **{**env_kw, "start_idx": st}) for st in full_starts])
    ro = eng.run_batch([eng.make(e0, e1, **{**env_kw, "start_idx": st}) for st in oos_starts])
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
    med_mo = int(med(f_ok, "max_orders_round", 0.0))
    med_mol = med(f_ok, "max_open_lots", 0.0)

    if not quiet:
        print(
            f"{label:48s} | MC={len(f_ok):2d}/12+{len(o_ok):2d}/8 ({tot:2d}/20) | "
            f"CAGR={med_cagr:+6.2f}% | DD={med_dd:5.1f}% (W:{worst_dd:5.1f}%) | "
            f"Cal={med_cal:5.2f} | Sh={med_sh:4.2f} | MaxO={med_mo:2d} Rds={med_rds:4d}",
            flush=True,
        )
    return {
        "label": label, "mc_tot": tot, "mc_full": f"{len(f_ok)}/12", "mc_oos": f"{len(o_ok)}/8",
        "med_cagr": round(med_cagr, 3), "med_dd": round(med_dd, 2), "worst_dd": round(worst_dd, 2),
        "med_cal": round(med_cal, 3), "med_sh": round(med_sh, 3),
        "rounds": med_rds, "max_orders": med_mo, "max_open_lots": round(med_mol, 2),
    }


def main():
    t0 = time.time()
    eng = Stage13Engine()
    xau_bin = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    xau_meta = os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz")

    out = {"13a_anchors": {}, "13b_dual_structure": [], "13b_corr": {}, "13c_risk_frontier": [], "13d_portfolios": {}}

    CENT = dict(comm_per_lot=0.0, swap_long_annual=0.0, swap_short_annual=0.0, slippage_entry=0.15, slippage_close=0.08)
    REGIMES = [
        ("BULL_0x", 0, 1.0, dict(slippage_entry=0.0, slippage_close=0.0)),
        ("BULL_1x", 0, 1.0, dict(slippage_entry=0.25, slippage_close=0.12)),
        ("BEAR_1x", 1, 1.0, dict(slippage_entry=0.25, slippage_close=0.12)),
        ("CENT_1x", 0, 1.0, CENT),
        ("CENT_2x", 0, 2.0, CENT),
        ("CENT_2.5", 0, 2.5, CENT),
    ]

    # =========================================================================
    # EXP 13A: 7 STRUCTURAL ANCHORS ACROSS ALL 6 REGIMES (120-RUN GRAND SCORE!)
    # =========================================================================
    print("========================================================================================================")
    print("EXP 13A: 7 STRUCTURAL ANCHORS ON XAUUSD ACROSS ALL 6 REGIMES (120 RUNS EACH!)")
    print("========================================================================================================", flush=True)

    anchors = [
        ("Classic AW90 (Base)", mk_eng(anchor_mode=0, step_from_channel=0, step_val=0.90, step_mult=1.0)),
        ("Don16h (ChStep sm=1.0)", mk_eng(anchor_mode=1, step_from_channel=1, step_mult=1.0)),
        ("Don24h (ChStep sm=1.0)", mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.0)),
        ("Don24h (ChStep sm=1.1)", mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.1)),
        ("Don24h (ChStep sm=1.0, Tgt=0.80)", mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.0, target_val=0.80)),
        ("Don36h (ChStep sm=1.0)", mk_eng(anchor_mode=3, step_from_channel=1, step_mult=1.0)),
        ("Don48h (ChStep sm=1.0)", mk_eng(anchor_mode=4, step_from_channel=1, step_mult=1.0)),
        ("Don48h (ChStep sm=1.1)", mk_eng(anchor_mode=4, step_from_channel=1, step_mult=1.1)),
        ("PDH/PDL PrevDay (sm=1.0)", mk_eng(anchor_mode=5, step_from_channel=1, step_mult=1.0)),
        ("PDH/PDL PrevDay (sm=1.1)", mk_eng(anchor_mode=5, step_from_channel=1, step_mult=1.1)),
        ("PDH/PDL PrevDay (Tgt=0.80)", mk_eng(anchor_mode=5, step_from_channel=1, step_mult=1.0, target_val=0.80)),
        ("AsianBox 00-07 (Lon 07-20 sm=1.0)", mk_eng(anchor_mode=6, step_from_channel=1, step_mult=1.0, session_start_h=7, session_end_h=20)),
        ("AsianBox 00-07 (Lon 07-20 sm=1.1)", mk_eng(anchor_mode=6, step_from_channel=1, step_mult=1.1, session_start_h=7, session_end_h=20)),
        ("PrevCash 07-20 (sm=1.0)", mk_eng(anchor_mode=7, step_from_channel=1, step_mult=1.0)),
    ]

    for albl, _ in anchors:
        out["13a_anchors"][albl] = {}

    for rlbl, mb, spm, env in REGIMES:
        eng.load(xau_bin, xau_meta, mb, spm)
        print(f"\n--- Regime: {rlbl} (medSp=${eng.med_spread:.3f}) ---")
        for albl, espec in anchors:
            out["13a_anchors"][albl][rlbl] = mc20_eval(eng, espec, None, env, f"[{rlbl:8s}] {albl}")

    print("\n>>> 13A GRAND SCORECARD (SUM ACROSS ALL 6 REGIMES = /120 RUNS) <<<")
    for albl, _ in anchors:
        res_map = out["13a_anchors"][albl]
        tot_mc = sum(v["mc_tot"] for v in res_map.values())
        avg_cagr = np.mean([v["med_cagr"] for v in res_map.values() if v["mc_tot"] >= 12])
        max_med_dd = max(v["med_dd"] for v in res_map.values())
        bear_dd = res_map["BEAR_1x"]["med_dd"]
        c2_dd = res_map["CENT_2x"]["med_dd"]
        c2_sh = res_map["CENT_2x"]["med_sh"]
        print(f"  {albl:36s} | Total={tot_mc:3d}/120 | AvgCAGR={avg_cagr:+5.2f}% | MaxMedDD={max_med_dd:5.1f}% | BearDD={bear_dd:5.1f}% | Cent2xDD={c2_dd:5.1f}% Sh={c2_sh:.2f}", flush=True)

    # =========================================================================
    # EXP 13B: CORRELATION & DUAL-STRUCTURE SAME-ACCOUNT SYNERGY ON XAUUSD!
    # =========================================================================
    print("\n========================================================================================================")
    print("EXP 13B: DUAL-STRUCTURE SAME-ACCOUNT SYNERGY ON XAUUSD (EXACT SHARED M1 MARGIN)")
    print("========================================================================================================", flush=True)

    eng.load(xau_bin, xau_meta, 0, 1.0)
    # Daily return correlations across structural engines on BULL 1x Slip
    corr_engs = {
        "AW90": mk_eng(anchor_mode=0, step_from_channel=0, step_val=0.90, step_mult=1.0),
        "Don24h": mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.0),
        "Don48h": mk_eng(anchor_mode=4, step_from_channel=1, step_mult=1.0),
        "PDH_PDL": mk_eng(anchor_mode=5, step_from_channel=1, step_mult=1.0),
        "AsianBox": mk_eng(anchor_mode=6, step_from_channel=1, step_mult=1.0, session_start_h=7, session_end_h=20),
    }
    dret_df = {}
    for k, es in corr_engs.items():
        _, eq = eng.run_detailed(eng.make(es, None))
        dret_df[k] = pd.Series(eq).pct_change().dropna()
    cmat = pd.DataFrame(dret_df).corr().round(3)
    print("\nDaily Return Correlation Matrix on XAUUSD (Same Asset, Different Structure!):")
    print(cmat.to_string(), flush=True)
    out["13b_corr"] = cmat.to_dict()

    dual_pairs = [
        ("Dual: Don24h(1.0) + AW90", mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.0), mk_eng(anchor_mode=0, step_from_channel=0, step_val=0.90, step_mult=1.0)),
        ("Dual: Don24h(1.1) + UNI(1.0,1.1)", mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.1), mk_eng(anchor_mode=0, step_from_channel=0, step_val=1.00, step_mult=1.1)),
        ("Dual: Don24h(1.0) + Don48h(1.0)", mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.0), mk_eng(anchor_mode=4, step_from_channel=1, step_mult=1.0)),
        ("Dual: Don24h(1.0) + PDH/PDL(1.0)", mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.0), mk_eng(anchor_mode=5, step_from_channel=1, step_mult=1.0)),
        ("Dual: Don24h(1.0) + AsianBox(1.0)", mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.0), mk_eng(anchor_mode=6, step_from_channel=1, step_mult=1.0, session_start_h=7, session_end_h=20)),
        ("Dual: PDH/PDL(1.0) + AsianBox(1.0)", mk_eng(anchor_mode=5, step_from_channel=1, step_mult=1.0), mk_eng(anchor_mode=6, step_from_channel=1, step_mult=1.0, session_start_h=7, session_end_h=20)),
    ]
    for rlbl, mb, spm, env in [("BULL_1x", 0, 1.0, dict(slippage_entry=0.25, slippage_close=0.12)),
                               ("BEAR_1x", 1, 1.0, dict(slippage_entry=0.25, slippage_close=0.12)),
                               ("CENT_2x", 0, 2.0, CENT),
                               ("CENT_2.5", 0, 2.5, CENT)]:
        eng.load(xau_bin, xau_meta, mb, spm)
        print(f"\n--- Dual-Structure on {rlbl} ---")
        for plbl, e0, e1 in dual_pairs:
            r = mc20_eval(eng, e0, e1, env, f"[{rlbl:8s}] {plbl}")
            r["regime"] = rlbl
            out["13b_dual_structure"].append(r)

    # =========================================================================
    # EXP 13C: RISK FRONTIER ON TOP STRUCTURAL ANCHORS (0.01 / 0.02 / 0.03 + TILT)
    # =========================================================================
    print("\n========================================================================================================")
    print("EXP 13C: RISK SCALING FRONTIER ON TOP STRUCTURAL ANCHORS (BULL 1x, BEAR -78% 1x, CENT 2x & 2.5x)")
    print("========================================================================================================", flush=True)

    # Auto-pick top 2 structural anchors by 120-run total survival & Bear+Cent Sharpe
    scored = []
    for albl, espec in anchors[1:]:
        rm = out["13a_anchors"][albl]
        tot_mc = sum(v["mc_tot"] for v in rm.values())
        sc = tot_mc * 10.0 + rm["BEAR_1x"]["med_cal"] * 20.0 + rm["CENT_2x"]["med_cal"] * 20.0 + rm["BULL_1x"]["med_cal"] * 20.0
        scored.append((sc, albl, espec))
    scored.sort(key=lambda x: x[0], reverse=True)
    top1_lbl, top1_e = scored[0][1], scored[0][2]
    top2_lbl, top2_e = scored[1][1], scored[1][2]
    print(f">>> Top 2 Structural Anchors selected for 13C: #1={top1_lbl} | #2={top2_lbl}", flush=True)

    def clone_e(base_e, **chg):
        d = {f[0]: getattr(base_e, f[0]) for f in EngSpec._fields_}
        d.update(chg)
        return EngSpec(**d)

    rf_specs = [
        (f"#1 {top1_lbl[:18]} | 0.01", top1_e),
        (f"#1 {top1_lbl[:18]} | 0.02 (2x)", clone_e(top1_e, base_lot=0.02)),
        (f"#1 {top1_lbl[:18]} | 0.03 (3x)", clone_e(top1_e, base_lot=0.03)),
        (f"#1 {top1_lbl[:18]} | 0.01+Tilt2x", clone_e(top1_e, base_lot=0.01, tilt_mode=1, tilt_lot_mult=2.0)),
        (f"#2 {top2_lbl[:18]} | 0.02 (2x)", clone_e(top2_e, base_lot=0.02)),
        (f"#2 {top2_lbl[:18]} | 0.01+Tilt2x", clone_e(top2_e, base_lot=0.01, tilt_mode=1, tilt_lot_mult=2.0)),
    ]
    for rlbl, mb, spm, env in [("BULL_1x", 0, 1.0, dict(slippage_entry=0.25, slippage_close=0.12)),
                               ("BEAR_1x", 1, 1.0, dict(slippage_entry=0.25, slippage_close=0.12)),
                               ("CENT_2x", 0, 2.0, CENT),
                               ("CENT_2.5", 0, 2.5, CENT)]:
        eng.load(xau_bin, xau_meta, mb, spm)
        print(f"\n--- Risk Frontier on {rlbl} ---")
        for flbl, es in rf_specs:
            r = mc20_eval(eng, es, None, env, f"[{rlbl:8s}] {flbl}")
            r["regime"] = rlbl
            out["13c_risk_frontier"].append(r)

    # =========================================================================
    # EXP 13D: UPGRADED 4-ASSET STANDARD PORTFOLIO & $100 CENT PORTFOLIO!
    # =========================================================================
    print("\n========================================================================================================")
    print("EXP 13D: UPGRADED 4-ASSET STANDARD PORTFOLIO (1x SLIP) & $100 CENT PORTFOLIO (Sp=2.0x)")
    print("========================================================================================================", flush=True)

    def get_dp(bp, mp, e0, e1, env, spm=1.0):
        eng.load(bp, mp, 0, spm)
        r, eq = eng.run_detailed(eng.make(e0, e1, **env))
        dates = pd.to_datetime(eng.unique_day_sec[:len(eq)], unit="s", utc=True).normalize()
        s = pd.Series(eq, index=dates)
        return r, s.diff().fillna(s.iloc[0] - env.get("initial_balance", 10000.0))

    # Standard 1x Slippage streams
    _, dp_xau_old = get_dp(xau_bin, xau_meta, mk_eng(anchor_mode=0, step_from_channel=0, step_val=0.90, step_mult=1.0), None, dict(slippage_entry=0.25, slippage_close=0.12), 1.0)
    _, dp_xau_top1 = get_dp(xau_bin, xau_meta, top1_e, None, dict(slippage_entry=0.25, slippage_close=0.12), 1.0)
    _, dp_xau_d24 = get_dp(xau_bin, xau_meta, mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.0), None, dict(slippage_entry=0.25, slippage_close=0.12), 1.0)
    _, dp_xau_dual = get_dp(xau_bin, xau_meta, mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.0), mk_eng(anchor_mode=0, step_from_channel=0, step_val=0.90, step_mult=1.0), dict(slippage_entry=0.25, slippage_close=0.12), 1.0)

    _, dp_wti = get_dp(
        os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_meta.npz"),
        mk_eng(anchor_mode=0, step_from_channel=0, step_val=0.90, step_mult=1.0, lot_mult=2.5, target_val=1.10, base_lot=0.01), None,
        dict(contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025, swap_long_annual=0.04, swap_short_annual=0.01), 1.0,
    )
    _, dp_brt = get_dp(
        os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_meta.npz"),
        mk_eng(anchor_mode=0, step_from_channel=0, first_half=0, step_val=0.90, step_mult=1.2, lot_mult=2.5, target_val=0.60, base_lot=0.01), None,
        dict(contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025, swap_long_annual=0.04, swap_short_annual=0.01), 1.0,
    )
    _, dp_jpy = get_dp(
        os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"), os.path.join(CROSS_DIR, "USDJPY_m1_meta.npz"),
        mk_eng(anchor_mode=0, step_from_channel=0, first_half=0, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03), None,
        dict(contract_size=100000.0, is_jpy_quote=1, min_step_floor=0.05, slippage_entry=0.02, slippage_close=0.01, swap_long_annual=0.02, swap_short_annual=0.02), 1.0,
    )

    # Cent Sp=2.0x streams
    _, dp_xauc_top1 = get_dp(xau_bin, xau_meta, top1_e, None, CENT, 2.0)
    _, dp_xauc_top1_2x = get_dp(xau_bin, xau_meta, clone_e(top1_e, base_lot=0.02), None, CENT, 2.0)
    _, dp_xauc_d24_tilt = get_dp(xau_bin, xau_meta, mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.0, tilt_mode=1, tilt_lot_mult=2.0), None, CENT, 2.0)
    _, dp_xauc_dual = get_dp(xau_bin, xau_meta, mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.1), mk_eng(anchor_mode=0, step_from_channel=0, step_val=1.00, step_mult=1.1), CENT, 2.0)
    _, dp_jpyc = get_dp(
        os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"), os.path.join(CROSS_DIR, "USDJPY_m1_meta.npz"),
        mk_eng(anchor_mode=0, step_from_channel=0, first_half=0, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03), None,
        dict(contract_size=100000.0, is_jpy_quote=1, min_step_floor=0.05, comm_per_lot=0.0, slippage_entry=0.015, slippage_close=0.008, swap_long_annual=0.02, swap_short_annual=0.02), 2.0,
    )

    def eval_port(plbl, plist, scale=1.0, is_cent=False):
        df = pd.concat(plist, axis=1, sort=True).fillna(0.0)
        eq = 10000.0 + (df.sum(axis=1) * scale).cumsum()
        peak = eq.cummax()
        dd_p = float(((peak - eq) / peak * 100.0).max())
        dd_u = float((peak - eq).max()) / (100.0 if is_cent else 1.0)
        yrs = (eq.index[-1] - eq.index[0]).days / 365.25
        fin = float(eq.iloc[-1]) / (100.0 if is_cent else 1.0)
        cagr = ((eq.iloc[-1] / 10000.0) ** (1.0 / yrs) - 1.0) * 100.0 if eq.min() > 500.0 else -100.0
        cal = cagr / dd_p if dd_p > 0.01 and cagr > -99 else -99.0
        dr = eq.pct_change().dropna()
        sh = float((dr.mean() / dr.std()) * np.sqrt(252.0)) if dr.std() > 1e-12 else 0.0
        yr_r = eq.resample("YE").last().pct_change().dropna() * 100.0
        py = f"{int((yr_r > 0).sum())}/{len(yr_r)}"
        unit = f"$100->${fin:6.2f}" if is_cent else f"$10k->${fin:8.0f}"
        print(f"{plbl:56s} | {unit} | CAGR={cagr:+6.2f}% | DailyDD={dd_p:5.1f}% (-${dd_u:6.1f}) | Cal={cal:4.2f} | Sh={sh:4.2f} | +Yrs={py}", flush=True)
        out["13d_portfolios"][plbl] = {"final": round(fin, 2), "cagr": round(cagr, 2), "dd_pct": round(dd_p, 2), "calmar": round(cal, 2), "sharpe": round(sh, 2), "pos_yrs": py}

    print("\n--- Standard $10,000 Shared 4-Asset Portfolios (1x Real Slippage) ---")
    eval_port("OLD 4-Asset (Classic XAU + WTI + BRT + JPY) 1x", [dp_xau_old, dp_wti, dp_brt, dp_jpy], 1.0, False)
    eval_port("NEW 4-Asset (Don24h XAU  + WTI + BRT + JPY) 1x", [dp_xau_d24, dp_wti, dp_brt, dp_jpy], 1.0, False)
    eval_port("NEW 4-Asset (Top1 XAU    + WTI + BRT + JPY) 1x", [dp_xau_top1, dp_wti, dp_brt, dp_jpy], 1.0, False)
    eval_port("NEW 5-Eng   (Don24+AW90 XAU+WTI+BRT+JPY)    1x", [dp_xau_dual, dp_wti, dp_brt, dp_jpy], 1.0, False)
    eval_port("NEW 4-Asset (Don24h XAU  + WTI + BRT + JPY) 2x", [dp_xau_d24, dp_wti, dp_brt, dp_jpy], 2.0, False)
    eval_port("NEW 5-Eng   (Don24+AW90 XAU+WTI+BRT+JPY)    2x", [dp_xau_dual, dp_wti, dp_brt, dp_jpy], 2.0, False)

    print("\n--- Cent $100 (10,000 USC, Sp=2.0x, $0 Comm, Swap-Free Gold) Portfolios ---")
    eval_port("Cent $100: Top1 Structural XAUc Solo", [dp_xauc_top1], 1.0, True)
    eval_port("Cent $100: Top1 Structural XAUc + USDJPYc", [dp_xauc_top1, dp_jpyc], 1.0, True)
    eval_port("Cent $100: Top1 XAUc (0.02 lot) + USDJPYc", [dp_xauc_top1_2x, dp_jpyc], 1.0, True)
    eval_port("Cent $100: Don24h+Tilt2x XAUc + USDJPYc", [dp_xauc_d24_tilt, dp_jpyc], 1.0, True)
    eval_port("Cent $100: Dual(Don24+UNI) XAUc + USDJPYc", [dp_xauc_dual, dp_jpyc], 1.0, True)

    out_path = os.path.join(RESULTS_DIR, "stage13_suite_results.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved Stage 13 results to {out_path} in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
