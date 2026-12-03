# รายงานตรวจสอบโค้ดฉบับเต็ม (Full Code & MQL5 Parity Audit Report)

> **ขอบเขตการตรวจสอบ:** Data Pipeline (`prepare_data.py` + ข้อมูล M1 Bid/Ask จริงทั้ง 11 สินทรัพย์ `38,652,184` แท่ง), Backtest C++ Engines ทั้ง 14 ตัว (`stage10`–`stage22`), MQL5 Production EAs ทั้ง 2 ตัว (`StopGridHedge_Pro.mq5` และ `CrisisAlpha_CTA_Overlay.mq5`), และไฟล์ `.set` ทั้งหมด `66` ไฟล์

---

## 1. สรุปผลการตรวจ Data Pipeline & Backtest Engines (มีจุดที่ทำให้ผล Backtest เพี้ยนหรือไม่?)

### ✅ ผลสรุปหลัก: **ไม่มี Look-Ahead Bias และไม่มี Bug ที่ปั่นตัวเลข Backtest จริงเกินจริงแม้แต่จุดเดียว!**

| รายการตรวจสอบ | ผลตรวจ | รายละเอียดหลักฐาน |
| :--- | :---: | :--- |
| **1. ความสมบูรณ์ของข้อมูล M1 ทั้ง 11 สินทรัพย์** | **PASS 100%** | ตรวจครบทั้ง `38,652,184` แท่ง: `non_mono = 0` (เวลาเรียงลำดับสมบูรณ์), `inv_sp = 0` (ไม่มี `Ask < Bid`), `bad_hl = 0`, `bad_nan = 0` |
| **2. ความเป็น Causal ของ D1 ATR(14) (`prepare_data.py`)** | **PASS 100%** | ตรวจ `intraday_ad1_chg = 0` ทุกสินทรัพย์ — ค่า `ATR D1` ถูก `shift(1)` จากแท่ง D1 ที่ปิดแล้วจริง 100% ไม่มีการเปลี่ยนกลางวันหรือแอบดูอนาคต |
| **3. ความเป็น Causal ของ Donchian H1/D1 & EMA20** | **PASS 100%** | ทุก Engine (`stage16`, `stage18`, `stage19`, `stage20`, `stage21`, `stage22`) อัปเดต Ring Buffer / `d_hi, d_lo` เฉพาะเมื่อแท่งก่อนหน้าปิดแล้ว (`day_idx[i] != cur_d`) |
| **4. วันศุกร์ (`utc_wd`) & Triple-Swap Rollover** | **PASS 100%** | สูตร `((ts / 86400) + 3) % 7` (`0=Mon .. 4=Fri .. 6=Sun`) ตรงกันเป๊ะทั้ง 14 C++ Engines และตรวจ `utc_wd == 4` สำหรับวันศุกร์ทุกจุด |
| **5. สูตร P&L, Commission (`$7/lot`), Margin & Swap** | **PASS 100%** | หักคอม `0.5×` ตอนเปิด + `0.5×` ตอนปิด = `1.0×` ครบถ้วน, คู่เงินลงท้าย JPY หารราคาปิดถูกต้อง (`/ px`), Hedged Margin ใช้ `max(BuyLots, SellLots)`, และตรวจ Floating DD ก่อนตัด SL (เข้มงวดกว่าตลาดจริง) |

### 🔧 จุดปรับปรุงเล็กน้อย 2 จุดใน Backtest Engine (แก้ไขเรียบร้อยแล้ว — ทั้งคู่ไม่มีผลปั่นกำไรจริง)
1. **`BT-1` (`stage20_cta_audit.cpp` — เฉพาะโหมดจำลองตลาดหมีสังเคราะห์ `mirror_bear=1`):**
   - **สิ่งที่พบ:** การกลับด้าน `std::reverse(ad1)` ในโหมดสังเคราะห์ Bear Mirror ทำให้ `ATR D1` เลื่อนไป 1 วัน *(ไม่มีผลต่อ Backtest ประวัติศาสตร์จริงทุก Stage ที่ใช้ `mirror_bear=0`)*
   - **การแก้ไข:** คำนวณ Wilder D1 ATR(14) แบบ Causal แท้บนชุดราคากลับด้านโดยตรงใน [stage20_cta_audit.cpp](../backtest/engines/stage20_cta_audit.cpp)
2. **`BT-2` (`stage21_hedgefund.cpp` — ราคาเติมไม้ Anti-Martingale Pyramid):**
   - **สิ่งที่พบ:** ตอนเติมไม้ Pyramid ใช้ราคา `ca + slip` (ปลายแท่ง) แทนราคาทริกเกอร์ `max(open, trig) + slip` ซึ่ง **เข้มงวดเกินจริง** (กดกำไร Pyramid ต่ำกว่าจริงเล็กน้อย)
   - **การแก้ไข:** ปรับให้ใช้ราคาทริกเกอร์ตรงกับ `stage22_funded_turtle.cpp` และตลาดจริง → ผลหลังแก้ **`40D + Pyr2` CAGR เพิ่มเล็กน้อยจาก `+7.24% → +7.31%` (DD ลด `13.1% → 12.8%`)** และ **`55D NoPyr` คงเดิมเป๊ะ 100% (`+5.45%`, DD `6.1%`, `Sharpe 1.02`, `PF 2.52`)**

---

## 2. สรุปผลการตรวจ Code MQL5 (`StopGridHedge_Pro.mq5` & `CrisisAlpha_CTA_Overlay.mq5`)

การ Audit เชิงลึกแบบทีละบรรทัดพบ **Bug / ช่องโหว่สำคัญในการรันจริง 4 จุด** (2 จุดระดับ CRITICAL ในฝั่ง Prop EA!) ซึ่งเราได้ **แก้ไขครบทั้งหมดแล้ว** และอัปเกรดเป็น **`StopGridHedge_Pro.mq5 v1.11`** และ **`CrisisAlpha_CTA_Overlay.mq5 v2.11`**:

| รหัส | ไฟล์ที่พบ | ระดับ | อาการของปัญหาที่ตรวจพบ | การแก้ไขที่ทำแล้ว |
| :--- | :--- | :---: | :--- | :--- |
| **`MQL5-BUG-1`** | `CrisisAlpha_CTA_Overlay.mq5` | **CRITICAL** | **Re-Entry ซ้ำวันเดิมหลังโดน Broker Hard SL:** เดิมบันทึก `last_exit_day` เฉพาะตอนเปิดไม้และตอนปิดวันศุกร์ หากถือข้ามวันแล้วโดน Broker SL ปิดไม้ `last_exit_day` ยังเป็นวันเก่า ทำให้บอทสามารถเปิดไม้ซ้ำทันทีใน Tick ถัดไปของวันเดียวกัน (ขัดกับ Backtest `x.tday = b.day_idx`) | เพิ่มการตรวจจับสถานะเปลี่ยนจาก `units > 0.5 → pos_cnt == 0` แล้วตั้ง `last_exit_day = utc_day` + บันทึก `GlobalVariable` ทันที ห้ามเข้าไม้ซ้ำจนกว่าจะขึ้นวัน UTC ใหม่ |
| **`MQL5-BUG-2`** | `CrisisAlpha_CTA_Overlay.mq5` | **CRITICAL** | **เกราะ Hard Shield (`-4.0%` Daily / `-8.5%` Total) ไม่ซิงก์ปิดครบทุกกราฟ:** เมื่อกราฟที่ 1 (`XAUUSD`) ชน `-8.5%` จะตั้ง `totl=1` แล้วปิดเฉพาะ `XAUUSD` พอ กราฟ 2–3 (`WTI, BRENT`) อ่านเจอ `g_totalHardLock=true` เงื่อนไข `if(... && !g_totalHardLock)` กลับข้ามไม่ปิดไม้ที่ค้างอยู่! | ซิงก์ทั้ง `PropGvKey("totl")` และ `PropGvKey("dayl")` (Daily Hard Lock) ข้ามทุกกราฟ พร้อมสั่ง `FlattenPositions(InpCloseAllOnTarget)` ทันทีที่ชน และสั่ง `FlattenPositions(false)` ซ้ำทุกกราฟตราบใดที่ Lock ทำงาน |
| **`MQL5-BUG-3`** | `CrisisAlpha_CTA_Overlay.mq5` | **MEDIUM** | **ความตรงเป๊ะของ Trailing Stop Peak & MaxLot:** เดิมคำนวณ Trailing SL จาก `bid - sl_dist` ทุก Tick (ถ้า ATR หด SL อาจขยับขึ้นแม้ไม่มี High ใหม่), Pyramid SL ผูกกับ `ask` แทน `bid`, และ `InpMaxLot=5.0` (อาจติดเพดานบนโบรกเกอร์น้ำมัน Mini 100-barrel) | บันทึก Peak Price (`HzGvKey(h, "pk")`) ให้เลื่อน Trailing SL เฉพาะเมื่อทำ High/Low ใหม่ตรงกับ C++ Backtest 100%, ผูก Pyramid SL กับ `bid/ask` ฝั่งปิด, และปรับ `InpMaxLot = 25.0` (รวมใน `.set` ใหม่ทั้ง 21 ไฟล์) |
| **`MQL5-BUG-4`** | `StopGridHedge_Pro.mq5` | **MEDIUM** | **`CheckContractSafety` ไม่คูณ `lot_scale` (`3× / 4×`):** บนคู่ `USDJPY (3×)`, `GBPUSD (3×)`, `NZDUSD (4×)` การ์ดความปลอดภัยเช็กแค่ `InpBaseLot` (`0.01`) แทนที่จะเช็ก `InpBaseLot * max_scale` (`0.03–0.04`) | แก้ `CheckContractSafety` ให้คูณ `max_scale` ของ Engine ที่เปิดใช้งานจริงแล้ว |

### ✅ จุดสำคัญที่ตรวจผ่าน 100% อยู่แล้วใน MQL5 ทั้ง 2 ตัว
- **Strict Causality (`shift = 1`):** Indicator ทุกตัว (`iATR`, `iMA`, `iHighest`, `iLowest`) ใช้แท่งที่ปิดสมบูรณ์แล้ว `shift = 1` ทั้งหมด — **Zero Repaint / Zero Look-Ahead!**
- **Preset Parity:** พารามิเตอร์ทุก Preset (`8-Eng SUPER`, `Dual Champ #1`, `WTI`, `BRENT`, `USDJPY`, `GBPUSD Don48`, `NZDUSD Don48`, `Turtle 55D`, `Pyr40D Balanced`, `Pyr40D Speed`, `Fast Multi`) ตรงกับพารามิเตอร์ที่ทดสอบใน C++ Backtest ทุกทศนิยม!
- **66 ไฟล์ `.set`:** เข้ารหัส **UTF-16LE + BOM** ถูกต้องครบ `66/66` ไฟล์, **ไม่มีชื่อตัวแปรผิดแม้แต่ตัวเดียว**, Magic Number ไม่ซ้ำกันในทุกโฟลเดอร์พอร์ตหลายกราฟ, และ Enum ID `0..4` เข้ากันได้ย้อนหลัง 100%!

---

## 3. ชุดทดสอบอัตโนมัติ (Automated Audit Test Suite)

จัดเก็บไว้ที่ [`tests/test_full_audit.py`](../tests/test_full_audit.py) สามารถรันตรวจสอบซ้ำได้ทุกเมื่อหลังแก้ไขโค้ด:

```bash
python3 -m unittest discover -s tests -v
```

ครอบคลุม **5 ชุดทดสอบหลัก (13 Test Cases)**:
1. `TestDataIntegrityAndCausality`: ตรวจ 11 ไฟล์ข้อมูลจริง M1 Bid/Ask (`38.6M` แท่ง) หา Look-Ahead / Spread กลับด้าน / Timestamp กระโดด
2. `TestStopGridHedgeEngineMath`: จำลองตลาดสังเคราะห์ทดสอบสูตร TP Cap, Commission `$7/lot`, Quarterly Vault 30% Conservation, และ Margin Stop-Out `50%`
3. `TestTurtleAndFTMOEngineMath`: จำลองตลาดสังเคราะห์ทดสอบ 55D Causal Breakout, Anti-Martingale Pyramiding, FTMO `+10%` Pass / `-5%` Daily Fail, และ Funded 80% Monthly Payout + Buffer `$2,000`
4. `TestMQL5StaticAndParityAudit`: ตรวจความสมดุลของวงเล็บ/ปีกกา, Zero `shift=0` Look-Ahead, Preset Parity ทุกตัว, และยืนยันการมีอยู่ของ Audit Fix ทั้ง 4 จุด (`v1.11` & `v2.11`)
5. `TestAll66PresetSetFiles`: ตรวจ UTF-16LE BOM, ชื่อ Input Key, เป้า FTMO (`10.1% / 5.1% / 0.0%`), และความไม่ซ้ำของ Magic Number ครบทั้ง `66` ไฟล์
