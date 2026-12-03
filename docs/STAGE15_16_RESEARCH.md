# Stage 15 & Stage 16 Quantitative Research Report (True M1 Multi-Asset, CTA Overlay, Cent $100 Rocket Lab & Broker Nightmare Torture)

All experiments below were run on **real 2016–2026 M1 Bid/Ask historical data** with **1× realistic slippage, $7/lot ECN commission + rollover swap** (or Cent `Sp=2.0×`, `$0` comm, Swap-Free Gold) using our **True Synchronized M1 Intraday Portfolio Engine** (`stage15b_true_m1_portfolio.cpp` & `stage16_ultimate_engine.cpp`), which evaluates **shared intraday margin & stop-out across all assets simultaneously on every OHLC sub-step**.

---

## 1. Stage 15A — Cross-Asset Donchian (`24h–72h + Tilt 2×`) across 9 Assets
- **Key Discovery:** Structural `Donchian 24h–48h` is a **Gold-specific superpower** (`XAUUSD Cal 0.50, Sh 0.85`). On `WTI`, `BRENT`, and `USDJPY`, Classic ATR still decisively outperforms Donchian.
- **2 New `20/20` FX Survivors Discovered:**
  - **`GBPUSD Don48h (SM=1.0, LM=2.5)`**: `20/20 MC`, `+2.50%/yr`, M1 DD `27.6%`, Sharpe `0.26`
  - **`NZDUSD Don48h (SM=1.0, LM=2.0)`**: `20/20 MC`, `+2.26%/yr`, M1 DD `21.9%`, Sharpe `0.24` (`+Tilt2x`: `+3.97%/yr`, DD `37.7%`, `20/20`)

---

## 2. Stage 15B — True Synchronized M1 Intraday Margin, Heat Shield & Quarterly Profit Vault (`$10,000` Start)

| Portfolio (True M1 Synchronized Intraday) | Status | Live Equity | Vault Banked | Total Wealth | CAGR | True M1 DD (DayDD) | Calmar_M1 | Sharpe |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **`8-Eng SUPER (+GBP+NZD Don48)` Static 1×** | OK | $44,983 | $0 | **$44,983** | **+16.24%** | **21.3%** (19.6%) | **0.76** | **0.82** |
| **`6-Eng (+AW90)` Static 1×** *(Audit Caveat Closed!)* | OK | $39,673 | $0 | **$39,673** | **+14.79%** | **21.9%** (20.3%) | 0.67 | 0.79 |
| **`6-Eng` Comp 1.0× (`$10,000/unit`)** | OK | $100,806 | $0 | **$100,806** | **+26.01%** | **36.5%** (29.3%) | 0.71 | **0.86** |
| **`8-Eng SUPER` Comp 1.0× (`$10,000/unit`)** | OK | $156,301 | $0 | **$156,301** | **+31.67%** | **36.8%** (27.6%) | **0.86** | **0.92** |
| **`6-Eng` Comp 1.5× (`$6,667/unit`)** | OK | $302,372 | $0 | **$302,372** | **+40.66%** | **45.0%** (41.0%) | **0.90** | **0.91** |
| **`6-Eng` Comp 1.5× + Vault 30% (90d)** | OK | $196,567 | **$24,854** | **$221,421** | **+36.34%** | 50.9% (40.9%) | 0.71 | **0.88** |
| **`5-Eng` Comp 2.0× + Vault 30% (90d)** | OK | $227,310 | **$43,929** | **$271,239** | **+39.13%** | 61.2% (49.8%) | 0.64 | 0.82 |
| `6-Eng` Comp 2.0× (No Vault) | BLOWN (2019-09) | $0 | $0 | $0 | -100% | 100% | — | — |
| `6-Eng` + Cross-Asset Heat Shield (`10–20%`) | **DISPROVED** | Worse / BLOWN | — | — | — | — | — | — |

- **Why Heat Shield Failed:** Pausing healthy uncorrelated assets during another asset's drawdown removes the live cashflow airbag keeping shared equity and margin alive. **Never enable cross-asset pause shields.**
- **Why Quarterly Profit Vault 30% Works:** Banking 30% of new realized HWM profit every 90 days locks in `2.5×–4.4×` principal safely outside the broker while naturally de-leveraging compounding tail risk.

---

## 3. Stage 15C — 1,000-Random-Start FTMO Prop Firm Simulator (`$100k | +10% Ph1 / +5% Ph2 | -5% Daily | -10% Total`)
- **Without DailyCut Guard:** Strict `-5%` Daily Equity Loss terminates `59%–83.8%` of runs (`FailTotal = 0.0%`). Stop-Grid Hedge is **not suited for 30-day sprint challenges**.
- **Only Positive-EV Setup (Unlimited-Time Prop Firms):** `Don48h(1.1) UltraSafe 3× (0.30 lot/$100k) + Emergency DailyCut -3.5%` achieves **`34.5% PASS` vs only `7.6% FAIL` (`4.5 : 1` pass-to-fail ratio)** over 365 days (`Med 252 days`), with `0.0%` daily-rule violations.

---

## 4. Stage 16A — Orthogonal CTA Crisis-Alpha Overlay (`CrisisAlpha_CTA_Overlay.mq5`)
Pure **20-Day Donchian Breakout + `3.0×` D1 ATR Trailing Stop (ZERO Martingale)** across 5 assets (`XAU, WTI, BRENT, USDJPY, EURUSD`):
- **Solo CTA-5 (`1.0%` risk):** `+$4,225` (`+3.59%/yr`, M1 DD `12.1%`, `519` trades, Sharpe `0.40`).
- **Blended with `6-Eng Comp 1.0×`:**
  - `6-Eng Comp 1.0×` alone: `$100,806` (`+26.01%/yr`, M1 DD `36.5%`, Cal `0.71`, Sh `0.86`)
  - **`+ CTA-5 (0.5% risk)`:** **`$130,878` (`+29.35%/yr`, M1 DD drops to `34.1%`, Cal `0.86`, Sh `0.90`)**
  - **`+ CTA-5 (1.0% risk)`:** **`$156,712` (`+31.70%/yr`, M1 DD drops to `36.3%`, Cal `0.87`, Sh `0.93` — ALL-TIME HIGHEST SHARPE!)**
- **Note:** Best paired at **`Comp 1.0×`** (not `Comp 1.5×`, where weekend CTA positions fail `1:50` dynamic leverage drops).

---

## 5. Stage 16B — Vol-Inverse Sizing & Asymmetric TP Verdict
- **Asymmetric TP (`0.80/0.45 ATR`):** **DISPROVED!** Stretching with-trend TP traps winning rounds before reversals (`6-Eng DD 21.9% → 73.8%`).
- **Vol-Inverse Sizing (`0.5–1.5×`):** Minor DD reduction on `XAU Comp 2×` (`44.2% → 40.9%`) at the cost of lower CAGR; did not save `6-Eng Comp 2.0×`. Kept out of EA to preserve clean simplicity.

---

## 6. Stage 16C — Cent `$100` Rocket Lab (`10,000 USC`, True M1 Intraday, `Sp=2.0×`, `$0` Comm, Swap-Free Gold)

| Cent `$100` Portfolio (True M1 Intraday, `Sp=2.0×`) | Status | Live USD | Vault USD | Total USD | CAGR | True M1 DD | Cal_M1 | Sharpe |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **`XAUc Dual` Static 1×** | OK | $218.14 | $0.00 | **$218.14** | +8.53% | **16.4%** | 0.52 | 0.81 |
| **`XAUc Dual` Comp 1.5× (`$67/unit`)** | OK | $388.35 | $0.00 | **$388.35** | +15.31% | 31.5% | 0.49 | 0.79 |
| **`XAUc Dual` Comp 2.0× (`$50/unit`)** *(Best Solo `$100`!)* | OK | $782.38 | $0.00 | **$782.38** | **+24.10%** | 42.9% | **0.56** | **0.82** |
| **`XAUc Dual` Comp 2.0× + Vault 30%** *(Principal Recovered!)* | OK | $526.55 | **$98.43** | **$624.98** | +21.21% | 41.4% | 0.51 | **0.84** |
| **`3-Eng (XAUc Dual + USDJPYc)` Comp 1.5×** | OK | $600.59 | $0.00 | **$600.59** | +19.65% | 39.5% | 0.50 | 0.68 |
| **`3-Eng (XAUc Dual + USDJPYc)` Comp 2.0× + Vault 30%** | OK | $912.78 | **$146.52** | **$1,059.30** | **+26.64%** | 50.5% | 0.53 | 0.69 |
| `5-Eng FX-Only Cent` (`+GBP+NZD`, `Sp=2.0×`) | **BLOWN** | $0.00 | — | — | — | 100% | — | — |

- **Critical Safety Rule for Cent Accounts (`Sp=2.0×`):** Stick to **`XAUc Dual`** or **`XAUc Dual + USDJPYc`**! Do NOT run `GBPUSD/NZDUSD` on wide `2.0×` spread Cent accounts.

---

## 7. Stage 16D — Broker Nightmare Torture & 10,000-Path Block-Bootstrap Future Risk
1. **Dynamic Leverage Drop (`1:500 → 1:50` every Friday 18:00–Mon 01:00 UTC + News Spikes) & Fixed `1:100`:**
   - **ALL 6 pure StopGridHedge portfolios (`8-Eng Static`, `6-Eng Static`, `6-Eng Comp 1.0×/1.5×`, `6-Eng Comp 1.5×+Vault`, `XAU Dual Comp 2.0×`) SURVIVED 100% WITH `0.0%` CHANGE IN MAX DD!**
2. **Random `4×` Slippage Spikes (`15%` of fills):** Degrades multi-asset Oil/JPY survival (`1–3/5`), while `XAU Dual Comp 2.0×` survived `4/5` (`$73,732`). **Always deploy on a low-latency ECN/Raw broker + VPS.**
3. **10,000-Path Stationary Block-Bootstrap (Mean Block = 20 Days, `$10,000` Start):**

| Portfolio | 1Y `P(Profit)` | 1Y Med | 3Y `P(Profit)` | 3Y `P(DD>50%)` | 5Y `P(Profit)` | 5Y Median (95th Pct) |
|---|---:|---:|---:|---:|---:|---:|
| **`8-Eng SUPER` Static 1×** | 78.7% | $11,184 | 92.1% | **0.0%** | **96.5%** | **$18,164** ($32,781) |
| **`6-Eng` Comp 1.0×** | **80.5%** | $11,908 | **93.4%** | **0.7%** | **97.1%** | **$25,037** ($57,857) |
| **`6-Eng` Comp 1.5× + Vault 30%** | 79.6% | $12,599 | 93.0% | **4.8%** | **96.7%** | **$33,877** ($111,536) |
| **`6-Eng` Comp 1.5×** | 79.3% | $12,936 | 92.6% | 7.8% | **96.7%** | **$38,241** ($144,171) |
| **`XAU Dual` Comp 2.0×** | 79.4% | $11,724 | 92.0% | **1.1%** | **96.6%** | **$23,980** ($56,837) |
