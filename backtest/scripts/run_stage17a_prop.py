import ctypes
import json
import os
import time
import numpy as np

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
LIB_PATH = os.path.join(BASE_DIR, "libstage17a.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


class PropStratCfg(ctypes.Structure):
    _fields_ = [
        ("asset_slot", ctypes.c_int32),
        ("strat_type", ctypes.c_int32),       # 0=LonORB, 1=NyORB, 2=MR, 3=CTA
        ("use_trend_filter", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
        ("risk_pct", ctypes.c_double),
        ("param1", ctypes.c_double),
        ("param2", ctypes.c_double),
        ("param3", ctypes.c_double),
    ]


class PropStratRes(ctypes.Structure):
    _fields_ = [
        ("n_trades", ctypes.c_int32),
        ("n_wins", ctypes.c_int32),
        ("final_eq", ctypes.c_double),
        ("cagr_pct", ctypes.c_double),
        ("max_dd_pct", ctypes.c_double),
        ("max_daily_dd_pct", ctypes.c_double),
        ("calmar", ctypes.c_double),
        ("sharpe", ctypes.c_double),
        ("profit_factor", ctypes.c_double),
    ]


class PropPortResult(ctypes.Structure):
    _fields_ = [
        ("outcome", ctypes.c_int32),        # 1=PASS, 2=FAIL_DAILY, 3=FAIL_TOTAL, 0=TIMEOUT
        ("days_used", ctypes.c_int32),
        ("n_trades", ctypes.c_int32),
        ("final_eq", ctypes.c_double),
        ("max_dd_pct", ctypes.c_double),
        ("max_day_dd_pct", ctypes.c_double),
    ]


def main():
    t0 = time.time()
    lib = ctypes.CDLL(LIB_PATH)
    lib.load_prop_asset.argtypes = [
        ctypes.c_int, ctypes.c_char_p, ctypes.c_double, ctypes.c_int, ctypes.c_double,
        ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ]
    lib.load_prop_asset.restype = ctypes.c_int
    lib.run_prop_scan_batch.argtypes = [ctypes.POINTER(PropStratCfg), ctypes.POINTER(PropStratRes), ctypes.c_int32]
    lib.run_prop_portfolio_mc.argtypes = [
        ctypes.POINTER(PropStratCfg), ctypes.c_int32,
        ctypes.POINTER(ctypes.c_int64), ctypes.c_int32,
        ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
        ctypes.POINTER(PropPortResult),
    ]

    # Load all 10 tradable assets + DXY (slot 10!) with 1x REAL slippage + $7/lot Comm + Swap!
    ASSETS = [
        (0, "XAUUSD",       os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"),         100.0,    0, 1.0,    0.25,    0.12,    7.0, 0.045, 0.005),
        (1, "LIGHTCMDUSD",  os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"),          1000.0,    0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
        (2, "BRENTCMDUSD",  os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"),          1000.0,    0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
        (3, "USDJPY",       os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"),             100000.0,    1, 0.05,   0.02,    0.01,    7.0, 0.02,  0.02),
        (4, "EURUSD",       os.path.join(CROSS_DIR, "EURUSD_m1_prepped.bin"),             100000.0,    0, 0.0005, 0.00015, 0.00008, 7.0, 0.02,  0.02),
        (5, "GBPUSD",       os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin"),             100000.0,    0, 0.0005, 0.00020, 0.00010, 7.0, 0.02,  0.02),
        (6, "AUDUSD",       os.path.join(CROSS_DIR, "AUDUSD_m1_prepped.bin"),             100000.0,    0, 0.0005, 0.00015, 0.00008, 7.0, 0.02,  0.02),
        (7, "USDCAD",       os.path.join(CROSS_DIR, "USDCAD_m1_prepped.bin"),             100000.0,    0, 0.0005, 0.00015, 0.00008, 7.0, 0.02,  0.02),
        (8, "USDCHF",       os.path.join(CROSS_DIR, "USDCHF_m1_prepped.bin"),             100000.0,    0, 0.0005, 0.00015, 0.00008, 7.0, 0.02,  0.02),
        (9, "NZDUSD",       os.path.join(CROSS_DIR, "NZDUSD_m1_prepped.bin"),             100000.0,    0, 0.0005, 0.00018, 0.00009, 7.0, 0.02,  0.02),
        (10, "DOLLARIDXUSD", os.path.join(CROSS_DIR, "DOLLARIDXUSD_m1_prepped.bin"),        1000.0,    0, 0.05,   0.03,    0.015,   7.0, 0.02,  0.02),
    ]
    print("Loading all 11 assets into Stage 17A Prop-Native Engine...", flush=True)
    for slot, sym, path, cs, jpy, ms, se, sc, cm, swl, sws in ASSETS:
        rc = lib.load_prop_asset(slot, path.encode("utf-8"), cs, jpy, ms, se, sc, cm, swl, sws)
        if rc != 0:
            raise RuntimeError(f"Failed loading {sym} rc={rc}")
    print(f"Loaded 11 assets in {time.time()-t0:.1f}s!\n", flush=True)

    # =========================================================================
    # PART 1: SCAN ALL 3 ZERO-MARTINGALE HARD-SL ALPHA FAMILIES ACROSS 11 ASSETS
    # =========================================================================
    print("================================================================================================================")
    print("STAGE 17A PART 1: ZERO-MARTINGALE HARD-SL ALPHA SCAN ACROSS ALL 11 ASSETS (1x REAL SLIPPAGE + $7 COMM + SWAP)")
    print("================================================================================================================", flush=True)

    templates = [
        # (name, strat_type, trend_filt, p1, p2, p3)
        ("LonORB_RR2.0",     0, 0, 0.4, 1.0, 2.0),
        ("LonORB_EOD",       0, 0, 0.4, 1.0, 0.0),
        ("LonORB_Trend_EOD", 0, 1, 0.4, 1.0, 0.0),
        ("NyORB_RR2.0",      1, 0, 0.4, 1.0, 2.0),
        ("NyORB_EOD",        1, 0, 0.4, 1.0, 0.0),
        ("NyORB_Trend_EOD",  1, 1, 0.4, 1.0, 0.0),
        ("MR_Fade_2.0ATR",   2, 0, 2.0, 1.5, 0.0),
        ("MR_Fade_2.5ATR",   2, 0, 2.5, 1.5, 1.5),
        ("MR_TrendFade_2.0", 2, 1, 2.0, 1.5, 0.0),
        ("CTA_5D_Trail2.0",  3, 0, 5.0, 2.0, 0.0),
        ("CTA_10D_Trail2.5", 3, 0, 10.0, 2.5, 0.0),
        ("CTA_20D_Trail3.0", 3, 0, 20.0, 3.0, 0.0),
        ("CTA_20D_Trend3.0", 3, 1, 20.0, 3.0, 0.0),
    ]

    cfgs = []
    meta = []
    for slot, sym, *_ in ASSETS:
        for tname, stype, tf, p1, p2, p3 in templates:
            cfgs.append(PropStratCfg(slot, stype, tf, 0, 0.005, p1, p2, p3))
            meta.append((slot, sym, tname, stype, tf, p1, p2, p3))

    n_all = len(cfgs)
    ac = (PropStratCfg * n_all)(*cfgs)
    ar = (PropStratRes * n_all)()
    lib.run_prop_scan_batch(ac, ar, n_all)

    scan_rows = []
    by_strat = {t[0]: [] for t in templates}
    for i in range(n_all):
        slot, sym, tname, stype, tf, p1, p2, p3 = meta[i]
        r = ar[i]
        row = dict(
            slot=slot, sym=sym, strat=tname, stype=stype, tf=tf, p1=p1, p2=p2, p3=p3,
            trades=r.n_trades, wr=round(100.0 * r.n_wins / max(1, r.n_trades), 1),
            cagr=round(r.cagr_pct, 2), dd=round(r.max_dd_pct, 1), day_dd=round(r.max_daily_dd_pct, 2),
            cal=round(r.calmar, 2), sh=round(r.sharpe, 2), pf=round(r.profit_factor, 2),
        )
        scan_rows.append(row)
        by_strat[tname].append(row)

    print("--- Strategy Family Aggregate Summary (across all 11 assets, 0.5% risk/trade) ---")
    for tname, rows in by_strat.items():
        pos_cnt = sum(1 for x in rows if x["cagr"] > 0)
        avg_sh = float(np.mean([x["sh"] for x in rows]))
        avg_pf = float(np.mean([x["pf"] for x in rows]))
        best = max(rows, key=lambda x: x["sh"])
        print(f"  {tname:18s} | PosAssets={pos_cnt:2d}/11 | AvgSh={avg_sh:+.2f} AvgPF={avg_pf:.2f} | Best: {best['sym']:12s} (CAGR={best['cagr']:+.2f}% DD={best['dd']:4.1f}% Sh={best['sh']:.2f} PF={best['pf']:.2f} N={best['trades']})", flush=True)

    # Top individual (Asset, Alpha) winners sorted by Sharpe
    top_winners = sorted([x for x in scan_rows if x["trades"] >= 80 and x["sh"] > 0.25], key=lambda x: -x["sh"])
    print(f"\n--- Top Prop-Native (Asset, Alpha) Winners (N>=80, Sharpe>0.25): {len(top_winners)} found ---")
    for w in top_winners[:25]:
        print(f"  {w['sym']:12s} | {w['strat']:18s} | CAGR={w['cagr']:+5.2f}% | DD={w['dd']:4.1f}% (Day={w['day_dd']:4.2f}%) | Cal={w['cal']:4.2f} Sh={w['sh']:4.2f} PF={w['pf']:.2f} WR={w['wr']:4.1f}% N={w['trades']:4d}", flush=True)

    # =========================================================================
    # PART 2: TRUE SYNCHRONIZED M1 MULTI-ASSET FTMO 1,000-START PROP SIMULATOR!
    # =========================================================================
    print("\n================================================================================================================")
    print("STAGE 17A PART 2: 500-START SYNCHRONIZED M1 FTMO PROP SIMULATOR ($100k | +10% Ph1 / +5% Ph2 | -5% Day | -10% Tot)")
    print("================================================================================================================", flush=True)

    # 500 evenly spread start timestamps from 2018-01-15 to 2025-11-15 (all 11 assets active, >=180-365d runway)
    t_min = 1515974400  # 2018-01-15
    t_max = 1747267200  # 2025-05-15 (so full 1-year runway exists for XAUUSD through Jun 2026!)
    rng = np.random.default_rng(42)
    starts = np.linspace(t_min, t_max, 500, dtype=np.int64) + rng.integers(-43200, 43200, size=500, dtype=np.int64)
    starts_c = (ctypes.c_int64 * len(starts))(*starts)

    # Build candidate Prop-Native Multi-Asset Portfolios (ZERO Martingale, Hard SL on every order!)
    def make_port_from_list(rows_list, risk_pct):
        return [PropStratCfg(x["slot"], x["stype"], x["tf"], 0, risk_pct, x["p1"], x["p2"], x["p3"]) for x in rows_list]

    # Portfolio A: Pure 10-Asset CTA-20D Trend (Trail 3.0 ATR) — classic institutional Diversified Trend (no overfitting!)
    p_cta20_10a = [PropStratCfg(s, 3, 0, 0, 0.005, 20.0, 3.0, 0.0) for s in range(10)]
    p_cta20_10a_hi = [PropStratCfg(s, 3, 0, 0, 0.010, 20.0, 3.0, 0.0) for s in range(10)]
    # Portfolio B: Multi-Horizon CTA (5D + 10D + 20D) on top 6 macro assets (XAU, WTI, BRENT, USDJPY, EURUSD, DXY)
    p_mcta = (
        [PropStratCfg(s, 3, 0, 0, 0.004, 5.0, 2.0, 0.0) for s in [0, 1, 2, 3, 4, 10]] +
        [PropStratCfg(s, 3, 0, 0, 0.004, 10.0, 2.5, 0.0) for s in [0, 1, 2, 3, 4, 10]] +
        [PropStratCfg(s, 3, 0, 0, 0.005, 20.0, 3.0, 0.0) for s in [0, 1, 2, 3, 4, 10]]
    )
    # Portfolio C: Pure Intraday ORB (Zero Overnight Gap!) across top assets (LonORB + NyORB Trend EOD)
    p_orb_all = (
        [PropStratCfg(s, 0, 1, 0, 0.005, 0.4, 1.0, 0.0) for s in [0, 1, 2, 3, 4, 5]] +
        [PropStratCfg(s, 1, 1, 0, 0.005, 0.4, 1.0, 0.0) for s in [0, 1, 2, 3, 4, 5]]
    )
    # Portfolio D: Data-Selected Top Prop-Native Blend (distinct asset+family winners with Sh >= 0.30, max 12 engines)
    seen_af = set()
    top_diverse = []
    for w in top_winners:
        key = (w["slot"], w["stype"])
        if key not in seen_af and len(top_diverse) < 12:
            seen_af.add(key)
            top_diverse.append(w)
    p_top_05 = make_port_from_list(top_diverse, 0.005)
    p_top_08 = make_port_from_list(top_diverse, 0.008)
    p_top_10 = make_port_from_list(top_diverse, 0.010)

    prop_eval_list = [
        ("Ph1(+10%, 90d)  CTA-20D 10-Asset (0.5%)",         p_cta20_10a,    10.0, 90.0),
        ("Ph1(+10%, 180d) CTA-20D 10-Asset (0.5%)",         p_cta20_10a,    10.0, 180.0),
        ("Ph1(+10%, 365d) CTA-20D 10-Asset (0.5%)",         p_cta20_10a,    10.0, 365.0),
        ("Ph1(+10%, 180d) CTA-20D 10-Asset (1.0%)",         p_cta20_10a_hi, 10.0, 180.0),
        ("Ph1(+10%, 365d) CTA-20D 10-Asset (1.0%)",         p_cta20_10a_hi, 10.0, 365.0),
        ("Ph1(+10%, 180d) Multi-CTA 5/10/20D (6-Asset)",    p_mcta,         10.0, 180.0),
        ("Ph1(+10%, 365d) Multi-CTA 5/10/20D (6-Asset)",    p_mcta,         10.0, 365.0),
        ("Ph1(+10%, 180d) Intraday ORB 6-Asset (NoGap)",    p_orb_all,      10.0, 180.0),
        ("Ph1(+10%, 90d)  Top-Diverse Blend (0.8%/trade)",  p_top_08,       10.0, 90.0),
        ("Ph1(+10%, 180d) Top-Diverse Blend (0.5%/trade)",  p_top_05,       10.0, 180.0),
        ("Ph1(+10%, 180d) Top-Diverse Blend (0.8%/trade)",  p_top_08,       10.0, 180.0),
        ("Ph1(+10%, 365d) Top-Diverse Blend (0.8%/trade)",  p_top_08,       10.0, 365.0),
        ("Ph1(+10%, 180d) Top-Diverse Blend (1.0%/trade)",  p_top_10,       10.0, 180.0),
        ("Ph2(+5%,  180d) CTA-20D 10-Asset (1.0%)",         p_cta20_10a_hi,  5.0, 180.0),
        ("Ph2(+5%,  180d) Top-Diverse Blend (0.8%/trade)",  p_top_08,        5.0, 180.0),
    ]

    mc_rows = []
    for lbl, slist, tgt, mdays in prop_eval_list:
        if not slist:
            continue
        ns = len(slist)
        sc_arr = (PropStratCfg * ns)(*slist)
        out_arr = (PropPortResult * len(starts))()
        lib.run_prop_portfolio_mc(sc_arr, ns, starts_c, len(starts), tgt, 5.0, 10.0, 2.5, mdays, out_arr)
        n_pass = sum(1 for r in out_arr if r.outcome == 1)
        n_fd = sum(1 for r in out_arr if r.outcome == 2)
        n_ft = sum(1 for r in out_arr if r.outcome == 3)
        n_to = sum(1 for r in out_arr if r.outcome == 0)
        pdays = [r.days_used for r in out_arr if r.outcome == 1]
        med_d = int(np.median(pdays)) if pdays else 0
        p_pct = 100.0 * n_pass / len(starts)
        fd_pct = 100.0 * n_fd / len(starts)
        ft_pct = 100.0 * n_ft / len(starts)
        to_pct = 100.0 * n_to / len(starts)
        ev_pass = 100.0 * n_pass / max(1, n_pass + n_fd + n_ft)
        print(f"{lbl:48s} | PASS={p_pct:5.1f}% | FailDay={fd_pct:4.1f}% FailTot={ft_pct:4.1f}% TO={to_pct:4.1f}% | EvPass={ev_pass:5.1f}% | MedDays={med_d:3d}d", flush=True)
        mc_rows.append(dict(
            label=lbl, n_eng=ns, tgt=tgt, max_days=mdays,
            pass_pct=round(p_pct, 1), fail_day_pct=round(fd_pct, 1), fail_tot_pct=round(ft_pct, 1),
            to_pct=round(to_pct, 1), eventual_pass_pct=round(ev_pass, 1), med_pass_days=med_d,
        ))

    out_path = os.path.join(RESULTS_DIR, "stage17a_prop_native_results.json")
    with open(out_path, "w") as f:
        json.dump({"scan_top": top_winners[:40], "top_diverse_blend": top_diverse, "prop_mc": mc_rows}, f, indent=2)
    print(f"\nSaved Stage 17A Prop-Native results to {out_path} in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
