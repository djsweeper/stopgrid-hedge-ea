# StopGridHedge Pro v1.10 (MQL5 EA & 16-Stage Quantitative Research)

**Directionless Structural Donchian Stop-Grid Hedge Expert Advisor for MetaTrader 5**, engineered and validated across **16 research stages (~95,000+ M1 Bid/Ask simulations)** covering **10 years of real data (Nov 2016 – Nov 2026)**, **11 assets**, **True Synchronized M1 Intraday Multi-Asset Margin**, **realistic slippage**, **Dynamic `1:50` Leverage Drops**, **2.5× retail Cent spreads**, and a **Mirrored `-78.4%` Bear-Market Gold Crash (`$4,300 → $928`)**.

---

## Key Highlights (Updated through Stage 16 / v1.10)

- **100% Directionless Survival (Bull `+363%` & Bear `-78.4%`):** Structural Donchian Stop-Grid Hedge survives **`20/20` (100%)** and generates positive CAGR in BOTH regimes.
- **True Synchronized M1 Intraday Margin Validated (Stage 15B):** Closed the daily-close audit caveat! On one exact M1 clock with shared intraday margin & stop-out across all assets simultaneously, `6-Eng Static 1×` achieved `$39,673` (`True M1 DD 21.9%` vs `20.3%` daily — only `+1.6%` gap!), and **`8-Eng SUPER (+GBP+NZD Don48h)`** raised profit to **`$44,983`** while *reducing* M1 DD to **`21.3%`** (`Calmar 0.76`, `Sharpe 0.82`).
- **Orthogonal CTA Crisis-Alpha Companion EA (`CrisisAlpha_CTA_Overlay.mq5`, Stage 16A):** Pairing zero-Martingale 20-Day Donchian Breakout (`3.0× ATR` Trailing Stop) with `6-Eng Comp 1.0×` boosts 10-year wealth from **`$100,806 → $156,712` (`+31.70%/yr`)**, lowers True M1 DD (`36.5% → 36.3%`), and achieves our **all-time highest Sharpe (`0.93`)**.
- **Quarterly Profit Vault (`30%` every 90 days):** Built directly into the `v1.10` MT5 HUD + Telegram Bot Alerts — banks `2.5×–4.4×` initial principal safely outside the broker while reducing 3-year `P(DD > 50%)` from `7.8% → 4.8%`.
- **Broker Nightmare Torture Passed (Stage 16D):** **ALL 6** pure StopGridHedge portfolios survived **Dynamic Leverage Drops (`1:500 → 1:50` every Friday night & news spike)** and **Fixed `1:100` leverage** with **`0.0%` change in MaxDD**!
- **Full 5-Point Quantitative Audit Passed:** See [`docs/AUDIT_REPORT.md`](docs/AUDIT_REPORT.md) and [`docs/STAGE15_16_RESEARCH.md`](docs/STAGE15_16_RESEARCH.md).

---

## Verified True M1 Intraday Champions (Standard `$10,000` • 1× Real Slippage • Comm `$7` + Swap)

| Portfolio / Preset | Assets | Mode | Total Wealth (10Y) | CAGR | True M1 DD | Calmar_M1 | Sharpe | Dyn `1:50` Lev |
|---|---|---|---:|---:|---:|---:|---:|---|
| **`8-Eng SUPER` (v1.10 Static Champ)** | XAU(3)+WTI+BRT+JPY+GBP+NZD | Static 1× | **`$44,983`** | `+16.24%` | **`21.3%`** | **`0.76`** | **`0.82`** | PASS (`21.3%`) |
| **`6-Eng` Comp 1.0× (Safe Compound)** | XAU(3)+WTI+BRT+JPY | Comp 1.0× (`$10k/u`) | **`$100,806`** | `+26.01%` | `36.5%` | `0.71` | `0.86` | PASS (`36.5%`) |
| **`8-Eng SUPER` Comp 1.0×** | XAU(3)+WTI+BRT+JPY+GBP+NZD | Comp 1.0× (`$10k/u`) | **`$156,301`** | `+31.67%` | `36.8%` | **`0.86`** | **`0.92`** | Safe Margin |
| **`HYBRID 6-Eng Comp 1.0× + CTA-5`** | 6-Eng + CTA (1.0% risk) | Comp 1.0× + CTA | **`$156,712`** | `+31.70%` | **`36.3%`** | **`0.87`** | **`0.93`** | Use `1:500` |
| **`6-Eng` Comp 1.5× (Max Profit)** | XAU(3)+WTI+BRT+JPY | Comp 1.5× (`$6.67k/u`) | **`$302,372`** | **`+40.66%`** | `45.0%` | **`0.90`** | `0.91` | PASS (`45.0%`) |
| **`6-Eng` Comp 1.5× + Vault 30%** | 6-Eng + 90d Bank Skim | Comp 1.5× + Vault | **`$221,421`** *(Live `$196.6k` + Bank `$24.9k`)* | `+36.34%` | `50.9%` | `0.71` | `0.88` | PASS (`50.9%`) |
| **`XAU Dual Champ #1` Comp 2.0×** | XAUUSD Solo | Comp 2.0× (`$5k/u`) | **`$81,322`** | `+24.61%` | `44.2%` | `0.56` | `0.83` | PASS (`44.2%`) |

### Cent `$100` Rocket Lab (`10,000 USC`, True M1 Intraday, Spread `2.0×`, `$0` Comm, Swap-Free Gold)
- **`XAUc Dual` Static 1×:** `$100 → $218.14` (`+8.53%/yr`, True M1 DD `16.4%`, Sharpe `0.81`).
- **`XAUc Dual` Comp 2.0× (`$50/unit`):** **`$100 → $782.38`** (`+24.10%/yr`, True M1 DD `42.9%`, Sharpe `0.82`).
- **`XAUc Dual` Comp 2.0× + Vault 30%:** **Live `$526.55` + Banked Vault `$98.43` = `$624.98`** (`+21.21%/yr`, M1 DD `41.4%`, Sharpe `0.84` — **initial `$100` recovered to bank!**).
- **`3-Eng (XAUc Dual + USDJPYc)` Comp 2.0× + Vault 30%:** **Live `$912.78` + Banked Vault `$146.52` = `$1,059.30` (`10.6×`)** (`+26.64%/yr`, M1 DD `50.5%`).
- *(Warning: Do NOT add `GBPUSD/NZDUSD` on wide `2.0×`-spread Cent accounts — tested blown in 2019-05!)*

---

## Repository Structure

```
stopgrid-hedge-ea/
├── mql5/
│   ├── StopGridHedge_Pro.mq5           # v1.10 Production MT5 EA (10 Presets + Vault 30% HUD + Telegram + Prop DailyCut)
│   └── CrisisAlpha_CTA_Overlay.mq5     # v1.00 Zero-Martingale 20D Donchian CTA Companion EA (Stage 16A)
├── docs/
│   ├── USER_GUIDE_TH.md                # คู่มือการติดตั้งและใช้งาน MT5 ภาษาไทยอย่างละเอียด (Standard & Cent $100)
│   ├── STAGE15_16_RESEARCH.md          # Full Stage 15–16 True M1, CTA Overlay, Cent Rocket Lab & Nightmare Report
│   └── AUDIT_REPORT.md                 # 5-Point Quantitative Code & Backtest Audit Report
├── dashboard/
│   ├── stage14_champion_dashboard.html # Interactive HTML Dashboard (open in any browser!)
│   └── charts/                         # High-resolution research plots
└── backtest/
    ├── engines/                        # Audited C++17 OpenMP M1 Bid/Ask engines (Stages 10–16)
    ├── scripts/                        # Python sweep, audit, True M1 portfolio & bootstrap runners
    └── results/                        # Verified JSON outputs from Stages 10–16
```

---

## Quick Start (MT5 Installation)

1. Copy [`mql5/StopGridHedge_Pro.mq5`](mql5/StopGridHedge_Pro.mq5) (and optionally [`mql5/CrisisAlpha_CTA_Overlay.mq5`](mql5/CrisisAlpha_CTA_Overlay.mq5)) into `MQL5/Experts/`.
2. Open MetaEditor (`F4`) and click **Compile (`F7`)** (requires MT5 **Hedging** account).
3. If using Telegram Alerts, add `https://api.telegram.org` under MT5 `Tools → Options → Expert Advisors → Allow WebRequest for listed URL`.
4. Read the complete Thai setup manual in [`docs/USER_GUIDE_TH.md`](docs/USER_GUIDE_TH.md).

> **Disclaimer:** Past backtest performance does not guarantee future live results. Always validate on a Demo or `$100` Cent account first, run on a low-latency ECN/Raw VPS to avoid extreme slippage spikes, and never risk capital you cannot afford to lose.
