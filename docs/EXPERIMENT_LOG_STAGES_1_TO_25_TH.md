# สมุดบันทึกการทดลองฉบับสมบูรณ์ (Master Experiment Log: Stages 1 – 27 Final Seal)

> **ฐานข้อมูลมาตรฐานทุกการทดลอง:** ข้อมูลจริง M1 Bid/Ask 10 ปีเต็ม (`Nov 2016 – Nov 2026`, รวม `38,652,184` แท่ง M1) ครอบคลุม **11 สินทรัพย์** (`XAUUSD, WTI, BRENT, USDJPY, EURUSD, GBPUSD, AUDUSD, NZDUSD, USDCAD, USDCHF, DOLLARIDXUSD`) — รวม Spread จริง, Slippage จริง, ค่าคอมมิชชั่น `$7/lot` (Standard), Rollover Swap (รวม Triple Swap วันพุธ), และตรวจรับรองความถูกต้อง **`17/17` Automated Audit Tests** (Zero Look-Ahead Bias, Zero Compiler Warnings)

---

## สรุปภาพรวมการเดินทาง (27 Stages → 2 Production EAs + 1 Broker Audit Script + 127 Verified `.set` Presets)

| สายงาน | EA พร้อมใช้งานล่าสุด | แชมป์สูงสุดที่ค้นพบ | ตัวเลขยืนยัน |
| :--- | :--- | :--- | :--- |
| **💼 พอร์ตส่วนตัว (Live / Cent)** | [`StopGridHedge_Pro.mq5`](../mql5/StopGridHedge_Pro.mq5) (`v1.20`) | `8-Eng Smooth 1× (NoVault)` (`21_`) / `6-Eng Smooth 1.5×+Vlt30` / `Cent $100 Smooth 2.5×` | `$10k → $238,150` (`8-Eng`, DD `38.5%`, Cal `0.97`) • `$315,203` (`6-Eng`, `$41.4k` banked) • `Cent $100`: `$1,272` (`12.7×`, `$226` banked) |
| **🏛️ สอบกองทุน Prop Firm (FTMO)** | [`CrisisAlpha_CTA_Overlay.mq5`](../mql5/CrisisAlpha_CTA_Overlay.mq5) (`v2.21`) | **`ULTIMATE Dual-Speed 55D→30D + Shield -1.5%→0.40×`** (`22_`) + **`OH 55D Funded`** (`13_`) | **`0 / 600` สอบผ่าน `100.0%` ใน `150 วัน`** (`0/252` ตกตลอด 7 ปีติด `2018–2024`!) • **Funded รอด 3 ปี `100.0%`, FTMO Scaling 4 พอร์ต `$400k` = `$98.8k–$112.4k` (`Dry Spell 8m`)** |
| **⚡ สอบกองทุนสายซิ่ง (`< 1 เดือน`)** | [`CrisisAlpha_CTA_Overlay.mq5`](../mql5/CrisisAlpha_CTA_Overlay.mq5) (`v2.21`) | `17_BLITZ_32D` (`20D+Pyr2`) & `18_BLITZ_26D` (`5D+Pyr2`) | จบ Ph1+Ph2 ใน **`26–32 วัน`** (`25.4%–33.3%` ผ่าน, เตรียมงบ `3–4` รอบ, **EV `+$3,211` ถึง `+$4,373`**) |
| **🛡️ ตรวจโบรกเกอร์ก่อนลงสนามจริง** | [`MT5_BrokerCheck.mq5`](../mql5/scripts/MT5_BrokerCheck.mq5) (`v1.00`) | สคริปต์รัน 1 คลิกตรวจโบรกเกอร์จริง (FTMO / Exness / IC) | เช็ค Hedging Mode, Contract Size, Tick Value, Spread, Swap, StopsLevel, UTC Offset & Lot Math พร้อมเซฟไฟล์รายงานอัตโนมัติ |

---

## บันทึกการทดลองราย Stage (เรียงตามลำดับเวลา Stage 1 → Stage 27)

### ระยะที่ 1: ปูพื้นฐาน Grid/Martingale & ค้นพบ Structural Stop-Grid Hedge (Stages 1 – 14)

| Stage | สิ่งที่ทดสอบ | ผลลัพธ์สำคัญที่ได้ (✅ ผ่าน / ❌ ตกเกณฑ์) | ไฟล์ผลลัพธ์ |
| :---: | :--- | :--- | :--- |
| **1–5** | กวาด Grid/Martingale ดั้งเดิม (`XAUUSD`) ทั้ง Buy-Only, Dual, Limit-Grid vs Stop-Grid, SL vs No-SL | ❌ Limit-Grid Martingale ทั่วไปแตกยับเมื่อทองวิ่งเทรนด์ยาว • ✅ ค้นพบว่า **Symmetric Stop-Grid Hedge (ปิดรวบเมื่อ Net Basket PnL แตะเป้า ATR)** มีโอกาสรอดสูงกว่าขาดลอยและทนการลากได้ทั้งสองฝั่ง | `stage4_showcase_summary.json`, `exp1_2_4_summary.json` |
| **6–7** | ปรับจูน Stop-Grid Hedge ข้ามสินทรัพย์ 6 คู่ (`XAU, WTI, BRENT, USDJPY, EURUSD, GBPUSD`) | ✅ พบสูตรเฉพาะตัวของ **WTI (`LM 2.5, TP 1.10`)**, **BRENT (`SM 1.2, LM 2.5`)**, **USDJPY (`Step 0.60, SM 1.2, LM 2.0, 3× Lot`)** ที่กระจายความเสี่ยงคู่กับทองคำได้ดีมาก | `stage7b_6asset_tuned.json`, `exp3_cross_asset_summary.json` |
| **8–9** | ทดสอบ Leverage Frontier (`1:100`–`1:500`), Slippage, Spread/Vol-Spike Filters และสแกนเพิ่มอีก 5 คู่ (`AUD, NZD, CAD, CHF, DXY`) | ✅ ยืนยันการ์ดป้องกัน **Session `01–20 UTC` + Max Spread `2×` + Vol-Spike `H1/D1 <= 0.25`** ลด DD ได้จริง • ✅ ค้นพบ `GBPUSD` & `NZDUSD` มีศักยภาพหากใช้ Donchian Anchor | `stage8_risk_frontier.json`, `stage9a_forensics_filters.json`, `stage9b_new5_slip_tuned.json` |
| **10–13** | คิดค้น **Structural Donchian H1 Anchor (`24h / 36h / 48h`)**, **EMA20 Trend Tilt (`2×`)**, และทดสอบ **Mirrored `-78.4%` Bear Gold Crash** (`$4,300 → $928`) | ✅ **Breakthrough ใหญ่!** `Don24h + Don48h+Tilt2×` (`Dual Champ #1`) และ `Don48h+Tilt2×` (`120/120 Unbreakable`) รอด **`20/20` (100%)** ทั้งตลาดกระทิง `+363%` และตลาดหมีจำลอง `-78.4%`! | `stage10..13_suite_results.json` |
| **14** | สรุปพอร์ตแชมป์ 6-Engine, สร้าง `StopGridHedge_Pro.mq5 v1.0`, Audit 5 ด้าน และสร้าง Dashboard v1 | ✅ ผ่าน Audit 5 ข้อครบถ้วน (`docs/AUDIT_REPORT.md`), เผยแพร่ Repo `djsweeper/stopgrid-hedge-ea` | `stage14_dashboard_data.json`, `AUDIT_REPORT.md` |

---

### ระยะที่ 2: พิสูจน์ True Synchronized M1 Intraday, Cent `$100` & Broker Nightmare (Stages 15 – 16)

| Stage | สิ่งที่ทดสอบ | ผลลัพธ์สำคัญที่ได้ (✅ ผ่าน / ❌ ตกเกณฑ์) | ไฟล์ผลลัพธ์ |
| :---: | :--- | :--- | :--- |
| **15** | ปิดช่องโหว่ Daily-Close Audit ด้วย **True Synchronized M1 Intraday Portfolio Engine** + `8-Eng SUPER (+GBP+NZD Don48h)` + Quarterly Profit Vault `30%` + Cross-Asset Heat Shield | ✅ **`6-Eng Static 1×`:** `$39,673`, True M1 DD `21.9%` (ห่างจาก Daily แค่ `+1.6%`!) • ✅ **`8-Eng SUPER Static 1×`:** `$44,983`, M1 DD `21.3%`, `Sh 0.82` • ✅ **`6-Eng Comp 1.5×`:** `$302,372`, M1 DD `45.0%`, `Sh 0.91` • ✅ **Quarterly Vault `30%`** ถอนคืนต้น `2.5–4.4×` • ❌ **Cross-Asset Heat Shield** ถูกตัดทิ้ง (ไม่ช่วยลด DD) | `stage15ac_results.json`, `stage15b_true_m1_results.json` |
| **16** | ทดสอบ **CTA Crisis-Alpha Overlay (`20D`)**, **Cent `$100` Rocket Lab (`Sp=2×`)**, **Broker Nightmare Torture (`Dyn Lev 1:500→1:50` + `4× Slip Spikes`)**, **10,000-Path Block Bootstrap**, Vol-Inverse & Asymmetric TP | ✅ **`HYBRID 6-Eng Comp 1.0× + CTA-5 (1%)`:** `$156,712`, DD `36.3%`, `Sh 0.93` • ✅ **Cent `$100`:** `XAUc Dual Comp 2×+Vault30%` ได้ `$625` (ถอนสด `$98.43`), `3-Eng (+JPYc)` ได้ `$1,059` (`10.6×`) • ❌ `GBP/NZD` บน Cent `Sp=2×` **พอร์ตแตก (`BLOWN`)** → ห้ามใช้บน Cent! • ✅ **Broker Nightmare:** พอร์ต StopGridHedge ทั้ง 6 ตัวรอด `Dyn Lev 1:50` แบบ **DD เปลี่ยน `0.0%`**! • ✅ Bootstrap 5 ปี โอกาสกำไร `96.5–97.1%` • ❌ **Asymmetric TP & Vol-Inverse** ถูกตัดทิ้ง | `stage16_all_results.json`, `STAGE15_16_RESEARCH.md` |

---

### ระยะที่ 3: สร้างอาวุธสอบกองทุน Prop Firm 100% Zero-Martingale (Stages 17 – 20)

| Stage | สิ่งที่ทดสอบ | ผลลัพธ์สำคัญที่ได้ (✅ ผ่าน / ❌ ตกเกณฑ์) | ไฟล์ผลลัพธ์ |
| :---: | :--- | :--- | :--- |
| **17** | สแกนกลยุทธ์ Prop-Native Zero-Martingale 11 สินทรัพย์ (ORB, Intraday MR Fade, CTA Breakout), ตรวจ 2D Parameter Plateau ของ StopGridHedge, ทดสอบ `DXY` Macro Compass | ❌ **London/NY ORB & Intraday MR Fade:** `0/11` สินทรัพย์กำไรบนต้นทุนจริง → ตัดทิ้ง! • ✅ **ค้นพบ `Comm-3 (XAU+WTI+BRENT) CTA-20D (1.5%)`:** FTMO Ph1 `EvPass 90.3%`, Ph2 `98.2%`, `FD 0.0%` • ✅ StopGridHedge 2D Plateau บวก **`51/56` (`91.1%`)** • ❌ `DXY` Macro Compass ไม่ช่วย → ตัดทิ้ง | `stage17a_prop_native_results.json`, `stage17_dash_ultra.json` |
| **18** | เปรียบเทียบ **FTMO Swing vs Standard (ปิดวันศุกร์)**, ทดสอบ Breakeven `+1.5R/+2.0R`, สร้าง `CrisisAlpha_CTA_Overlay.mq5 v2.00` | ✅ **FTMO Swing (`67.8%` Ph1) ชนะ FTMO Standard ปิดวันศุกร์ (`27.0%`) ขาดลอย!** • ❌ Breakeven `+1.5R/+2.0R` ไม่มีผลต่างเพราะ `3.0 ATR` Trailing ล็อกให้เองแล้ว | `stage18_prop_tune.json` |
| **19** | จำลอง **FTMO Funded `$100k` 2-Year Monthly Payout (`80%` Split)**, ทดสอบ Pillar 3 `RSI(2)+EMA50` Pullback Sniper, สร้าง 45 ไฟล์ `.set` + `live_audit_monitor.py` | ✅ **`Comm-3 20D Funded`:** `1.25% + $2k Buf` รอด 2 ปี `81.8%`, EV `+$9,438`; `1.50%` รอด `70.8%`, EV `+$11,987` • ❌ `RSI(2)+EMA50` PF บวก (`1.26–1.50`) แต่ CAGR ต่ำเกินไป (`+0.2–0.3%/yr`) → ตัดทิ้ง | `stage19_desk_results.json` |
| **20** | Institutional Audit 4 ด้านบน `Comm-3 CTA-20D` + **5,000-Path Prop-to-Personal Wealth Flywheel** | ✅ 2D Plateau **`36/36` (`100%`)**, ทน `3×` Slip + `$10` Comm (`EvPass 88.4%`) • ✅ **Wealth Flywheel:** งบ `$1,620` (3 พอร์ต FTMO) โอน Payout เข้าพอร์ตส่วนตัว `6-Eng Comp 1.0×` → ค่ากลาง 5 ปี **`$104,744`** (`P(Loss) = 0.4%`) เทียบกับลง Cent ตรงๆ ได้ `$4,306` | `stage20_final_audit_flywheel.json` |

---

### ระยะที่ 4: ค้นหา Alpha ระดับ Hedge Fund, Full Audit & Master Scaling (Stages 21 – 26)

| Stage | สิ่งที่ทดสอบ | ผลลัพธ์สำคัญที่ได้ (✅ ผ่าน / ❌ ตกเกณฑ์) | ไฟล์ผลลัพธ์ |
| :---: | :--- | :--- | :--- |
| **21** | เหมาทดสอบ **4 ตระกูล Hedge-Fund Alpha:** (1) Turtle System 2 (`40D–80D`) + Anti-Martingale Pyramiding, (2) WTI vs BRENT Pair Trading, (3) 10-Asset XSMOM, (4) Turn-of-Month & 24h Session Drift | 🏆 **BREAKTHROUGH #1:** **`Comm-3 55D Trail 3.0` (Turtle System 2)** ทะลุ **`Sharpe 1.02`, `PF 2.52`, DD `6.1%`** และดัน FTMO Funded เป็น **`99.1%` (`0.0%` FD, ตกแค่ `1/300`)!** + `40D+Pyr2` ลดเวลาสอบเกือบครึ่ง! • ❌ **WTI–BRENT Pair Trading** พังเพราะ CFD Swap 2 ขา • ❌ **10-Asset XSMOM** (`Sh 0.15–0.33`) อ่อนเกินไป • ❌ **TOM & 24h Session Drift** โดน Bid/Ask Spread กินเรียบ | `stage21_hedgefund_results.json` |
| **22** | Institutional Audit `Turtle 55D` + **FTMO Funded 2Y Payout (`55D`)** + **True M1 `HYBRID + 55D`** + อัปเกรด EA `v2.10` | 🏆 **`Turtle 55D 1.50%` Funded 2Y รอด `100.0%` (`0/120` แตก!), EV `+$12,626`**, `1.75%+$2k Buf` รอด `99.2%`, **EV `+$14,087`** • ✅ Walk-Forward `H1 Sh 1.16 / H2 Sh 0.90`, ทน `3×` Slip (`EvPass 98.2%`) • ⚠️ **พบข้อควรระวังใหญ่:** ห้ามผสม `StopGridHedge Comp` กับ `55D` ในบัญชีเดียวกัน (เกิด Step-Cliff DD `91.9%` / `BLOWN`) | `stage22_turtle_upgrade.json` |
| **Audit** | **Full Code & MQL5 Parity Audit** (38.6M แท่ง M1, 14 C++ Engines, 2 MQL5 EAs, `.set` ทั้งหมด) + สร้างชุดทดสอบอัตโนมัติ `tests/test_full_audit.py` | ✅ พิสูจน์ **0 Look-Ahead Bias** ใน Backtest • 🔧 จับและแก้ **4 Bug จริงใน MQL5** (2 ตัวระดับ CRITICAL: Same-day re-entry หลัง SL & Multi-Chart Hard Shield Sync) → ออก **`v1.11` / `v2.11`** + ผ่าน **`13/13` Unit Tests** | `CODE_AUDIT_REPORT_TH.md`, `tests/test_full_audit.py` |
| **23** | **Smooth Compounding + DD-Brake** + **`20D+55D` Ensemble** + **Correlation-Aware Risk Budget (`Oil-Halved`)** + **Vol-Squeeze Filter** + **Master Dashboard v3** | 🏆 **BREAKTHROUGH #2:** **`Oil-Halved 55D` (`XAU 1.5 / WTI 0.75 / BRENT 0.75`)** หยุดเบิ้ลน้ำมันซ้ำ → **`Sharpe 1.12`, `PF 2.74`, WF `1.16/1.09` นิ่งเท่ากัน!** • **FTMO `2.25/1.125/1.125`:** Funded 2Y รอด **`100.0%`, EV `+$14,087` ไม่ต้องเก็บ Buffer!** • **FTMO `2.0/1.0/1.0`:** **`0 / 720` อมตะ `100.0%`!** • ✅ Smooth Comp ช่วย `8-Eng Comp 1.0×` (`$156k → $238k`) แต่ยืนยันกฎเหล็กให้แยกบัญชีจาก CTA • ❌ Vol-Squeeze ไม่เป็น Plateau → ตัดทิ้ง | `stage23_alpha_smooth.json`, `dashboard/master_dashboard_v3.html` |
| **24** | **FTMO Turbo Sprinter Lab (`16` สูตรซิ่ง)** + **Blitz `< 30 วัน` Lab (`11` สูตร)** | ✅ **`TURBO Boost (3.0/1.5)`:** `0.0% FD`, `95.9%` ผ่านใน `183d` • ✅ **`TURBO Nitro (4.0/2.0)`:** `85.5%` ผ่านใน `143d` (เทรนด์ `73d`) • ✅ **สาย `< 1 เดือน`:** `BLITZ-8` (`20D+Pyr2`) จบ **`32 วัน`** (`33.3%`, ~3 รอบ, EV `+$4,373`), `BLITZ-3` (`5D+Pyr2`) จบ **`26 วัน`** (`25.4%`, ~4 รอบ, EV `+$3,211`) | `stage24_ftmo_turbo.json` |
| **25** | **FTMO Speed-Control Lab (`10` สินทรัพย์ + `House-Money Optimal Control` + `H1 Donchian` + `Target-Proximity Tighten`)** + อัปเกรด EA **`v2.20`** (`114` `.set`) | 👑 **BREAKTHROUGH #3:** **`House-Money King` (`OH 55D 3.0/1.5 + HM +3%→1.75× / -2%→0.50×`):** **`0/300` Ph1 สอบตก (`100.0%`), โอกาสผ่านรวม `99.6%`, จบไวขึ้น 2.5 เดือน (`167 วัน`), EV ทำลายสถิติ `+$14,175`!** • 🚀 **`House-Money Speed (+Pyr2)`:** จบ **`121 วัน`**, ผ่าน `84.1%` • ❌ **10-Asset FX Scanner**, **H1 Donchian**, และ **Target-Proximity Tighten** แพ้ชัดเจน → ตัดทิ้ง! | `stage25_speed_control.json`, `CrisisAlpha_CTA_Overlay.mq5 v2.20` |
| **26** | **4-Track Master Audit & Live-Readiness:** (A) Audit 4 ด่านบน `House-Money` + `Dual-Speed 55D→30D` + `Funded House-Money`, (B) สแกน `Comm-3 + 1` รายตัวครบทั้ง 11 สินทรัพย์, (C) `1-Step` vs `FTMO 2-Step` + `FTMO Scaling (+25%/90%)`, (D) อัปเกรด **`v1.20` Smooth Comp**, **`v2.21` Dual-Speed+CSV**, **`MT5_BrokerCheck.mq5`**, **`127` `.set`**, **`16/16` Unit Tests** | ✅ **`HM_King` ผ่าน Audit ขาดลอย:** WF `H1 100.0% / H2 98.9%`, `3×` Slip+`$10` Comm `99.2%`, 2D Plateau **`18/18` จุด (`95.5%–100.0%`)**, `-1.5%→0.40×` ได้ **`0/600` (`100.0%`) ใน `160d`** • 🏆 **`Dual-Speed 55D→30D` (`22_`):** ลดเวลาลงเหลือ `153 วัน` • ❌ **Funded House-Money ถูกตัดทิ้ง!** • ❌ **`Comm-3` ชนะ FX/DXY ครบ `8–0`** • ✅ **FTMO 2-Step ชนะ 1-Step ขาดลอย** • 👑 **FTMO Scaling 3 ปี:** รอด `100.0%`, 4 พอร์ต `$102k–$116k` | `stage26_master_audit.json`, `MT5_BrokerCheck.mq5` |
| **27 (Seal)** | **Final Research Seal (3 แทร็กสุดท้าย):** (1) Classic Turtle Channel Exit (`20D/25D/30D`) vs `3.0 ATR Trail` + Ultimate Combo (`Dual-30D` + `-1.5%→0.40×`) & ผ่ารายปี `2018–2025`, (2) จำลอง **3-Year Dry-Spell & 4-Acc (`$400k`) Cashflow**, (3) **Smooth Comp + DD-Brake + Vault 30% Frontier** (`8-Eng`, `6-Eng`, `Cent $100`) | ❌ **Classic Turtle Channel Exit (`20D/25D/30D`) พัง!** (`Sh` ร่วง `0.97 → 0.36–0.41`, DD พุ่ง `17%`, Swap พุ่ง `+$4k–$7.5k`) → **`Pure 3.0 ATR Trail` ชนะขาด!** • 👑 **ULTIMATE `22_Dual30D + Shield -1.5%→0.40×`:** **`0 / 600` (`100.0%` Ph1+Ph2) ใน `150 วัน`!** ผ่ารายปี `2018–2024` **`0/252` สอบตก (`100%` 7 ปีติด!)**, ปี `2025` ผันผวนสุดขีดยังผ่าน `80.6%` (`71d`, `FT 0%`) • 📊 **Dry-Spell Reality (`4× 55D 2.50`):** `3Y Avg $112,366` (`P10 $53.6k`, `Surv 100%`), จ่ายปันผล `26.4%` ของเดือน, **ช่วงแห้งแล้งปกติ `8 เดือน` (`P90 11m`)** — ชนะพอร์ตผสม `55D+40D+20D` (`$94.2k`) ขาด! • 🚨 **จับจุดเสี่ยงใหญ่ฝั่งส่วนตัว:** **`8-Eng Smooth 1.0×` ห้ามเปิด `Vault 30%`** (แตก! ต้อง `NoVault` → `$238k`, DD `38.5%`, แก้ Preset `21_` แล้ว!) ส่วน **`6-Eng Smooth 1.5× + Vault 30%`** รอดสวยงามที่ **`$315,203` (`$41.4k` ถอนเข้าแบงก์!)** และ **Swap-Free Cent `$100` `XAUc Dual Smooth 2.5× + Vault 30%`** ทำสถิติใหม่ **`$1,272` (`12.7×`, ถอนสด `$225.87`, M1DD `47.8%`, `Sh 0.86`)!** • ❌ **DD-Brake (`15–20%`)** ไม่ช่วยลด Peak DD (ตั้ง `0=OFF` ดีที่สุด) | `stage27_final_seal.json`, `tests/test_full_audit.py` (`17/17` PASS) |

---

## สรุป "สุสานกลยุทธ์ที่พิสูจน์แล้วว่าใช้ไม่ได้บนต้นทุนจริง" (ห้ามเสียเวลากลับไปลองซ้ำ!)
1. **Limit-Grid Martingale แบบดั้งเดิม** → แตกทุกครั้งเมื่อทองวิ่งเทรนด์ยาว
2. **London/NY ORB & Intraday Mean-Reversion Fade** → `0/11` สินทรัพย์กำไรเมื่อหัก Spread/Slippage จริง
3. **WTI vs BRENT Pair Trading บน Retail CFD** → โดน Rollover Swap 2 ขา + Spread กินกำไรเกือบหมด
4. **10-Asset Cross-Sectional Momentum (`XSMOM`)** → อ่อนเกินไป (`Sharpe 0.15–0.33`)
5. **Turn-of-Month & 24h UTC Session Drift** → กำไรก่อนต้นทุนกลายเป็นติดลบยับหลังหัก Spread จริง
6. **FTMO Standard (ห้ามถือข้ามวันศุกร์)** → ตัดเทรนด์ใหญ่จนอัตราสอบผ่านร่วงจาก `68% → 27%`
7. **เพิ่มคู่เงิน FX หรือ `DXY` เข้าพอร์ต FTMO CTA (`Comm-3 + 1` แพ้ครบทั้ง `8/8` ตัว)** → ฉุด Sharpe จาก `0.97` เหลือ `0.35–0.77` และเพิ่ม `FD`
8. **`GBPUSD / NZDUSD` บนบัญชี Cent `Sp=2×`** (และบัญชี Cent แบบ **มี Swap ทอง `4.5%/ปี`**) → แตกจาก Spread/Swap กว้าง
9. **ผสม `StopGridHedge Compounding` + `CTA 55D` ในบัญชีเดียวกัน** → เกิด Margin Step-Cliff (ต้องแยก Sub-Account เสมอ!)
10. **Breakeven Stop, Target-Proximity Tighten, Asymmetric TP, Vol-Inverse, DXY Filter, Cross-Asset Heat Shield, Vol-Squeeze Filter, DD-Brake (`15–20%`)** → ไม่มีประโยชน์จริงหรือลดผลตอบแทน
11. **เปิด `House-Money` ในพอร์ต Funded (Stage 26)** → ไม่มีเส้นชัยหยุดเกม ทำให้การคูณ Lot `1.5–1.75×` เสี่ยงโดน `-5%` Daily Loss (`Surv` ร่วงจาก `100%` เหลือ `69–94%`!) → **ต้องใช้ Static `Oil-Halved 55D` เสมอในพอร์ต Funded!**
12. **1-Step Prop Firm แบบ Trailing DD ถอนกำไรหมดทุกเดือน (Stage 26)** → Trailing Floor ถูกล็อกติด `$100k` ทำให้เหลือ DD `$0` แตกทันที (`2Y Surv 3.3%`!) — **FTMO 2-Step Static DD เหนือกว่าขาดลอย!**
13. **Classic Turtle Channel Exit (`20D/25D/30D`) (Stage 27)** → ถือไม้นานเกินไปจน Sharpe ร่วงจาก `0.97 → 0.36–0.41`, DD พุ่ง `2×`, และเสีย Swap เพิ่ม `+$4k–$7.5k`! (`Pure 3.0 ATR Trail` ชนะขาด!)
14. **`8-Eng SUPER Smooth Comp 1.0×` ผสม `Vault 30%` (หรือเร่งเกิน `1.0×`) (Stage 27)** → หักเงินออกจาก Margin Cushion กลางคลื่นจนแตก! (**`8-Eng Smooth 1.0×` ต้องปิด Vault (`0%`)**, ถ้าอยากเปิด `Vault 30%` ให้ใช้ `6-Eng` หรือ `8-Eng Step Comp`!)
