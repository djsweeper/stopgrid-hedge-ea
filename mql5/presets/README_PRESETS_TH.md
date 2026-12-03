# คู่มือโหลดไฟล์ `.set` สำเร็จรูปใน MetaTrader 5 (1-Click Presets)

ทุกไฟล์ในโฟลเดอร์นี้เข้ารหัสแบบ **UTF-16LE (มาตรฐานแท้ของ MT5)** ตั้งค่า Magic Number แยกไม่ซ้ำกัน, ค่า Commission (`7.0` Standard / `0.0` Cent), Spread Guard, และ Quarterly Vault 30% เรียบร้อยแล้ว — **แค่เปิดกราฟ → ลาก EA ใส่ → กดปุ่ม `Load` → เลือกไฟล์ `.set` → กด `OK`!**

---

## รายการชุดพอร์ตพร้อมโหลด

### 1. `01_Cent100_Rocket/` — พอร์ต Cent ทุนน้อย `$100` (`10,000 USC`) *(ใช้ `StopGridHedge_Pro.mq5`)*
- `Cent100_XAUc_Dual_Static1x.set` → ทองคำตัวเดียว สายเซฟสุด (`$100 → $218`, M1 DD `16.4%`, บวก `10/10` ปี)
- `Cent100_XAUc_Dual_Comp2x_Vault30.set` → **แนะนำ #1 สำหรับทุน `$100`!** (`$100 → $625`, ถอนคืนทุนสด `$98.43` เข้าแบงก์, บวก `10/10` ปี)
- `Cent100_3Eng_01_XAUc_Dual_Comp2x.set` + `Cent100_3Eng_02_USDJPYc_Comp2x.set` → 2 กราฟปั้นพอร์ตทะลุ `$1,059` (`10.6×`) + ถอนสด `$146.52` *(ห้ามใส่ GBP/NZD บน Cent!)*

### 2. `02_Std10k_8Eng_SUPER_Static1x/` & `03_Std10k_8Eng_SUPER_Comp1x/` *(ใช้ `StopGridHedge_Pro.mq5`)*
- เปิด 7 กราฟ (`XAUUSD` 2 กราฟ + `WTI`, `BRENT`, `USDJPY`, `GBPUSD`, `NZDUSD`) โหลดไฟล์ `.set` ตามชื่อคู่เงิน
- **Static `1×`:** `$10k → $44,983` (`+16.24%/ปี`, True M1 DD `21.3%`)
- **Comp `1.0×`:** `$10k → $156,301` (`+31.67%/ปี`, True M1 DD `36.8%`, `Sharpe 0.92`)

### 3. `04_Std10k_HYBRID_6Eng_Comp1x_CTA/` — แชมป์ Sharpe สูงสุดตลอดกาล (`0.93`)!
- โหลดไฟล์ `SGH_*.set` ใส่ `StopGridHedge_Pro.mq5` (5 กราฟ) + โหลดไฟล์ `CTA_*.set` ใส่ `CrisisAlpha_CTA_Overlay.mq5` (5 กราฟ)
- ผลลัพธ์ 10 ปี True M1: `$10k → $156,712` (`+31.70%/ปี`, True M1 DD `36.3%`, **`Sharpe 0.93`**)

### 4. `05_Std10k_6Eng_Comp15x_Vault30/` — สายเร่งกำไรสูงสุด + ถอนสดเข้าแบงก์
- เปิด 5 กราฟ (`XAU Dual`, `XAU AW90`, `WTI`, `BRENT`, `USDJPY`) โหลด `.set` ใส่ `StopGridHedge_Pro.mq5`
- ผลลัพธ์ 10 ปี True M1: Live `$196,567` + Vault ถอนสด `$24,854` = **`$221,421`** (`+36.34%/ปี`) *(ถ้าปิด Vault ได้ `$302,372`)*

### 5. `06_FTMO_100k_Comm3_*` — สอบกองทุน FTMO Swing `$100,000` *(ใช้ `CrisisAlpha_CTA_Overlay.mq5 v2.00`)*
- **Phase 1 (`+10%`):** โหลด `06_FTMO_100k_Comm3_King_Ph1/` บน 3 กราฟ (`XAUUSD, WTI, BRENT`) → **EvPass `90.4%`, `0.0%` FailDay!** *(หรือใช้ `07_...FastMulti_Ph1/` ถ้าอยากจบไวใน ~77 วัน)*
- **Phase 2 (`+5%`):** โหลด `06_FTMO_100k_Comm3_King_Ph2/` → **EvPass `98.2%`, `Med 60 วัน`**
- **Funded Account (หลังสอบผ่าน):** โหลด `08_FTMO_100k_Comm3_Funded_Optimal/` (`Risk 1.25%`) → เก็บ Buffer `$2,000` ก่อนถอน Payout รายเดือน (**รอด 2 ปี `81.8%`**, ถอนสดเฉลี่ย **`$10,802`**, **EV ต่อค่าสอบ `$540` = `+$9,438` (`+1,748%` ROI)!**)

---

## การตรวจสุขภาพพอร์ตจริงรายเดือน
Export History จาก MT5 เป็น `.csv` หรือ `.html` แล้วรัน:
```bash
python3 tools/live_audit_monitor.py --html ReportHistory.html --profile 6eng_comp1x --start-bal 10000
```
