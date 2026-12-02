import os
import json
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

DATA_DIR = "/home/antigravity/xauusd_grid_martingale/data"

def inspect():
    for tf in ["D1", "H1", "M1"]:
        path = os.path.join(DATA_DIR, f"XAUUSD_{tf}_UTC.parquet")
        pf = pq.ParquetFile(path)
        print(f"=== {tf} ({pf.metadata.num_rows:,} rows) ===")
        print("Schema:", pf.schema_arrow)
        df = pd.read_parquet(path)
        print("Head:")
        print(df[["ts_utc", "bid_open", "bid_close", "ask_close", "spread_avg", "tick_count"]].head(3))
        print("Tail:")
        print(df[["ts_utc", "bid_open", "bid_close", "ask_close", "spread_avg", "tick_count"]].tail(3))
        print()

    # Detailed yearly stats on D1 & M1
    df_d1 = pd.read_parquet(os.path.join(DATA_DIR, "XAUUSD_D1_UTC.parquet"))
    df_d1["ts_utc"] = pd.to_datetime(df_d1["ts_utc"], utc=True)
    df_d1["year"] = df_d1["ts_utc"].dt.year
    df_d1["tr"] = np.maximum(
        df_d1["mid_high"] - df_d1["mid_low"],
        np.maximum(
            np.abs(df_d1["mid_high"] - df_d1["mid_close"].shift(1)),
            np.abs(df_d1["mid_low"] - df_d1["mid_close"].shift(1)),
        ),
    )
    df_d1["atr14"] = df_d1["tr"].rolling(14).mean()
    df_d1["atr14_pct"] = df_d1["atr14"] / df_d1["mid_close"] * 100.0

    yearly = df_d1.groupby("year").agg(
        bars=("mid_close", "count"),
        open_px=("mid_open", "first"),
        close_px=("mid_close", "last"),
        low_px=("mid_low", "min"),
        high_px=("mid_high", "max"),
        avg_atr14_usd=("atr14", "mean"),
        max_atr14_usd=("atr14", "max"),
        avg_atr14_pct=("atr14_pct", "mean"),
        avg_spread=("spread_avg", "mean"),
    )
    yearly["return_pct"] = (yearly["close_px"] / yearly["open_px"] - 1.0) * 100.0
    print("=== XAUUSD Yearly Regime Summary (D1) ===")
    print(yearly.to_string(float_format=lambda x: f"{x:,.2f}"))

    # Check largest sustained one-way runs (drawdowns & run-ups without X% pullback) on H1
    df_h1 = pd.read_parquet(os.path.join(DATA_DIR, "XAUUSD_H1_UTC.parquet"))
    df_h1["ts_utc"] = pd.to_datetime(df_h1["ts_utc"], utc=True)
    print("\n=== Worst Adverse Excursions (Max Rally & Max Drop on H1) ===")
    for name, col_hi, col_lo in [("Full 2016-2026", "mid_high", "mid_low")]:
        hi = df_h1[col_hi].values
        lo = df_h1[col_lo].values
        ts = df_h1["ts_utc"].values

        # Max drop from peak (hurts Long grid)
        peak = lo[0]
        peak_i = 0
        max_dd_usd = 0.0
        max_dd_pct = 0.0
        dd_usd_info = None
        dd_pct_info = None
        for i in range(len(hi)):
            if hi[i] > peak:
                peak = hi[i]
                peak_i = i
            dd_u = peak - lo[i]
            dd_p = dd_u / peak * 100.0
            if dd_u > max_dd_usd:
                max_dd_usd = dd_u
                dd_usd_info = (ts[peak_i], peak, ts[i], lo[i], dd_u, dd_p)
            if dd_p > max_dd_pct:
                max_dd_pct = dd_p
                dd_pct_info = (ts[peak_i], peak, ts[i], lo[i], dd_u, dd_p)

        # Max rally from trough (hurts Short grid)
        trough = hi[0]
        trough_i = 0
        max_ru_usd = 0.0
        max_ru_pct = 0.0
        ru_usd_info = None
        ru_pct_info = None
        for i in range(len(hi)):
            if lo[i] < trough:
                trough = lo[i]
                trough_i = i
            ru_u = hi[i] - trough
            ru_p = ru_u / trough * 100.0
            if ru_u > max_ru_usd:
                max_ru_usd = ru_u
                ru_usd_info = (ts[trough_i], trough, ts[i], hi[i], ru_u, ru_p)
            if ru_p > max_ru_pct:
                max_ru_pct = ru_p
                ru_pct_info = (ts[trough_i], trough, ts[i], hi[i], ru_u, ru_p)

        print("Max Peak-to-Trough Drop ($):", dd_usd_info)
        print("Max Peak-to-Trough Drop (%):", dd_pct_info)
        print("Max Trough-to-Peak Rally ($):", ru_usd_info)
        print("Max Trough-to-Peak Rally (%):", ru_pct_info)

    # Check longest streak without pullback of p% (or $d) — critical for Martingale grid!
    print("\n=== Worst One-Way Runs Without Pullback (H1) ===")
    closes = df_h1["mid_close"].values
    highs = df_h1["mid_high"].values
    lows = df_h1["mid_low"].values
    ts = df_h1["ts_utc"].values

    for pb_pct in [1.0, 2.0, 3.0, 5.0]:
        # Upward run without pb_pct% pullback from running high (kills Shorts)
        start_px = lows[0]
        run_hi = highs[0]
        max_up_pct = 0.0
        max_up_usd = 0.0
        max_up_ts = None
        for i in range(len(highs)):
            if highs[i] > run_hi:
                run_hi = highs[i]
                gain_pct = (run_hi / start_px - 1.0) * 100.0
                gain_usd = run_hi - start_px
                if gain_pct > max_up_pct:
                    max_up_pct = gain_pct
                    max_up_usd = gain_usd
                    max_up_ts = (str(ts[i])[:10], start_px, run_hi)
            if lows[i] <= run_hi * (1.0 - pb_pct / 100.0):
                start_px = lows[i]
                run_hi = highs[i]

        # Downward run without pb_pct% bounce from running low (kills Longs)
        start_px = highs[0]
        run_lo = lows[0]
        max_dn_pct = 0.0
        max_dn_usd = 0.0
        max_dn_ts = None
        for i in range(len(lows)):
            if lows[i] < run_lo:
                run_lo = lows[i]
                drop_pct = (1.0 - run_lo / start_px) * 100.0
                drop_usd = start_px - run_lo
                if drop_pct > max_dn_pct:
                    max_dn_pct = drop_pct
                    max_dn_usd = drop_usd
                    max_dn_ts = (str(ts[i])[:10], start_px, run_lo)
            if highs[i] >= run_lo * (1.0 + pb_pct / 100.0):
                start_px = highs[i]
                run_lo = lows[i]

        print(f"Pullback {pb_pct:.1f}% | Worst UP run (hurts Short): +{max_up_pct:.1f}% (+${max_up_usd:.0f}) {max_up_ts} | Worst DN run (hurts Long): -{max_dn_pct:.1f}% (-${max_dn_usd:.0f}) {max_dn_ts}")

if __name__ == "__main__":
    inspect()
