import ctypes
import json
import os
import struct
import time
import numpy as np
import pandas as pd

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
LIB_PATH = os.path.join(BASE_DIR, "libstage21.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


class TurtleCfg21(ctypes.Structure):
    _fields_ = [
        ("n_assets", ctypes.c_int32), ("don_days", ctypes.c_int32), ("pyr_max", ctypes.c_int32), ("prop_mode", ctypes.c_int32),
        ("start_ts", ctypes.c_int64),
        ("risk_pct", ctypes.c_double), ("trail_atr", ctypes.c_double), ("pyr_step_atr", ctypes.c_double),
        ("pyr_scale", ctypes.c_double), ("prop_tgt_pct", ctypes.c_double), ("max_days", ctypes.c_double),
    ]


class TurtleRes21(ctypes.Structure):
    _fields_ = [
        ("outcome", ctypes.c_int32), ("days_used", ctypes.c_int32), ("trades", ctypes.c_int32), ("pyr_adds", ctypes.c_int32),
        ("final_eq", ctypes.c_double), ("cagr", ctypes.c_double), ("max_dd", ctypes.c_double),
        ("calmar", ctypes.c_double), ("sharpe", ctypes.c_double), ("pf", ctypes.c_double),
    ]


class PairCfg21(ctypes.Structure):
    _fields_ = [
        ("lookback_days", ctypes.c_int32), ("max_hold_days", ctypes.c_int32),
        ("z_entry", ctypes.c_double), ("z_exit", ctypes.c_double), ("z_stop", ctypes.c_double), ("lot_each", ctypes.c_double),
    ]


class PairRes21(ctypes.Structure):
    _fields_ = [
        ("trades", ctypes.c_int32), ("wins", ctypes.c_int32),
        ("final_eq", ctypes.c_double), ("cagr", ctypes.c_double), ("max_dd", ctypes.c_double),
        ("calmar", ctypes.c_double), ("sharpe", ctypes.c_double), ("pf", ctypes.c_double),
        ("tot_comm", ctypes.c_double), ("tot_swap", ctypes.c_double),
    ]


def read_daily_and_hourly_from_bin(path):
    """Fast vectorized numpy reader for our exact prepped M1 .bin layout."""
    with open(path, "rb") as f:
        hdr = np.frombuffer(f.read(24), dtype=np.int64)
        n = int(hdr[0])
        ts = np.fromfile(f, dtype=np.int64, count=n)
        day_idx = np.fromfile(f, dtype=np.int32, count=n)
        f.seek(n * 4, 1)  # skip is_rollover
        bo = np.fromfile(f, dtype=np.float64, count=n)
        f.seek(n * 8 * 2, 1)  # skip bh, bl
        bc = np.fromfile(f, dtype=np.float64, count=n)
        ao = np.fromfile(f, dtype=np.float64, count=n)
        f.seek(n * 8 * 2, 1)  # skip ah, al
        ac = np.fromfile(f, dtype=np.float64, count=n)
        atr_d1 = np.fromfile(f, dtype=np.float64, count=n)

    mid_c = 0.5 * (bc + ac)
    mid_o = 0.5 * (bo + ao)
    sp = ac - bc
    med_sp = float(np.median(sp[::60]))

    # Extract daily last bar (strictly aligned by UTC date)
    chg = np.flatnonzero(np.diff(day_idx) != 0)
    end_idx = np.append(chg, n - 1)
    dts = pd.to_datetime(ts[end_idx], unit="s", utc=True).normalize()
    df_d = pd.DataFrame({"close": mid_c[end_idx], "atr": atr_d1[end_idx]}, index=dts)
    df_d = df_d[~df_d.index.duplicated(keep="last")]

    # Extract hourly open->close mid return (strictly by UTC hour!)
    hb = ts // 3600
    h_chg = np.flatnonzero(np.diff(hb) != 0)
    h_starts = np.insert(h_chg + 1, 0, 0)
    h_ends = np.append(h_chg, n - 1)
    h_utc = ((ts[h_starts] % 86400) // 3600).astype(np.int32)
    h_ret = (mid_c[h_ends] - mid_o[h_starts]) / np.maximum(mid_o[h_starts], 1e-9)
    h_net_long = (bc[h_ends] - ao[h_starts]) / np.maximum(ao[h_starts], 1e-9)
    h_net_short = (bo[h_starts] - ac[h_ends]) / np.maximum(bo[h_starts], 1e-9)

    return df_d, med_sp, h_utc, h_ret, h_net_long, h_net_short


def main():
    t0 = time.time()
    lib = ctypes.CDLL(LIB_PATH)
    lib.load_s21.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double, ctypes.c_int, ctypes.c_double,
                             ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double]
    lib.run_turtle_batch.argtypes = [ctypes.POINTER(TurtleCfg21), ctypes.POINTER(TurtleRes21), ctypes.c_int32]
    lib.run_pair_batch.argtypes = [ctypes.POINTER(PairCfg21), ctypes.POINTER(PairRes21), ctypes.c_int32]

    xau_p = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    wti_p = os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin")
    brt_p = os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin")
    jpy_p = os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin")

    print("Loading Comm-3 + USDJPY into Stage 21 Hedge-Fund C++ Engine...", flush=True)
    assert lib.load_s21(0, xau_p.encode(), 100.0, 0, 1.0, 0.25, 0.12, 7.0, 0.045, 0.005) == 0
    assert lib.load_s21(1, wti_p.encode(), 1000.0, 0, 0.20, 0.05, 0.025, 7.0, 0.04, 0.01) == 0
    assert lib.load_s21(2, brt_p.encode(), 1000.0, 0, 0.20, 0.05, 0.025, 7.0, 0.04, 0.01) == 0
    assert lib.load_s21(3, jpy_p.encode(), 100000.0, 1, 0.05, 0.02, 0.01, 7.0, 0.02, 0.02) == 0
    print(f"Loaded in {time.time()-t0:.1f}s!\n", flush=True)

    out = {"f1_turtle_full": [], "f1_turtle_ftmo": [], "f2_pair_wti_brent": [], "f3_xsmom": [], "f4_tom": [], "f4_hourly": {}}
    t_2018 = 1514764800

    # =========================================================================
    # FAMILY 1: TURTLE SYSTEM 2 (20D..80D) + ANTI-MARTINGALE PYRAMIDING!
    # =========================================================================
    print("========================================================================================================================")
    print("FAMILY 1: TURTLE SYSTEM 2 (20D..80D) + ANTI-MARTINGALE PYRAMIDING (Comm-3: XAU+WTI+BRENT, 2018-2026, 1x Real Slip)")
    print("========================================================================================================================", flush=True)

    t_specs = [
        ("Comm-3 20D Trail 3.0 | NoPyr (Baseline)",        3, 20, 1, 0.010, 3.0, 2.0, 0.5),
        ("Comm-3 40D Trail 3.0 | NoPyr",                   3, 40, 1, 0.010, 3.0, 2.0, 0.5),
        ("Comm-3 55D Trail 3.0 | NoPyr (Turtle Sys 2!)",   3, 55, 1, 0.010, 3.0, 2.0, 0.5),
        ("Comm-3 65D Trail 3.0 | NoPyr",                   3, 65, 1, 0.010, 3.0, 2.0, 0.5),
        ("Comm-3 80D Trail 3.0 | NoPyr",                   3, 80, 1, 0.010, 3.0, 2.0, 0.5),
        ("Comm-3 40D Trail 3.0 | Pyr2 (Step 1.5, 0.5x)",   3, 40, 2, 0.010, 3.0, 1.5, 0.5),
        ("Comm-3 40D Trail 3.0 | Pyr2 (Step 2.0, 1.0x)",   3, 40, 2, 0.010, 3.0, 2.0, 1.0),
        ("Comm-3 40D Trail 3.0 | Pyr3 (Step 1.5, 0.5x)",   3, 40, 3, 0.010, 3.0, 1.5, 0.5),
        ("Comm-3 55D Trail 3.0 | Pyr2 (Step 1.5, 0.5x)",   3, 55, 2, 0.010, 3.0, 1.5, 0.5),
        ("Comm-3 55D Trail 3.0 | Pyr2 (Step 2.0, 1.0x)",   3, 55, 2, 0.010, 3.0, 2.0, 1.0),
        ("Comm-3 55D Trail 3.0 | Pyr3 (Step 1.5, 0.5x)",   3, 55, 3, 0.010, 3.0, 1.5, 0.5),
        ("Comm-3 20D Trail 3.0 | Pyr2 (Step 2.0, 1.0x)",   3, 20, 2, 0.010, 3.0, 2.0, 1.0),
        ("Core-4 40D Trail 3.0 | NoPyr (+USDJPY)",         4, 40, 1, 0.010, 3.0, 2.0, 0.5),
        ("Core-4 55D Trail 3.0 | Pyr2 (Step 2.0, 1.0x)",   4, 55, 2, 0.010, 3.0, 2.0, 1.0),
    ]
    cfgs = [TurtleCfg21(na, d, pm, 0, t_2018, rk, tr, ps, psc, 10.0, 0.0) for _, na, d, pm, rk, tr, ps, psc in t_specs]
    ac = (TurtleCfg21 * len(cfgs))(*cfgs); ar = (TurtleRes21 * len(cfgs))()
    lib.run_turtle_batch(ac, ar, len(cfgs))
    for (lbl, *_), r in zip(t_specs, ar):
        print(f"  {lbl:48s} | CAGR={r.cagr:+5.2f}% | DD={r.max_dd:4.1f}% | Cal={r.calmar:4.2f} Sh={r.sharpe:4.2f} PF={r.pf:4.2f} | Tr={r.trades:3d} Pyr={r.pyr_adds:3d}", flush=True)
        out["f1_turtle_full"].append(dict(label=lbl, cagr=round(r.cagr,2), dd=round(r.max_dd,1), cal=round(r.calmar,2), sh=round(r.sharpe,2), pf=round(r.pf,2), trades=r.trades, pyr_adds=r.pyr_adds))

    # FTMO 300-Start Test on Top Turtle System 2 & Pyramiding Candidates!
    print("\n--- Family 1 FTMO $100k Prop Check (300 Random Starts, 365d Ph1 +10% & 180d Ph2 +5%) ---")
    rng = np.random.default_rng(42)
    starts = np.linspace(1515974400, 1747267200, 300, dtype=np.int64) + rng.integers(-43200, 43200, size=300)
    ftmo_specs = [
        ("Ph1(+10%) Comm-3 20D 1.5% NoPyr (Stage 18 King)",  3, 20, 1, 0.015, 3.0, 2.0, 1.0, 10.0, 365.0),
        ("Ph1(+10%) Comm-3 40D 1.5% NoPyr",                  3, 40, 1, 0.015, 3.0, 2.0, 1.0, 10.0, 365.0),
        ("Ph1(+10%) Comm-3 55D 1.5% NoPyr (Turtle Sys 2)",   3, 55, 1, 0.015, 3.0, 2.0, 1.0, 10.0, 365.0),
        ("Ph1(+10%) Comm-3 40D 1.5% + Pyr2 (2.0 ATR, 1.0x)", 3, 40, 2, 0.015, 3.0, 2.0, 1.0, 10.0, 365.0),
        ("Ph1(+10%) Comm-3 55D 1.5% + Pyr2 (2.0 ATR, 1.0x)", 3, 55, 2, 0.015, 3.0, 2.0, 1.0, 10.0, 365.0),
        ("Ph1(+10%) Comm-3 40D 1.2% + Pyr3 (1.5 ATR, 0.5x)", 3, 40, 3, 0.012, 3.0, 1.5, 0.5, 10.0, 365.0),
        ("Ph1(+10%) Comm-3 20D 1.2% + Pyr2 (2.0 ATR, 1.0x)", 3, 20, 2, 0.012, 3.0, 2.0, 1.0, 10.0, 365.0),
        ("Ph2(+5%)  Comm-3 40D 1.5% + Pyr2 (2.0 ATR, 1.0x)", 3, 40, 2, 0.015, 3.0, 2.0, 1.0,  5.0, 180.0),
        ("Ph2(+5%)  Comm-3 55D 1.5% NoPyr (Turtle Sys 2)",   3, 55, 1, 0.015, 3.0, 2.0, 1.0,  5.0, 180.0),
    ]
    for lbl, na, d, pm, rk, tr, ps, psc, tgt, md in ftmo_specs:
        fc = [TurtleCfg21(na, d, pm, 1, int(s), rk, tr, ps, psc, tgt, md) for s in starts]
        fac = (TurtleCfg21 * len(fc))(*fc); far = (TurtleRes21 * len(fc))()
        lib.run_turtle_batch(fac, far, len(fc))
        np_ = sum(1 for r in far if r.outcome == 1)
        nfd = sum(1 for r in far if r.outcome == 2)
        nft = sum(1 for r in far if r.outcome == 3)
        nto = sum(1 for r in far if r.outcome == 0)
        med = int(np.median([r.days_used for r in far if r.outcome == 1])) if np_ else 0
        ev = 100.0 * np_ / max(1, np_ + nfd + nft)
        print(f"  {lbl:50s} | PASS={100*np_/300:5.1f}% | FD={100*nfd/300:4.1f}% FT={100*nft/300:4.1f}% TO={100*nto/300:4.1f}% | EvPass={ev:5.1f}% Med={med:3d}d", flush=True)
        out["f1_turtle_ftmo"].append(dict(label=lbl, pass_pct=round(100*np_/300,1), fd=round(100*nfd/300,1), ft=round(100*nft/300,1), to=round(100*nto/300,1), ev_pass=round(ev,1), med_days=med))

    # =========================================================================
    # FAMILY 2: WTI vs BRENT STATISTICAL ARBITRAGE PAIR TRADING (EXACT M1 BID/ASK!)
    # =========================================================================
    print("\n========================================================================================================================")
    print("FAMILY 2: WTI vs BRENT STATISTICAL ARBITRAGE PAIR TRADING (EXACT M1 BID/ASK, BOTH LEGS SPREAD+SLIP+$7 COMM+SWAP)")
    print("========================================================================================================================", flush=True)
    pair_specs = [
        (L, mh, ze, zx, zs, 0.20)
        for L in [10, 20, 30, 45]
        for ze in [1.5, 2.0, 2.5]
        for zs in [4.0]
        for zx in [0.0]
        for mh in [20]
    ]
    pc = [PairCfg21(L, mh, ze, zx, zs, lt) for L, mh, ze, zx, zs, lt in pair_specs]
    pac = (PairCfg21 * len(pc))(*pc); par = (PairRes21 * len(pc))()
    lib.run_pair_batch(pac, par, len(pc))
    for (L, mh, ze, zx, zs, lt), r in zip(pair_specs, par):
        wr = 100.0 * r.wins / max(1, r.trades)
        print(f"  WTI-BRENT L={L:2d}d Z={ze:.1f}/0.0/{zs:.1f} (0.20 lot/leg) | CAGR={r.cagr:+6.2f}% | DD={r.max_dd:5.1f}% | Cal={r.calmar:5.2f} Sh={r.sharpe:+5.2f} PF={r.pf:4.2f} WR={wr:4.1f}% N={r.trades:3d} (Comm=${r.tot_comm:.0f} Sw=${r.tot_swap:+.0f})", flush=True)
        out["f2_pair_wti_brent"].append(dict(L=L, ze=ze, cagr=round(r.cagr,2), dd=round(r.max_dd,1), sh=round(r.sharpe,2), pf=round(r.pf,2), wr=round(wr,1), n=r.trades))

    # =========================================================================
    # FAMILY 3: 10-ASSET CROSS-SECTIONAL MOMENTUM (XSMOM — AQR / MAN AHL STYLE!)
    # =========================================================================
    print("\n========================================================================================================================")
    print("FAMILY 3: 10-ASSET CROSS-SECTIONAL MOMENTUM (XSMOM — WEEKLY/MONTHLY VOL-WEIGHTED ROTATION, NET OF REAL COSTS)")
    print("========================================================================================================================", flush=True)
    all10 = [
        ("XAUUSD", xau_p, 0.00040), ("LIGHTCMDUSD", wti_p, 0.00120), ("BRENTCMDUSD", brt_p, 0.00120),
        ("USDJPY", jpy_p, 0.00025), ("EURUSD", os.path.join(CROSS_DIR, "EURUSD_m1_prepped.bin"), 0.00020),
        ("GBPUSD", os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin"), 0.00025),
        ("AUDUSD", os.path.join(CROSS_DIR, "AUDUSD_m1_prepped.bin"), 0.00030),
        ("USDCAD", os.path.join(CROSS_DIR, "USDCAD_m1_prepped.bin"), 0.00025),
        ("USDCHF", os.path.join(CROSS_DIR, "USDCHF_m1_prepped.bin"), 0.00025),
        ("NZDUSD", os.path.join(CROSS_DIR, "NZDUSD_m1_prepped.bin"), 0.00035),
    ]
    daily_close = {}
    daily_atr = {}
    hourly_pack = {}
    cost_rt = {}
    for sym, path, rt_bps in all10:
        df_d, med_sp, hu, hret, hnl, hns = read_daily_and_hourly_from_bin(path)
        daily_close[sym] = df_d["close"]
        daily_atr[sym] = df_d["atr"]
        cost_rt[sym] = rt_bps  # realistic one-way spread + slip + $7 comm fraction
        if sym in ("XAUUSD", "LIGHTCMDUSD", "BRENTCMDUSD", "USDJPY", "EURUSD"):
            hourly_pack[sym] = (df_d, med_sp, hu, hret, hnl, hns)

    px_df = pd.DataFrame(daily_close).sort_index().ffill().dropna()
    atr_df = pd.DataFrame(daily_atr).reindex(px_df.index).ffill().dropna()
    px_df = px_df.loc["2018-01-01":]
    atr_df = atr_df.loc[px_df.index]
    ret_df = px_df.pct_change().fillna(0.0)
    vol_df = (atr_df / px_df).clip(lower=0.002)
    syms = list(px_df.columns)
    costs = np.array([cost_rt[s] for s in syms])

    px_a = px_df.values; ret_a = ret_df.values; vol_a = vol_df.values
    T, M = px_a.shape

    for mode_name, mode in [("Market-Neutral L/S Top2/Bot2", "ls"), ("TSMOM-Filtered L/S Top2/Bot2", "ts_ls"), ("Long-Only Top 3 Strongest", "long")]:
        for lb in [20, 40, 60, 90]:
            for reb in [5, 20]:
                w_cur = np.zeros(M)
                eq = np.ones(T)
                target_vol_per_pos = 0.004  # 0.4% daily vol per position (~10% ann portfolio vol)
                for t in range(lb + 1, T):
                    # Apply daily return of weights held from t-1
                    day_r = float(np.dot(w_cur, ret_a[t]))
                    eq[t] = eq[t - 1] * (1.0 + day_r)
                    if (t - lb) % reb == 0:
                        # Strictly causal score up to t-1 (no lookahead!)
                        mom = (px_a[t - 1] / px_a[t - 1 - lb] - 1.0) / (vol_a[t - 1] * np.sqrt(lb))
                        order = np.argsort(mom)
                        w_new = np.zeros(M)
                        if mode == "ls":
                            for j in order[-2:]: w_new[j] = +target_vol_per_pos / vol_a[t - 1, j]
                            for j in order[:2]:  w_new[j] = -target_vol_per_pos / vol_a[t - 1, j]
                        elif mode == "ts_ls":
                            for j in order[-2:]:
                                if mom[j] > 0: w_new[j] = +target_vol_per_pos / vol_a[t - 1, j]
                            for j in order[:2]:
                                if mom[j] < 0: w_new[j] = -target_vol_per_pos / vol_a[t - 1, j]
                        else:
                            for j in order[-3:]:
                                if mom[j] > 0: w_new[j] = +target_vol_per_pos / vol_a[t - 1, j]
                        turnover = np.abs(w_new - w_cur)
                        eq[t] *= (1.0 - float(np.dot(turnover, costs)))
                        w_cur = w_new
                eq_s = eq[lb:]
                yrs = len(eq_s) / 252.0
                cagr = (eq_s[-1] ** (1.0 / yrs) - 1.0) * 100.0
                pk = np.maximum.accumulate(eq_s)
                dd = float(np.max((pk - eq_s) / pk) * 100.0)
                dr = np.diff(eq_s) / eq_s[:-1]
                sh = float(np.mean(dr) / np.std(dr) * np.sqrt(252.0)) if np.std(dr) > 1e-12 else 0.0
                if reb == 20 or sh > 0.45:
                    lbl = f"{mode_name:28s} | LB={lb:2d}d Reb={reb:2d}d"
                    print(f"  {lbl:48s} | CAGR={cagr:+6.2f}% | DD={dd:5.1f}% | Cal={cagr/max(dd,0.1):4.2f} Sh={sh:+5.2f}", flush=True)
                    out["f3_xsmom"].append(dict(label=lbl, cagr=round(cagr,2), dd=round(dd,1), sh=round(sh,2)))

    # =========================================================================
    # FAMILY 4: SEASONALITY (TURN-OF-MONTH) & 24-HOUR UTC SESSION DRIFT MAP!
    # =========================================================================
    print("\n========================================================================================================================")
    print("FAMILY 4A: TURN-OF-MONTH (TOM: LAST 2 TRADING DAYS + FIRST 3 TRADING DAYS) vs REST OF MONTH (2017-2026)")
    print("========================================================================================================================", flush=True)
    for sym, (df_d, med_sp, hu, hret, hnl, hns) in hourly_pack.items():
        s = df_d["close"].loc["2017-01-01":]
        r = s.pct_change().dropna()
        # Identify trading day index within each month
        grp = r.groupby([r.index.year, r.index.month])
        day_from_start = grp.cumcount() + 1
        month_len = grp.transform("count")
        is_tom = (day_from_start <= 3) | (day_from_start >= month_len - 1)
        # Net of round-trip cost once per month (~12 entries/yr)
        rt = cost_rt[sym] * 2.0
        tom_ann = float(r[is_tom].mean() * 60.0 * 100.0 - 12.0 * rt * 100.0) # ~5 trading days/mo = 60 days/yr
        rest_ann = float(r[~is_tom].mean() * 192.0 * 100.0)
        tom_sh = float((r[is_tom].mean() - rt/5.0) / max(1e-9, r[is_tom].std()) * np.sqrt(60.0))
        print(f"  {sym:12s} | TOM (5d/mo) Net Ann={tom_ann:+6.2f}% (Sh={tom_sh:+5.2f}) | Rest-of-Month Ann={rest_ann:+6.2f}%", flush=True)
        out["f4_tom"].append(dict(sym=sym, tom_ann=round(tom_ann,2), tom_sh=round(tom_sh,2), rest_ann=round(rest_ann,2)))

    print("\n========================================================================================================================")
    print("FAMILY 4B: 24-HOUR UTC SESSION DRIFT MAP (TOP STRUCTURAL HOURS — GROSS vs NET OF REAL BID/ASK SPREAD!)")
    print("========================================================================================================================", flush=True)
    for sym, (df_d, med_sp, hu, hret, hnl, hns) in hourly_pack.items():
        best_l = (-99, 0, 0, 0)
        best_s = (-99, 0, 0, 0)
        hrs_summary = []
        for h in range(24):
            m = (hu == h)
            if np.sum(m) < 500:
                continue
            g_ann = float(np.mean(hret[m]) * 252.0 * 100.0)
            nl_ann = float(np.mean(hnl[m]) * 252.0 * 100.0)
            ns_ann = float(np.mean(hns[m]) * 252.0 * 100.0)
            sd_h = float(np.std(hret[m]) * np.sqrt(252.0) * 100.0)
            sh_l = nl_ann / max(0.1, sd_h)
            sh_s = ns_ann / max(0.1, sd_h)
            hrs_summary.append(dict(h=h, gross_ann=round(g_ann,2), net_long=round(nl_ann,2), net_short=round(ns_ann,2)))
            if nl_ann > best_l[0]: best_l = (nl_ann, h, g_ann, sh_l)
            if ns_ann > best_s[0]: best_s = (ns_ann, h, g_ann, sh_s)
        out["f4_hourly"][sym] = hrs_summary
        print(f"  {sym:12s} | Best LONG Hour: {best_l[1]:02d} UTC (Gross={best_l[2]:+5.2f}% -> NetAfterSpread={best_l[0]:+6.2f}%, Sh={best_l[3]:+.2f}) | Best SHORT Hour: {best_s[1]:02d} UTC (Net={best_s[0]:+6.2f}%, Sh={best_s[3]:+.2f})", flush=True)

    out_path = os.path.join(RESULTS_DIR, "stage21_hedgefund_results.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved ALL Stage 21 Hedge-Fund Multi-Alpha results to {out_path} in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
