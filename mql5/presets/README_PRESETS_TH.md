# คู่มือโหลดไฟล์ `.set` สำเร็จรูปใน MetaTrader 5 (127 Verified 1-Click Presets)

ทุกไฟล์ในโฟลเดอร์นี้เข้ารหัสแบบ **UTF-16LE (มาตรฐานแท้ของ MT5)** ตั้งค่า Magic Number แยกไม่ซ้ำกัน, ค่า Commission (`7.0` Standard / `0.0` Cent), Spread Guard, และ Quarterly Vault 30% เรียบร้อยแล้ว — **แนะนำให้รันสคริปต์ตรวจโบรกเกอร์ 1 คลิก [`mql5/scripts/MT5_BrokerCheck.mq5`](../scripts/MT5_BrokerCheck.mq5) ก่อน จากนั้นเปิดกราฟ → ลาก EA ใส่ → กดปุ่ม `Load` → เลือกไฟล์ `.set` → กด `OK`!**

---

## ส่วนที่ 1: พอร์ตส่วนตัว (`StopGridHedge_Pro.mq5 v1.20`)

### 1. `01_Cent100_Rocket/` — พอร์ต Cent ทุนน้อย `$100` (`10,000 USC`)
- `Cent100_XAUc_Dual_Static1x.set` → ทองคำตัวเดียว สายเซฟสุด (`$100 → $218`, M1 DD `16.4%`, บวก `10/10` ปี)
- `Cent100_XAUc_Dual_Comp2x_Vault30.set` → **แนะนำ #1 สำหรับทุน `$100`!** (`$100 → $625`, ถอนคืนทุนสด `$98.43` เข้าแบงก์, บวก `10/10` ปี)
- `Cent100_3Eng_01_XAUc_Dual_Comp2x.set` + `Cent100_3Eng_02_USDJPYc_Comp2x.set` → 2 กราฟปั้นพอร์ตทะลุ `$1,059` (`10.6×`) + ถอนสด `$146.52` *(ห้ามใส่ GBP/NZD บน Cent!)*

### 2. `02_Std10k_8Eng_SUPER_Static1x/`, `03_...Comp1x/` & 🆕 `21_Std10k_8Eng_SUPER_SmoothComp1x/`
- เปิด 7 กราฟ (`XAUUSD` 2 กราฟ + `WTI`, `BRENT`, `USDJPY`, `GBPUSD`, `NZDUSD`) โหลดไฟล์ `.set` ตามชื่อคู่เงิน
- **Static `1×` (`02_`):** `$10k → $44,983` (`+16.24%/ปี`, True M1 DD `21.3%`)
- **Step Comp `1.0×` (`03_`):** `$10k → $156,301` (`+31.67%/ปี`, True M1 DD `36.8%`, `Sharpe 0.92`)
- **🆕 Smooth Continuous Comp `1.0×` (`21_` — ต้องใช้ EA `v1.20`):** **`$10k → $238,150`** (`+37.3%/ปี`, True M1 DD `38.5%`, **`Calmar 0.97`** — ตั้ง `InpVaultSkimPct=0.0` ห้ามเปิด Vault บน `8-Eng Smooth`!)

### 3. `04_Std10k_HYBRID_6Eng_Comp1x_CTA/` — พอร์ต Hybrid (`StopGridHedge + CTA`)
- โหลดไฟล์ `SGH_*.set` ใส่ `StopGridHedge_Pro.mq5` (5 กราฟ) + โหลดไฟล์ `CTA_*.set` ใส่ `CrisisAlpha_CTA_Overlay.mq5` (5 กราฟ)
- ผลลัพธ์ 10 ปี True M1: `$10k → $156,712` (`+31.70%/ปี`, True M1 DD `36.3%`, **`Sharpe 0.93`**)
- *กฎเหล็ก Stage 22–23:* ห้ามผสม `StopGridHedge Compounding` กับ `CTA 55D` ในบัญชีเดียวกัน — แนะนำแยก Sub-Account เสมอ!

### 4. `05_Std10k_6Eng_Comp15x_Vault30/` — สายเร่งกำไรสูงสุด + ถอนสดเข้าแบงก์
- เปิด 5 กราฟ (`XAU Dual`, `XAU AW90`, `WTI`, `BRENT`, `USDJPY`) โหลด `.set` ใส่ `StopGridHedge_Pro.mq5`
- ผลลัพธ์ 10 ปี True M1: Live `$196,567` + Vault ถอนสด `$24,854` = **`$221,421`** (`+36.34%/ปี`) *(ถ้าเปลี่ยน `InpSmoothComp=true` บน `v1.20` ได้ **`$315,203` + ถอนสด `$41,395`**!)*

---

## ส่วนที่ 2: สอบกองทุน FTMO Swing `$100,000` (`CrisisAlpha_CTA_Overlay.mq5 v2.21` — 127 ไฟล์ `.set` รวมทั้งชุด!)

### 5. 👑 `22_FTMO_100k_HM_Dual30D_King_Ph1/Ph2/` & `19_...HouseMoney_King` & `20_...HouseMoney_Speed` — **NEW #1 ALL-TIME CHAMPIONS (Stages 25–27!)**
- **หลักการ House-Money Optimal Control (`v2.21`):** ตอนบวกเกิน `+3%` (Ph1) / `+1.5%` (Ph2) เร่ง Risk `1.75×` + ปลดล็อก `30D` ปิดจ๊อบไว; ตอนติดลบต่ำกว่า `-1.5%` ลด Risk เหลือ `0.40×` กันสอบตก! (ผ่าน Audit Walk-Forward H1 `100.0%` / H2 `98.9%`, `3×` Slippage `99.2%`, 2D Plateau `18/18` จุด!)
- **👑 `22_...HM_Dual30D_King` (`OH 55D→30D 3.0/1.5% + HM +3%→1.75× / -1.5%→0.40×` — Stage 27 ULTIMATE!):**
  - **`0 / 600` ไม่เคยสอบตกเลย (`100.0%` ทั้ง Ph1 & Ph2, `FD 0.0%`, `FT 0.0%`)!!**
  - จบ Ph1+Ph2 ใน **`112 + 38 = 150 วัน`** *(เร็วขึ้น `17 วัน` จาก `19_` และ `0/252` สอบตกตลอด 7 ปีติด `2018–2024`!)*, **EV `+$14,234`**!
- **👑 `19_...HouseMoney_King` (`OH 55D 3.0/1.5% + HM 1.75×/0.5×`):** `0/300` Ph1 ตก, ผ่านรวม **`99.6%`**, **`167 วัน`**, **EV `+$14,175`**
- **🚀 `20_...HouseMoney_Speed` (`OH 55D 3.0/1.5% + Pyr2 + HM 1.5×/0.5×`):** จบ **`121–127 วัน`** *(ช่วงเทรนด์ `~65 วัน`)*, ผ่านรวม **`84%–88%`**, **EV `+$11,884+`**
- ⚠️ **กฎเหล็ก Stage 26–27 (ห้ามใช้ House-Money ในพอร์ต Funded!):** หลังสอบผ่านให้สลับมาโหลด **`13_FTMO_100k_OilHalved_55D_King_Funded/`** (Static `2.25/1.125/1.125`, `InpHmUpPct=0.0`) ทันทีเพื่อ **รอด 3 ปี `100.0%` (`0/100` แตก!)** และรับ FTMO Scaling `+25%/4M + 90% Split`!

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
