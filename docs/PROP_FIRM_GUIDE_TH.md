# คู่มือสอบกองทุน Prop Firm (FTMO / FundedNext / The5ers) — CrisisAlpha CTA v2.00

> **100% ถูกกฎกองทุนทุกเจ้า:** Zero Martingale • Zero Grid • Zero Hedging • Hard Stop Loss ทุกออเดอร์ • ผ่านการจำลอง 500 จุดเริ่มแบบสุ่มบนข้อมูล M1 Bid/Ask จริง 10 ปี (หัก Slippage จริง + ค่าคอม `$7/lot` + Swap)

---

## 1. เลือกประเภทบัญชี Prop Firm (สำคัญมาก — ผลวิจัย Stage 18!)

| ประเภทบัญชี | สูตร `Comm-3 20D (1.5%)` Phase 1 | สูตร `Comm-3 Multi (5/10/20D)` Phase 1 | คำแนะนำ |
|---|---|---|---|
| **FTMO SWING (ถือข้ามสัปดาห์ได้)** | **PASS 67.8%** (`FD 0.0%`, **EvPass 90.4%**) | **PASS 61.2%** (`Med 77 วัน`) | **แนะนำอันดับ 1!** (ตั้ง `InpCloseFriHourUTC = -1`) |
| **FTMO Standard (ห้ามถือข้ามศุกร์)** | PASS 27.0% (`EvPass 62.2%`) | PASS 52.0% (`Med 100 วัน`) | ใช้ได้เฉพาะโหมด `FAST_MULTI` (`InpCloseFriHourUTC = 20`) |

> **ข้อสรุป:** ให้สมัครบัญชีแบบ **Swing (ถือข้ามเสาร์-อาทิตย์และเทรดข่าวได้)** เสมอ เพื่อให้บอท Trend-Following รันเทรนด์ใหญ่ได้เต็มรอบ!

---

## 2. เลือก Preset ให้ตรงสไตล์ของคุณ (บน `CrisisAlpha_CTA_Overlay.mq5 v2.00`)

| Preset ใน EA | กราฟที่ต้องเปิด | Phase 1 (`+10%`) | Phase 2 (`+5%`) | โอกาสได้พอร์ต Funded | เหมาะกับใคร |
|---|---|---|---|---|---|
| **`PRESET_FTMO_KING_20D`** *(แนะนำ #1)* | **3 กราฟ:** `XAUUSD`, `WTI` (`USOIL`), `BRENT` (`UKOIL`) | **PASS 67.8%** (`EvPass 90.4%`, `FD 0.0%`) | **PASS 67.0%** (`EvPass 98.2%`, `Med 60d`) | **~88.7%** (Unlimited Time) | สายชัวร์ เน้นผ่านสูงที่สุด ไม่เคยผิดกฎ Daily `-5%` |
| **`PRESET_FTMO_FAST_MULTI`** *(สายเร็ว)* | **3 กราฟ:** `XAUUSD`, `WTI`, `BRENT` *(รัน 5D+10D+20D ในกราฟเดียว!)* | **PASS 61.2%** (`Med 77 วัน`) | **PASS 71.2%** (`Med 27 วัน`) | **~43.7%** ภายใน ~3.5 เดือน | สายอยากจบไวใน 3–4 เดือน |
| **`PRESET_FTMO_ZEROFAIL_20D`** *(สายอมตะ)* | **4 กราฟ:** `XAUUSD`, `WTI`, `BRENT`, `USDJPY` | **PASS 44.4%** (**ตก 0/500!** `EvPass 100%`) | **>98%** | **~100%** (ช้าหน่อย ~7 เดือน) | สายห้ามตกเด็ดขาด เน้นเซฟค่าสอบ 100% |

---

## 3. ขั้นตอนการตั้งค่าบน MT5 (ทีละสเต็ป)

1. ก๊อปปี้ [`mql5/CrisisAlpha_CTA_Overlay.mq5`](../mql5/CrisisAlpha_CTA_Overlay.mq5) ไปที่ `MQL5/Experts/` แล้วกด Compile (`F7`) ใน MetaEditor
2. เปิดกราฟ **`XAUUSD`**, **`WTI` (`USOIL`)**, **`BRENT` (`UKOIL`)** (Timeframe ไหนก็ได้ EA อ่านแท่ง `D1` ที่ปิดแล้ว `shift=1` เอง 100% ไม่ Repaint)
3. ลาก `CrisisAlpha_CTA_Overlay` ใส่ทีละกราฟ และตั้งค่าดังนี้:
   - **Magic Number ห้ามซ้ำกัน!**
     - กราฟ `XAUUSD`: `InpMagicBase = 160101`
     - กราฟ `WTI`: `InpMagicBase = 160201`
     - กราฟ `BRENT`: `InpMagicBase = 160301`
     - *(ถ้าใช้ `ZEROFAIL` กราฟ `USDJPY`: `InpMagicBase = 160401`)*
   - **Phase 1 (เป้า `+10%`):** ตั้ง `InpPropTargetPct = 10.1` *(เผื่อ `0.1%` กัน Slippage ตอนปิดรวบ)*
   - **Phase 2 (เป้า `+5%`):** เมื่อผ่าน Phase 1 ได้บัญชีใหม่ ให้ตั้ง `InpPropTargetPct = 5.1` *(ถ้าใช้เลขบัญชีเดิม ให้ปรับ `InpResetChallengeGV = true` กด OK 1 ครั้ง แล้วปรับกลับเป็น `false`)*
   - **Funded Account (พอร์ตจริงหลังสอบผ่าน):** ตั้ง `InpPropTargetPct = 0.0` (ไม่จำกัดกำไร), ลดความเสี่ยงเป็น `PRESET_FTMO_ZEROFAIL_20D` (`1.0%`) เพื่อถอน Payout ยาวๆ!
   - **เกราะป้องกัน 2 ชั้น (ตั้งไว้แล้วเป็นค่าเริ่มต้น — ไม่ต้องแก้):**
     - `InpDailyNewTradeCap = 2.5` (หยุดเปิดไม้ใหม่ของวันถ้า Daily DD แตะ `-2.5%`)
     - `InpDailyHardFlatten = 4.0` (ปิดรวบฉุกเฉินก่อนชน `-5%` Daily Loss)
     - `InpTotalHardFlatten = 8.5` (ปิดรวบฉุกเฉินก่อนชน `-10%` Total Loss)
4. *(ตัวเลือกเสริม)* เปิด **Telegram Alert:** เพิ่ม `https://api.telegram.org` ใน MT5 `Tools → Options → Expert Advisors → Allow WebRequest` แล้วใส่ Token + Chat ID เพื่อให้แจ้งเตือนทันทีเมื่อสอบผ่าน!

---

## 4. หมายเหตุสำคัญเกี่ยวกับ Breakeven & Leverage
- **Breakeven (`InpBreakevenR = 0.0`):** ผลทดสอบ Stage 18 พิสูจน์แล้วว่าการตั้ง Breakeven ที่ `+1.5R / +2.0R` ให้ผล **เท่าเดิมเป๊ะ (`67.8% / 90.4%`)** เพราะ `3.0× ATR Trailing Stop` ขยับเกินจุดคุ้มทุนให้เองโดยอัตโนมัติอยู่แล้ว
- **Minimum Trading Days (FTMO 4 วัน):** EA แสดงตัวนับ `Days` บนหน้าจอ HUD — หากเป้า `+10.1%` ชนก่อนครบ 4 วัน ให้เปิด-ปิด `0.01 lot` ด้วยมือวันละ 1 ไม้จนครบ 4 วันเพื่อให้ครบเงื่อนไขขั้นต่ำของกองทุน
