# คู่มือโหลดไฟล์ `.set` สำเร็จรูปใน MetaTrader 5 (66 Verified 1-Click Presets)

ทุกไฟล์ในโฟลเดอร์นี้เข้ารหัสแบบ **UTF-16LE (มาตรฐานแท้ของ MT5)** ตั้งค่า Magic Number แยกไม่ซ้ำกัน, ค่า Commission (`7.0` Standard / `0.0` Cent), Spread Guard, และ Quarterly Vault 30% เรียบร้อยแล้ว — **แค่เปิดกราฟ → ลาก EA ใส่ → กดปุ่ม `Load` → เลือกไฟล์ `.set` → กด `OK`!**

---

## ส่วนที่ 1: พอร์ตส่วนตัว (`StopGridHedge_Pro.mq5 v1.10`)

### 1. `01_Cent100_Rocket/` — พอร์ต Cent ทุนน้อย `$100` (`10,000 USC`)
- `Cent100_XAUc_Dual_Static1x.set` → ทองคำตัวเดียว สายเซฟสุด (`$100 → $218`, M1 DD `16.4%`, บวก `10/10` ปี)
- `Cent100_XAUc_Dual_Comp2x_Vault30.set` → **แนะนำ #1 สำหรับทุน `$100`!** (`$100 → $625`, ถอนคืนทุนสด `$98.43` เข้าแบงก์, บวก `10/10` ปี)
- `Cent100_3Eng_01_XAUc_Dual_Comp2x.set` + `Cent100_3Eng_02_USDJPYc_Comp2x.set` → 2 กราฟปั้นพอร์ตทะลุ `$1,059` (`10.6×`) + ถอนสด `$146.52` *(ห้ามใส่ GBP/NZD บน Cent!)*

### 2. `02_Std10k_8Eng_SUPER_Static1x/` & `03_Std10k_8Eng_SUPER_Comp1x/`
- เปิด 7 กราฟ (`XAUUSD` 2 กราฟ + `WTI`, `BRENT`, `USDJPY`, `GBPUSD`, `NZDUSD`) โหลดไฟล์ `.set` ตามชื่อคู่เงิน
- **Static `1×`:** `$10k → $44,983` (`+16.24%/ปี`, True M1 DD `21.3%`)
- **Comp `1.0×`:** `$10k → $156,301` (`+31.67%/ปี`, True M1 DD `36.8%`, `Sharpe 0.92`)

### 3. `04_Std10k_HYBRID_6Eng_Comp1x_CTA/` — พอร์ต Hybrid (`StopGridHedge + CTA`)
- โหลดไฟล์ `SGH_*.set` ใส่ `StopGridHedge_Pro.mq5` (5 กราฟ) + โหลดไฟล์ `CTA_*.set` ใส่ `CrisisAlpha_CTA_Overlay.mq5` (5 กราฟ)
- ผลลัพธ์ 10 ปี True M1: `$10k → $156,712` (`+31.70%/ปี`, True M1 DD `36.3%`, **`Sharpe 0.93`**)
- *หมายเหตุ Stage 22:* หากต้องการเพิ่ม `Turtle 55D` คู่กับพอร์ตส่วนตัว แนะนำแยกบัญชี (Sub-Account) เพื่อไม่ให้กำไร CTA ดัน `Comp` ข้ามขั้น Lot ผิดจังหวะ หรือใส่คู่กับ `Static 1×` (`8-Eng Static + 55D 1.5%` ได้ `$53,116`, DD `24.2%`, `Sharpe 0.92`)

### 4. `05_Std10k_6Eng_Comp15x_Vault30/` — สายเร่งกำไรสูงสุด + ถอนสดเข้าแบงก์
- เปิด 5 กราฟ (`XAU Dual`, `XAU AW90`, `WTI`, `BRENT`, `USDJPY`) โหลด `.set` ใส่ `StopGridHedge_Pro.mq5`
- ผลลัพธ์ 10 ปี True M1: Live `$196,567` + Vault ถอนสด `$24,854` = **`$221,421`** (`+36.34%/ปี`) *(ถ้าปิด Vault ได้ `$302,372`)*

---

## ส่วนที่ 2: สอบกองทุน FTMO Swing `$100,000` (`CrisisAlpha_CTA_Overlay.mq5 v2.20` — 114 ไฟล์ `.set` รวมทั้งชุด!)

### 5. 👑 `19_FTMO_100k_HouseMoney_King_Ph1/Ph2/` & `20_...HouseMoney_Speed_Ph1/Ph2/` — **NEW #1 ALL-TIME CHAMPION (Stage 25!)**
- **หลักการ House-Money Optimal Control (`v2.20`):** ตอนบวกเกิน `+3%` (Ph1) / `+1.5%` (Ph2) เร่ง Risk `1.75×` ปิดจ๊อบไว; ตอนติดลบต่ำกว่า `-2%` ลด Risk เหลือ `0.50×` กันสอบตก!
- **👑 `19_...HouseMoney_King` (`OH 55D 3.0/1.5% + HM 1.75×/0.5×`):** **อันดับ 1 ตลอดกาล!**
  - **`0 / 300` Ph1 สอบตก (`EvPass 100.0%`, `FD 0.0%`, `FT 0.0%`), โอกาสผ่านรวม `99.6%`!!**
  - จบ Ph1+Ph2 ใน **`115 + 52 = 167 วัน`** *(เร็วขึ้น 2.5 เดือนเต็ม! ช่วงเทรนด์ `~90 วัน`)*, **EV ทำลายสถิติ `+$14,175` (`+2,625%` ROI)!**
- **🚀 `20_...HouseMoney_Speed` (`OH 55D 3.0/1.5% + Pyr2 + HM 1.5×/0.5×`):**
  - จบ Ph1+Ph2 ใน **`87 + 34 = 121 วัน`** *(ช่วงมีเทรนด์ ~`65 วัน` / 2 เดือน!)*, โอกาสผ่านรวม **`84.1%`**, `FT = 0.3%`, **EV `+$11,884`**!
- ⚠️ **หลังสอบผ่าน:** สลับมาโหลด **`13_FTMO_100k_OilHalved_55D_King_Funded/`** เพื่อรัน Funded กิน Payout แบบ **รอด 2 ปี `100.0%`!**

### 6. ⚡ `17_FTMO_100k_BLITZ_32D_Ph1/Ph2/` & `18_...BLITZ_26D_Ph1/Ph2/` — **สายซิ่งสุดขีดจบ ~1 เดือน! (เตรียมงบสอบ 3–4 รอบ)**
- **`17_...BLITZ_32D` (`OH 20D 4/2/2% + Pyr2`, Trail `2.5 ATR`):** จบ Ph1+Ph2 ใน **`20 + 12 = 32 วัน`**, โอกาสผ่านรวม **`33.3%`** (`~3.0` รอบ), **EV `+$4,373`** (ดีที่สุดในกลุ่ม ~1 เดือน!)
- **`18_...BLITZ_26D` (`OH 5D 3/1.5/1.5% + Pyr2`, Trail `2.0 ATR`):** จบ Ph1+Ph2 ใน **`16 + 10 = 26 วัน` (< 1 เดือนจริง!)**, โอกาสผ่านรวม **`25.4%`** (`~3.9` รอบ), **EV `+$3,211`**
- ⚠️ **กฎเหล็ก:** ใช้ `17_` / `18_` **เฉพาะตอนสอบ Ph1 & Ph2 เท่านั้น!** ห้ามใช้กับพอร์ต Funded เด็ดขาด — พอสอบผ่านให้สลับมาใช้ **`13_FTMO_100k_OilHalved_55D_King_Funded/`** ทันทีเพื่อรอด 2 ปี **`100.0%`**!

### 6. 🏎️ `15_FTMO_100k_TURBO_Boost_Ph1/Ph2/` & `16_...TURBO_Nitro_Ph1/Ph2/` — **สายซิ่งสมดุล ผ่านสูง 85%–96%!**
- **`15_...TURBO_Boost` (`XAU 3.0% / WTI 1.5% / BRENT 1.5%`, `55D`):** จบ **`183 วัน`** *(เทรนด์ `98 วัน`)*, **`FD = 0.0%`**, ผ่านรวม **`95.9%`**, **EV `+$13,634`**!
- **`16_...TURBO_Nitro` (`XAU 4.0% / WTI 2.0% / BRENT 2.0%`, `55D`):** จบ **`143 วัน`** *(เทรนด์ `73 วัน` ~2.4 เดือน!)*, **`Ph1 PASS 83.7%`**, ผ่านรวม **`85.5%`**, **EV `+$12,086`**!

### 6. 🏆 `13_FTMO_100k_OilHalved_55D_King_*` & `14_...Immortal_Ph1/` — **แชมป์ EV & สายอมตะ (Stage 23!)**
- **`13_...King_Ph1/Ph2/Funded/` (`XAU 2.25% / WTI 1.125% / BRENT 1.125%`):** `Sharpe 1.12`, `PF 2.74`, `Ph1/Ph2 Ev 99.5%`, **Funded 2Y รอด `100.0%`**, **EV `+$14,087`**!
- **`14_...Immortal_Ph1/` (`XAU 2.00% / WTI 1.00% / BRENT 1.00%`):** **สายอมตะ `0 / 720` ไม่เคยตก (`100.0%` ทุกรายการ!)**, **EV `+$12,695`**!

### 7. 🐢 `09_FTMO_100k_Turtle55D_Ph1/Ph2/` & `10_...Funded_150/175/` — Equal-Weight Turtle 55D (Stage 21–22)
- เปิด 3 กราฟ (`XAUUSD, WTI, BRENT`) Risk เท่ากัน `1.50%` → `Funded 2Y Surv 100.0%`, `EV +$12,626` (หรือ `1.75% + $2k Buf`: `Surv 99.2%`, `EV +$14,087`)

### 7. ⚡ `11_FTMO_100k_Pyr40D_Speed_Ph1/Ph2/` & `12_FTMO_100k_Pyr40D_Balanced_Ph1/` — **สายสปีด Anti-Martingale Pyramiding**
- **`Pyr40D_Speed` (`40D 1.5% + Pyr2 Step 2.0 ATR, 1.0×`):** ลดเวลาสอบลงเกือบครึ่ง! **`Ph1 PASS 76.0%` ใน `110 วัน`**, **`Ph2 PASS 74.7%` ใน `43 วัน` (`FD 0.0%`, `EvPass 89.6%`)**
- **`Pyr40D_Balanced` (`40D 1.2% + Pyr3 Step 1.5 ATR, 0.5×`):** **`Ph1 PASS 77.3%`**, **`FD 0.3%`**, **`EvPass 93.2%`** ใน `153 วัน`

### 8. ชุดเดิม Stage 18–19 (`20D` — เข้ากันได้ 100% กับ `v2.10`)
- `06_FTMO_100k_Comm3_King_Ph1/Ph2/` (`20D 1.5%` — เหมาะหากต้องการพลิก Short เร็วในตลาดหมีรุนแรง)
- `07_FTMO_100k_Comm3_FastMulti_Ph1/` (`5D+10D+20D` — ใช้กับบัญชี FTMO Standard ปิดวันศุกร์ได้)
- `08_FTMO_100k_Comm3_Funded_Optimal/` (`20D 1.25% + $2k Buf`)

---

## การตรวจสุขภาพพอร์ตจริงรายเดือน
Export History จาก MT5 เป็น `.csv` หรือ `.html` แล้วรัน:
```bash
python3 tools/live_audit_monitor.py --html ReportHistory.html --profile 6eng_comp1x --start-bal 10000
```
