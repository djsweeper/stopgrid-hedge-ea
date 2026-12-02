import os
import numpy as np
import pandas as pd
from run_stage13_suite import Stage13Engine, EngSpec, mk_eng, mc20_eval, BASE_DIR, CROSS_DIR


def clone_e(base_e, **chg):
    d = {f[0]: getattr(base_e, f[0]) for f in EngSpec._fields_}
    d.update(chg)
    return EngSpec(**d)


def main():
    eng = Stage13Engine()
    xau_bin = os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin")
    xau_meta = os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz")

    e_aw90 = mk_eng(anchor_mode=0, step_from_channel=0, step_val=0.90, step_mult=1.0)
    e_d24 = mk_eng(anchor_mode=2, step_from_channel=1, step_mult=1.0)
    e_d48t = clone_e(mk_eng(anchor_mode=4, step_from_channel=1, step_mult=1.0), tilt_mode=1, tilt_lot_mult=2.0)

    STD1 = dict(
        initial_balance=10000.0, comm_per_lot=7.0,
        swap_long_annual=0.045, swap_short_annual=0.005,
        slippage_entry=0.25, slippage_close=0.12,
    )

    print("=== PART 1: XAUUSD CHAMP #1 (Dual Don24+Don48T2) & CHAMP #2 (Solo Don48T2) — STATIC & COMPOUNDING RISK LADDER (BULL 1x SLIP) ===", flush=True)
    eng.load(xau_bin, xau_meta, 0, 1.0)

    for cname, e0, e1 in [("Champ#1 Dual24+48T2", e_d24, e_d48t), ("Champ#2 Solo48T2", e_d48t, None)]:
        print(f"\n--- {cname} (Standard $10,000, Real Slip 1x) ---")
        for m in [1, 2, 3, 4]:
            ce0 = clone_e(e0, base_lot=0.01 * m)
            ce1 = clone_e(e1, base_lot=0.01 * m) if e1 else None
            r_mc = mc20_eval(eng, ce0, ce1, STD1, f"Static {m}x", quiet=True)
            rd, eq = eng.run_detailed(eng.make(ce0, ce1, **STD1))
            fin = rd["final_equity"]
            avg_m = (fin - 10000.0) / 116.0
            print(
                f"  Static {m}x (0.0{m} fixed)   | MC={r_mc['mc_tot']:2d}/20 | $10k->${fin:10,.0f} (+${fin-10000:9,.0f}) | "
                f"CAGR={rd['cagr_pct']:+6.2f}% | Avg/mo=${avg_m:+7,.0f} | M1 DD={rd['max_dd_pct']:5.1f}% (-${rd['max_dd_usd']:8,.0f}) | Cal={rd['calmar']:4.2f}",
                flush=True,
            )
        for unit_lbl, unit_val in [("Comp 1x ($10k/0.01)", 10000), ("Comp 2x ($5k/0.01)", 5000),
                                   ("Comp 3x ($3.3k/0.01)", 3333), ("Comp 4x ($2.5k/0.01)", 2500)]:
            env_c = {**STD1, "_pad": unit_val}
            r_mc = mc20_eval(eng, e0, e1, env_c, unit_lbl, quiet=True)
            rd, eq = eng.run_detailed(eng.make(e0, e1, **env_c))
            fin = rd["final_equity"]
            avg_m = (fin - 10000.0) / 116.0
            print(
                f"  {unit_lbl:22s} | MC={r_mc['mc_tot']:2d}/20 | $10k->${fin:10,.0f} (+${fin-10000:9,.0f}) | "
                f"CAGR={rd['cagr_pct']:+6.2f}% | Avg/mo=${avg_m:+7,.0f} | M1 DD={rd['max_dd_pct']:5.1f}% (-${rd['max_dd_usd']:8,.0f}) | Cal={rd['calmar']:4.2f}",
                flush=True,
            )

    print("\n=== PART 2: BEAR -78.4% SURVIVAL CHECK AT 1x, 2x & 3x COMPOUNDING ===", flush=True)
    eng.load(xau_bin, xau_meta, 1, 1.0)
    for cname, e0, e1 in [("Champ#1 Dual24+48T2", e_d24, e_d48t), ("Champ#2 Solo48T2", e_d48t, None)]:
        for unit_lbl, unit_val in [("Comp 1x ($10k)", 10000), ("Comp 2x ($5k)", 5000), ("Comp 3x ($3.3k)", 3333)]:
            mc20_eval(eng, e0, e1, {**STD1, "_pad": unit_val}, f"BEAR | {cname:19s} {unit_lbl}", quiet=False)

    print("\n=== PART 3: CHAMP #3 (NEW 6-ENGINE) — STATIC & COMPOUNDED RISK LADDER ($10,000 STANDARD, 1x SLIP) ===", flush=True)

    def get_dp(bp, mp, e0, e1, env):
        eng.load(bp, mp, 0, 1.0)
        r, eq = eng.run_detailed(eng.make(e0, e1, **env))
        dates = pd.to_datetime(eng.unique_day_sec[:len(eq)], unit="s", utc=True).normalize()
        s = pd.Series(eq, index=dates)
        return s.diff().fillna(s.iloc[0] - 10000.0)

    dp1 = get_dp(xau_bin, xau_meta, e_d24, e_d48t, STD1)
    dp_aw = get_dp(xau_bin, xau_meta, e_aw90, None, STD1)
    dp_wti = get_dp(
        os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "LIGHTCMDUSD_m1_meta.npz"),
        mk_eng(anchor_mode=0, step_from_channel=0, step_val=0.90, step_mult=1.0, lot_mult=2.5, target_val=1.10, base_lot=0.01), None,
        dict(initial_balance=10000.0, contract_size=1000.0, min_step_floor=0.20, comm_per_lot=7.0, slippage_entry=0.05, slippage_close=0.025, swap_long_annual=0.04, swap_short_annual=0.01),
    )
    dp_brt = get_dp(
        os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_prepped.bin"), os.path.join(CROSS_DIR, "BRENTCMDUSD_m1_meta.npz"),
        mk_eng(anchor_mode=0, step_from_channel=0, first_half=0, step_val=0.90, step_mult=1.2, lot_mult=2.5, target_val=0.60, base_lot=0.01), None,
        dict(initial_balance=10000.0, contract_size=1000.0, min_step_floor=0.20, comm_per_lot=7.0, slippage_entry=0.05, slippage_close=0.025, swap_long_annual=0.04, swap_short_annual=0.01),
    )
    dp_jpy = get_dp(
        os.path.join(CROSS_DIR, "USDJPY_m1_prepped.bin"), os.path.join(CROSS_DIR, "USDJPY_m1_meta.npz"),
        mk_eng(anchor_mode=0, step_from_channel=0, first_half=0, step_val=0.60, step_mult=1.2, lot_mult=2.0, target_val=0.60, base_lot=0.03), None,
        dict(initial_balance=10000.0, contract_size=100000.0, is_jpy_quote=1, min_step_floor=0.05, comm_per_lot=7.0, slippage_entry=0.02, slippage_close=0.01, swap_long_annual=0.02, swap_short_annual=0.02),
    )

    df6 = pd.concat([dp1, dp_aw, dp_wti, dp_brt, dp_jpy], axis=1, sort=True).fillna(0.0).sum(axis=1)
    dret6 = df6 / 10000.0

    for mode_lbl, is_comp in [("STATIC (Fixed Lot)", False), ("COMPOUNDED (Auto-Scale Lot with Equity)", True)]:
        print(f"\n--- Champ #3: NEW 6-Engine Standard | {mode_lbl} ---")
        for m in [1.0, 1.5, 2.0, 2.5, 3.0]:
            if not is_comp:
                eq = 10000.0 + (df6 * m).cumsum()
            else:
                vals = [10000.0]
                for r in dret6.values:
                    cur = vals[-1]
                    mult = min(50.0, max(1.0, (cur / 10000.0)) * m)
                    nxt = cur + (r * 10000.0) * mult
                    if nxt <= 1000.0:
                        vals.append(0.0)
                        break
                    vals.append(nxt)
                eq = pd.Series(vals[1:], index=dret6.index[:len(vals) - 1])
            if float(eq.min()) <= 1000.0:
                print(f"  Risk {m:.1f}x | BLOWN (Stop-Out!)", flush=True)
                continue
            yrs = (eq.index[-1] - eq.index[0]).days / 365.25
            fin = float(eq.iloc[-1])
            cagr = ((fin / 10000.0) ** (1.0 / yrs) - 1.0) * 100.0
            pk = eq.cummax()
            dd_p = float(((pk - eq) / pk * 100.0).max())
            dd_u = float((pk - eq).max())
            cal = cagr / dd_p
            avg_m = (fin - 10000.0) / 121.0
            print(
                f"  Risk {m:.1f}x | $10k->${fin:11,.0f} (+${fin-10000:10,.0f}) | CAGR={cagr:+6.2f}% | "
                f"Avg/mo=${avg_m:+8,.0f} | DailyDD={dd_p:5.1f}% (-${dd_u:9,.0f}) | Cal={cal:4.2f}",
                flush=True,
            )


if __name__ == "__main__":
    main()
