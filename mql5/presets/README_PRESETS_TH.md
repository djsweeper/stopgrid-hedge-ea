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

## ส่วนที่ 2: สอบกองทุน FTMO Swing `$100,000` (`CrisisAlpha_CTA_Overlay.mq5 v2.10`)

### 5. 🏆 `09_FTMO_100k_Turtle55D_Ph1/` & `Ph2/` — **NEW #1 ULTIMATE KING (Stage 21–22!)**
- **เปิด 3 กราฟ:** `XAUUSD`, `WTI` (`USOIL`), `BRENT` (`UKOIL`) — **Zero Martingale 100%, Hard SL ทุกไม้ (`Sharpe 1.02`, `PF 2.52`)**
- **Phase 1 (`+10%`):** โหลด `09_FTMO_100k_Turtle55D_Ph1/` → **`PASS 74.3%`, `FD 0.0%`, `FT 0.3%` (ตกแค่ 1/300!), `EvPass 99.6%` (`Med 177d`)**
- **Phase 2 (`+5%`):** โหลด `09_FTMO_100k_Turtle55D_Ph2/` → **`FD 0.0%`, `FT 0.3%`, `EvPass 99.5%` (`Med 72d`)**
- **โอกาสสอบผ่านได้พอร์ต Funded รวม (Unlimited Time):** **`99.1%`!!**

### 6. 💰 `10_FTMO_100k_Turtle55D_Funded_150/` & `Funded_175_Buf2k/` — **เครื่องผลิต Payout รายเดือนหลังสอบผ่าน!**
- **`Funded_150/` (`Risk 1.50%`, ถอนทุกเดือน):** รอดครบ 2 ปี **`100.0%` (`0/120` พอร์ตแตก!)**, ถอนสดเฉลี่ย **`$12,746`**, **EV ต่อค่าสอบ `$540` = `+$12,626` (`+2,338%` ROI)!**
- **`Funded_175_Buf2k/` (`Risk 1.75%` + เก็บ Buffer `$2,000` ก่อนถอน):** รอดครบ 2 ปี **`99.2%` (`0.0%` FailDay)**, ถอนสดเฉลี่ย **`$14,220`**, **EV ต่อค่าสอบ `$540` = `+$14,087` (`+2,609%` ROI)!**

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
