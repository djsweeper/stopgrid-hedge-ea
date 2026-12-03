import ctypes
import json
import os
import time
import numpy as np

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
LIB_PATH = os.path.join(BASE_DIR, "libstage19.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


class FundedEng19(ctypes.Structure):
    _fields_ = [("slot", ctypes.c_int32), ("don_days", ctypes.c_int32), ("risk_pct", ctypes.c_double), ("trail_atr", ctypes.c_double)]


class FundedRes19(ctypes.Structure):
    _fields_ = [
        ("breached", ctypes.c_int32), ("days_alive", ctypes.c_int32), ("n_payouts", ctypes.c_int32),
        ("trader_cash_usd", ctypes.c_double), ("final_eq", ctypes.c_double), ("max_dd_pct", ctypes.c_double),
    ]


class PullbackCfg(ctypes.Structure):
    _fields_ = [
        ("slot", ctypes.c_int32), ("mode", ctypes.c_int32), ("max_hold_days", ctypes.c_int32), ("_pad", ctypes.c_int32),
        ("rsi_thresh", ctypes.c_double), ("sl_atr", ctypes.c_double), ("tp_rr", ctypes.c_double), ("risk_pct", ctypes.c_double),
    ]


class PullbackRes(ctypes.Structure):
    _fields_ = [
        ("trades", ctypes.c_int32), ("wins", ctypes.c_int32),
        ("cagr", ctypes.c_double), ("max_dd", ctypes.c_double), ("calmar", ctypes.c_double), ("sharpe", ctypes.c_double), ("pf", ctypes.c_double),
    ]


def main():
    t0 = time.time()
    lib = ctypes.CDLL(LIB_PATH)
    lib.load_s19.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double, ctypes.c_int, ctypes.c_double,
                             ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double]
    lib.run_funded_lifecycle_mc.argtypes = [ctypes.POINTER(FundedEng19), ctypes.c_int32, ctypes.POINTER(ctypes.c_int64), ctypes.c_int32,
                                            ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.POINTER(FundedRes19)]
    lib.run_pullback_scan.argtypes = [ctypes.POINTER(PullbackCfg), ctypes.POINTER(PullbackRes), ctypes.c_int32]

    ASSETS = [
        (0, "XAUUSD",      os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"),         100.0, 0, 1.0,    0.25,    0.12,    7.0, 0.045, 0.005),
        (1, "LIGHTCMDUSD", os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"),          1000.0, 0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
        (2, "BRENTCMDUSD", os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"),          1000.0, 0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
        (3, "USDJPY",      os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"),             100000.0, 1, 0.05,   0.02,    0.01,    7.0, 0.02,  0.02),
        (4, "EURUSD",      os.path.join(CROSS_DIR, "EURUSD_m1_prepped.bin"),             100000.0, 0, 0.0005, 0.00015, 0.00008, 7.0, 0.02,  0.02),
        (5, "GBPUSD",      os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin"),             100000.0, 0, 0.0005, 0.00020, 0.00010, 7.0, 0.02,  0.02),
        (6, "AUDUSD",      os.path.join(CROSS_DIR, "AUDUSD_m1_prepped.bin"),             100000.0, 0, 0.0005, 0.00015, 0.00008, 7.0, 0.02,  0.02),
        (7, "USDCAD",      os.path.join(CROSS_DIR, "USDCAD_m1_prepped.bin"),             100000.0, 0, 0.0005, 0.00015, 0.00008, 7.0, 0.02,  0.02),
        (8, "USDCHF",      os.path.join(CROSS_DIR, "USDCHF_m1_prepped.bin"),             100000.0, 0, 0.0005, 0.00015, 0.00008, 7.0, 0.02,  0.02),
        (9, "NZDUSD",      os.path.join(CROSS_DIR, "NZDUSD_m1_prepped.bin"),             100000.0, 0, 0.0005, 0.00018, 0.00009, 7.0, 0.02,  0.02),
    ]
    print("Loading 10 assets into Stage 19 Desk Engine...", flush=True)
    for slot, sym, p, cs, jpy, ms, se, sc, cm, swl, sws in ASSETS:
        assert lib.load_s19(slot, p.encode(), cs, jpy, ms, se, sc, cm, swl, sws) == 0
    print(f"Loaded in {time.time()-t0:.1f}s!\n", flush=True)

    # =========================================================================
    # EXP 19A: FTMO FUNDED $100,000 ACCOUNT 2-YEAR PAYOUT LIFECYCLE SIMULATOR
    # =========================================================================
    print("========================================================================================================================")
    print("EXP 19A: FTMO $100k FUNDED ACCOUNT 2-YEAR MONTHLY PAYOUT SIMULATOR (80% SPLIT | 400 RANDOM STARTS | $540 FEE EV!)")
    print("========================================================================================================================", flush=True)

    # 400 random starts from 2018-01-15 to 2024-06-01 (full 2-year = 730d runway for XAUUSD through Jun 2026!)
    rng = np.random.default_rng(42)
    starts = np.linspace(1515974400, 1717200000, 400, dtype=np.int64) + rng.integers(-43200, 43200, size=400, dtype=np.int64)
    sc = (ctypes.c_int64 * len(starts))(*starts)

    def mk_c3(rk): return [FundedEng19(s, 20, rk, 3.0) for s in [0, 1, 2]]
    def mk_c3m(scale):
        return ([FundedEng19(s, 5, 0.007*scale, 2.0) for s in [0, 1, 2]] +
                [FundedEng19(s, 10, 0.007*scale, 2.5) for s in [0, 1, 2]] +
                [FundedEng19(s, 20, 0.010*scale, 3.0) for s in [0, 1, 2]])

    # End-to-End EV per $540 FTMO Swing Challenge:
    # Using Stage 17A/18 verified pass probability P(Funded) = 88.7% for Comm-3 20D (1.5%), or 43.7% for Multi-CTA!
    funded_cases = [
        ("Comm-3 20D | Risk=0.50% | Buffer=$0",     mk_c3(0.0050), 0.0,    0.887),
        ("Comm-3 20D | Risk=0.75% | Buffer=$0",     mk_c3(0.0075), 0.0,    0.887),
        ("Comm-3 20D | Risk=1.00% | Buffer=$0",     mk_c3(0.0100), 0.0,    0.887),
        ("Comm-3 20D | Risk=1.25% | Buffer=$0",     mk_c3(0.0125), 0.0,    0.887),
        ("Comm-3 20D | Risk=1.50% | Buffer=$0",     mk_c3(0.0150), 0.0,    0.887),
        ("Comm-3 20D | Risk=1.00% | Buffer=$2,000", mk_c3(0.0100), 2000.0, 0.887),
        ("Comm-3 20D | Risk=1.25% | Buffer=$2,000", mk_c3(0.0125), 2000.0, 0.887),
        ("Comm-3 20D | Risk=1.50% | Buffer=$3,000", mk_c3(0.0150), 3000.0, 0.887),
        ("Comm-3 Multi 5/10/20D | 0.5x | Buf=$0",   mk_c3m(0.50),  0.0,    0.887),
        ("Comm-3 Multi 5/10/20D | 0.75x | Buf=$2k", mk_c3m(0.75),  2000.0, 0.887),
        ("Comm-3 Multi 5/10/20D | 1.0x | Buf=$2k",  mk_c3m(1.00),  2000.0, 0.887),
    ]
    funded_out = []
    for lbl, elist, buf, p_fund in funded_cases:
        arr = (FundedEng19 * len(elist))(*elist)
        out = (FundedRes19 * len(starts))()
        lib.run_funded_lifecycle_mc(arr, len(elist), sc, len(starts), 730.0, buf, 2.5, out)
        surv_pct = 100.0 * sum(1 for r in out if r.breached == 0) / len(starts)
        cash_arr = np.array([r.trader_cash_usd for r in out])
        avg_cash = float(np.mean(cash_arr))
        med_cash = float(np.median(cash_arr))
        avg_pays = float(np.mean([r.n_payouts for r in out]))
        avg_days = float(np.mean([r.days_alive for r in out]))
        # Full Lifecycle Expected Value per $540 FTMO Challenge Fee (including $540 refund if >=1 payout!)
        p_ref = float(np.mean([1.0 if r.n_payouts >= 1 else 0.0 for r in out]))
        ev_net = p_fund * (avg_cash + 540.0 * p_ref) - 540.0
        roi_fee = (ev_net / 540.0) * 100.0
        print(f"{lbl:42s} | Surv2Y={surv_pct:5.1f}% | AvgCash=${avg_cash:7.0f} (Med=${med_cash:7.0f}) | Pays={avg_pays:4.1f} | Days={avg_days:3.0f} | EV/$540=${ev_net:+7.0f} ({roi_fee:+5.0f}%)", flush=True)
        funded_out.append(dict(label=lbl, surv2y_pct=round(surv_pct,1), avg_cash=round(avg_cash,0), med_cash=round(med_cash,0), avg_pays=round(avg_pays,1), avg_days=round(avg_days,0), ev_net_usd=round(ev_net,0), roi_fee_pct=round(roi_fee,0)))

    # =========================================================================
    # EXP 19B: PILLAR 3 ZERO-MARTINGALE TREND-PULLBACK SNIPER SCAN (10 ASSETS)
    # =========================================================================
    print("\n========================================================================================================================")
    print("EXP 19B: PILLAR 3 ZERO-MARTINGALE HARD-SL TREND-PULLBACK SNIPER SCAN (ALL 10 ASSETS | 1x REAL SLIP + $7 COMM + SWAP)")
    print("========================================================================================================================", flush=True)

    pb_templates = [
        ("PB_RSI2_15_EMA50",    0, 5, 15.0, 2.0, 0.0),
        ("PB_RSI2_10_EMA50",    0, 7, 10.0, 2.5, 2.0),
        ("PB_RSI2_15_EMA200",   1, 5, 15.0, 2.0, 0.0),
        ("PB_3DayDip_EMA50",    2, 5, 15.0, 2.0, 1.5),
        ("PB_RSI2_15_LongOnly", 3, 5, 15.0, 2.0, 0.0),
        ("PB_RSI2_20_LongOnly", 3, 7, 20.0, 2.5, 2.0),
    ]
    cfgs, meta = [], []
    for slot, sym, *_ in ASSETS:
        for tname, mode, mh, rth, sla, tpr in pb_templates:
            cfgs.append(PullbackCfg(slot, mode, mh, 0, rth, sla, tpr, 0.005))
            meta.append((sym, tname))

    ac = (PullbackCfg * len(cfgs))(*cfgs)
    ar = (PullbackRes * len(cfgs))()
    lib.run_pullback_scan(ac, ar, len(cfgs))

    by_t = {t[0]: [] for t in pb_templates}
    pb_winners = []
    for i, (sym, tname) in enumerate(meta):
        r = ar[i]
        row = dict(sym=sym, strat=tname, trades=r.trades, wr=round(100.0*r.wins/max(1,r.trades),1),
                   cagr=round(r.cagr,2), dd=round(r.max_dd,1), cal=round(r.calmar,2), sh=round(r.sharpe,2), pf=round(r.pf,2))
        by_t[tname].append(row)
        if r.trades >= 40 and r.cagr > 0 and r.pf >= 1.15:
            pb_winners.append(row)

    for tname, rows in by_t.items():
        pos = sum(1 for x in rows if x["cagr"] > 0)
        avg_pf = float(np.mean([x["pf"] for x in rows]))
        best = max(rows, key=lambda x: x["sh"])
        print(f"  {tname:22s} | Pos={pos:2d}/10 | AvgPF={avg_pf:.2f} | Best: {best['sym']:12s} (CAGR={best['cagr']:+.2f}% DD={best['dd']:4.1f}% Sh={best['sh']:.2f} PF={best['pf']:.2f} WR={best['wr']:.1f}% N={best['trades']})", flush=True)

    pb_winners.sort(key=lambda x: -x["sh"])
    print(f"\n--- Top Pillar 3 Trend-Pullback Winners (N>=40, CAGR>0, PF>=1.15): {len(pb_winners)} found ---")
    for w in pb_winners[:15]:
        print(f"  {w['sym']:12s} | {w['strat']:22s} | CAGR={w['cagr']:+5.2f}% | DD={w['dd']:4.1f}% | Cal={w['cal']:4.2f} Sh={w['sh']:4.2f} PF={w['pf']:.2f} WR={w['wr']:4.1f}% N={w['trades']:3d}", flush=True)

    out_path = os.path.join(RESULTS_DIR, "stage19_desk_results.json")
    with open(out_path, "w") as f:
        json.dump({"19a_funded_lifecycle": funded_out, "19b_pullback_winners": pb_winners[:25]}, f, indent=2)
    print(f"\nSaved Stage 19 results to {out_path} in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
