import os
import shutil
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

from engine_wrapper import GridEngine
from diagnostics_utils import equity_curve_to_df, compute_yearly_breakdown, compute_monthly_stats

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
RESULTS_DIR = os.path.join(BASE_DIR, "results")
CHARTS_DIR = os.path.join(RESULTS_DIR, "charts")
ARTIFACT_DIR = "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/d6243fda-99a6-4420-aa97-2f9892ec0c1f"

plt.rcParams.update({
    "figure.facecolor": "#0f172a",
    "axes.facecolor": "#1e293b",
    "axes.edgecolor": "#475569",
    "axes.labelcolor": "#e2e8f0",
    "text.color": "#e2e8f0",
    "xtick.color": "#cbd5e1",
    "ytick.color": "#cbd5e1",
    "grid.color": "#334155",
    "grid.alpha": 0.5,
    "legend.facecolor": "#0f172a",
    "legend.edgecolor": "#475569",
    "font.size": 10,
})


def main():
    eng = GridEngine()
    df5b = pd.read_parquet(os.path.join(RESULTS_DIR, "stage5b_nosl_dual_precision.parquet"))

    # Check neighborhood stability at $25k for the top Dual No-SL configs
    print("=== PLATEAU CHECK FOR TOP DUAL NO-SL ($25k / 0.01 lot) ===")
    for sm, stpm, tpr in [("D1_ATR", 1.0, 0.06), ("Pct_%", 1.15, 0.16), ("Pct_%", 1.0, 0.10), ("Pct_%", 1.0, 0.03)]:
        sub = df5b[(df5b["step_mode"] == sm) & (np.isclose(df5b["step_mult"], stpm)) & (np.isclose(df5b["tp_ratio"], tpr))]
        piv = sub.pivot(index="step_val", columns="lot_mult", values="b25_ok_all")
        print(f"\nSlice {sm} sm={stpm} tp={tpr} (1 = Survived IS+OOS+Full at $25k):")
        print(piv.to_string())

    # Detailed runs for Top 4 Pure No-SL TP-Only Dual Grids ($25k) vs Top Buy-Only No-SL ($10k scaled to % return)
    specs = [
        ("Dual1_ATR1.5_lm2.1_tp0.06", "Dual No-SL #1: D1 ATR 1.5x, lm=2.1, tp=0.06 ($25k)", dict(dir_mode=0, step_mode=2, step_val=1.5, step_mult=1.0, lot_mult=2.1, tp_ratio=0.06, sl_mode=0, initial_balance=25000.0), "#f43f5e"),
        ("Dual2_Pct6_sm1.15_lm2.3_tp0.16", "Dual No-SL #2: Pct 6%, sm=1.15, lm=2.3, tp=0.16 ($25k)", dict(dir_mode=0, step_mode=1, step_val=6.0, step_mult=1.15, lot_mult=2.3, tp_ratio=0.16, sl_mode=0, initial_balance=25000.0), "#fb923c"),
        ("Dual3_Pct4_sm1.0_lm1.5_tp0.10", "Dual No-SL #3: Pct 4%, sm=1.0, lm=1.5, tp=0.10 ($25k)", dict(dir_mode=0, step_mode=1, step_val=4.0, step_mult=1.0, lot_mult=1.5, tp_ratio=0.10, sl_mode=0, initial_balance=25000.0), "#c084fc"),
        ("Dual4_Pct10_sm1.0_lm2.3_tp0.03", "Dual No-SL #4: Pct 10%, sm=1.0, lm=2.3, tp=0.03 ($10k)", dict(dir_mode=0, step_mode=1, step_val=10.0, step_mult=1.0, lot_mult=2.3, tp_ratio=0.03, sl_mode=0, initial_balance=10000.0), "#eab308"),
        ("BuyA_ATR4_sm1.15_lm2.0_tp0.60", "Buy-Only No-SL A: D1 ATR 4.0x, sm=1.15, lm=2.0, tp=0.60 ($10k)", dict(dir_mode=1, step_mode=2, step_val=4.0, step_mult=1.15, lot_mult=2.0, tp_ratio=0.60, sl_mode=0, initial_balance=10000.0), "#38bdf8"),
        ("BuyC_ATR0.75_sm1.15_lm2.0_tp0.35", "Buy-Only No-SL C: D1 ATR 0.75x, sm=1.15, lm=2.0, tp=0.35 ($10k)", dict(dir_mode=1, step_mode=2, step_val=0.75, step_mult=1.15, lot_mult=2.0, tp_ratio=0.35, sl_mode=0, initial_balance=10000.0), "#22c55e"),
    ]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13.5, 8.8), sharex=True, gridspec_kw={"height_ratios": [1.45, 1.0]})
    fig.suptitle("Pure No-SL (TP-Only) Comparison: Tuned Fast-Escape Dual Grid vs Buy-Only Grid (2016–2026, Standard Swap)", fontsize=13, fontweight="bold", y=0.98)
    oos_dt = pd.Timestamp("2024-01-01", tz="UTC")

    print("\n=== DETAILED METRICS: PURE NO-SL (TP-ONLY) SHOWCASE ===")
    for key, label, params, color in specs:
        cfg_sw = eng.make_config(**params, swap_long_annual=0.045, swap_short_annual=0.005)
        res_sw, eq_sw, bal_sw = eng.run_detailed(cfg_sw)
        cfg_sf = eng.make_config(**params, swap_long_annual=0.0, swap_short_annual=0.0)
        res_sf = eng.run_batch([cfg_sf])[0]

        df_eq = equity_curve_to_df(eq_sw, bal_sw, eng.unique_day_sec, 0)
        mo = compute_monthly_stats(df_eq)
        norm_eq = df_eq["equity"] / params["initial_balance"] * 100.0  # Normalized index starting at 100

        print(f"\n{label}")
        print(f"  StdSwap: Start=${params['initial_balance']:,.0f} -> End=${res_sw['final_equity']:,.0f} ({res_sw['total_return_pct']:+.1f}%) | CAGR={res_sw['cagr_pct']:+.2f}% | MaxDD={res_sw['max_dd_pct']:.1f}% (${res_sw['max_dd_usd']:,.0f}) | Calmar={res_sw['calmar']:.3f} | Sharpe={res_sw['daily_sharpe']:.2f} | MaxLvl=({res_sw['max_level_buy']},{res_sw['max_level_sell']}) | MaxLot={res_sw['max_open_lots']:.2f} | Baskets={res_sw['total_baskets_closed']} | MoWin={mo['monthly_win_rate_pct']:.1f}% | WorstMo={mo['worst_month_pct']:.1f}% ({mo['worst_month_date']}) | Swap=${res_sw['total_swap']:,.0f}")
        print(f"  SwapFree: End=${res_sf['final_equity']:,.0f} | CAGR={res_sf['cagr_pct']:+.2f}% | MaxDD={res_sf['max_dd_pct']:.1f}% | Calmar={res_sf['calmar']:.3f}")

        lw = 1.9 if key.startswith("Dual1") or key.startswith("Dual2") or key.startswith("BuyA") else 1.4
        ls = "--" if key.startswith("Buy") else "-"
        ax1.plot(df_eq["date"], norm_eq, color=color, lw=lw, ls=ls, label=f"{label} [CAGR {res_sw['cagr_pct']:+.1f}%, DD {res_sw['max_dd_pct']:.0f}%]")
        ax2.plot(df_eq["date"], -df_eq["dd_pct"], color=color, lw=lw * 0.85, ls=ls)

    for ax in (ax1, ax2):
        ax.axvspan(oos_dt, df_eq["date"].iloc[-1], color="#ef4444", alpha=0.09)
        ax.axvline(oos_dt, color="#ef4444", ls=":", lw=1.3)
        ax.grid(True)

    ax1.set_yscale("log")
    ax1.set_ylabel("Normalized Equity Index (Start = 100, Log)")
    ax1.legend(loc="upper left", fontsize=8.5)
    ax2.set_ylabel("Drawdown from Peak (%)")
    ax2.set_ylim(-90, 3)
    ax2.axhline(-20, color="#22c55e", ls=":", lw=0.9, alpha=0.7)
    ax2.axhline(-50, color="#f87171", ls=":", lw=0.9, alpha=0.7)
    ax2.xaxis.set_major_locator(mdates.YearLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    out = os.path.join(CHARTS_DIR, "05_nosl_dual_vs_buyonly.png")
    plt.savefig(out, dpi=160)
    shutil.copy2(out, os.path.join(ARTIFACT_DIR, "05_nosl_dual_vs_buyonly.png"))
    plt.close(fig)
    print("\nSaved Chart 5!")


if __name__ == "__main__":
    main()
