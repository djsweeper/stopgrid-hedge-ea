# คู่มือสอบกองทุน Prop Firm (FTMO / FundedNext / The5ers) — CrisisAlpha CTA v2.10

> **100% ถูกกฎกองทุนทุกเจ้า:** Zero Martingale • Zero Grid • Zero Hedging • Hard Stop Loss ทุกออเดอร์ • ผ่านการตรวจสอบ Institutional Audit 4 ด้าน (36/36 Plateau, Walk-Forward 2018–2026, 3× Slippage + `$10` Comm, และ Funded 2Y Monthly Payout Simulation)

---

## 1. เลือกประเภทบัญชี Prop Firm (สำคัญมาก — ผลวิจัย Stage 18!)

| ประเภทบัญชี | สูตร `Turtle 55D (1.5%)` Phase 1 | สูตร `Comm-3 Multi (5/10/20D)` Phase 1 | คำแนะนำ |
|---|---|---|---|
| **FTMO SWING (ถือข้ามสัปดาห์ได้)** | **PASS 74.3%** (`FD 0.0%`, **EvPass 99.6%**) | **PASS 61.2%** (`Med 77 วัน`) | **แนะนำอันดับ 1!** (ตั้ง `InpCloseFriHourUTC = -1`) |
| **FTMO Standard (ห้ามถือข้ามศุกร์)** | ไม่แนะนำ (โดนตัดเทรนด์วันศุกร์) | PASS 52.0% (`Med 100 วัน`) | ใช้ได้เฉพาะโหมด `FAST_MULTI` (`InpCloseFriHourUTC = 20`) |

> **ข้อสรุป:** ให้สมัครบัญชีแบบ **Swing (ถือข้ามเสาร์-อาทิตย์และเทรดข่าวได้)** เสมอ เพื่อให้บอท Trend-Following รันเทรนด์ใหญ่ได้เต็มรอบ!

---

## 2. เปรียบเทียบ Preset ทุกตัวบน `CrisisAlpha_CTA_Overlay.mq5 v2.10`

| Preset ใน EA (`v2.10`) | กราฟ (3 ตัวหลัก) | Phase 1 (`+10%`) | Phase 2 (`+5%`) | โอกาสได้ Funded (Unlimited) | เหมาะกับใคร |
|---|---|---|---|---|---|
| 🏆 **`PRESET_FTMO_TURTLE_55D`** *(NEW KING #1!)* | `XAUUSD`, `WTI`, `BRENT` | **PASS 74.3%**, `FD 0.0%`, `FT 0.3%`, **EvPass 99.6%** (`177d`) | **PASS 64.0%**, `FD 0.0%`, `FT 0.3%`, **EvPass 99.5%** (`72d`) | **`99.1%`!!** (`Sharpe 1.02`, `PF 2.52`) | **แนะนำอันดับ 1!** ชัวร์ที่สุด แทบไม่เคยตก (`1/300`) |
| ⚡ **`PRESET_FTMO_PYR_BALANCED`** | `XAUUSD`, `WTI`, `BRENT` | **PASS 77.3%**, `FD 0.3%`, `FT 5.3%`, **EvPass 93.2%** (`153d`) | *(ใช้คู่ `Turtle 55D` หรือ `Pyr Speed`)* | **~92.7%** | สายสมดุล เร่งสปีดด้วย Anti-Martingale Pyramid 3 ไม้ |
| 🚀 **`PRESET_FTMO_PYR_SPEED`** | `XAUUSD`, `WTI`, `BRENT` | **PASS 76.0%**, `FD 2.0%`, `EvPass 80.0%` (**`110 วัน`**) | **PASS 74.7%**, `FD 0.0%`, `EvPass 89.6%` (**`43 วัน`**) | **~71.7%** (ไวสุด ~5 เดือนจบ!) | สายอยากจบไวครึ่งต่อครึ่ง อัด Pyramid 2 ไม้เต็ม |
| `PRESET_FTMO_KING_20D` *(Legacy)* | `XAUUSD`, `WTI`, `BRENT` | PASS 68.7%, `FD 0.0%`, EvPass 90.4% (`191d`) | PASS 67.0%, `FD 0.0%`, EvPass 98.2% (`60d`) | **~88.7%** | พลิก Short เร็วกว่า `55D` ในตลาดหมีดิ่งชันรุนแรง |
| `PRESET_FTMO_FAST_MULTI` | `XAUUSD`, `WTI`, `BRENT` | PASS 61.2% (`77d`) | PASS 71.2% (`27d`) | ~43.7% ใน ~3.5 เดือน | เหมาะกับบัญชี **FTMO Standard** ที่ห้ามถือข้ามศุกร์ |

---

## 3. ตารางกลยุทธ์หลังสอบผ่าน (FTMO Funded `$100k` 2-Year Monthly Payout — Stage 22B)

จำลองพอร์ต Funded จริง 120 จุดเริ่มต้น (รันต่อเนื่องจุดละ 2 ปีเต็ม ถอน Payout 80% ทุก 30 วัน):

| สูตรบนพอร์ต Funded | รอดครบ 2 ปี | Fail Daily / Total | ถอนเงินสดเฉลี่ย (2 ปี) | **EV ต่อค่าสอบ `$540`** | ROI ต่อค่าสอบ |
|---|---|---|---|---|---|
| `OLD 20D 1.25% + $2k Buf` | `81.7%` | `0.0% / 18.3%` | `$10,548` | `+$9,295` | `+1,721%` |
| `TURTLE 55D 1.25%` (No Buf) | **`100.0%`** | **`0.0% / 0.0%`** | `$10,649` | `+$10,548` | `+1,953%` |
| 🏆 **`TURTLE 55D 1.50%` (No Buf)** | **`100.0%`** *(0/120 แตก!)* | **`0.0% / 0.0%`** | **`$12,746`** (`5.5` ครั้ง) | **`+$12,626`** | **`+2,338%`** |
| 🚀 **`TURTLE 55D 1.75% + $2k Buf`** | **`99.2%`** | `0.0% / 0.8%` | **`$14,220`** (`4.9` ครั้ง) | **`+$14,087`** | **`+2,609%`** |
| `TURTLE 55D 2.00% + $2k Buf` | `86.7%` | `11.7% / 1.7%` | `$15,791` | `+$15,644` | `+2,897%` *(เสี่ยง Daily 11.7%)* |
| `PYR 55D 1.25% + Pyr2(1.5, 0.5×) + $2k Buf` | **`100.0%`** | **`0.0% / 0.0%`** | `$12,010` | `+$11,897` | `+2,203%` |

> **ข้อสรุปสำหรับพอร์ต Funded:** ใช้ **`TURTLE 55D 1.50%`** (โหลดโฟลเดอร์ `10_FTMO_100k_Turtle55D_Funded_150/`) เพื่อความชัวร์ **รอด 100% เต็ม** หรือ **`TURTLE 55D 1.75% + เก็บกำไรกันชน $2,000 ก่อนถอน`** (`10_FTMO_100k_Turtle55D_Funded_175_Buf2k/`) เพื่อดัน EV ทะลุ **`+$14,087`**!

---

## 4. ผลการตรวจสอบ 4 ด้านของ `Turtle 55D` (Stage 22A Institutional Audit)
1. **2D Parameter Plateau (`30D–80D × 2.0–4.5 ATR`):** **บวก `36/36` ช่อง (`100.0%`)**, ช่วง `50D–65D × 2.5–3.5 ATR` ทำ `Sharpe 0.90–1.02` และ `PF 2.05–2.52` กว้างขวาง ไม่ Overfit
2. **Walk-Forward Out-of-Sample:**
   - ครึ่งแรก `2018–2021`: `CAGR +6.92%`, DD `5.0%`, **`Sharpe 1.16`, `PF 2.72`** | FTMO Ph1 **`PASS 97.0%`, `EvPass 100.0%`**
   - ครึ่งหลัง `2022–2026`: `CAGR +5.45%`, DD `7.7%`, **`Sharpe 0.90`, `PF 2.36`** | FTMO Ph1 **`FD 0.0%`, `FT 1.0%`, `EvPass 97.8%`**
3. **ทนทานค่าสลิปสุดโหด (`3× Slippage + $10 Comm`):** FTMO Ph1 **`PASS 71.7%`, `FD 0.0%`, `FT 1.3%`, `EvPass 98.2%`** (แทบไม่สะทกสะท้าน!)
4. **ข้อสังเกตเชิงวิทยาศาสตร์ (Mirrored `-78%` Bear Gold Crash):** บนกราฟย้อนกลับที่ทองคำดิ่งเหว `-78%` แบบรีบาวด์แรงตลอดทาง `55D` (`PF 0.90`, `EvPass 51.6%`) จะกลับตัวเป็น Short ช้ากว่า `20D` (`PF 1.33`, `EvPass 66.2%`) — หากในอนาคตเกิดวิกฤตตลาดหมีดิ่งชันรุนแรง สามารถสลับหรือแบ่งพอร์ตใช้ `20D` ควบคู่ได้

---

## 5. ขั้นตอนการติดตั้ง 1-Click บน MT5
1. คัดลอก [`mql5/CrisisAlpha_CTA_Overlay.mq5`](../mql5/CrisisAlpha_CTA_Overlay.mq5) (`v2.10`) ไปที่ `MQL5/Experts/` แล้ว Compile (`F7`)
2. เปิด 3 กราฟ: **`XAUUSD`**, **`WTI` (`USOIL`)**, **`BRENT` (`UKOIL`)** (Timeframe ใดก็ได้)
3. ลาก EA ใส่ทีละกราฟ → กดปุ่ม **`Load`** → เลือกไฟล์ `.set` จากโฟลเดอร์ `mql5/presets/09_FTMO_100k_Turtle55D_Ph1/` (หรือ `11_FTMO_100k_Pyr40D_Speed_Ph1/` สำหรับสายสปีด)
4. เมื่อผ่าน Phase 1 ให้โหลดโฟลเดอร์ `Ph2/` (`InpPropTargetPct = 5.1`) และเมื่อได้บัญชี Funded ให้โหลด `10_FTMO_100k_Turtle55D_Funded_150/` หรือ `175_Buf2k/` (`InpPropTargetPct = 0.0`)
5. *(ตัวเลือกเสริม)* เปิด Telegram Alert โดยเพิ่ม `https://api.telegram.org` ใน MT5 `Tools → Options → Expert Advisors → Allow WebRequest` แล้วใส่ Token + Chat ID
