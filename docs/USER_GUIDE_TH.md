# คู่มือการติดตั้งและใช้งาน StopGridHedge Pro (MT5)

เอกสารนี้สรุปขั้นตอนการติดตั้ง การเลือก Preset ที่ผ่านการวิจัยทั้ง 14 Stage การตั้งค่าสำหรับบัญชี **Cent `$100`** และ **Standard `$10,000+`** รวมถึงเช็กลิสต์ความปลอดภัยก่อนรันเงินจริง

---

## 1. ข้อกำหนดของบัญชี MT5 (สำคัญมาก!)

1. **ต้องเป็นบัญชีแบบ Hedging เท่านั้น** (`ACCOUNT_MARGIN_MODE_RETAIL_HEDGING`) — EA จะตรวจสอบอัตโนมัติใน `OnInit()` และจะไม่ทำงานบนบัญชี Netting
2. **แนะนำ Leverage ตั้งแต่ `1:100` ขึ้นไป** (งาน Audit ยืนยันว่ารอดแม้ที่ `1:50` แต่ `1:200–1:500` จะมี Free Margin เผื่อสบายที่สุด)
3. **ต้องรันบน VPS ตลอด 24 ชั่วโมง** เพื่อให้ EA คุมจังหวะปิด TP ทันที (Instant TP) และวาง Pending Stop ไม้ถัดไปได้ทันทีโดยไม่สะดุด (EA มีระบบบันทึกสถานะลง GlobalVariables กู้คืนอัตโนมัติหาก VPS รีสตาร์ท)
4. **ข้อกำหนดเงินทุนขั้นต่ำ:**
   - **บัญชี Standard:** ขั้นต่ำ **`$10,000` ต่อ `0.01 lot`** (หรือ `$5,000` ต่อ `0.01 lot` สำหรับสายซิ่ง `Comp 2x`) — **ห้ามรัน `0.01` Standard บนทุน `$100–$1,000` เด็ดขาด!** (EA มีระบบ Safety Guard บล็อกให้อัตโนมัติหาก 1 D1 ATR เกิน 8% ของ Equity)
   - **บัญชี Cent (`10,000 USC = $100`):** เริ่มต้นได้จริงที่ **`$100` (`10,000 USC`)** โดยต้องตรวจสอบว่า Contract Size ของ `XAUUSDc` ให้ค่าขยับ **`1 USC` ต่อการวิ่ง `$1` ของทองคำที่ `0.01 cent lot`**

---

## 2. วิธีติดตั้งและคอมไพล์ใน MetaTrader 5

1. เปิดโปรแกรม **MetaTrader 5** → ไปที่เมนู `File` → `Open Data Folder`
2. เข้าโฟลเดอร์ `MQL5/Experts/` แล้ววางไฟล์ [`mql5/StopGridHedge_Pro.mq5`](../mql5/StopGridHedge_Pro.mq5)
3. กด `F4` เพื่อเปิด **MetaEditor** → เปิดไฟล์ `StopGridHedge_Pro.mq5` แล้วกด **Compile (`F7`)** (ตรวจสอบว่า 0 errors)
4. กลับมาที่ MT5 → กดคลิกขวาที่ `Expert Advisors` ในหน้าต่าง Navigator → กด **Refresh**
5. เปิดเมนู `Tools` → `Options` → แท็บ `Expert Advisors` → ติ๊กถูก **"Allow algorithmic trading"**
6. ลาก `StopGridHedge_Pro` ไปวางบนกราฟ (ใช้ Timeframe ไหนก็ได้ เช่น `M15` หรือ `H1` เพราะ EA อ่านค่า `H1` และ `D1` แบบ Causal จากภายในอัตโนมัติ)

---

## 3. เลือกสูตรแชมป์ (Presets) ให้เหมาะกับทุนและสไตล์ของคุณ

### A. สำหรับผู้เริ่มต้น / บัญชี Cent `$100` (`10,000 USC`)
*ตั้งค่า `InpEstCommPerLot = 0.0` (สำหรับบัญชี Cent แบบ Spread-Only)*

| สไตล์ | กราฟที่เปิด | Preset ที่เลือก (`InpPreset`) | `InpBaseLot` | `InpCompUnitBal` | ผลทดสอบย้อนหลัง 10 ปี (`Sp 2.0x = 67 pts`) |
|---|---|---|---:|---:|---|
| **เนียนสุดขีด (DD ต่ำสุด)** | `XAUUSDc` (1 กราฟ) | `PRESET_XAU_ULTRASAFE` | `0.01` | `0` | `$100 → $144` (`+3.88%/ปี`, M1 DD **`7.1%`**, Max 6 ไม้, บวก 10/10 ปี) |
| **สมดุล-ทำกำไรดี (แนะนำ!)** | `XAUUSDc` (1 กราฟ) | `PRESET_XAU_DUAL_CHAMP1` | `0.01` | `0` | `$100 → $219` (`+8.56%/ปี`, DailyDD `10.4%`, M1 DD `16.5%`, **บวก 10/10 ปี**) |
| **สาย Smooth 2 เครื่อง** | `XAUUSDc` (1 กราฟ) | `PRESET_XAU_CENT_SMOOTH` | `0.01` | `0` | รอด `20/20` ทุกสเปรด `1x–2.5x`, `+6.66%/ปี`, M1 DD **`11.7%`**, Max 6 ไม้ |
| **กระจาย 2 สินทรัพย์** | กราฟ 1: `XAUUSDc`<br>กราฟ 2: `USDJPYc` | กราฟ 1: `PRESET_XAU_DUAL_CHAMP1` (Magic `140001`)<br>กราฟ 2: `PRESET_USDJPY` (Magic `140501`) | `0.01`<br>`0.01` *(EA คูณ 3 เป็น 0.03 เอง)* | `0` | `$100 → $255` (`+9.79%/ปี`, DailyDD `21.0%`, บวก 9/10 ปี) |

---

### B. สำหรับบัญชี Standard `$10,000+` (เลือกความเร็วตามระดับ DD ที่รับได้)
*ตั้งค่า `InpEstCommPerLot = 7.0` (สำหรับบัญชี Raw/ECN ที่มีค่าคอมมิชชัน `$7/lot`, หรือ `0.0` หากเป็น Standard Spread-Only)*

| แชมป์ | กราฟ & Preset | `InpBaseLot` | `InpCompUnitBal` (ทบต้น) | ผลทดสอบ 10 ปี (`1x Real Slippage`) |
|---|---|---:|---:|---|
| **แชมป์ #2 สายอมตะ (`120/120`)** *(รอด 20/20 แม้ตลาดหมี `-78%`!)* | `XAUUSD` → `PRESET_XAU_SOLO_120` | `0.01` | `0` (Static 1×)<br>**`5000` (Comp 2× แนะนำ)** | `$10k → $18.1k` (`+6.4%/ปี`, M1 DD `18.1%`)<br>**`$10k → $40.6k` (`+15.8%/ปี`, M1 DD `33.3%`, รอดหมี `20/20`!)** |
| **แชมป์ #1 ทองคำตัวเดียว แรง-เนียนสุด** | `XAUUSD` → `PRESET_XAU_DUAL_CHAMP1` | `0.01` | `0` (Static 1×)<br>**`5000` (Comp 2× แนะนำ)** | `$10k → $22.0k` (`+8.6%/ปี`, M1 DD `17.4%`, บวก 10/10 ปี)<br>**`$10k → $84.0k` (`+24.95%/ปี`, M1 DD `45.0%`, `20/20` MC)** |
| **แชมป์ #3 พอร์ต 5–6 Engine (4 สินทรัพย์)** *(ดีที่สุดในงานวิจัย!)* | เปิด 4–5 กราฟในบัญชีเดียว (ตั้ง `InpMagicBase` ต่างกัน!):<br>1. `XAUUSD` → `PRESET_XAU_DUAL_CHAMP1` (Magic `140001`)<br>2. `USOIL/WTI` → `PRESET_WTI_OIL` (Magic `140301`)<br>3. `UKOIL/BRENT` → `PRESET_BRENT_OIL` (Magic `140401`)<br>4. `USDJPY` → `PRESET_USDJPY` (Magic `140501`)<br>5. *(เฉพาะบัญชีมี Swap)* `XAUUSD` → `PRESET_XAU_CLASSIC_AW90` (Magic `140601`) | `0.01` ทุกกราฟ | `0` (Static 1×)<br>**`10000` (Comp 1× แนะนำ)**<br>**`6667` (Comp 1.5× สายซิ่ง)** | `$10k → $39.5k` (`+14.7%/ปี`, DailyDD `20.4%`, Cal `0.72`)<br>**`$10k → $127.7k` (`+28.95%/ปี`, DailyDD `31.8%`, Cal `0.91`)**<br>**`$10k → $350.2k` (`+42.6%/ปี`, DailyDD `45.2%`, Cal `0.94`)** |

> **ข้อสำคัญเรื่อง Magic Number:** หากเปิด EA หลายกราฟในบัญชีเดียวกัน ต้องตั้ง `InpMagicBase` ให้ห่างกันอย่างน้อย 200 (เช่น `140001`, `140301`, `140401`, `140501`, `140601`) เพราะโหมด Dual-Engine ใช้ `Base` และ `Base + 100`

---

## 4. คำอธิบายพารามิเตอร์สำคัญ (Inputs)

- **`InpUtcOffsetHours`**: ส่วนต่างเวลาของโบรคเกอร์เทียบกับ UTC
  - ตัวอย่าง: โบรคเกอร์เวลา `GMT+2` (หน้าหนาว) ใส่ `2` / `GMT+3` (หน้าร้อน) ใส่ `3` / Exness (`GMT+0`) ใส่ `0`
  - มีผลกับ `Session Guard (01:00–20:00 UTC)` เพื่อหลบช่วง Rollover ที่สเปรดถ่างมาก
- **`InpCompUnitBal`**: ระบบทบต้นอัตโนมัติ (Pure Equity Compounding)
  - ใส่ `0` = ปิด (ใช้ `InpBaseLot` คงที่)
  - ใส่ `5000` = ทุกๆ `$5,000` ของ `min(Balance, Equity)` จะเพิ่ม `base_lot` ทีละ `0.01` (เริ่ม `$10k` = `0.02`, โตเป็น `$15k` = `0.03`, หากติด DD ต่ำกว่า `$10k` จะหดกลับมา `0.01` อัตโนมัติ!)
  - **สำหรับบัญชี Cent (`10,000 USC`):** ใส่หน่วยเป็น USC เช่น `10000` (ทบต้นทุก `10,000 USC = $100`)
- **`InpFridayCutoffH`**: หยุดเปิดรอบใหม่เย็นวันศุกร์ (หน่วยชั่วโมง UTC; `-1` = ปิด, `14` = หยุดเปิดรอบใหม่ตั้งแต่ศุกร์ 21:00 น. เวลาไทย เพื่อลดโอกาสถือรอบใหม่ข้ามแก๊ปเสาร์-อาทิตย์)
- **`InpMaxSpreadPts`**: สเปรดสูงสุด (Points) ที่อนุญาตให้เปิดรอบใหม่ (เช่น ทองคำ 2 ทศนิยม `120 pts = $1.20` — ถ้าใช้บัญชี Cent สเปรดกว้างกว่าปกติให้ตั้งเป็น `150–200`)
- **`InpMaxAtrPctEq`**: ระบบเบรกนิรภัย (ค่าเริ่มต้น `8.0%`) — หาก 1 D1 ATR บน `InpBaseLot` มีมูลค่าเกิน `8%` ของ Equity (เช่น เผลอเอา `0.01` Standard ทองคำไปรันบนพอร์ต `$100`) EA จะแสดงข้อความเตือนแดงบนจอและไม่เปิดรอบใหม่ให้ทันที

---

## 5. เช็กลิสต์ก่อนเปิดรันเงินจริง (Live Deployment Checklist)

1. [ ] ทดสอบบน **Strategy Tester (Every Tick based on real ticks)** หรือ **Demo Account** อย่างน้อย 1–2 สัปดาห์ เพื่อเช็กว่า `InpUtcOffsetHours` และ `InpMaxSpreadPts` ตรงกับโบรคเกอร์ของคุณ
2. [ ] ตรวจดูข้อความบนหน้าจอ HUD มุมซ้ายบนว่าขึ้น `Guards: READY` และไม่ติดข้อความ `SAFETY STOP`
3. [ ] ยืนยันว่าเปิดบัญชีแบบ **Hedging** และตั้ง `InpMagicBase` ไม่ซ้ำกันหากเปิดหลายกราฟ
4. [ ] กรณีใช้บัญชี **Swap-Free Gold** ในพอร์ต Multi-Asset: ให้ใช้ชุด **5-Engine** (ไม่ต้องเปิดกราฟ `AW90` เพิ่ม)
5. [ ] หากใช้โหมด **Compounding (`Comp 1.5×–2×`)** แนะนำให้ถอนกำไรบางส่วน (Profit Skimming) ทุกๆ 6–12 เดือน หรือกำหนด `InpMaxBaseLot` เพื่อจำกัดความเสี่ยงระยะยาว

---

## 6. การเปิดดู Interactive Dashboard

เปิดไฟล์ [`dashboard/stage14_champion_dashboard.html`](../dashboard/stage14_champion_dashboard.html) ในเว็บเบราว์เซอร์ (Chrome / Edge / Safari) ได้ทันทีโดยไม่ต้องติดตั้งโปรแกรมเสริม สามารถกดสลับดูกราฟ Equity, Drawdown, ผลตอบแทนรายปี (2017–2026) และตลาดหมีจำลอง `-78.4%` ของแชมป์ทุกตัวได้ครับ

---

## 9. อัปเดตเวอร์ชัน v1.10 (Stage 15–16 Upgrade Guide)

### 9.1 พอร์ตใหม่ **`8-Eng SUPER`** และ **`HYBRID 6-Eng + CTA`**
1. **`8-Eng SUPER` (แชมป์ Static `1×` ใหม่ + Comp `1.0×` ทะลุ `$156k`):**
   - เปิด 6 กราฟเดิม (`XAU Dual`, `XAU AW90`, `WTI`, `BRENT`, `USDJPY`) แล้วเพิ่มอีก 2 กราฟ:
     - กราฟ **`GBPUSD`**: เลือก `PRESET_GBPUSD_DON48`, `InpMagicBase = 140801` (EA คูณ Lot `3×` ให้อัตโนมัติ)
     - กราฟ **`NZDUSD`**: เลือก `PRESET_NZDUSD_DON48`, `InpMagicBase = 140901` (EA คูณ Lot `4×` ให้อัตโนมัติ)
   - *คำเตือน:* ใช้เฉพาะพอร์ต **Standard/ECN (สเปรด `1×`)** เท่านั้น! **ห้ามใส่ `GBPUSD / NZDUSD` บนบัญชี Cent สเปรดกว้าง `2×`** (ทดสอบแล้วแตกปี 2019)
2. **บอทเสริม `CrisisAlpha_CTA_Overlay.mq5` (Zero-Martingale Trend Breakout):**
   - แนะนำใช้คู่กับ **`6-Eng Comp 1.0×` (`InpCompUnitBal = 10000`)** เท่านั้น!
   - แปะ `CrisisAlpha_CTA_Overlay.mq5` ลง 5 กราฟ (`XAUUSD, WTI, BRENT, USDJPY, EURUSD`) ตั้ง `InpRiskPct = 0.50` ถึง `1.00`, `InpTrailAtrMult = 3.0`, `InpExitDonDays = 0` → ดัน Sharpe รวมขึ้นสูงสุดเป็น **`0.93`** (`$10k → $156,712`)

### 9.2 การใช้งาน **Quarterly Profit Vault `30%`** (ระบบเตือนถอนกำไรทุก 90 วัน)
- EA v1.10 จะคำนวณยอดถอน `30%` ของกำไรส่วนเกิน High-Water Mark (`min(Balance, Equity)`) และนับถอยหลัง 90 วันบนหน้าจอ HUD ให้อัตโนมัติ
- เมื่อครบ 90 วัน หน้าจอจะขึ้น **`VAULT PAYDAY DUE!`** (และส่งแจ้งเตือนเข้า Telegram ถ้าเปิดไว้)
- หลังจากคุณ **ถอนเงินสดเข้าธนาคารเรียบร้อยแล้ว** ให้กดเปิด Input ของ EA แล้วปรับ `InpVaultAckReset = true` กด OK หนึ่งครั้ง แล้วปรับกลับเป็น `false` เพื่อเริ่มรอบ 90 วันใหม่

### 9.3 การเปิดแจ้งเตือน **Telegram Bot Alert**
1. ไปที่เมนู MT5: `Tools → Options → Expert Advisors`
2. ติ๊กถูก **`Allow WebRequest for listed URL`** แล้วเพิ่ม `https://api.telegram.org`
3. ใส่ `InpEnableTelegram = true`, `InpTelegramToken`, และ `InpTelegramChatId` ใน EA

### 9.4 การปั้นพอร์ต **Cent `$100` Rocket Lab** (ทดสอบ True M1 `Sp=2.0×` จริง!)
- **`XAUc Dual` + `Comp 2.0×` (`InpCompUnitBal = 5000`, `InpEstCommPerLot = 0`):** `$100 → $782.38` (`+24.10%/yr`, M1 DD `42.9%`)
- **`XAUc Dual` + `Comp 2.0×` + ถอน Vault 30%:** พอร์ตโต `$526.55` + ถอนสดเข้าแบงก์ `$98.43` (ได้ทุน `$100` คืนเกือบครบ!) = **`$624.98`**
- **`3-Eng (XAUc Dual + USDJPYc)` + `Comp 2.0×` + ถอน Vault 30%:** พอร์ตโต `$912.78` + ถอนสด `$146.52` = **`$1,059.30` (`10.6×`)**

### 9.5 กฎเหล็กที่พิสูจน์แล้ว (ห้ามฝ่าฝืน!)
- **Dynamic Leverage `1:50` (Exness/IC Markets วันศุกร์/ข่าว):** พอร์ต StopGridHedge ล้วนรอด 100% ทุกตัว แต่ต้องใช้ **โบรกเกอร์ ECN/Raw + VPS Ping ต่ำ** เพื่อหลีกเลี่ยง Slippage กระตุก `4×`
- **Prop Firm (`FTMO / FundedNext`):** อย่าเปิด `InpDailyCutDDPct` บนพอร์ตส่วนตัว! ใช้ `InpDailyCutDDPct = 3.5` เฉพาะพอร์ตสอบ Prop แบบ **Unlimited Time** คู่กับ `PRESET_XAU_ULTRASAFE` (`0.30 lot/$100k`) เท่านั้น
- **ห้ามเปิด/ห้ามเพิ่มเด็ดขาด:** Cross-Asset Heat Shield (ปิดบอททุกคู่ตอน DD), Trailing TP, Asymmetric TP (`0.80/0.45`), และ Fibonacci Lot Ladder — พิสูจน์แล้วทุกตัวว่าทำให้พอร์ตแย่ลง/แตกง่ายขึ้น
