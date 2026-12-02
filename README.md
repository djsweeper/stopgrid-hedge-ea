# StopGridHedge Pro (MQL5 EA & 14-Stage Quantitative Research)

**Directionless Structural Donchian Stop-Grid Hedge Expert Advisor for MetaTrader 5**, engineered and validated across **14 research stages (~75,000+ M1 Bid/Ask simulations)** covering **10 years of real data (Nov 2016 – Jun 2026)**, **11 assets**, **realistic slippage**, **2.5× retail Cent spreads**, and a **Mirrored `-78.4%` Bear-Market Gold Crash (`$4,300 → $928`)**.

---

## Key Highlights

- **100% Directionless Survival (Bull `+363%` & Bear `-78.4%`):** Unlike Buy-Only limit grids (which wipe out `0/20` in a bear crash), the Structural Donchian Stop-Grid Hedge survives **`20/20` (100%)** and generates positive CAGR in BOTH regimes.
- **Structural Donchian 24h/48h Breakthrough (Stages 12–13):** Anchoring initial `Buy Stop` / `Sell Stop` orders to strictly causal completed **24h / 48h Donchian High/Low** levels (instead of arbitrary mid-price centers) cuts Bear-market MaxDD by up to **80%** (`56.3% → 10.8%`), caps worst-case depth to **6 orders** on `sm=1.1`, and eliminates phase-shift sensitivity across `1.0×–2.5×` spreads.
- **Near-Zero Same-Asset Correlation (`+0.067`):** Running `Don24h` + `Don48h+Tilt2x` simultaneously on `XAUUSD` nearly **doubles CAGR (`+4.6% → +8.6%` Static / `+25.0%` Comp 2×)** while keeping M1 MaxDD lower (`17.4%` Static).
- **Full Quantitative Code Audit Passed:** Zero look-ahead bias, invariant to Leverage `1:500 → 1:50`, invariant to adversarial reversed OHLC wick paths + 100% gross unhedged margin, and verified double-entry accounting. See [`docs/AUDIT_REPORT.md`](docs/AUDIT_REPORT.md).

---

## Stage 14 Champion Presets (Standard `$10,000` • 1× Real Slippage • Comm `$7` + Swap)

| Champion Preset | Assets | Mode | `$10k` → Final | Net Profit | CAGR | MaxDD | Calmar | Bear `-78%` |
|---|---|---|---:|---:|---:|---:|---:|---|
| **Champ #1: `Dual Don24h + Don48h+Tilt2x`** | XAUUSD | Static 1× | `$22,038` | `+$12,038` | `+8.62%` | M1 `17.4%` | `0.49` | `20/20` (`+9.55%`) |
| **Champ #1: `Dual Don24h + Don48h+Tilt2x`** | XAUUSD | **Comp 2× (`$5k/0.01`)** | **`$83,979`** | **`+$73,979`** | **`+24.95%`** | M1 `45.0%` | `0.55` | `9/20` (Tight) |
| **Champ #2: `Solo Don48h+Tilt2x` (`120/120`)** | XAUUSD | Static 1× | `$18,067` | `+$8,067` | `+6.39%` | M1 `18.1%` | `0.35` | `20/20` (`+6.83%`) |
| **Champ #2: `Solo Don48h+Tilt2x` (`120/120`)** | XAUUSD | **Comp 2× (`$5k/0.01`)** | **`$40,578`** | **`+$30,578`** | **`+15.79%`** | M1 `33.3%` | `0.47` | **`20/20` (`+17.4%`)** |
| **Champ #3: `NEW 6-Engine Portfolio`** | XAU+WTI+BRT+JPY | Static 1× | `$39,525` | `+$29,525` | `+14.70%` | Daily `20.4%` | `0.72` | Multi-Asset |
| **Champ #3: `NEW 6-Engine Portfolio`** | XAU+WTI+BRT+JPY | **Comp 1.0×** | **`$127,711`** | **`+$117,711`** | **`+28.95%`** | Daily `31.8%` | **`0.91`** | Multi-Asset |
| **Champ #3: `NEW 6-Engine Portfolio`** | XAU+WTI+BRT+JPY | **Comp 1.5×** | **`$350,154`** | **`+$340,154`** | **`+42.61%`** | Daily `45.2%` | **`0.94`** | Multi-Asset |

### Cent Account `$100` (`10,000 USC`, Spread `2.0×` = 67 pts, `$0` Comm, Swap-Free Gold)
- **`Dual Don24h + Don48h+Tilt2x` (XAUUSDc Solo):** `$100 → $219.11` (`+8.56%/yr`, DailyDD `10.4%` = `-$17.9`, **10/10 winning years**, Calmar `0.82`, Sharpe `0.82`).
- **`Don48h(1.1)` UltraSafe (XAUUSDc Solo):** `$100 → $143.86` (`+3.88%/yr`, DailyDD `6.3%` = `-$7.0`, M1 DD `7.1%`, Max 6 orders).

---

## Repository Structure

```
stopgrid-hedge-ea/
├── mql5/
│   └── StopGridHedge_Pro.mq5          # Production MetaTrader 5 EA (8 Presets + Compounding + Crash Recovery)
├── docs/
│   ├── USER_GUIDE_TH.md               # คู่มือการติดตั้งและใช้งาน MT5 ภาษาไทยอย่างละเอียด (Standard & Cent $100)
│   └── AUDIT_REPORT.md                # 5-Point Quantitative Code & Backtest Audit Report
├── dashboard/
│   ├── stage14_champion_dashboard.html # Interactive HTML Dashboard (open in any browser!)
│   └── charts/                        # High-resolution research plots
└── backtest/
    ├── engines/                       # Audited C++17 OpenMP M1 Bid/Ask backtest engines
    ├── scripts/                       # Python sweep, audit, and portfolio runner scripts
    └── results/                       # Verified JSON outputs from Stages 10–14
```

---

## Quick Start (MT5 Installation)

1. Copy [`mql5/StopGridHedge_Pro.mq5`](mql5/StopGridHedge_Pro.mq5) into your MT5 folder: `MQL5/Experts/StopGridHedge_Pro.mq5`.
2. Open MetaEditor (`F4`) and click **Compile (`F7`)** (requires MT5 **Hedging** account).
3. Attach to an `XAUUSD` (or `XAUUSDc` Cent) chart (any timeframe — EA reads `H1` and `D1` causally internally).
4. Select your Preset (`PRESET_XAU_DUAL_CHAMP1` by default) and read the complete Thai manual in [`docs/USER_GUIDE_TH.md`](docs/USER_GUIDE_TH.md).

> **Disclaimer:** Past backtest performance does not guarantee future live results. Always validate on a Demo or `$100` Cent account first, verify your broker's Contract Size and Hedging margin rules, and never risk capital you cannot afford to lose.
