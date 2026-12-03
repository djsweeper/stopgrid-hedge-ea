import ctypes
import json
import os
import time

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
LIB_PATH = os.path.join(BASE_DIR, "libstage15b.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")

MAX_ENGINES = 12


class PortEngSpec(ctypes.Structure):
    _fields_ = [
        ("asset_slot", ctypes.c_int32),
        ("anchor_mode", ctypes.c_int32),        # 0=Classic ATR, 1=Don24h, 2=Don36h, 3=Don48h, 4=Don72h
        ("step_from_channel", ctypes.c_int32),
        ("first_half", ctypes.c_int32),
        ("tilt_mode", ctypes.c_int32),          # 0=Off, 1=EMA20
        ("is_jpy_quote", ctypes.c_int32),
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
    ]


class PortConfig(ctypes.Structure):
    _fields_ = [
        ("n_engines", ctypes.c_int32),
        ("session_start_h", ctypes.c_int32),
        ("session_end_h", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
        ("start_ts", ctypes.c_int64),
        ("initial_balance", ctypes.c_double),
        ("leverage", ctypes.c_double),
        ("stopout_level", ctypes.c_double),
        ("max_spread_mult", ctypes.c_double),
        ("max_h1_d1_ratio", ctypes.c_double),
        ("comp_unit_usd", ctypes.c_double),
        ("max_comp_mult", ctypes.c_double),
        ("heat_shield_dd_pct", ctypes.c_double),
        ("skim_pct", ctypes.c_double),
        ("eng", PortEngSpec * MAX_ENGINES),
    ]


class PortResult(ctypes.Structure):
    _fields_ = [
        ("blown", ctypes.c_int32),
        ("rounds_closed", ctypes.c_int32),
        ("heat_triggers", ctypes.c_int32),
        ("skim_events", ctypes.c_int32),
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
    ]


def mk_spec(**kw):
    d = dict(
        asset_slot=0, anchor_mode=0, step_from_channel=0, first_half=1, tilt_mode=0, is_jpy_quote=0,
        base_lot=0.01, step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60, tilt_lot_mult=2.0,
        contract_size=100.0, min_step_floor=1.0, slippage_entry=0.25, slippage_close=0.12,
        comm_per_lot=7.0, swap_long_annual=0.045, swap_short_annual=0.005,
    )
    d.update(kw)
    return PortEngSpec(**d)


EMPTY_SPEC = mk_spec()


class TrueM1PortfolioEngine:
    def __init__(self):
        self.lib = ctypes.CDLL(LIB_PATH)
        self.lib.load_asset_s15b.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double]
        self.lib.load_asset_s15b.restype = ctypes.c_int
        self.lib.run_true_m1_portfolio.argtypes = [ctypes.POINTER(PortConfig), ctypes.POINTER(PortResult)]

    def load_asset(self, slot, bin_path, spread_mult=1.0):
        rc = self.lib.load_asset_s15b(int(slot), bin_path.encode("utf-8"), float(spread_mult))
        if rc != 0:
            raise RuntimeError(f"load_asset_s15b slot={slot} failed rc={rc}")

    def run(self, engines, **kw):
        assert 1 <= len(engines) <= MAX_ENGINES
        arr = (PortEngSpec * MAX_ENGINES)(*(list(engines) + [EMPTY_SPEC] * (MAX_ENGINES - len(engines))))
        d = dict(
            n_engines=len(engines),
            session_start_h=1,
            session_end_h=20,
            _pad=0,
            start_ts=1480291200,  # 2016-11-28 00:00 UTC
            initial_balance=10000.0,
            leverage=500.0,
            stopout_level=0.50,
            max_spread_mult=2.0,
            max_h1_d1_ratio=0.25,
            comp_unit_usd=0.0,
            max_comp_mult=25.0,
            heat_shield_dd_pct=0.0,
            skim_pct=0.0,
            eng=arr,
        )
        d.update(kw)
        cfg = PortConfig(**d)
        res = PortResult()
        self.lib.run_true_m1_portfolio(ctypes.byref(cfg), ctypes.byref(res))
        return {k: getattr(res, k) for k, _ in PortResult._fields_}


def scale_engines(engines, lot_scale):
    out = []
    for e in engines:
        d = {f[0]: getattr(e, f[0]) for f in PortEngSpec._fields_}
        d["base_lot"] = round(d["base_lot"] * lot_scale, 2)
        out.append(PortEngSpec(**d))
    return out


def main():
    t0 = time.time()
    eng = TrueM1PortfolioEngine()

    print("Loading assets into True M1 Synchronized Multi-Asset Engine (libstage15b.so)...", flush=True)
    # Slot 0: XAUUSD, Slot 1: LIGHTCMDUSD (WTI), Slot 2: BRENTCMDUSD, Slot 3: USDJPY
    # Slot 4: EURUSD, Slot 5: GBPUSD, Slot 6: USDCAD, Slot 7: USDCHF, Slot 8: NZDUSD
    asset_files = [
        (0, os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"), 1.0),
        (1, os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"), 1.0),
        (2, os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"), 1.0),
        (3, os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"), 1.0),
        (4, os.path.join(CROSS_DIR, "EURUSD_m1_prepped.bin"), 1.0),
        (5, os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin"), 1.0),
        (6, os.path.join(CROSS_DIR, "USDCAD_m1_prepped.bin"), 1.0),
        (7, os.path.join(CROSS_DIR, "NZDUSD_m1_prepped.bin"), 1.0),
    ]
    for slot, path, spm in asset_files:
        eng.load_asset(slot, path, spm)
    print(f"Loaded {len(asset_files)} assets in {time.time()-t0:.1f}s!\n", flush=True)

    # Core Engine Specs (1x Standard $10,000, 1x Real Slippage, $7/lot Comm + Swap)
    e_xau_d24 = mk_spec(asset_slot=0, anchor_mode=1, step_from_channel=1, first_half=1, tilt_mode=0, base_lot=0.01)
    e_xau_d48t = mk_spec(asset_slot=0, anchor_mode=3, step_from_channel=1, first_half=1, tilt_mode=1, tilt_lot_mult=2.0, base_lot=0.01)
    e_xau_aw90 = mk_spec(asset_slot=0, anchor_mode=0, step_from_channel=0, first_half=1, step_val=0.90, base_lot=0.01)
    e_wti = mk_spec(
        asset_slot=1, anchor_mode=0, step_from_channel=0, first_half=1,
        step_val=0.90, step_mult=1.0, lot_mult=2.5, target_val=1.10, base_lot=0.01,
        contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025,
        swap_long_annual=0.04, swap_short_annual=0.01,
    )
    e_brt = mk_spec(
        asset_slot=2, anchor_mode=0, step_from_channel=0, first_half=0,
        step_val=0.90, step_mult=1.2, lot_mult=2.5, target_val=0.60, base_lot=0.01,
        contract_size=1000.0, min_step_floor=0.20, slippage_entry=0.05, slippage_close=0.025,
        swap_long_annual=0.04, swap_short_annual=0.01,
    )
    e_jpy = mk_spec(
        asset_slot=3, anchor_mode=0, step_from_channel=0, first_half=0, is_jpy_quote=1,
        step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03,
        contract_size=100000.0, min_step_floor=0.05, slippage_entry=0.02, slippage_close=0.01,
        swap_long_annual=0.02, swap_short_annual=0.02,
    )
    # 15A 20/20 Donchian FX Survivors
    e_gbp_d48 = mk_spec(
        asset_slot=5, anchor_mode=3, step_from_channel=1, first_half=1,
        step_val=0.90, step_mult=1.0, lot_mult=2.5, target_val=0.60, base_lot=0.03,
        contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00020, slippage_close=0.00010,
        swap_long_annual=0.02, swap_short_annual=0.02,
    )
    e_nzd_d48 = mk_spec(
        asset_slot=7, anchor_mode=3, step_from_channel=1, first_half=1,
        step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60, base_lot=0.04,
        contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00018, slippage_close=0.00009,
        swap_long_annual=0.02, swap_short_annual=0.02,
    )
    e_nzd_d48t = mk_spec(
        asset_slot=7, anchor_mode=3, step_from_channel=1, first_half=1, tilt_mode=1, tilt_lot_mult=2.0,
        step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60, base_lot=0.04,
        contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00018, slippage_close=0.00009,
        swap_long_annual=0.02, swap_short_annual=0.02,
    )
    e_eur_d48 = mk_spec(
        asset_slot=4, anchor_mode=3, step_from_channel=1, first_half=1,
        step_val=0.90, step_mult=1.0, lot_mult=2.0, target_val=0.60, base_lot=0.03,
        contract_size=100000.0, min_step_floor=0.0005, slippage_entry=0.00015, slippage_close=0.00008,
        swap_long_annual=0.02, swap_short_annual=0.02,
    )

    P5 = [e_xau_d24, e_xau_d48t, e_wti, e_brt, e_jpy]
    P6 = [e_xau_d24, e_xau_d48t, e_xau_aw90, e_wti, e_brt, e_jpy]
    P8_SUPER = [e_xau_d24, e_xau_d48t, e_xau_aw90, e_wti, e_brt, e_jpy, e_gbp_d48, e_nzd_d48]
    P9_SUPER = [e_xau_d24, e_xau_d48t, e_xau_aw90, e_wti, e_brt, e_jpy, e_gbp_d48, e_nzd_d48t, e_eur_d48]
    P5_FX_NO_OIL = [e_xau_d24, e_xau_d48t, e_jpy, e_gbp_d48, e_nzd_d48]

    tests = [
        # --- TEST 1: CLOSING THE AUDIT CAVEAT (TRUE M1 INTRADAY vs DAILY ESTIMATE) ---
        ("T1_Static", "5-Eng (Don24+48T2+WTI+BRT+JPY) Static 1x", P5, {}),
        ("T1_Static", "5-Eng (Don24+48T2+WTI+BRT+JPY) Static 2x", scale_engines(P5, 2.0), {}),
        ("T1_Static", "6-Eng (+AW90) Static 1x", P6, {}),
        ("T1_Static", "6-Eng (+AW90) Static 2x", scale_engines(P6, 2.0), {}),
        ("T1_Static", "8-Eng SUPER (+GBP+NZD Don48) Static 1x", P8_SUPER, {}),
        ("T1_Static", "9-Eng SUPER (+GBP+NZDT2+EUR) Static 1x", P9_SUPER, {}),
        ("T1_Static", "5-Eng FX-Only (XAU+JPY+GBP+NZD) Static 1x", P5_FX_NO_OIL, {}),

        # --- TEST 2: TRUE DISCRETE 0.01-LOT PURE EQUITY COMPOUNDING ---
        ("T2_Comp", "5-Eng Comp 1.0x ($10,000/unit)", P5, {"comp_unit_usd": 10000.0}),
        ("T2_Comp", "5-Eng Comp 1.5x ($6,667/unit)", P5, {"comp_unit_usd": 6667.0}),
        ("T2_Comp", "5-Eng Comp 2.0x ($5,000/unit)", P5, {"comp_unit_usd": 5000.0}),
        ("T2_Comp", "6-Eng Comp 1.0x ($10,000/unit)", P6, {"comp_unit_usd": 10000.0}),
        ("T2_Comp", "6-Eng Comp 1.5x ($6,667/unit)", P6, {"comp_unit_usd": 6667.0}),
        ("T2_Comp", "6-Eng Comp 2.0x ($5,000/unit)", P6, {"comp_unit_usd": 5000.0}),
        ("T2_Comp", "8-Eng SUPER Comp 1.5x ($6,667/unit)", P8_SUPER, {"comp_unit_usd": 6667.0}),
        ("T2_Comp", "5-Eng FX-Only Comp 1.5x ($6,667/unit)", P5_FX_NO_OIL, {"comp_unit_usd": 6667.0}),

        # --- TEST 3: CROSS-ASSET HEAT SHIELD (PAUSE NEW ROUNDS WHEN LIVE DD >= X%) ---
        ("T3_Heat", "6-Eng Static 1x + HeatShield 10%", P6, {"heat_shield_dd_pct": 10.0}),
        ("T3_Heat", "6-Eng Static 1x + HeatShield 15%", P6, {"heat_shield_dd_pct": 15.0}),
        ("T3_Heat", "6-Eng Comp 1.5x + HeatShield 15%", P6, {"comp_unit_usd": 6667.0, "heat_shield_dd_pct": 15.0}),
        ("T3_Heat", "6-Eng Comp 1.5x + HeatShield 20%", P6, {"comp_unit_usd": 6667.0, "heat_shield_dd_pct": 20.0}),
        ("T3_Heat", "6-Eng Comp 2.0x + HeatShield 15%", P6, {"comp_unit_usd": 5000.0, "heat_shield_dd_pct": 15.0}),
        ("T3_Heat", "6-Eng Comp 2.0x + HeatShield 20%", P6, {"comp_unit_usd": 5000.0, "heat_shield_dd_pct": 20.0}),

        # --- TEST 4: QUARTERLY PROFIT VAULT / SKIMMING (BANK 30%/50% EVERY 90 DAYS) ---
        ("T4_Vault", "6-Eng Comp 1.5x + Vault 30% (90d)", P6, {"comp_unit_usd": 6667.0, "skim_pct": 0.30}),
        ("T4_Vault", "6-Eng Comp 1.5x + Vault 50% (90d)", P6, {"comp_unit_usd": 6667.0, "skim_pct": 0.50}),
        ("T4_Vault", "6-Eng Comp 2.0x + Vault 30% (90d)", P6, {"comp_unit_usd": 5000.0, "skim_pct": 0.30}),
        ("T4_Vault", "6-Eng Comp 2.0x + Vault 50% (90d)", P6, {"comp_unit_usd": 5000.0, "skim_pct": 0.50}),
        ("T4_Vault", "6-Eng Comp 2.0x + Heat20% + Vault 30%", P6, {"comp_unit_usd": 5000.0, "heat_shield_dd_pct": 20.0, "skim_pct": 0.30}),
        ("T4_Vault", "5-Eng Comp 2.0x + Vault 30% (90d)", P5, {"comp_unit_usd": 5000.0, "skim_pct": 0.30}),
    ]

    results = []
    cur_grp = None
    for grp, label, engs, kw in tests:
        if grp != cur_grp:
            cur_grp = grp
            print(f"\n====================================================================================================================")
            print(f"GROUP: {grp}")
            print(f"====================================================================================================================", flush=True)
        ts = time.time()
        r = eng.run(engs, **kw)
        dt = time.time() - ts
        st_str = "BLOWN" if r["blown"] else "OK   "
        print(
            f"{label:44s} | {st_str} | Live=${r['final_live_equity']:9.0f} Vault=${r['vault_banked_usd']:8.0f} Tot=${r['total_wealth_usd']:9.0f} | "
            f"CAGR={r['cagr_total_pct']:+6.2f}% | M1DD={r['m1_max_dd_pct']:5.1f}% (DayDD={r['daily_max_dd_pct']:4.1f}%) | "
            f"Cal={r['calmar_m1']:5.2f} Sh={r['daily_sharpe']:4.2f} | Heat={r['heat_triggers']:2d} Skim={r['skim_events']:2d} MaxMrg=${r['max_margin_used']:5.0f} ({dt:.1f}s)",
            flush=True,
        )
        results.append({"group": grp, "label": label, **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}})

    out_path = os.path.join(RESULTS_DIR, "stage15b_true_m1_results.json")
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved True M1 Intraday Portfolio results to {out_path} in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
