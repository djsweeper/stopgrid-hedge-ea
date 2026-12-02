import os
import struct
import json
import time
import numpy as np
import pandas as pd
from run_exp1_2_4_xauusd import AdvEngine, mc30_eval

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
CROSS_DIR = os.path.join(BASE_DIR, "data", "cross")
RESULTS_DIR = os.path.join(BASE_DIR, "results")


def compute_atr(df, period=14):
    hi = df["mid_high"].values
    lo = df["mid_low"].values
    cl = df["mid_close"].values
    prev_cl = np.empty_like(cl)
    prev_cl[0] = df["mid_open"].values[0]
    prev_cl[1:] = cl[:-1]
    tr = np.maximum(hi - lo, np.maximum(np.abs(hi - prev_cl), np.abs(lo - prev_cl)))
    atr = np.empty_like(tr)
    atr[:period] = np.cumsum(tr[:period]) / np.arange(1, period + 1)
    alpha = 1.0 / period
    for i in range(period, len(tr)):
        atr[i] = atr[i - 1] * (1.0 - alpha) + tr[i] * alpha
    return atr


def prep_symbol(sym):
    out_bin = os.path.join(CROSS_DIR, f"{sym}_m1_prepped.bin")
    out_meta = os.path.join(CROSS_DIR, f"{sym}_m1_meta.npz")
    if os.path.exists(out_bin) and os.path.exists(out_meta):
        return out_bin, out_meta

    t0 = time.time()
    df_d1 = pd.read_parquet(os.path.join(CROSS_DIR, f"{sym}_D1_UTC.parquet"))
    df_m1 = pd.read_parquet(os.path.join(CROSS_DIR, f"{sym}_M1_UTC.parquet"))

    df_d1 = df_d1.assign(ts_utc=pd.to_datetime(df_d1["ts_utc"], utc=True)).sort_values("ts_utc").reset_index(drop=True)
    df_m1 = df_m1.assign(ts_utc=pd.to_datetime(df_m1["ts_utc"], utc=True)).sort_values("ts_utc").reset_index(drop=True)

    df_d1["atr14"] = compute_atr(df_d1, 14)
    df_d1["atr14_causal"] = df_d1["atr14"].shift(1).bfill()

    d1_map = pd.merge_asof(
        df_m1[["ts_utc"]],
        df_d1[["ts_utc", "atr14_causal"]].rename(columns={"atr14_causal": "atr_d1"}),
        on="ts_utc",
        direction="backward",
    )
    atr_d1 = d1_map["atr_d1"].bfill().values.astype(np.float64)
    atr_h1 = np.zeros_like(atr_d1)

    epoch = pd.Timestamp("1970-01-01 00:00:00", tz="UTC")
    ts_sec = ((df_m1["ts_utc"] - epoch) // pd.Timedelta("1s")).values.astype(np.int64)

    shifted = df_m1["ts_utc"] + pd.Timedelta(hours=2)
    roll_day_int = ((shifted.dt.floor("D") - epoch) // pd.Timedelta("1D")).values.astype(np.int64)
    shifted_wd = shifted.dt.day_of_week.values
    is_rollover = np.zeros(len(df_m1), dtype=np.int32)
    day_change = np.zeros(len(df_m1), dtype=bool)
    day_change[1:] = roll_day_int[1:] != roll_day_int[:-1]
    for idx in np.where(day_change)[0]:
        is_rollover[idx] = 3 if shifted_wd[idx] == 3 else 1

    utc_date = df_m1["ts_utc"].dt.floor("D")
    unique_days, day_idx = np.unique(utc_date.values, return_inverse=True)
    day_idx = day_idx.astype(np.int32)
    unique_day_sec = ((pd.to_datetime(unique_days, utc=True) - epoch) // pd.Timedelta("1s")).values.astype(np.int64)

    oos_ts = int(pd.Timestamp("2024-01-01 00:00:00", tz="UTC").timestamp())
    oos_idx = int(np.searchsorted(ts_sec, oos_ts))

    with open(out_bin, "wb") as f:
        f.write(struct.pack("<qqq", len(df_m1), len(unique_days), oos_idx))
        ts_sec.tofile(f)
        day_idx.tofile(f)
        is_rollover.tofile(f)
        for col in ["bid_open", "bid_high", "bid_low", "bid_close", "ask_open", "ask_high", "ask_low", "ask_close"]:
            df_m1[col].values.astype(np.float64).tofile(f)
        atr_d1.tofile(f)
        atr_h1.tofile(f)
        unique_day_sec.tofile(f)

    np.savez(out_meta, n_bars=len(df_m1), n_days=len(unique_days), oos_start_idx=oos_idx, unique_day_sec=unique_day_sec)
    print(f"Prepped {sym}: {len(df_m1):,} M1 bars, med ATR={np.median(atr_d1):.5f}, {time.time()-t0:.1f}s", flush=True)
    return out_bin, out_meta


def main():
    # Asset specs normalized so 1x D1 ATR on base_lot is ~$20-$30 USD across all 6 assets!
    assets = [
        ("XAUUSD", os.path.join(BASE_DIR, "data", "xauusd_m1_prepped.bin"), os.path.join(BASE_DIR, "data", "xauusd_m1_meta.npz"),
         dict(contract_size=100.0, is_jpy_quote=0, min_step_floor=1.0, base_lot=0.01, swap_long_annual=0.045, swap_short_annual=0.005)),
        ("EURUSD", None, None,
         dict(contract_size=100000.0, is_jpy_quote=0, min_step_floor=0.0005, base_lot=0.03, swap_long_annual=0.020, swap_short_annual=0.020)),
        ("GBPUSD", None, None,
         dict(contract_size=100000.0, is_jpy_quote=0, min_step_floor=0.0005, base_lot=0.02, swap_long_annual=0.020, swap_short_annual=0.020)),
        ("USDJPY", None, None,
         dict(contract_size=100000.0, is_jpy_quote=1, min_step_floor=0.05, base_lot=0.03, swap_long_annual=0.020, swap_short_annual=0.020)),
        ("BRENTCMDUSD", None, None,
         dict(contract_size=1000.0, is_jpy_quote=0, min_step_floor=0.20, base_lot=0.01, swap_long_annual=0.040, swap_short_annual=0.010)),
        ("LIGHTCMDUSD", None, None,
         dict(contract_size=1000.0, is_jpy_quote=0, min_step_floor=0.20, base_lot=0.01, swap_long_annual=0.040, swap_short_annual=0.010)),
    ]

    # Zero-retuned Stop-Grid Hedge rules directly from XAUUSD Stage 6!
    rules = [
        ("RuleA_ATR0.60_lm2.0_Dyn0.70", dict(step_mode=2, first_half=1, step_val=0.60, step_mult=1.0, lot_mult=2.0, target_mode=1, target_val=0.70)),
        ("RuleB_ATR1.25_lm1.75_Dyn0.70", dict(step_mode=2, first_half=0, step_val=1.25, step_mult=1.0, lot_mult=1.75, target_mode=1, target_val=0.70)),
        ("RuleC_ATR0.60_lm2.0_Decay6_0", dict(step_mode=2, first_half=1, step_val=0.60, step_mult=1.0, lot_mult=2.0, target_mode=1, target_val=0.70, decay_orders=6, decay_target_usd=0.0)),
    ]

    eng = None
    all_mc = []
    eq_series = {rname: {} for rname, _ in rules}

    for sym, bpath, mpath, aspec in assets:
        if bpath is None:
            bpath, mpath = prep_symbol(sym)
        if eng is None:
            eng = AdvEngine(bpath, mpath)
        else:
            eng.load(bpath, mpath)

        print(f"\n=== CROSS-ASSET VALIDATION (ZERO RE-TUNING): {sym} (base_lot={aspec['base_lot']}) ===", flush=True)
        for rname, rparams in rules:
            kw = {**aspec, **rparams, "initial_balance": 10000.0}
            mc = mc30_eval(eng, kw, f"{sym:11s} | {rname}")
            mc["symbol"] = sym
            mc["rule"] = rname
            all_mc.append(mc)

            # Detailed daily equity curve for Multi-Asset Portfolio check
            res_det, eq_det = eng.run_detailed(eng.make(**kw))
            if res_det["blown"] == 0:
                dates = pd.to_datetime(eng.unique_day_sec[: len(eq_det)], unit="s", utc=True)
                eq_series[rname][sym] = pd.Series(eq_det / 10000.0, index=dates)

    # Multi-Asset Portfolio evaluation over common overlap window (2017-12-01 -> 2026-06-08)
    print("\n=================================================================")
    print("MULTI-ASSET EQUAL-WEIGHT STOP-GRID HEDGE PORTFOLIO (2017-12 -> 2026-06)")
    print("=================================================================")
    port_summary = {}
    for rname, smap in eq_series.items():
        if len(smap) < 2:
            continue
        df_eq = pd.DataFrame(smap).sort_index().ffill().dropna()
        df_eq = df_eq.loc["2017-12-01":"2026-06-08"]
        # Rebase each asset to 1.0 at start of common overlap
        df_norm = df_eq / df_eq.iloc[0]
        rets = df_norm.pct_change().dropna()
        corr = rets.corr()
        avg_offdiag = (corr.values.sum() - len(corr)) / (len(corr) * (len(corr) - 1))

        port_eq = df_norm.mean(axis=1) * 10000.0
        peak = port_eq.cummax()
        dd = ((peak - port_eq) / peak * 100.0).max()
        yrs = (port_eq.index[-1] - port_eq.index[0]).total_seconds() / (365.25 * 86400.0)
        cagr = ((port_eq.iloc[-1] / 10000.0) ** (1.0 / yrs) - 1.0) * 100.0
        pret = port_eq.pct_change().dropna()
        sharpe = (pret.mean() / pret.std()) * np.sqrt(252.0)
        calmar = cagr / dd if dd > 0 else 0.0
        print(f"\n[{rname}] Assets ({len(smap)}): {list(smap.keys())}")
        print(f"  Avg Pairwise Corr = {avg_offdiag:+.3f} | End=${port_eq.iloc[-1]:,.0f} | CAGR={cagr:+.2f}% | EOD_MaxDD={dd:.1f}% | Calmar={calmar:.3f} | Sharpe={sharpe:.2f}")
        print("  Correlation Matrix:")
        print(corr.round(2).to_string())
        port_summary[rname] = {
            "assets": list(smap.keys()), "avg_corr": float(avg_offdiag),
            "end": float(port_eq.iloc[-1]), "cagr": float(cagr),
            "dd": float(dd), "calmar": float(calmar), "sharpe": float(sharpe),
        }

    with open(os.path.join(RESULTS_DIR, "exp3_cross_asset_summary.json"), "w") as f:
        json.dump({"mc": all_mc, "portfolios": port_summary}, f, indent=2, default=str)
    print("\nSaved results/exp3_cross_asset_summary.json!")


if __name__ == "__main__":
    main()
