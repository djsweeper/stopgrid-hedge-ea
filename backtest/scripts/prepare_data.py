import os
import struct
import time
import numpy as np
import pandas as pd

DATA_DIR = "/home/antigravity/xauusd_grid_martingale/data"
OUT_BIN = os.path.join(DATA_DIR, "xauusd_m1_prepped.bin")
OUT_META = os.path.join(DATA_DIR, "xauusd_m1_meta.npz")

def compute_atr(df, period=14):
    hi = df["mid_high"].values
    lo = df["mid_low"].values
    cl = df["mid_close"].values
    prev_cl = np.empty_like(cl)
    prev_cl[0] = df["mid_open"].values[0]
    prev_cl[1:] = cl[:-1]
    tr = np.maximum(hi - lo, np.maximum(np.abs(hi - prev_cl), np.abs(lo - prev_cl)))
    # Wilder's EMA / RMA ATR (standard MT5 iATR)
    atr = np.empty_like(tr)
    atr[:period] = np.cumsum(tr[:period]) / np.arange(1, period + 1)
    alpha = 1.0 / period
    for i in range(period, len(tr)):
        atr[i] = atr[i - 1] * (1.0 - alpha) + tr[i] * alpha
    return atr

def main():
    t0 = time.time()
    print("Loading D1, H1, M1 parquets...")
    df_d1 = pd.read_parquet(os.path.join(DATA_DIR, "XAUUSD_D1_UTC.parquet"))
    df_h1 = pd.read_parquet(os.path.join(DATA_DIR, "XAUUSD_H1_UTC.parquet"))
    df_m1 = pd.read_parquet(os.path.join(DATA_DIR, "XAUUSD_M1_UTC.parquet"))

    # Ensure sorted by ts_utc
    df_d1 = df_d1.assign(ts_utc=pd.to_datetime(df_d1["ts_utc"], utc=True)).sort_values("ts_utc").reset_index(drop=True)
    df_h1 = df_h1.assign(ts_utc=pd.to_datetime(df_h1["ts_utc"], utc=True)).sort_values("ts_utc").reset_index(drop=True)
    df_m1 = df_m1.assign(ts_utc=pd.to_datetime(df_m1["ts_utc"], utc=True)).sort_values("ts_utc").reset_index(drop=True)

    # Strictly causal ATR: shift by 1 bar so M1 bars on day D only see ATR completed at end of day D-1
    df_d1["atr14"] = compute_atr(df_d1, 14)
    df_d1["atr14_causal"] = df_d1["atr14"].shift(1).bfill()

    df_h1["atr14"] = compute_atr(df_h1, 14)
    df_h1["atr14_causal"] = df_h1["atr14"].shift(1).bfill()

    # Map causal ATR onto M1 using merge_asof (backward)
    m1_ts = df_m1[["ts_utc"]].copy()
    d1_map = pd.merge_asof(
        m1_ts,
        df_d1[["ts_utc", "atr14_causal"]].rename(columns={"atr14_causal": "atr_d1"}),
        on="ts_utc",
        direction="backward",
    )
    h1_map = pd.merge_asof(
        m1_ts,
        df_h1[["ts_utc", "atr14_causal"]].rename(columns={"atr14_causal": "atr_h1"}),
        on="ts_utc",
        direction="backward",
    )

    atr_d1 = d1_map["atr_d1"].bfill().values.astype(np.float64)
    atr_h1 = h1_map["atr_h1"].bfill().values.astype(np.float64)

    # Unit-safe Unix timestamps in int64 seconds
    epoch = pd.Timestamp("1970-01-01 00:00:00", tz="UTC")
    ts_sec = ((df_m1["ts_utc"] - epoch) // pd.Timedelta("1s")).values.astype(np.int64)

    # Rollover detection: broker trading day rolls over at 22:00 UTC
    shifted = df_m1["ts_utc"] + pd.Timedelta(hours=2)
    roll_day_int = ((shifted.dt.floor("D") - epoch) // pd.Timedelta("1D")).values.astype(np.int64)
    shifted_wd = shifted.dt.day_of_week.values

    is_rollover = np.zeros(len(df_m1), dtype=np.int32)
    day_change = np.zeros(len(df_m1), dtype=bool)
    day_change[1:] = roll_day_int[1:] != roll_day_int[:-1]
    idx_changes = np.where(day_change)[0]
    for idx in idx_changes:
        wd = shifted_wd[idx]
        if wd == 3:  # Wednesday 22:00 UTC rollover -> triple swap
            is_rollover[idx] = 3
        else:
            is_rollover[idx] = 1

    # Calendar UTC date index for daily equity curve
    utc_date = df_m1["ts_utc"].dt.floor("D")
    unique_days, day_idx = np.unique(utc_date.values, return_inverse=True)
    day_idx = day_idx.astype(np.int32)
    unique_day_sec = ((pd.to_datetime(unique_days, utc=True) - epoch) // pd.Timedelta("1s")).values.astype(np.int64)

    # Extract Bid/Ask OHLC arrays
    bid_o = df_m1["bid_open"].values.astype(np.float64)
    bid_h = df_m1["bid_high"].values.astype(np.float64)
    bid_l = df_m1["bid_low"].values.astype(np.float64)
    bid_c = df_m1["bid_close"].values.astype(np.float64)
    ask_o = df_m1["ask_open"].values.astype(np.float64)
    ask_h = df_m1["ask_high"].values.astype(np.float64)
    ask_l = df_m1["ask_low"].values.astype(np.float64)
    ask_c = df_m1["ask_close"].values.astype(np.float64)

    # Sanity checks: fix any minor ask < bid glitches if any exist
    n_inv = np.sum((ask_o < bid_o) | (ask_h < bid_h) | (ask_l < bid_l) | (ask_c < bid_c))
    print(f"Total M1 bars: {len(df_m1):,}, unique UTC days: {len(unique_days):,}, rollover events: {np.sum(is_rollover > 0):,}, inv quotes: {n_inv}")
    print(f"Date range: {df_m1['ts_utc'].iloc[0]} -> {df_m1['ts_utc'].iloc[-1]}")
    print(f"ATR D1 range: min={atr_d1.min():.2f}, median={np.median(atr_d1):.2f}, max={atr_d1.max():.2f}")

    # Find train/test split index: OOS starts 2024-01-01 00:00:00 UTC
    oos_start_ts = int(pd.Timestamp("2024-01-01 00:00:00", tz="UTC").timestamp())
    oos_start_idx = int(np.searchsorted(ts_sec, oos_start_ts))
    print(f"Train/IS bars: 0 .. {oos_start_idx - 1} ({oos_start_idx:,} bars, ends {df_m1['ts_utc'].iloc[oos_start_idx - 1]})")
    print(f"Test/OOS bars: {oos_start_idx} .. {len(df_m1) - 1} ({len(df_m1) - oos_start_idx:,} bars, starts {df_m1['ts_utc'].iloc[oos_start_idx]})")

    # Pack into flat struct-of-arrays binary file for C++
    # Header: int64 n_bars, int64 n_days, int64 oos_start_idx
    # Followed by arrays in exact order:
    # ts_sec (int64 * n), day_idx (int32 * n), is_rollover (int32 * n),
    # bid_o, bid_h, bid_l, bid_c, ask_o, ask_h, ask_l, ask_c, atr_d1, atr_h1 (float64 * n each)
    # unique_day_sec (int64 * n_days)
    with open(OUT_BIN, "wb") as f:
        f.write(struct.pack("<qqq", len(df_m1), len(unique_days), oos_start_idx))
        ts_sec.tofile(f)
        day_idx.tofile(f)
        is_rollover.tofile(f)
        bid_o.tofile(f)
        bid_h.tofile(f)
        bid_l.tofile(f)
        bid_c.tofile(f)
        ask_o.tofile(f)
        ask_h.tofile(f)
        ask_l.tofile(f)
        ask_c.tofile(f)
        atr_d1.tofile(f)
        atr_h1.tofile(f)
        unique_day_sec.tofile(f)

    np.savez(
        OUT_META,
        n_bars=len(df_m1),
        n_days=len(unique_days),
        oos_start_idx=oos_start_idx,
        unique_day_sec=unique_day_sec,
    )
    print(f"Saved {OUT_BIN} ({os.path.getsize(OUT_BIN) / 1e6:.1f} MB) in {time.time() - t0:.1f}s")

if __name__ == "__main__":
    main()
