import ctypes
import json
import os
import time
import numpy as np

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
MAX_A25 = 10


class SpeedCfg25(ctypes.Structure):
    _fields_ = [
        ("n_assets", ctypes.c_int32),
        ("slots", ctypes.c_int32 * MAX_A25),
        ("risks", ctypes.c_double * MAX_A25),
        ("don_days", ctypes.c_int32), ("h1_mode", ctypes.c_int32), ("max_conc", ctypes.c_int32), ("pyr_max", ctypes.c_int32),
        ("trail_atr", ctypes.c_double), ("pyr_step_atr", ctypes.c_double), ("pyr_scale", ctypes.c_double),
        ("hm_up_pct", ctypes.c_double), ("hm_up_mult", ctypes.c_double),
        ("hm_dn_pct", ctypes.c_double), ("hm_dn_mult", ctypes.c_double),
        ("prox_frac", ctypes.c_double), ("prox_trail_atr", ctypes.c_double),
        ("tgt_pct", ctypes.c_double), ("max_days", ctypes.c_double), ("daily_cap_pct", ctypes.c_double),
    ]


class SpeedRes25(ctypes.Structure):
    _fields_ = [("outcome", ctypes.c_int32), ("days_used", ctypes.c_int32), ("max_dd", ctypes.c_double)]


def mk_cfg(slot_risks, don=55, h1=0, max_conc=0, pyr_max=1, tr=3.0, pstep=1.5, pscale=0.5,
           hm_up=(0.0, 1.0), hm_dn=(0.0, 1.0), prox=(0.0, 1.5), tgt=10.0, md=365.0, dcap=2.5):
    na = len(slot_risks)
    sl = (ctypes.c_int32 * MAX_A25)(*([x[0] for x in slot_risks] + [0] * (MAX_A25 - na)))
    rk = (ctypes.c_double * MAX_A25)(*([x[1] for x in slot_risks] + [0.0] * (MAX_A25 - na)))
    return SpeedCfg25(
        na, sl, rk, don, h1, max_conc, pyr_max, tr, pstep, pscale,
        hm_up[0], hm_up[1], hm_dn[0], hm_dn[1], prox[0], prox[1], tgt, md, dcap,
    )


def eval_p(lib, cfg, starts):
    cs = (ctypes.c_int64 * len(starts))(*starts)
    out = (SpeedRes25 * len(starts))()
    lib.run_s25_mc(ctypes.byref(cfg), cs, len(starts), out)
    np_ = sum(1 for r in out if r.outcome == 1)
    nfd = sum(1 for r in out if r.outcome == 2)
    nft = sum(1 for r in out if r.outcome == 3)
    med = int(np.median([r.days_used for r in out if r.outcome == 1])) if np_ else 999
    p25 = int(np.percentile([r.days_used for r in out if r.outcome == 1], 25)) if np_ else 999
    u30 = 100.0 * sum(1 for r in out if r.outcome == 1 and r.days_used <= 30) / len(starts)
    ev = 100.0 * np_ / max(1, np_ + nfd + nft)
    return dict(
        pass_pct=round(100.0 * np_ / len(starts), 1),
        fd=round(100.0 * nfd / len(starts), 1),
        ft=round(100.0 * nft / len(starts), 1),
        ev=round(ev, 1), med=med, p25=p25, u30=round(u30, 1),
    )


def main():
    t0 = time.time()
    lib = ctypes.CDLL(os.path.join(BASE_DIR, "libstage25_speed.so"))
    lib.load_s25.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double, ctypes.c_int,
                             ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
                             ctypes.c_double, ctypes.c_double]
    lib.run_s25_mc.argtypes = [ctypes.POINTER(SpeedCfg25), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32, ctypes.POINTER(SpeedRes25)]

    ASSETS = [
        (0, os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"),         100.0,    0, 1.0,    0.25,    0.12,    7.0, 0.045, 0.005),
        (1, os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"),           1000.0,   0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
        (2, os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"),           1000.0,   0, 0.20,   0.05,    0.025,   7.0, 0.04,  0.01),
        (3, os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"),                100000.0, 1, 0.05,   0.02,    0.01,    7.0, 0.02,  0.02),
        (4, os.path.join(CROSS_DIR, "EURUSD_m1_prepped.bin"),                100000.0, 0, 0.0005, 0.00015, 0.00008, 7.0, 0.02,  0.02),
        (5, os.path.join(CROSS_DIR, "GBPUSD_m1_prepped.bin"),                100000.0, 0, 0.0005, 0.00020, 0.00010, 7.0, 0.02,  0.02),
        (6, os.path.join(CROSS_DIR, "AUDUSD_m1_prepped.bin"),                100000.0, 0, 0.0005, 0.00018, 0.00009, 7.0, 0.02,  0.02),
        (7, os.path.join(CROSS_DIR, "NZDUSD_m1_prepped.bin"),                100000.0, 0, 0.0005, 0.00018, 0.00009, 7.0, 0.02,  0.02),
        (8, os.path.join(CROSS_DIR, "USDCAD_m1_prepped.bin"),                100000.0, 0, 0.0005, 0.00018, 0.00009, 7.0, 0.02,  0.02),
        (9, os.path.join(CROSS_DIR, "USDCHF_m1_prepped.bin"),                100000.0, 0, 0.0005, 0.00018, 0.00009, 7.0, 0.02,  0.02),
    ]
    print("Loading ALL 10 assets (38M M1 bars + causal D1 & H1 rings)...", flush=True)
    for row in ASSETS:
        assert lib.load_s25(row[0], row[1].encode(), *row[2:]) == 0
    print(f"Loaded 10 assets in {time.time()-t0:.1f}s!\n", flush=True)

    starts = np.linspace(1514764800, 1735689600, 300, dtype=np.int64)

    OH3 = lambda r: [(0, r), (1, r * 0.5), (2, r * 0.5)]
    TOP6 = lambda r: [(0, r), (1, r * 0.5), (2, r * 0.5), (3, r * 0.75), (5, r * 0.65), (6, r * 0.65)]
    ALL10 = lambda r: [(0, r), (1, r * 0.5), (2, r * 0.5)] + [(s, r * 0.65) for s in range(3, 10)]

    # (label, fn_returning_ph1_cfg, fn_returning_ph2_cfg)
    tests = [
        # --- LEVER 1: MULTI-ASSET SCANNER + MAX CONCURRENT CAP ---
        ("REF: OH-3 55D Boost (3.0/1.5)",
            mk_cfg(OH3(0.030), 55, 0, 0, 1, 3.0, tgt=10.0, md=365.0),
            mk_cfg(OH3(0.030), 55, 0, 0, 1, 3.0, tgt=5.0,  md=180.0)),
        ("L1-A: TOP-6 55D (3.0x | MaxConc=3)",
            mk_cfg(TOP6(0.030), 55, 0, 3, 1, 3.0, tgt=10.0, md=365.0),
            mk_cfg(TOP6(0.030), 55, 0, 3, 1, 3.0, tgt=5.0,  md=180.0)),
        ("L1-B: ALL-10 55D (2.5x | MaxConc=3)",
            mk_cfg(ALL10(0.025), 55, 0, 3, 1, 3.0, tgt=10.0, md=365.0),
            mk_cfg(ALL10(0.025), 55, 0, 3, 1, 3.0, tgt=5.0,  md=180.0)),
        ("L1-C: ALL-10 55D (3.0x | MaxConc=3)",
            mk_cfg(ALL10(0.030), 55, 0, 3, 1, 3.0, tgt=10.0, md=365.0),
            mk_cfg(ALL10(0.030), 55, 0, 3, 1, 3.0, tgt=5.0,  md=180.0)),
        ("L1-D: ALL-10 20D (2.5x | MaxConc=3)",
            mk_cfg(ALL10(0.025), 20, 0, 3, 1, 3.0, tgt=10.0, md=365.0),
            mk_cfg(ALL10(0.025), 20, 0, 3, 1, 3.0, tgt=5.0,  md=180.0)),
        ("L1-E: ALL-10 20D (3.5x | MaxConc=2)",
            mk_cfg(ALL10(0.035), 20, 0, 2, 1, 2.5, tgt=10.0, md=365.0, dcap=3.0),
            mk_cfg(ALL10(0.035), 20, 0, 2, 1, 2.5, tgt=5.0,  md=180.0, dcap=3.0)),

        # --- LEVER 2: HOUSE-MONEY BOOST + TARGET-PROXIMITY TIGHTEN ---
        ("L2-A: OH-3 55D (3.0) + HouseMoney (+3%->1.75x / -2%->0.5x)",
            mk_cfg(OH3(0.030), 55, 0, 0, 1, 3.0, hm_up=(3.0, 1.75), hm_dn=(2.0, 0.50), tgt=10.0, md=365.0),
            mk_cfg(OH3(0.030), 55, 0, 0, 1, 3.0, hm_up=(1.5, 1.75), hm_dn=(2.0, 0.50), tgt=5.0,  md=180.0)),
        ("L2-B: OH-3 55D (3.0) + ProxTight (70%->1.5 ATR)",
            mk_cfg(OH3(0.030), 55, 0, 0, 1, 3.0, prox=(0.70, 1.50), tgt=10.0, md=365.0),
            mk_cfg(OH3(0.030), 55, 0, 0, 1, 3.0, prox=(0.70, 1.50), tgt=5.0,  md=180.0)),
        ("L2-C: OH-3 55D (3.5) + HouseMoney + ProxTight",
            mk_cfg(OH3(0.035), 55, 0, 0, 1, 3.0, hm_up=(3.0, 1.75), hm_dn=(2.0, 0.50), prox=(0.70, 1.50), tgt=10.0, md=365.0),
            mk_cfg(OH3(0.035), 55, 0, 0, 1, 3.0, hm_up=(1.5, 1.75), hm_dn=(2.0, 0.50), prox=(0.70, 1.50), tgt=5.0,  md=180.0)),
        ("L2-D: OH-3 20D (3.0) + HouseMoney (+3%->2.0x / -2%->0.5x)",
            mk_cfg(OH3(0.030), 20, 0, 0, 1, 3.0, hm_up=(3.0, 2.00), hm_dn=(2.0, 0.50), prox=(0.75, 1.50), tgt=10.0, md=365.0),
            mk_cfg(OH3(0.030), 20, 0, 0, 1, 3.0, hm_up=(1.5, 2.00), hm_dn=(2.0, 0.50), prox=(0.75, 1.50), tgt=5.0,  md=180.0)),

        # --- LEVER 3: INTRADAY H1 DONCHIAN BREAKOUT (48h / 72h / 96h / 168h) ---
        ("L3-A: OH-3 H1-72h (3D hourly | 3.0/1.5, Tr 2.0)",
            mk_cfg(OH3(0.030), 1, 1, 0, 1, 2.0, tgt=10.0, md=365.0, dcap=3.0),
            mk_cfg(OH3(0.030), 1, 1, 0, 1, 2.0, tgt=5.0,  md=180.0, dcap=3.0)),
        ("L3-B: OH-3 H1-120h (5D hourly | 3.0/1.5, Tr 2.5)",
            mk_cfg(OH3(0.030), 3, 1, 0, 1, 2.5, tgt=10.0, md=365.0, dcap=3.0),
            mk_cfg(OH3(0.030), 3, 1, 0, 1, 2.5, tgt=5.0,  md=180.0, dcap=3.0)),
        ("L3-C: OH-3 H1-168h (7D hourly | 3.5/1.75, Tr 2.5)",
            mk_cfg(OH3(0.035), 4, 1, 0, 1, 2.5, tgt=10.0, md=365.0, dcap=3.0),
            mk_cfg(OH3(0.035), 4, 1, 0, 1, 2.5, tgt=5.0,  md=180.0, dcap=3.0)),
        ("L3-D: ALL-10 H1-168h (7D hourly | 2.5x, MaxConc=3, Tr 2.5)",
            mk_cfg(ALL10(0.025), 4, 1, 3, 1, 2.5, tgt=10.0, md=365.0, dcap=3.0),
            mk_cfg(ALL10(0.025), 4, 1, 3, 1, 2.5, tgt=5.0,  md=180.0, dcap=3.0)),

        # --- SUPER COMBO: ALL 3 LEVERS TOGETHER! ---
        ("COMBO-1: TOP-6 55D (3.5x MC=3) + HouseMoney + ProxTight",
            mk_cfg(TOP6(0.035), 55, 0, 3, 1, 3.0, hm_up=(3.0, 1.75), hm_dn=(2.0, 0.50), prox=(0.75, 1.50), tgt=10.0, md=365.0),
            mk_cfg(TOP6(0.035), 55, 0, 3, 1, 3.0, hm_up=(1.5, 1.75), hm_dn=(2.0, 0.50), prox=(0.75, 1.50), tgt=5.0,  md=180.0)),
        ("COMBO-2: TOP-6 20D (3.0x MC=3) + Pyr2 + HouseMoney + Prox",
            mk_cfg(TOP6(0.030), 20, 0, 3, 2, 2.5, 1.2, 0.75, hm_up=(3.0, 1.50), hm_dn=(2.0, 0.50), prox=(0.75, 1.50), tgt=10.0, md=365.0, dcap=3.0),
            mk_cfg(TOP6(0.030), 20, 0, 3, 2, 2.5, 1.2, 0.75, hm_up=(1.5, 1.50), hm_dn=(2.0, 0.50), prox=(0.75, 1.50), tgt=5.0,  md=180.0, dcap=3.0)),
        ("COMBO-3: ALL-10 20D (3.0x MC=3) + HouseMoney + ProxTight",
            mk_cfg(ALL10(0.030), 20, 0, 3, 1, 2.5, hm_up=(3.0, 1.75), hm_dn=(2.0, 0.50), prox=(0.75, 1.50), tgt=10.0, md=365.0, dcap=3.0),
            mk_cfg(ALL10(0.030), 20, 0, 3, 1, 2.5, hm_up=(1.5, 1.75), hm_dn=(2.0, 0.50), prox=(0.75, 1.50), tgt=5.0,  md=180.0, dcap=3.0)),
        ("COMBO-4: OH-3 55D (3.0) + Pyr2(1.2,0.75x) + HouseMoney",
            mk_cfg(OH3(0.030), 55, 0, 0, 2, 3.0, 1.2, 0.75, hm_up=(3.0, 1.50), hm_dn=(2.0, 0.50), prox=(0.75, 1.50), tgt=10.0, md=365.0, dcap=3.0),
            mk_cfg(OH3(0.030), 55, 0, 0, 2, 3.0, 1.2, 0.75, hm_up=(1.5, 1.50), hm_dn=(2.0, 0.50), prox=(0.75, 1.50), tgt=5.0,  md=180.0, dcap=3.0)),
    ]

    print("=========================================================================================================================================")
    print("STAGE 25: FTMO SPEED-CONTROL LAB (10-ASSET SCANNER + HOUSE-MONEY OPTIMAL CONTROL + H1 DONCHIAN + TARGET-PROXIMITY TIGHTEN)")
    print("=========================================================================================================================================")
    print(f"{'Strategy':58s} | {'Ph1 Pass(Ev)':13s} {'FD/FT':9s} {'D1(P25)':9s} | {'Ph2 Ev':6s} {'D2':4s} | {'TOT':5s} | {'P(Fnd)':6s} | {'EV/$540':8s}")
    print("-" * 138, flush=True)

    rows = []
    for lbl, c1, c2 in tests:
        p1 = eval_p(lib, c1, starts)
        p2 = eval_p(lib, c2, starts)
        pf = (p1["ev"] / 100.0) * (p2["ev"] / 100.0)
        tot = p1["med"] + p2["med"]
        ev_usd = pf * (14234.0 + 540.0) - 540.0
        print(f"{lbl:58s} | {p1['pass_pct']:5.1f}%({p1['ev']:5.1f}%) {p1['fd']:4.1f}/{p1['ft']:4.1f} {p1['med']:3d}d({p1['p25']:2d}) | {p2['ev']:5.1f}% {p2['med']:3d}d | {tot:4d}d | {pf*100:5.1f}% | ${ev_usd:+7.0f}", flush=True)
        rows.append(dict(label=lbl, ph1=p1, ph2=p2, tot_med_days=tot, p_funded_pct=round(pf * 100, 1), ev_usd=round(ev_usd, 0)))

    os.makedirs(RESULTS_DIR, exist_ok=True)
    pout = os.path.join(RESULTS_DIR, "stage25_speed_control.json")
    with open(pout, "w") as f:
        json.dump(rows, f, indent=2)
    print(f"\nSaved -> {pout} in {time.time()-t0:.1f}s!")


if __name__ == "__main__":
    main()
