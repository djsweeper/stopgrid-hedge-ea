import numpy as np
import pandas as pd


def equity_curve_to_df(daily_eq, daily_bal, unique_day_sec, start_day_offset=0):
    n = len(daily_eq)
    dates = pd.to_datetime(unique_day_sec[start_day_offset : start_day_offset + n], unit="s", utc=True)
    df = pd.DataFrame(
        {
            "date": dates,
            "equity": daily_eq,
            "balance": daily_bal,
        }
    )
    df["peak_equity"] = df["equity"].cummax()
    df["dd_pct"] = (df["peak_equity"] - df["equity"]) / df["peak_equity"].replace(0, np.nan) * 100.0
    df["dd_usd"] = df["peak_equity"] - df["equity"]
    df["daily_ret"] = df["equity"].pct_change().fillna(0.0)
    return df


def compute_yearly_breakdown(eq_df):
    df = eq_df.copy()
    df["year"] = df["date"].dt.year
    rows = []
    prev_end = df["equity"].iloc[0]
    for yr, g in df.groupby("year"):
        end_eq = g["equity"].iloc[-1]
        ret_pct = (end_eq / prev_end - 1.0) * 100.0 if prev_end > 0 else -100.0
        # Within-year max peak-to-trough drawdown
        yr_peak = g["equity"].cummax()
        yr_dd = ((yr_peak - g["equity"]) / yr_peak.replace(0, np.nan) * 100.0).max()
        rows.append(
            {
                "year": int(yr),
                "start_eq": prev_end,
                "end_eq": end_eq,
                "profit_usd": end_eq - prev_end,
                "return_pct": ret_pct,
                "max_dd_pct": float(yr_dd) if np.isfinite(yr_dd) else 100.0,
            }
        )
        prev_end = end_eq
    return pd.DataFrame(rows)


def compute_monthly_stats(eq_df):
    df = eq_df.set_index("date")
    monthly = df["equity"].resample("ME").last().dropna()
    mret = monthly.pct_change().dropna() * 100.0
    # Include first month return relative to initial equity
    first_ret = (monthly.iloc[0] / eq_df["equity"].iloc[0] - 1.0) * 100.0
    mret = pd.concat([pd.Series([first_ret], index=[monthly.index[0]]), mret])
    win_months = int((mret > 0).sum())
    total_months = len(mret)
    return {
        "total_months": total_months,
        "win_months": win_months,
        "monthly_win_rate_pct": win_months / total_months * 100.0 if total_months > 0 else 0.0,
        "avg_monthly_ret_pct": float(mret.mean()),
        "median_monthly_ret_pct": float(mret.median()),
        "best_month_pct": float(mret.max()),
        "worst_month_pct": float(mret.min()),
        "worst_month_date": str(mret.idxmin())[:7],
        "monthly_returns": mret,
    }


def compute_underwater_stats(eq_df):
    is_uw = eq_df["equity"] < eq_df["peak_equity"] - 1e-6
    max_streak = 0
    cur = 0
    for v in is_uw.values:
        if v:
            cur += 1
            if cur > max_streak:
                max_streak = cur
        else:
            cur = 0
    return {
        "max_underwater_trading_days": int(max_streak),
        "pct_days_underwater": float(is_uw.mean() * 100.0),
    }
