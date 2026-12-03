import ctypes
import json
import os
import time
import numpy as np

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


class TurboEng24(ctypes.Structure):
    _fields_ = [
        ("slot", ctypes.c_int32), ("don_days", ctypes.c_int32), ("pyr_max", ctypes.c_int32), ("_pad", ctypes.c_int32),
        ("risk_pct", ctypes.c_double), ("trail_atr", ctypes.c_double),
        ("pyr_step_atr", ctypes.c_double), ("pyr_scale", ctypes.c_double),
    ]


class TurboRes24(ctypes.Structure):
    _fields_ = [("outcome", ctypes.c_int32), ("days_used", ctypes.c_int32), ("max_dd", ctypes.c_double)]


def eval_phase(lib, eng_list, starts, tgt, md, dcap=2.5):
    arr = (TurboEng24 * len(eng_list))(*eng_list)
    cs = (ctypes.c_int64 * len(starts))(*starts)
    out = (TurboRes24 * len(starts))()
    lib.run_s24_mc(arr, len(eng_list), cs, len(starts), float(tgt), float(md), float(dcap), out)
    np_ = sum(1 for r in out if r.outcome == 1)
    nfd = sum(1 for r in out if r.outcome == 2)
    nft = sum(1 for r in out if r.outcome == 3)
    nto = sum(1 for r in out if r.outcome == 0)
    med = int(np.median([r.days_used for r in out if r.outcome == 1])) if np_ else 999
    p25 = int(np.percentile([r.days_used for r in out if r.outcome == 1], 25)) if np_ else 999
    ev = 100.0 * np_ / max(1, np_ + nfd + nft)
    return dict(
        pass_pct=round(100.0 * np_ / len(starts), 1),
        fd=round(100.0 * nfd / len(starts), 1),
        ft=round(100.0 * nft / len(starts), 1),
        to=round(100.0 * nto / len(starts), 1),
        ev=round(ev, 1),
        med_d=med,
        p25_d=p25,
    )


def oh(don, rx, ro, pyr_max=1, pstep=1.5, pscale=0.5, tr=3.0):
    return [
        TurboEng24(0, don, pyr_max, 0, rx, tr, pstep, pscale),
        TurboEng24(1, don, pyr_max, 0, ro, tr, pstep, pscale),
        TurboEng24(2, don, pyr_max, 0, ro, tr, pstep, pscale),
    ]


def main():
    t0 = time.time()
    lib = ctypes.CDLL(os.path.join(BASE_DIR, "libstage24_turbo.so"))
    lib.load_s24.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_double, ctypes.c_double,
                             ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double]
    lib.run_s24_mc.argtypes = [ctypes.POINTER(TurboEng24), ctypes.c_int32, ctypes.POINTER(ctypes.c_int64),
                               ctypes.c_int32, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.POINTER(TurboRes24)]

    assert lib.load_s24(0, os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin").encode(), 100.0, 1.0, 0.25, 0.12, 7.0, 0.045, 0.005) == 0
    assert lib.load_s24(1, os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin").encode(), 1000.0, 0.20, 0.05, 0.025, 7.0, 0.04, 0.01) == 0
    assert lib.load_s24(2, os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin").encode(), 1000.0, 0.20, 0.05, 0.025, 7.0, 0.04, 0.01) == 0

    starts = np.linspace(1514764800, 1735689600, 300, dtype=np.int64)

    # All candidates: switch to Oil-Halved 55D King Funded ($14,234 avg 2Y cash) once funded!
    specs = [
        ("REF: Oil-Halved 55D King (2.25/1.125)",             oh(55, 0.0225, 0.01125)),
        ("A1: Oil-Halved 55D Boost (3.0/1.50)",               oh(55, 0.0300, 0.0150)),
        ("A2: Oil-Halved 55D Turbo (3.5/1.75)",               oh(55, 0.0350, 0.0175)),
        ("A3: Oil-Halved 55D Nitro (4.0/2.00)",               oh(55, 0.0400, 0.0200)),
        ("B1: Oil-Halved 40D Boost (3.0/1.50)",               oh(40, 0.0300, 0.0150)),
        ("B2: Oil-Halved 20D Boost (2.5/1.25)",               oh(20, 0.0250, 0.0125)),
        ("B3: Oil-Halved 20D Turbo (3.0/1.50)",               oh(20, 0.0300, 0.0150)),
        ("C1: Oil-Halved 55D + Pyr2 (2.25/1.125 | 1.5,0.75x)",oh(55, 0.0225, 0.01125, 2, 1.5, 0.75)),
        ("C2: Oil-Halved 55D + Pyr2 (2.5/1.25 | 1.5,1.0x)",   oh(55, 0.0250, 0.0125,  2, 1.5, 1.00)),
        ("C3: Oil-Halved 40D + Pyr2 (2.25/1.125 | 1.5,1.0x)", oh(40, 0.0225, 0.01125, 2, 1.5, 1.00)),
        ("C4: Oil-Halved 40D + Pyr3 (2.0/1.0 | 1.25,0.75x)",  oh(40, 0.0200, 0.0100,  3, 1.25, 0.75)),
        ("C5: Oil-Halved 20D + Pyr2 (2.0/1.0 | 1.5,1.0x)",    oh(20, 0.0200, 0.0100,  2, 1.5, 1.00)),
        ("C6: Oil-Halved 20D + Pyr3 (1.8/0.9 | 1.0,0.75x)",   oh(20, 0.0180, 0.0090,  3, 1.0, 0.75)),
        ("C7: Oil-Halved 10D + Pyr2 (1.8/0.9 | 1.5,1.0x)",    oh(10, 0.0180, 0.0090,  2, 1.5, 1.00, 2.5)),
        ("D1: Multi-OH (10D+20D+55D | XAU 1+1+1.5 / Oil /2)",
            oh(10, 0.010, 0.005, 1, 0, 0, 2.5) + oh(20, 0.010, 0.005, 1, 0, 0, 3.0) + oh(55, 0.015, 0.0075, 1, 0, 0, 3.0)),
        ("D2: Multi-OH Fast (5D+10D+20D | XAU 1+1+1.5 / Oil /2)",
            oh(5, 0.010, 0.005, 1, 0, 0, 2.0) + oh(10, 0.010, 0.005, 1, 0, 0, 2.5) + oh(20, 0.015, 0.0075, 1, 0, 0, 3.0)),
    ]

    print("====================================================================================================================================")
    print("STAGE 24: FTMO $100k SWING TURBO SPRINTER LAB (300 STARTS EACH PH1/PH2 | FUNDED EV ASSUMES SWITCH TO OIL-HALVED 55D KING $14,234)")
    print("====================================================================================================================================")
    print(f"{'Strategy':54s} | {'Ph1 Pass(Ev)':13s} {'FD/FT':9s} {'D1':4s} | {'Ph2 Ev':6s} {'D2':4s} | {'TOT':5s} | {'P(Fnd)':6s} | {'EV/$540':8s}")
    print("-" * 132, flush=True)

    rows = []
    for lbl, engs in specs:
        p1 = eval_phase(lib, engs, starts, 10.0, 365.0)
        p2 = eval_phase(lib, engs, starts, 5.0, 180.0)
        pf = (p1["ev"] / 100.0) * (p2["ev"] / 100.0)
        tot_d = p1["med_d"] + p2["med_d"]
        ev_usd = pf * (14234.0 + 540.0) - 540.0
        print(f"{lbl:54s} | {p1['pass_pct']:5.1f}%({p1['ev']:5.1f}%) {p1['fd']:4.1f}/{p1['ft']:4.1f} {p1['med_d']:3d}d | {p2['ev']:5.1f}% {p2['med_d']:3d}d | {tot_d:4d}d | {pf*100:5.1f}% | ${ev_usd:+7.0f}", flush=True)
        rows.append(dict(label=lbl, ph1=p1, ph2=p2, tot_med_days=tot_d, p_funded_pct=round(pf * 100, 1), ev_usd=round(ev_usd, 0)))

    os.makedirs(RESULTS_DIR, exist_ok=True)
    pout = os.path.join(RESULTS_DIR, "stage24_ftmo_turbo.json")
    with open(pout, "w") as f:
        json.dump(rows, f, indent=2)
    print(f"\nSaved -> {pout} in {time.time()-t0:.1f}s!")


if __name__ == "__main__":
    main()
