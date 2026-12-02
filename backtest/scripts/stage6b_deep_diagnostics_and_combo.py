import os
import json
import numpy as np
import pandas as pd

from engine_wrapper import GridEngine
from stage6_hedge_finetune import HedgeEngineV2
from diagnostics_utils import equity_curve_to_df, compute_yearly_breakdown, compute_monthly_stats

RESULTS_DIR = "/home/antigravity/xauusd_grid_martingale/results"


def eval_combo(name, eq1, eq2, dates, w1=0.5, w2=0.5):
    # Normalized starting at $10,000 each -> blended portfolio $10,000
    r1 = pd.Series(eq1).pct_change().fillna(0.0).values
    r2 = pd.Series(eq2).pct_change().fillna(0.0).values
    corr = float(np.corrcoef(r1, r2)[0, 1])

    # Daily rebalanced / static capital allocation (50% in account 1, 50% in account 2 -> sum of equities!)
    combo_eq = w1 * (eq1 / eq1[0] * 10000.0) + w2 * (eq2 / eq2[0] * 10000.0)
    peak = np.maximum.accumulate(combo_eq)
    dd_pct = np.max((peak - combo_eq) / peak) * 100.0
    years = (dates.iloc[-1] - dates.iloc[0]).total_seconds() / (365.25 * 86400.0)
    cagr = ((combo_eq[-1] / 10000.0) ** (1.0 / years) - 1.0) * 100.0
    dret = pd.Series(combo_eq).pct_change().dropna().values
    sharpe = (np.mean(dret) / np.std(dret)) * np.sqrt(252.0) if np.std(dret) > 1e-12 else 0.0
    calmar = cagr / dd_pct if dd_pct > 0 else 0.0
    print(f"COMBO [{name}]: Corr={corr:+.3f} | End=${combo_eq[-1]:,.0f} | CAGR={cagr:+.2f}% | EOD_MaxDD={dd_pct:.1f}% | Calmar={calmar:.3f} | Sharpe={sharpe:.2f}")
    return {"corr": corr, "end": float(combo_eq[-1]), "cagr": float(cagr), "dd": float(dd_pct), "calmar": float(calmar), "sharpe": float(sharpe)}


def main():
    heng = HedgeEngineV2()
    geng = GridEngine()

    # Champion #1: D1 ATR 0.60x (±0.30x), sm=1.0, lm=2.0, Fixed $30
    c_h1 = heng.make(0, heng.n_bars, step_mode=2, first_half=1, target_mode=0, initial_balance=10000.0, base_lot=0.01, step_val=0.60, step_mult=1.0, lot_mult=2.0, target_val=30.0)
    res_h1, eq_h1 = heng.run_detailed_with_log(c_h1, os.path.join(RESULTS_DIR, "hedge_champ1_rounds.csv"))

    # Champion #2 (DynATR): D1 ATR 0.60x (±0.30x), sm=1.0, lm=2.0, DynATR 0.70x
    c_h2 = heng.make(0, heng.n_bars, step_mode=2, first_half=1, target_mode=1, initial_balance=10000.0, base_lot=0.01, step_val=0.60, step_mult=1.0, lot_mult=2.0, target_val=0.70)
    res_h2, eq_h2 = heng.run_detailed_with_log(c_h2, os.path.join(RESULTS_DIR, "hedge_champ2_dynatr_rounds.csv"))

    # Champion #3 ($5 Ultra-Safe): D1 ATR 1.50x (±0.75x), sm=1.25, lm=2.5, Fixed $5
    c_h3 = heng.make(0, heng.n_bars, step_mode=2, first_half=1, target_mode=0, initial_balance=10000.0, base_lot=0.01, step_val=1.50, step_mult=1.25, lot_mult=2.5, target_val=5.0)
    res_h3, eq_h3 = heng.run_detailed_with_log(c_h3, os.path.join(RESULTS_DIR, "hedge_champ3_5usd_rounds.csv"))

    # Champion #4 ($10 Balanced): D1 ATR 1.00x (±0.50x), sm=1.25, lm=2.5, Fixed $10
    c_h4 = heng.make(0, heng.n_bars, step_mode=2, first_half=1, target_mode=0, initial_balance=10000.0, base_lot=0.01, step_val=1.00, step_mult=1.25, lot_mult=2.5, target_val=10.0)
    res_h4, eq_h4 = heng.run_detailed_with_log(c_h4, os.path.join(RESULTS_DIR, "hedge_champ4_10usd_rounds.csv"))

    # Lot-scaling test on Champion #3 ($5 Ultra-Safe -> 0.02 lot/$10 target & 0.03 lot/$15 target on $10k!)
    print("=== LOT SCALING ON ULTRA-SAFE $5 CHAMPION (0.01/$5 -> 0.02/$10 -> 0.03/$15 on $10k) ===")
    for mult in [1, 2, 3]:
        cs = heng.make(0, heng.n_bars, step_mode=2, first_half=1, target_mode=0, initial_balance=10000.0, base_lot=0.01 * mult, step_val=1.50, step_mult=1.25, lot_mult=2.5, target_val=5.0 * mult)
        rs = heng.run_batch([cs])[0]
        print(f"  {0.01*mult:.2f} lot, Target ${5*mult:2d}: blown={rs['blown']} | End=${rs['final_equity']:,.0f} | CAGR={rs['cagr_pct']:+.2f}% | MaxDD={rs['max_dd_pct']:.1f}% (${rs['max_dd_usd']:,.0f}) | Calmar={rs['calmar']:.3f} | Sharpe={rs['sharpe']:.2f}")

    # Yearly breakdown & round histogram stats for Champion #1
    df_h1_eq = equity_curve_to_df(eq_h1, eq_h1, heng.unique_day_sec, 0)
    yb1 = compute_yearly_breakdown(df_h1_eq)
    mo1 = compute_monthly_stats(df_h1_eq)
    print(f"\n=== CHAMPION #1 (D1 ATR 0.60x, lm=2.0, Fixed $30) YEARLY BREAKDOWN ===")
    print(f"End=${res_h1['final_equity']:,.0f} | CAGR={res_h1['cagr_pct']:+.2f}% | M1_DD={res_h1['max_dd_pct']:.1f}% (${res_h1['max_dd_usd']:,.0f}) | Calmar={res_h1['calmar']:.3f} | Sharpe={res_h1['sharpe']:.2f} | MoWin={mo1['monthly_win_rate_pct']:.1f}% ({mo1['win_months']}/{mo1['total_months']}) | WorstMo={mo1['worst_month_pct']:.1f}% ({mo1['worst_month_date']})")
    print(yb1[["year", "return_pct", "max_dd_pct", "profit_usd"]].to_string(index=False, float_format=lambda x: f"{x:,.1f}"))

    # Analyze Champion #1 round log for Histogram
    rd = pd.read_csv(os.path.join(RESULTS_DIR, "hedge_champ1_rounds.csv"))
    print(f"\n=== CHAMPION #1 ROUND HISTOGRAM STATS (n={len(rd)}) ===")
    print("Trading min quantiles [0,10,25,50,75,90,95,99,100]:", np.quantile(rd["trading_min"], [0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99, 1.0]).round(0))
    print("Calendar min quantiles [0,10,25,50,75,90,95,99,100]:", np.quantile(rd["calendar_min"], [0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99, 1.0]).round(0))

    bins = [0, 60, 240, 480, 1440, 2880, 7200, 14400, 28800, 200000]
    lbls = ["≤1h", "1–4h", "4–8h", "8–24h", "1–2d", "2–5d", "5–10d", "10–20d", ">20d"]
    rd["tb"] = pd.cut(rd["trading_min"], bins=bins, labels=lbls)
    print("\nDuration buckets (Trading Min):")
    tb = rd.groupby("tb", observed=False).agg(count=("total_orders", "count"), avg_ord=("total_orders", "mean"))
    tb["pct"] = tb["count"] / len(rd) * 100
    tb["cum"] = tb["pct"].cumsum()
    print(tb.to_string(float_format=lambda x: f"{x:,.1f}"))

    print("\nBy Total Orders Opened in Round (Buy + Sell):")
    og = rd.groupby("total_orders").agg(
        count=("total_orders", "count"),
        pct=("total_orders", lambda s: len(s) / len(rd) * 100),
        med_tmin=("trading_min", "median"),
        mean_lots=("total_lots", "mean"),
        max_lots=("total_lots", "max"),
        worst_dd=("max_dd_usd", "max"),
        net_sum=("net_pnl", "sum"),
    )
    print(og.to_string(float_format=lambda x: f"{x:,.1f}"))

    # 50/50 Portfolio Combos with Buy-Only A and Buy-Only C!
    print("\n=== 50/50 PORTFOLIO BLENDS (Breakout Stop-Grid Hedge + Mean-Reversion Buy-Only) ===")
    cfg_ba = geng.make_config(dir_mode=1, step_mode=2, step_val=4.0, step_mult=1.15, lot_mult=2.0, tp_ratio=0.60, sl_mode=0)
    _, eq_ba, _ = geng.run_detailed(cfg_ba)
    cfg_bc = geng.make_config(dir_mode=1, step_mode=2, step_val=0.75, step_mult=1.15, lot_mult=2.0, tp_ratio=0.35, sl_mode=0)
    _, eq_bc, _ = geng.run_detailed(cfg_bc)

    dates = df_h1_eq["date"]
    eval_combo("100% Buy-Only A (Ref)", eq_ba, eq_ba, dates, 1.0, 0.0)
    eval_combo("100% Buy-Only C (Ref)", eq_bc, eq_bc, dates, 1.0, 0.0)
    eval_combo("100% StopGrid Hedge #1 (Ref)", eq_h1, eq_h1, dates, 1.0, 0.0)
    eval_combo("50% Buy-Only A + 50% StopGrid Hedge #1", eq_ba, eq_h1, dates, 0.5, 0.5)
    eval_combo("50% Buy-Only C + 50% StopGrid Hedge #1", eq_bc, eq_h1, dates, 0.5, 0.5)
    eval_combo("50% Buy-Only A + 50% StopGrid Hedge #2 (DynATR)", eq_ba, eq_h2, dates, 0.5, 0.5)
    eval_combo("50% Buy-Only C + 50% StopGrid Hedge #2 (DynATR)", eq_bc, eq_h2, dates, 0.5, 0.5)


if __name__ == "__main__":
    main()
