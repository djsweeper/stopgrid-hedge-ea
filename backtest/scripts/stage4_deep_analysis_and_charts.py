import os
import json
import shutil
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.colors import LinearSegmentedColormap

from engine_wrapper import GridEngine
from diagnostics_utils import (
    equity_curve_to_df,
    compute_yearly_breakdown,
    compute_monthly_stats,
    compute_underwater_stats,
)

BASE_DIR = "/home/antigravity/xauusd_grid_martingale"
RESULTS_DIR = os.path.join(BASE_DIR, "results")
CHARTS_DIR = os.path.join(RESULTS_DIR, "charts")
ARTIFACT_DIR = "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/d6243fda-99a6-4420-aa97-2f9892ec0c1f"
os.makedirs(CHARTS_DIR, exist_ok=True)
os.makedirs(ARTIFACT_DIR, exist_ok=True)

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


def run_showcase(eng):
    # Showcase strategies (Protective SL set safely above historical worst DD where applicable so 0 false triggers historically + black-swan insurance)
    specs = [
        {
            "key": "A_Conservative_D1ATR",
            "label": "A. Buy-Only D1 ATR (Conservative: s=4.0x, sm=1.15, lm=2.0, tp=0.60)",
            "short": "A. D1 ATR Conserv (4.0x, lm=2.0)",
            "params": dict(dir_mode=1, step_mode=2, step_val=4.0, step_mult=1.15, lot_mult=2.0, tp_ratio=0.60, sl_mode=2, sl_pct=0.35),
            "color": "#38bdf8",
        },
        {
            "key": "B_Balanced_D1ATR",
            "label": "B. Buy-Only D1 ATR (Balanced Plateau: s=2.5x, sm=1.15, lm=1.4, tp=0.60)",
            "short": "B. D1 ATR Balanced (2.5x, lm=1.4)",
            "params": dict(dir_mode=1, step_mode=2, step_val=2.5, step_mult=1.15, lot_mult=1.4, tp_ratio=0.60, sl_mode=2, sl_pct=0.35),
            "color": "#22c55e",
        },
        {
            "key": "C_Growth_D1ATR",
            "label": "C. Buy-Only D1 ATR (High-Growth: s=0.75x, sm=1.15, lm=2.0, tp=0.35)",
            "short": "C. D1 ATR Growth (0.75x, lm=2.0)",
            "params": dict(dir_mode=1, step_mode=2, step_val=0.75, step_mult=1.15, lot_mult=2.0, tp_ratio=0.35, sl_mode=0, sl_pct=0.0),
            "color": "#f59e0b",
        },
        {
            "key": "D_Balanced_Pct",
            "label": "D. Buy-Only Pct % (s=5.0%, sm=1.0, lm=1.4, tp=0.85)",
            "short": "D. Pct % (5.0%, lm=1.4)",
            "params": dict(dir_mode=1, step_mode=1, step_val=5.0, step_mult=1.0, lot_mult=1.4, tp_ratio=0.85, sl_mode=2, sl_pct=0.40),
            "color": "#a78bfa",
        },
        {
            "key": "E_FixedUSD",
            "label": "E. Buy-Only Fixed $ (s=$150, sm=1.2, lm=1.3, tp=0.35)",
            "short": "E. Fixed $ ($150, lm=1.3)",
            "params": dict(dir_mode=1, step_mode=0, step_val=150.0, step_mult=1.2, lot_mult=1.3, tp_ratio=0.35, sl_mode=0, sl_pct=0.0),
            "color": "#94a3b8",
        },
        {
            "key": "F_Dual_BestSL",
            "label": "F. Directionless Dual + MaxLvlHardSL (D1 ATR s=2.0x, lm=1.25, maxL=7)",
            "short": "F. Dual + HardSL (2.0x, maxL=7)",
            "params": dict(dir_mode=0, step_mode=2, step_val=2.0, step_mult=1.0, lot_mult=1.25, tp_ratio=0.50, sl_mode=3, max_levels=7, cooldown_bars=720),
            "color": "#ef4444",
        },
    ]

    summary = {}
    curves = {}
    for sp in specs:
        p = sp["params"]
        # 1. Full StdSwap (Fixed 0.01 lot)
        cfg_sw = eng.make_config(**p, swap_long_annual=0.045, swap_short_annual=0.005, dynamic_lot=0)
        res_sw, eq_sw, bal_sw = eng.run_detailed(cfg_sw)
        df_eq_sw = equity_curve_to_df(eq_sw, bal_sw, eng.unique_day_sec, 0)
        yr_sw = compute_yearly_breakdown(df_eq_sw)
        mo_sw = compute_monthly_stats(df_eq_sw)
        uw_sw = compute_underwater_stats(df_eq_sw)

        # 2. Full SwapFree (Fixed 0.01 lot)
        cfg_sf = eng.make_config(**p, swap_long_annual=0.0, swap_short_annual=0.0, dynamic_lot=0)
        res_sf, eq_sf, bal_sf = eng.run_detailed(cfg_sf)
        df_eq_sf = equity_curve_to_df(eq_sf, bal_sf, eng.unique_day_sec, 0)

        # 3. Standalone IS & OOS (StdSwap)
        cfg_is = eng.make_config(start_idx=0, end_idx=eng.oos_start_idx, **p)
        res_is = eng.run_batch([cfg_is])[0]
        cfg_oos = eng.make_config(start_idx=eng.oos_start_idx, end_idx=eng.n_bars, **p)
        res_oos = eng.run_batch([cfg_oos])[0]

        # 4. Dynamic Compounding (0.01 lot per $10,000 balance) - StdSwap & SwapFree
        cfg_comp_sw = eng.make_config(**p, dynamic_lot=1, swap_long_annual=0.045, swap_short_annual=0.005)
        res_comp_sw = eng.run_batch([cfg_comp_sw])[0]
        cfg_comp_sf = eng.make_config(**p, dynamic_lot=1, swap_long_annual=0.0, swap_short_annual=0.0)
        res_comp_sf = eng.run_batch([cfg_comp_sf])[0]

        # 5. Capital Stress Test ($2,500 / $5,000 / $10,000 / $20,000 for 0.01 lot, StdSwap)
        cap_stress = {}
        for cap in [2500.0, 5000.0, 10000.0, 20000.0]:
            cc = eng.make_config(initial_balance=cap, **p)
            rc = eng.run_batch([cc])[0]
            cap_stress[f"${int(cap):,}"] = {
                "blown": rc["blown"],
                "cagr_pct": round(rc["cagr_pct"], 2),
                "max_dd_pct": round(rc["max_dd_pct"], 2),
                "calmar": round(rc["calmar"], 3),
                "min_ml_pct": round(rc["min_margin_level_pct"], 0),
            }

        summary[sp["key"]] = {
            "label": sp["label"],
            "short": sp["short"],
            "std_swap": res_sw,
            "swap_free": res_sf,
            "is_std": res_is,
            "oos_std": res_oos,
            "comp_std": res_comp_sw,
            "comp_sf": res_comp_sf,
            "monthly_std": {k: v for k, v in mo_sw.items() if k != "monthly_returns"},
            "underwater_std": uw_sw,
            "yearly_std": yr_sw.to_dict(orient="records"),
            "cap_stress": cap_stress,
        }
        curves[sp["key"]] = {
            "df_sw": df_eq_sw,
            "df_sf": df_eq_sf,
            "color": sp["color"],
            "short": sp["short"],
        }

        print(f"\n>>> {sp['label']}")
        print(
            f"  [StdSwap Fixed0.01] Eq=${res_sw['final_equity']:,.0f} | Ret={res_sw['total_return_pct']:+.1f}% | CAGR={res_sw['cagr_pct']:+.2f}% | MaxDD={res_sw['max_dd_pct']:.1f}% (${res_sw['max_dd_usd']:,.0f}) | Calmar={res_sw['calmar']:.3f} | Sharpe={res_sw['daily_sharpe']:.2f} | MaxLvl=({res_sw['max_level_buy']},{res_sw['max_level_sell']}) | MaxLot={res_sw['max_open_lots']:.2f}"
        )
        print(
            f"  [SwapFree Fixed0.01] Eq=${res_sf['final_equity']:,.0f} | Ret={res_sf['total_return_pct']:+.1f}% | CAGR={res_sf['cagr_pct']:+.2f}% | MaxDD={res_sf['max_dd_pct']:.1f}% | Calmar={res_sf['calmar']:.3f} | Sharpe={res_sf['daily_sharpe']:.2f}"
        )
        print(
            f"  [Compounding 0.01/$10k] StdSwap: CAGR={res_comp_sw['cagr_pct']:+.2f}% DD={res_comp_sw['max_dd_pct']:.1f}% Calmar={res_comp_sw['calmar']:.3f} (blown={res_comp_sw['blown']}) | SwapFree: CAGR={res_comp_sf['cagr_pct']:+.2f}% DD={res_comp_sf['max_dd_pct']:.1f}% Calmar={res_comp_sf['calmar']:.3f}"
        )
        print(
            f"  [IS vs OOS StdSwap] IS: CAGR={res_is['cagr_pct']:+.2f}% DD={res_is['max_dd_pct']:.1f}% | OOS: CAGR={res_oos['cagr_pct']:+.2f}% DD={res_oos['max_dd_pct']:.1f}%"
        )
        print(
            f"  [Costs & Cashflow] Gross=${res_sw['gross_trading_pnl']:,.0f} | Comm=-${res_sw['total_comm']:,.0f} | Swap=${res_sw['total_swap']:,.0f} | MoWinRate={mo_sw['monthly_win_rate_pct']:.1f}% ({mo_sw['win_months']}/{mo_sw['total_months']}) | WorstMo={mo_sw['worst_month_pct']:.1f}% ({mo_sw['worst_month_date']}) | MaxStuck={res_sw['max_stuck_days']:.1f}d"
        )
        print(f"  [Capital Stress] {cap_stress}")

    # Benchmark: Buy & Hold XAUUSD (1x unlevered, starting $10,000 on 2016-11-18)
    df_d1 = pd.read_parquet(os.path.join(BASE_DIR, "data", "XAUUSD_D1_UTC.parquet"))
    df_d1["ts_utc"] = pd.to_datetime(df_d1["ts_utc"], utc=True)
    df_d1 = df_d1.sort_values("ts_utc").reset_index(drop=True)
    bh_eq = 10000.0 * (df_d1["mid_close"] / df_d1["mid_open"].iloc[0])
    bh_df = pd.DataFrame({"date": df_d1["ts_utc"], "equity": bh_eq.values, "balance": bh_eq.values})
    bh_df["peak_equity"] = bh_df["equity"].cummax()
    bh_df["dd_pct"] = (bh_df["peak_equity"] - bh_df["equity"]) / bh_df["peak_equity"] * 100.0
    bh_df["daily_ret"] = bh_df["equity"].pct_change().fillna(0.0)
    bh_years = (df_d1["ts_utc"].iloc[-1] - df_d1["ts_utc"].iloc[0]).total_seconds() / (365.25 * 86400.0)
    bh_cagr = ((bh_eq.iloc[-1] / 10000.0) ** (1.0 / bh_years) - 1.0) * 100.0
    bh_dd = bh_df["dd_pct"].max()
    bh_sharpe = (bh_df["daily_ret"].mean() / bh_df["daily_ret"].std()) * np.sqrt(252.0)
    bh_yr = compute_yearly_breakdown(bh_df)
    bh_mo = compute_monthly_stats(bh_df)
    print(f"\n>>> G. Benchmark: Buy & Hold XAUUSD (1x Unlevered, No Swap)")
    print(f"  Eq=${bh_eq.iloc[-1]:,.0f} | Ret={(bh_eq.iloc[-1]/10000-1)*100:+.1f}% | CAGR={bh_cagr:+.2f}% | MaxDD={bh_dd:.1f}% | Calmar={bh_cagr/bh_dd:.3f} | Sharpe={bh_sharpe:.2f} | MoWinRate={bh_mo['monthly_win_rate_pct']:.1f}%")

    summary["G_BuyAndHold"] = {
        "final_equity": float(bh_eq.iloc[-1]),
        "total_return_pct": float((bh_eq.iloc[-1] / 10000.0 - 1.0) * 100.0),
        "cagr_pct": float(bh_cagr),
        "max_dd_pct": float(bh_dd),
        "calmar": float(bh_cagr / bh_dd),
        "daily_sharpe": float(bh_sharpe),
        "monthly_win_rate_pct": float(bh_mo["monthly_win_rate_pct"]),
        "yearly": bh_yr.to_dict(orient="records"),
    }

    with open(os.path.join(RESULTS_DIR, "stage4_showcase_summary.json"), "w") as f:
        json.dump(summary, f, indent=2, default=str)

    return summary, curves, df_d1, bh_df


def make_chart_1_regimes_and_blowups(df_d1):
    s1 = pd.read_parquet(os.path.join(RESULTS_DIR, "stage1_nosl_sweep.parquet"))
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(13, 10), gridspec_kw={"height_ratios": [1.3, 1.0, 1.1]})
    fig.suptitle("XAUUSD 10-Year Market Regime Shift (2016–2026) & Why Directionless Dual Grid (No SL) Fails", fontsize=14, fontweight="bold", y=0.98)

    # Panel 1: Price with IS/OOS shading
    ax1.plot(df_d1["ts_utc"], df_d1["mid_close"], color="#fbbf24", lw=1.6, label="XAUUSD Mid Close ($)")
    oos_dt = pd.Timestamp("2024-01-01", tz="UTC")
    ax1.axvspan(oos_dt, df_d1["ts_utc"].iloc[-1], color="#ef4444", alpha=0.12, label="Out-of-Sample Stress Period (2024–2026)")
    ax1.axvline(oos_dt, color="#ef4444", ls="--", lw=1.2)
    ax1.annotate("Peak $5,598\n(2026-01-28)", xy=(pd.Timestamp("2026-01-28", tz="UTC"), 5598), xytext=(pd.Timestamp("2023-06-01", tz="UTC"), 5100),
                 arrowprops=dict(arrowstyle="->", color="#f87171"), color="#fca5a5", fontweight="bold")
    ax1.annotate("Crash -$1,499 (-26.8%)\nto $4,099 (2026-03-23)", xy=(pd.Timestamp("2026-03-23", tz="UTC"), 4099), xytext=(pd.Timestamp("2022-08-01", tz="UTC"), 3700),
                 arrowprops=dict(arrowstyle="->", color="#38bdf8"), color="#bae6fd", fontweight="bold")
    ax1.set_ylabel("Price (USD/oz)")
    ax1.legend(loc="upper left")
    ax1.grid(True)

    # Panel 2: Daily ATR(14) in USD vs %
    hi, lo, cl = df_d1["mid_high"].values, df_d1["mid_low"].values, df_d1["mid_close"].values
    prev_cl = np.r_[df_d1["mid_open"].values[0], cl[:-1]]
    tr = np.maximum(hi - lo, np.maximum(np.abs(hi - prev_cl), np.abs(lo - prev_cl)))
    atr14 = pd.Series(tr).rolling(14).mean()
    atr_pct = atr14 / df_d1["mid_close"] * 100.0

    ax2.plot(df_d1["ts_utc"], atr14, color="#38bdf8", lw=1.4, label="Daily ATR(14) in USD ($)")
    ax2.set_ylabel("ATR(14) USD ($)", color="#38bdf8")
    ax2.axvspan(oos_dt, df_d1["ts_utc"].iloc[-1], color="#ef4444", alpha=0.12)
    ax2.axvline(oos_dt, color="#ef4444", ls="--", lw=1.2)
    ax2.grid(True)
    ax2b = ax2.twinx()
    ax2b.plot(df_d1["ts_utc"], atr_pct, color="#a78bfa", lw=1.1, alpha=0.85, label="Daily ATR(14) in % of Price")
    ax2b.set_ylabel("ATR(14) % of Price", color="#a78bfa")
    lines1, labels1 = ax2.get_legend_handles_labels()
    lines2, labels2 = ax2b.get_legend_handles_labels()
    ax2.legend(lines1 + lines2, labels1 + labels2, loc="upper left")

    # Panel 3: Dual Grid (No SL) Blow-up Wave by Year across spacing modes
    d_blown = s1[(s1["dir_mode"] == "Dual") & (s1["full_blown"] == 1) & (s1["step_mode"].isin(["Fixed_$", "Pct_%", "D1_ATR"]))].copy()
    d_blown["yr"] = pd.to_datetime(d_blown["full_blown_ts"], unit="s", utc=True).dt.year
    piv = d_blown.groupby(["yr", "step_mode"]).size().unstack(fill_value=0)
    years = list(range(2016, 2027))
    piv = piv.reindex(years, fill_value=0)
    x = np.arange(len(years))
    w = 0.26
    ax3.bar(x - w, piv["Fixed_$"], width=w, color="#94a3b8", label="Fixed $ (n=1,120)")
    ax3.bar(x, piv["Pct_%"], width=w, color="#a78bfa", label="Percent % (n=1,120)")
    ax3.bar(x + w, piv["D1_ATR"], width=w, color="#38bdf8", label="D1 ATR (n=1,120)")
    ax3.set_xticks(x)
    ax3.set_xticklabels(years)
    ax3.set_ylabel("# Blown Dual Configs")
    ax3.set_title("Stage 1 Dual Grid (No SL) Blow-Ups by Year — 2020, 2024 & 2025 Wiped Out >99.9% of Configs", fontsize=11)
    ax3.legend(loc="upper right")
    ax3.grid(True, axis="y")

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    out = os.path.join(CHARTS_DIR, "01_gold_regimes_and_dual_blowups.png")
    plt.savefig(out, dpi=160)
    shutil.copy2(out, os.path.join(ARTIFACT_DIR, "01_gold_regimes_and_dual_blowups.png"))
    plt.close(fig)
    print("Saved Chart 1")


def make_chart_2_heatmaps():
    df = pd.read_parquet(os.path.join(RESULTS_DIR, "stage3b_buyonly_fine.parquet"))
    nosl = df[df["sl_mode"] == 0].copy()

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.6))
    fig.suptitle("Buy-Only Grid Martingale: Calmar Ratio & Survival Plateau (Step Distance × Lot Multiplier)", fontsize=13.5, fontweight="bold", y=0.98)

    # Best representative (step_mult, tp_ratio) slice per spacing mode
    slices = [
        ("D1_ATR", 1.15, 0.60, "D1 ATR (step_mult=1.15, tp=0.60)\nBROAD SAFE PLATEAU (Calmar up to 0.50)"),
        ("Pct_%", 1.00, 0.85, "Percent % (step_mult=1.0, tp=0.85)\nMODERATE PLATEAU (Calmar up to 0.34)"),
        ("Fixed_$", 1.20, 0.35, "Fixed $ (step_mult=1.2, tp=0.35)\nNARROW/WEAK PLATEAU (Calmar ≤ 0.20)"),
    ]

    cmap = LinearSegmentedColormap.from_list("quant", ["#1e293b", "#b45309", "#eab308", "#22c55e", "#06b6d4"])

    for ax, (sm, stpm, tpr, title) in zip(axes, slices):
        sub = nosl[(nosl["step_mode"] == sm) & (np.isclose(nosl["step_mult"], stpm)) & (np.isclose(nosl["tp_ratio"], tpr))].copy()
        # Mask blown configs as NaN (drawn dark red/gray)
        sub["val"] = np.where((sub["is_blown"] == 0) & (sub["oos_blown"] == 0) & (sub["full_blown"] == 0), sub["full_calmar"], np.nan)
        piv = sub.pivot(index="step_val", columns="lot_mult", values="val").sort_index(ascending=False)

        data = piv.values
        im = ax.imshow(data, cmap=cmap, aspect="auto", vmin=0.0, vmax=0.52)
        ax.set_xticks(np.arange(len(piv.columns)))
        ax.set_xticklabels([f"{c:.1f}" for c in piv.columns], fontsize=8.5)
        ax.set_yticks(np.arange(len(piv.index)))
        ax.set_yticklabels([f"{r:g}" for r in piv.index], fontsize=8.5)
        ax.set_xlabel("Lot Multiplier (lot_mult)")
        ax.set_ylabel(f"Grid Step ({sm})")
        ax.set_title(title, fontsize=10, fontweight="bold", pad=8)

        for r in range(data.shape[0]):
            for c in range(data.shape[1]):
                v = data[r, c]
                if np.isnan(v):
                    ax.add_patch(plt.Rectangle((c - 0.5, r - 0.5), 1, 1, facecolor="#450a0a", edgecolor="#7f1d1d", lw=0.6))
                    ax.text(c, r, "X", ha="center", va="center", color="#f87171", fontsize=8, fontweight="bold")
                else:
                    txt_col = "#0f172a" if v > 0.28 else "#f8fafc"
                    ax.text(c, r, f"{v:.2f}", ha="center", va="center", color=txt_col, fontsize=7.5, fontweight="bold")

    plt.subplots_adjust(left=0.05, right=0.88, top=0.84, bottom=0.12, wspace=0.22)
    cax = fig.add_axes([0.90, 0.12, 0.016, 0.72])
    cbar = fig.colorbar(im, cax=cax)
    cbar.set_label("Full 10Y Calmar Ratio (Standard Swap) | Red 'X' = Blown in IS/OOS/Full", fontsize=9.5)
    out = os.path.join(CHARTS_DIR, "02_calmar_survival_heatmaps.png")
    plt.savefig(out, dpi=160)
    shutil.copy2(out, os.path.join(ARTIFACT_DIR, "02_calmar_survival_heatmaps.png"))
    plt.close(fig)
    print("Saved Chart 2")


def make_chart_3_equity_and_drawdown(curves, bh_df):
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13.5, 9), sharex=True, gridspec_kw={"height_ratios": [1.5, 1.0]})
    fig.suptitle("10-Year Equity Curves & Underwater Drawdowns (2016–2026, $10,000 Start, Fixed 0.01 Lot, Standard Swap)", fontsize=13.5, fontweight="bold", y=0.98)

    oos_dt = pd.Timestamp("2024-01-01", tz="UTC")
    # Plot Buy & Hold dashed reference
    ax1.plot(bh_df["date"], bh_df["equity"], color="#fbbf24", ls="--", lw=1.6, alpha=0.85, label="G. Benchmark: Buy & Hold Gold 1x (\\$10k→\\$35.6k)")
    ax2.plot(bh_df["date"], -bh_df["dd_pct"], color="#fbbf24", ls="--", lw=1.2, alpha=0.7, label="Buy & Hold Gold 1x")

    for key in ["A_Conservative_D1ATR", "B_Balanced_D1ATR", "C_Growth_D1ATR", "D_Balanced_Pct", "E_FixedUSD", "F_Dual_BestSL"]:
        c = curves[key]
        df = c["df_sw"]
        end_eq = df["equity"].iloc[-1]
        ax1.plot(df["date"], df["equity"], color=c["color"], lw=1.8 if key in ("A_Conservative_D1ATR", "B_Balanced_D1ATR", "F_Dual_BestSL") else 1.3, label=f"{c['short']} (${end_eq:,.0f})")
        ax2.plot(df["date"], -df["dd_pct"], color=c["color"], lw=1.4 if key in ("A_Conservative_D1ATR", "B_Balanced_D1ATR", "F_Dual_BestSL") else 1.0, alpha=0.9)

    for ax in (ax1, ax2):
        ax.axvspan(oos_dt, bh_df["date"].iloc[-1], color="#ef4444", alpha=0.09)
        ax.axvline(oos_dt, color="#ef4444", ls=":", lw=1.3)
        ax.grid(True)

    ax1.set_yscale("log")
    ax1.set_ylabel("Account Equity (USD, Log Scale)")
    ax1.legend(loc="upper left", fontsize=8.8, ncol=2)
    ax1.text(pd.Timestamp("2024-02-01", tz="UTC"), ax1.get_ylim()[0] * 1.15, "Out-of-Sample\n(2024–2026)", color="#fca5a5", fontsize=9, fontweight="bold")

    ax2.set_ylabel("Drawdown from Peak (%)")
    ax2.set_ylim(-95, 3)
    ax2.axhline(-20, color="#22c55e", ls=":", lw=0.9, alpha=0.7)
    ax2.axhline(-50, color="#f87171", ls=":", lw=0.9, alpha=0.7)
    ax2.xaxis.set_major_locator(mdates.YearLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    out = os.path.join(CHARTS_DIR, "03_equity_and_drawdown_curves.png")
    plt.savefig(out, dpi=160)
    shutil.copy2(out, os.path.join(ARTIFACT_DIR, "03_equity_and_drawdown_curves.png"))
    plt.close(fig)
    print("Saved Chart 3")


def make_chart_4_yearly_and_costs(summary):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 5.8), gridspec_kw={"width_ratios": [1.35, 1.0]})
    fig.suptitle("Yearly Returns Breakdown (2017–2026) & Swap Cost Drag Analysis", fontsize=13.5, fontweight="bold", y=0.98)

    # Panel 1: Yearly returns comparing A, B, C, F_Dual, and Buy & Hold
    years = list(range(2017, 2027))
    x = np.arange(len(years))
    w = 0.18
    series_list = [
        ("A_Conservative_D1ATR", "A. D1 ATR Conserv", "#38bdf8"),
        ("B_Balanced_D1ATR", "B. D1 ATR Balanced", "#22c55e"),
        ("C_Growth_D1ATR", "C. D1 ATR Growth", "#f59e0b"),
        ("F_Dual_BestSL", "F. Dual + HardSL", "#ef4444"),
    ]
    for idx, (k, lbl, col) in enumerate(series_list):
        yr_map = {r["year"]: r["return_pct"] for r in summary[k]["yearly_std"]}
        vals = [yr_map.get(y, 0.0) for y in years]
        ax1.bar(x + (idx - 1.5) * w, vals, width=w, color=col, label=lbl)

    bh_map = {r["year"]: r["return_pct"] for r in summary["G_BuyAndHold"]["yearly"]}
    bh_vals = [bh_map.get(y, 0.0) for y in years]
    ax1.plot(x, bh_vals, color="#fbbf24", marker="o", lw=2.0, ls="--", label="Buy & Hold Gold (1x)")
    ax1.axhline(0, color="#cbd5e1", lw=0.8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(years)
    ax1.set_ylabel("Annual Return (%)")
    ax1.set_title("Annual Returns (2017–2026, Standard Swap)", fontsize=11)
    ax1.legend(loc="upper left", fontsize=8.5)
    ax1.grid(True, axis="y")

    # Panel 2: Standard Swap vs Swap-Free Calmar & Swap Drag ($)
    keys = ["A_Conservative_D1ATR", "B_Balanced_D1ATR", "C_Growth_D1ATR", "D_Balanced_Pct", "E_FixedUSD", "F_Dual_BestSL"]
    short_lbls = ["A. ATR\nConserv", "B. ATR\nBalanced", "C. ATR\nGrowth", "D. Pct %\n(5%)", "E. Fixed $\n($150)", "F. Dual\n+HardSL"]
    cal_sw = [max(summary[k]["std_swap"]["calmar"], -0.05) for k in keys]
    cal_sf = [max(summary[k]["swap_free"]["calmar"], -0.05) for k in keys]
    sw_drag = [abs(summary[k]["std_swap"]["total_swap"]) for k in keys]

    x2 = np.arange(len(keys))
    w2 = 0.35
    b1 = ax2.bar(x2 - w2 / 2, cal_sw, width=w2, color="#38bdf8", label="Calmar (Standard Swap)")
    b2 = ax2.bar(x2 + w2 / 2, cal_sf, width=w2, color="#22c55e", label="Calmar (Swap-Free)")
    for rect, v in zip(b1, cal_sw):
        ax2.text(rect.get_x() + rect.get_width() / 2, max(v, 0) + 0.015, f"{v:.2f}", ha="center", va="bottom", fontsize=8, color="#bae6fd")
    for rect, v, sw in zip(b2, cal_sf, sw_drag):
        ax2.text(rect.get_x() + rect.get_width() / 2, max(v, 0) + 0.015, f"{v:.2f}", ha="center", va="bottom", fontsize=8, color="#bbf7d0")
        ax2.text(rect.get_x(), -0.04, f"Swap\n-${sw:,.0f}", ha="center", va="top", fontsize=7.5, color="#fca5a5")

    ax2.axhline(summary["G_BuyAndHold"]["calmar"], color="#fbbf24", ls="--", lw=1.4, label=f"Buy & Hold Calmar ({summary['G_BuyAndHold']['calmar']:.2f})")
    ax2.axhline(0, color="#cbd5e1", lw=0.8)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(short_lbls, fontsize=8.5)
    ax2.set_ylim(-0.14, 0.78)
    ax2.set_ylabel("10-Year Calmar Ratio (CAGR / Max DD)")
    ax2.set_title("Impact of Overnight Swap on Calmar Ratio", fontsize=11)
    ax2.legend(loc="upper right", fontsize=8.5)
    ax2.grid(True, axis="y")

    plt.tight_layout(rect=[0, 0, 1, 0.95])
    out = os.path.join(CHARTS_DIR, "04_yearly_returns_and_cost_drag.png")
    plt.savefig(out, dpi=160)
    shutil.copy2(out, os.path.join(ARTIFACT_DIR, "04_yearly_returns_and_cost_drag.png"))
    plt.close(fig)
    print("Saved Chart 4")


def main():
    eng = GridEngine()
    summary, curves, df_d1, bh_df = run_showcase(eng)
    make_chart_1_regimes_and_blowups(df_d1)
    make_chart_2_heatmaps()
    make_chart_3_equity_and_drawdown(curves, bh_df)
    make_chart_4_yearly_and_costs(summary)
    print("\nALL STAGE 4 DIAGNOSTICS & CHARTS COMPLETE!")


if __name__ == "__main__":
    main()
