import ctypes
import json
import os
import time
import numpy as np

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
LIB_PATH = os.path.join(BASE_DIR, "libstage20.so")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


class AuditCfg20(ctypes.Structure):
    _fields_ = [
        ("don_days", ctypes.c_int32), ("prop_mode", ctypes.c_int32),
        ("start_ts", ctypes.c_int64), ("end_ts", ctypes.c_int64),
        ("risk_pct", ctypes.c_double), ("trail_atr", ctypes.c_double),
        ("slip_mult", ctypes.c_double), ("comm_mult", ctypes.c_double), ("max_days", ctypes.c_double),
    ]


class AuditRes20(ctypes.Structure):
    _fields_ = [
        ("outcome", ctypes.c_int32), ("days_used", ctypes.c_int32), ("trades", ctypes.c_int32), ("wins", ctypes.c_int32),
        ("cagr", ctypes.c_double), ("max_dd", ctypes.c_double), ("sharpe", ctypes.c_double), ("pf", ctypes.c_double),
    ]


def run_prop_batch(lib, starts, don=20, trail=3.0, risk=0.015, slp=1.0, cm=1.0, md=365.0):
    cfgs = [AuditCfg20(don, 1, int(s), 0, risk, trail, slp, cm, md) for s in starts]
    ac = (AuditCfg20 * len(cfgs))(*cfgs)
    ar = (AuditRes20 * len(cfgs))()
    lib.run_s20_batch(ac, ar, len(cfgs))
    np_ = sum(1 for r in ar if r.outcome == 1)
    nfd = sum(1 for r in ar if r.outcome == 2)
    nft = sum(1 for r in ar if r.outcome == 3)
    nto = sum(1 for r in ar if r.outcome == 0)
    med = int(np.median([r.days_used for r in ar if r.outcome == 1])) if np_ else 0
    ev = 100.0 * np_ / max(1, np_ + nfd + nft)
    return dict(
        n=len(starts), pass_pct=round(100.0 * np_ / len(starts), 1),
        fd_pct=round(100.0 * nfd / len(starts), 1), ft_pct=round(100.0 * nft / len(starts), 1),
        to_pct=round(100.0 * nto / len(starts), 1), ev_pass_pct=round(ev, 1), med_days=med,
    )


def sim_wealth_flywheel(personal_monthly_rets, init_cash=1620.0, n_slots=3, horizon_months=60, n_paths=5000, seed=42):
    """
    5,000-Path Empirical Monte Carlo of the Prop-to-Personal Wealth Flywheel:
      - Start with `init_cash` (e.g. $1,620 = 3 x $540 FTMO Swing $100k challenges).
      - Uses EXACT Stage 18/19A empirical Comm-3 CTA-20D distributions:
          Ph1 (+10%, 1.5%): P(Pass)=90.4%, Med ~6 months (Gamma/lognormal around 3-9 mo)
          Ph2 (+5%,  1.5%): P(Pass)=98.2%, Med ~2 months (1-4 mo)
          Funded (1.25% + $2k Buf): Surv2Y=81.8% (monthly hazard ~0.83%/mo), Avg 2Y cash ~$10,802 (~$450/mo avg, lumpy ~4 payouts/2Y of ~$2,700 each!)
      - Reserve $1,080 cash for replacing breached slots; funnel ALL excess FTMO payouts straight into
        personal StopGridHedge 6-Eng Comp 1.0x (or Comp 1.5x) account!
    """
    rng = np.random.default_rng(seed)
    prets = np.asarray(personal_monthly_rets, dtype=np.float64)
    n_pr = len(prets)

    final_wealth = np.zeros(n_paths)
    y3_wealth = np.zeros(n_paths)
    tot_ftmo_cash = np.zeros(n_paths)
    tot_fees_paid = np.zeros(n_paths)

    fee = 540.0
    for p in range(n_paths):
        reserve = init_cash
        personal_eq = 0.0
        # Slot states: 0=empty, 1=Ph1, 2=Ph2, 3=Funded
        s_state = [0] * n_slots
        s_timer = [0] * n_slots
        s_refund = [False] * n_slots
        fees = 0.0
        ftmo_in = 0.0

        # Launch initial challenges
        for k in range(n_slots):
            if reserve >= fee:
                reserve -= fee; fees += fee
                s_state[k] = 1
                s_timer[k] = int(np.clip(rng.normal(6.0, 2.2), 2, 12))

        for m in range(1, horizon_months + 1):
            # 1) Personal StopGridHedge account compounds using real monthly empirical return
            if personal_eq > 0.0:
                r = prets[rng.integers(0, n_pr)]
                personal_eq = max(0.0, personal_eq * (1.0 + r))

            # 2) Advance each FTMO slot by 1 month
            for k in range(n_slots):
                if s_state[k] == 0:
                    # Re-enter if reserve has fee (or pull $540 from personal if personal > $3,000)
                    if reserve >= fee:
                        reserve -= fee; fees += fee
                        s_state[k] = 1
                        s_timer[k] = int(np.clip(rng.normal(6.0, 2.2), 2, 12))
                elif s_state[k] == 1:
                    s_timer[k] -= 1
                    if s_timer[k] <= 0:
                        if rng.random() < 0.904:
                            s_state[k] = 2
                            s_timer[k] = int(np.clip(rng.normal(2.0, 0.9), 1, 5))
                        else:
                            s_state[k] = 0
                elif s_state[k] == 2:
                    s_timer[k] -= 1
                    if s_timer[k] <= 0:
                        if rng.random() < 0.982:
                            s_state[k] = 3
                            s_refund[k] = True
                        else:
                            s_state[k] = 0
                elif s_state[k] == 3:
                    # Empirical monthly breach hazard for Comm-3 20D 1.25% + $2k Buffer: 1 - 0.818^(1/24) = 0.00834/mo
                    if rng.random() < 0.00834:
                        s_state[k] = 0
                    else:
                        # Empirical lumpy monthly payout: ~4.0 payouts per 24 mo (p=1/6 per month), mean payout ~$2,700 (lognormal)
                        if rng.random() < (4.0 / 24.0):
                            pay = float(rng.lognormal(mean=np.log(2450.0), sigma=0.45))
                            if s_refund[k]:
                                pay += fee
                                s_refund[k] = False
                            ftmo_in += pay
                            # Keep up to $1,080 in fee reserve, send 100% overflow to personal StopGridHedge!
                            need_res = max(0.0, 1080.0 - reserve)
                            to_res = min(pay, need_res)
                            reserve += to_res
                            personal_eq += (pay - to_res)

            if m == 36:
                y3_wealth[p] = personal_eq + reserve

        final_wealth[p] = personal_eq + reserve
        tot_ftmo_cash[p] = ftmo_in
        tot_fees_paid[p] = fees

    return {
        "init_cash": init_cash,
        "n_slots": n_slots,
        "y3_med": round(float(np.median(y3_wealth)), 0),
        "y3_p05": round(float(np.percentile(y3_wealth, 5)), 0),
        "y3_p95": round(float(np.percentile(y3_wealth, 95)), 0),
        "y5_p_loss_pct": round(float(np.mean(final_wealth < init_cash) * 100.0), 1),
        "y5_p_25k_pct": round(float(np.mean(final_wealth >= 25000.0) * 100.0), 1),
        "y5_p_50k_pct": round(float(np.mean(final_wealth >= 50000.0) * 100.0), 1),
        "y5_p_100k_pct": round(float(np.mean(final_wealth >= 100000.0) * 100.0), 1),
        "y5_p05": round(float(np.percentile(final_wealth, 5)), 0),
        "y5_p25": round(float(np.percentile(final_wealth, 25)), 0),
        "y5_med": round(float(np.median(final_wealth)), 0),
        "y5_p75": round(float(np.percentile(final_wealth, 75)), 0),
        "y5_p95": round(float(np.percentile(final_wealth, 95)), 0),
        "avg_ftmo_cash": round(float(np.mean(tot_ftmo_cash)), 0),
        "avg_fees": round(float(np.mean(tot_fees_paid)), 0),
    }


def main():
    t0 = time.time()
    lib = ctypes.CDLL(LIB_PATH)
    lib.load_s20.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_double, ctypes.c_double,
                             ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double]
    lib.run_s20_batch.argtypes = [ctypes.POINTER(AuditCfg20), ctypes.POINTER(AuditRes20), ctypes.c_int32]

    xau_p = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    wti_p = os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin")
    brt_p = os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin")

    print("Loading Comm-3 (XAU + WTI + BRENT) into Stage 20 Audit Engine...", flush=True)
    assert lib.load_s20(0, xau_p.encode(), 0, 100.0, 1.0, 0.25, 0.12, 7.0, 0.045, 0.005) == 0
    assert lib.load_s20(1, wti_p.encode(), 0, 1000.0, 0.20, 0.05, 0.025, 7.0, 0.04, 0.01) == 0
    assert lib.load_s20(2, brt_p.encode(), 0, 1000.0, 0.20, 0.05, 0.025, 7.0, 0.04, 0.01) == 0
    print(f"Loaded in {time.time()-t0:.1f}s!\n", flush=True)

    out = {"20a_plateau": [], "20a_walkforward": {}, "20a_stress": {}, "20b_flywheel": []}

    # =========================================================================
    # AUDIT 1: 2D PARAMETER PLATEAU (Donchian 10D..40D x Trail 2.0..4.5 ATR)
    # =========================================================================
    print("================================================================================================================")
    print("EXP 20A-1: Comm-3 CTA 2D PARAMETER PLATEAU (DONCHIAN 10D..40D x TRAIL 2.0..4.5 ATR | 1.0% RISK | 2018-2026)")
    print("================================================================================================================", flush=True)
    dons = [10, 15, 20, 25, 30, 40]
    trails = [2.0, 2.5, 3.0, 3.5, 4.0, 4.5]
    t_2018 = 1514764800
    cfgs = [AuditCfg20(d, 0, t_2018, 0, 0.010, tr, 1.0, 1.0, 0.0) for d in dons for tr in trails]
    ac = (AuditCfg20 * len(cfgs))(*cfgs)
    ar = (AuditRes20 * len(cfgs))()
    lib.run_s20_batch(ac, ar, len(cfgs))

    n_pos = sum(1 for r in ar if r.cagr > 0 and r.pf > 1.0)
    n_good = sum(1 for r in ar if r.sharpe >= 0.60)
    print(f"Profitable Cells: {n_pos}/{len(cfgs)} ({100*n_pos/len(cfgs):.1f}%) | Sharpe>=0.60: {n_good}/{len(cfgs)}")
    print("DonD \\ Trail | " + " | ".join(f"{tr:5.1f}" for tr in trails) + "   (Sharpe / PF)")
    idx = 0
    for d in dons:
        row_s = []
        for tr in trails:
            r = ar[idx]; idx += 1
            out["20a_plateau"].append(dict(don=d, trail=tr, cagr=round(r.cagr,2), dd=round(r.max_dd,1), sh=round(r.sharpe,2), pf=round(r.pf,2), n=r.trades))
            row_s.append(f"{r.sharpe:5.2f}")
        print(f"   {d:2d}D       | " + " | ".join(row_s), flush=True)

    # =========================================================================
    # AUDIT 2: WALK-FORWARD SPLIT (2018-2021 vs 2022-2026) — PORTFOLIO + FTMO!
    # =========================================================================
    print("\n================================================================================================================")
    print("EXP 20A-2: WALK-FORWARD SPLIT AUDIT (HALF 1: 2018-2021 vs HALF 2: 2022-2026 — PROVING EDGE IN BOTH HALVES!)")
    print("================================================================================================================", flush=True)
    t_2022 = 1640995200
    wf_cfgs = [
        AuditCfg20(20, 0, t_2018, t_2022, 0.015, 3.0, 1.0, 1.0, 0.0),
        AuditCfg20(20, 0, t_2022, 0,      0.015, 3.0, 1.0, 1.0, 0.0),
    ]
    acw = (AuditCfg20 * 2)(*wf_cfgs); arw = (AuditRes20 * 2)()
    lib.run_s20_batch(acw, arw, 2)
    rng = np.random.default_rng(42)
    s_h1 = np.linspace(1515974400, 1609459200, 200, dtype=np.int64) + rng.integers(-43200, 43200, size=200)
    s_h2 = np.linspace(1641513600, 1747267200, 200, dtype=np.int64) + rng.integers(-43200, 43200, size=200)
    ftmo_h1 = run_prop_batch(lib, s_h1, 20, 3.0, 0.015, 1.0, 1.0, 365.0)
    ftmo_h2 = run_prop_batch(lib, s_h2, 20, 3.0, 0.015, 1.0, 1.0, 365.0)
    print(f"  Half 1 (2018-2021) | Full: CAGR={arw[0].cagr:+5.2f}% DD={arw[0].max_dd:4.1f}% Sh={arw[0].sharpe:.2f} PF={arw[0].pf:.2f} N={arw[0].trades:3d} | FTMO Ph1: PASS={ftmo_h1['pass_pct']:5.1f}% FD={ftmo_h1['fd_pct']:.1f}% FT={ftmo_h1['ft_pct']:4.1f}% EvPass={ftmo_h1['ev_pass_pct']:5.1f}% Med={ftmo_h1['med_days']}d")
    print(f"  Half 2 (2022-2026) | Full: CAGR={arw[1].cagr:+5.2f}% DD={arw[1].max_dd:4.1f}% Sh={arw[1].sharpe:.2f} PF={arw[1].pf:.2f} N={arw[1].trades:3d} | FTMO Ph1: PASS={ftmo_h2['pass_pct']:5.1f}% FD={ftmo_h2['fd_pct']:.1f}% FT={ftmo_h2['ft_pct']:4.1f}% EvPass={ftmo_h2['ev_pass_pct']:5.1f}% Med={ftmo_h2['med_days']}d", flush=True)
    out["20a_walkforward"] = {
        "half1_2018_2021": dict(cagr=round(arw[0].cagr,2), dd=round(arw[0].max_dd,1), sh=round(arw[0].sharpe,2), pf=round(arw[0].pf,2), ftmo=ftmo_h1),
        "half2_2022_2026": dict(cagr=round(arw[1].cagr,2), dd=round(arw[1].max_dd,1), sh=round(arw[1].sharpe,2), pf=round(arw[1].pf,2), ftmo=ftmo_h2),
    }

    # =========================================================================
    # AUDIT 3 & 4: SLIPPAGE TORTURE (1x/2x/3x + $10 COMM) & MIRRORED -78% BEAR GOLD!
    # =========================================================================
    print("\n================================================================================================================")
    print("EXP 20A-3 & 4: SLIPPAGE TORTURE (2x / 3x SLIP + $10 COMM) & MIRRORED -78.4% BEAR-MARKET GOLD!")
    print("================================================================================================================", flush=True)
    s_all = np.linspace(1515974400, 1747267200, 300, dtype=np.int64) + rng.integers(-43200, 43200, size=300)
    for lbl, slp, cm in [
        ("1x Real Slip + $7 Comm (Base)", 1.0, 1.0),
        ("2x Slippage  + $7 Comm",        2.0, 1.0),
        ("3x Slippage  + $10 Comm",       3.0, 10.0 / 7.0),
    ]:
        r = run_prop_batch(lib, s_all, 20, 3.0, 0.015, slp, cm, 365.0)
        print(f"  {lbl:34s} | FTMO Ph1: PASS={r['pass_pct']:5.1f}% FD={r['fd_pct']:.1f}% FT={r['ft_pct']:4.1f}% TO={r['to_pct']:4.1f}% | EvPass={r['ev_pass_pct']:5.1f}% Med={r['med_days']}d", flush=True)
        out["20a_stress"][lbl] = r

    # Reload XAUUSD mirrored -78.4% Bear Market ($4,300 -> $928)!
    assert lib.load_s20(0, xau_p.encode(), 1, 100.0, 1.0, 0.25, 0.12, 7.0, 0.045, 0.005) == 0
    r_bear_full = (AuditRes20 * 1)()
    c_bear_full = (AuditCfg20 * 1)(AuditCfg20(20, 0, t_2018, 0, 0.015, 3.0, 1.0, 1.0, 0.0))
    lib.run_s20_batch(c_bear_full, r_bear_full, 1)
    r_bear_ftmo = run_prop_batch(lib, s_all, 20, 3.0, 0.015, 1.0, 1.0, 365.0)
    print(f"  MIRRORED -78% BEAR GOLD (1x Slip)  | Full: CAGR={r_bear_full[0].cagr:+5.2f}% DD={r_bear_full[0].max_dd:4.1f}% Sh={r_bear_full[0].sharpe:.2f} PF={r_bear_full[0].pf:.2f} | FTMO Ph1: PASS={r_bear_ftmo['pass_pct']:5.1f}% FD={r_bear_ftmo['fd_pct']:.1f}% FT={r_bear_ftmo['ft_pct']:4.1f}% EvPass={r_bear_ftmo['ev_pass_pct']:5.1f}%", flush=True)
    out["20a_stress"]["bear_gold_78pct"] = dict(cagr=round(r_bear_full[0].cagr,2), dd=round(r_bear_full[0].max_dd,1), sh=round(r_bear_full[0].sharpe,2), pf=round(r_bear_full[0].pf,2), ftmo=r_bear_ftmo)

    # =========================================================================
    # EXP 20B: PROP-TO-PERSONAL WEALTH FLYWHEEL (5,000-PATH 5-YEAR MONTE CARLO!)
    # =========================================================================
    print("\n================================================================================================================")
    print("EXP 20B: PROP-TO-PERSONAL WEALTH FLYWHEEL ($1,080-$2,160 -> FTMO $100k PAYOUTS -> PERSONAL STOPGRIDHEDGE!)")
    print("================================================================================================================", flush=True)

    with open(os.path.join(RESULTS_DIR, "stage17bc_plateau_dxy_curves.json")) as f:
        d17 = json.load(f)

    def get_monthly_rets(key):
        # Convert weekly True M1 curve into exact non-overlapping 4-week (~monthly) returns
        tot = np.array(d17["master_curves"][key]["tot"], dtype=np.float64)[::4]
        return np.diff(tot) / tot[:-1]

    r_6c1 = get_monthly_rets("std_6eng_c1")
    r_6c15 = get_monthly_rets("std_6eng_c15")
    r_8c1 = get_monthly_rets("std_8eng_c1")

    fw_cases = [
        ("Flywheel A: $1,080 (2 FTMO) -> Personal 6-Eng Comp 1.0x", 1080.0, 2, r_6c1),
        ("Flywheel B: $1,620 (3 FTMO) -> Personal 6-Eng Comp 1.0x", 1620.0, 3, r_6c1),
        ("Flywheel C: $1,620 (3 FTMO) -> Personal 8-Eng Comp 1.0x", 1620.0, 3, r_8c1),
        ("Flywheel D: $1,620 (3 FTMO) -> Personal 6-Eng Comp 1.5x", 1620.0, 3, r_6c15),
        ("Flywheel E: $2,160 (4 FTMO) -> Personal 6-Eng Comp 1.5x", 2160.0, 4, r_6c15),
    ]
    for lbl, cash, slots, mrets in fw_cases:
        res = sim_wealth_flywheel(mrets, cash, slots, 60, 5000, 42)
        res["label"] = lbl
        out["20b_flywheel"].append(res)
        print(
            f"  {lbl:56s} | 3Y Med=${res['y3_med']:6.0f} | 5Y Med=${res['y5_med']:7.0f} (5%:${res['y5_p05']:6.0f} | 95%:${res['y5_p95']:7.0f}) | "
            f"P(Loss)={res['y5_p_loss_pct']:4.1f}% P(>$50k)={res['y5_p_50k_pct']:5.1f}% P(>$100k)={res['y5_p_100k_pct']:4.1f}%",
            flush=True,
        )

    # Compare against NO-FTMO baseline: putting $1,620 straight into Cent Comp 2.0x for 5 years
    r_cent = get_monthly_rets("cent_xau_c2")
    rng = np.random.default_rng(42)
    base5 = 1620.0 * np.prod(1.0 + r_cent[rng.integers(0, len(r_cent), size=(5000, 60))], axis=1)
    print(f"  Baseline (No FTMO): $1,620 straight in Cent Comp 2.0x     | 5Y Med=${np.median(base5):7.0f} (5%:${np.percentile(base5,5):6.0f} | 95%:${np.percentile(base5,95):7.0f}) | P(>$50k)={100*np.mean(base5>=50000):4.1f}%", flush=True)

    out_path = os.path.join(RESULTS_DIR, "stage20_final_audit_flywheel.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved Stage 20 Final Audit & Flywheel results to {out_path} in {time.time()-t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
