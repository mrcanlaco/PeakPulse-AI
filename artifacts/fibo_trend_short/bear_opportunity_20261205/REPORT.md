# Báo Cáo Thử Nghiệm 6 Năm PIT (`2020–2025`): Phát Hiện & Khai Thác Mạnh Hơn Cơ Hội Khi Thị Trường Bán Tháo

- **Ngày kiểm định:** `2026-12-05`
- **Phạm vi dữ liệu & Kỷ luật chống rò rỉ (PIT):**
  - Kho dữ liệu khóa `2020-01-01` → `2025-12-31` (**tuyệt đối không chạm dữ liệu `2026`**).
  - Tách biệt **Train (`2020–2023`, 4 năm)** và **Validation (`2024–2025`, 2 năm)**.
  - Hai kịch bản chi phí thực tế: **`standard_vip6`** (`2.5 bps` phí + `10 bps` trượt giá; Maker Limit TP `2 bps + 0 bps`) và **`stress_regular`** (`5.0 bps` phí + `50 bps` trượt giá) kèm lịch sử funding 8h thực tế.
- **Mã nguồn & dữ liệu đối chứng:**
  - Phần A (`Fibo Short` 15 biến thể): `artifacts/fibo_trend_short/bear_opportunity_20261205/study_bear_opportunity.py` · `RESULTS_PART_A.json`
  - Phần B (Vệ tinh *Bear Breakdown Short* 5 biến thể trên `114` mã Core Top-35 từ kho 5m Data Lake): `study_bear_breakdown_satellite.py` · `RESULTS_PART_B.json`
  - Kiểm định độ nhạy chống overfit & tổ hợp sạch: `RESULTS_SENSITIVITY.json`
- **Baseline đối chiếu (`B0_baseline_g3`):** `v4.0.27 CLEAN_C_DEF_TIERED + G2 (funding >= 0 bps) + G3 (BTC 1H ATR >= 2.2× pause)`.

---

## 1. Chẩn Đoán Phân Rã Chế Độ Thị Trường (`2020–2025`, VIP6, `n = 804`)

| Chế độ thị trường (tính PIT trước `entry_ts`) | Số lệnh (`n`) | Win Rate | Tỷ lệ chạm `TP3` | Tổng PnL | Trung bình/lệnh | Nhận xét |
|---|---:|---:|---:|---:|---:|---|
| `CALM_BULL` (`btc_weak=False`, `ATR < 2.2×`) | `468` | `56.4%` | `5.8%` | `+11.27%` | `+0.0241%` | Ổn định nhờ phòng thủ `0.5×` + `elite_sniper` |
| `CALM_BEAR_MILD` (`btc_weak=True`, `ATR < 2.2×`) | `95` | **`60.0%`** | `4.2%` | `+3.91%` | **`+0.0411%`** | Hiệu suất/lệnh gần gấp đôi Bull |
| `STRONG_BEAR_ORDERLY` (`btc_weak=True`, `ewmac_d1 <= -1.0`, `ATR < 2.2×`) | `187` | `57.2%` | **`6.4%`** | **`+7.09%`** | **`+0.0379%`** | **Mỏ vàng chính** — đang bị tắc **`70` lệnh** tại `portfolio_cap` |
| `ATR_SPIKE_BEAR_CASCADE` (`ATR >= 2.2×`, `r24 <= -5%`, `r4 <= 0`) | `2` | `100.0%` | `0.0%` | `+0.49%` | `+0.2463%` | Rất ít setup Fibo khi rơi thẳng đứng |
| `ATR_SPIKE_WHIPSAW_OR_BOUNCE` (`ATR >= 2.2×`, giật râu/hồi) | `52` | **`38.5%`** | `1.9%` | **`-2.62%`** | **`-0.0503%`** | Vùng độc hại mà `G3` chặn đúng |

---

## 2. Kết Quả Phần B — Thử Nghiệm Chiến Lược Vệ Tinh *Bear Breakdown Continuation Short* (BÁC BỎ)

Kiểm định trên `114` mã Core Top-35 (lịch sử PIT `MEMBERSHIP.json`, `1,053` tín hiệu phá đáy 1H khi `BTC ewmac_d1 <= 0` và `BTC r24 <= -4%` hoặc `r72 <= -6%`, kèm lọc `funding >= 0` & chặn đuổi quá `-18%/24h`):

| Biến thể vệ tinh Breakdown | VIP6 Train `20–23` | VIP6 Val `24–25` | VIP6 6 năm (DD / Calmar R) | Stress `50 bps` 6 năm (DD) | Quyết định |
|---|---:|---:|---:|---:|---|
| `BD1_low24h_fixed_rr` | `+2.35%` | `-2.48%` | `-0.19%` (`6.36%` / `-0.005`) | `-11.41%` (`12.27%`) | ❌ **Bác bỏ** |
| `BD2_low48h_fixed_rr` | `+2.18%` | `+1.68%` | `+3.90%` (`5.41%` / `+0.118`) | `-7.25%` (`7.89%`) | ❌ **Bác bỏ** (âm nặng ở Stress) |
| `BD3_low48h_atr_trail` | `-0.05%` | `-2.66%` | `-2.70%` (`8.97%` / `-0.051`) | `-14.14%` (`14.57%`) | ❌ **Bác bỏ** |
| `BD4_low48h_trail_calm_g3` | `-0.05%` | `-2.03%` | `-2.08%` (`8.97%` / `-0.039`) | `-13.10%` (`13.54%`) | ❌ **Bác bỏ** |
| `BD5_low48h_crash_only_trail` | `-0.61%` | `-5.55%` | `-6.13%` (`8.39%` / `-0.125`) | `-11.17%` (`11.79%`) | ❌ **Bác bỏ** |

> **Kết luận Phần B:** Trong crypto, **bán đuổi ngay khi altcoin phá đáy 24h/48h** có kỳ vọng âm dưới chi phí thực tế (dễ dính bẫy thanh lý ngược / short-squeeze). Không triển khai nhánh bán đuổi phá đáy.

---

## 3. Kết Quả Phần A — 15 Biến Thể Khai Thác Sóng Giảm Trên `Fibo Short`

### 3.1. Các hướng bị BÁC BỎ (dù nghe trực quan hấp dẫn)
- **Đổi thang chốt lời TP sang giữ runner (`E1 35/35/30`, `E2 30/30/40`, `E3 25/35/40`):** Đều **làm giảm hiệu năng Validation `2024–2025`** (`+14.29% / R +2.204` → `+14.09%..+14.27% / R +2.144..+2.175`) và tăng `MaxDD` ở Stress. Thang chuẩn **`50/30/20` + dời SL hòa vốn** vẫn tối ưu.
- **Tăng rủi ro trên mỗi lệnh đơn lẻ (`M1 1.25×`, `M2 1.50×`, `M3 D1 1.50×`):** Tăng tổng lãi nhưng **làm xấu Calmar R ở Validation `2024–2025`** (`+2.204 → +1.884..+1.933`) do phình `Val MaxDD`.

### 3.2. Ba cơ chế THẮNG TUYỆT ĐỐI & Kiểm định độ nhạy chống Overfit

| Biến thể | VIP6 Train `20–23` (R) | VIP6 Val `24–25` (R) | VIP6 6 năm / DD (R) | Stress `50 bps` Train / Val | Stress 6 năm / DD (R) | Trạng thái |
|---|---:|---:|---:|---:|---:|---|
| **`B0_baseline_g3`** (Hiện tại) | `+7.88%` (`+0.339`) | `+14.29%` (`+2.204`) | `+23.30%` / `5.65%` (`+0.629`) | `-2.06%` / `+7.58%` | `+5.36%` / `7.83%` (`+0.112`) | Baseline |
| `A2_cap2.6` *(độ nhạy)* | `+9.04%` (`+0.388`) | `+14.49%` (`+2.233`) | `+24.84%` / `5.65%` (`+0.667`) | `-1.09%` / `+7.74%` | `+6.56%` / `7.83%` (`+0.136`) | ✅ Vượt baseline |
| **`A2_cap3.0`** *(G3 bất đối xứng `2.2× / 3.0×`)* | **`+10.36%`** (`+0.442`) | **`+14.49%`** (`+2.233`) | **`+26.35%` / `5.65%` (`+0.704`)** | `-0.03%` / `+7.74%` | **`+7.70%` / `7.79%` (`+0.160`)** | ✅ **Chấp nhận** |
| `A2_cap3.5` *(độ nhạy)* | `+10.13%` (`+0.432`) | `+14.49%` (`+2.233`) | `+26.08%` / `5.65%` (`+0.698`) | `-0.26%` / `+7.74%` | `+7.46%` / `7.79%` (`+0.155`) | ✅ Vượt baseline |
| **`C1_risk_free_slot_release`** *(Giải phóng suất hòa vốn)* | `+7.94%` (`+0.342`) | `+14.72%` (`+2.296`) | `+23.83%` / `5.65%` (`+0.642`) | `-2.11%` / `+7.85%` | `+5.58%` / `7.88%` (`+0.116`) | ✅ **Chấp nhận** |
| `C2_slots6_cap2.5` *(độ nhạy)* | `+8.46%` (`+0.357`) | `+14.82%` (`+2.282`) | `+24.53%` / `5.75%` (`+0.648`) | `-1.89%` / `+8.00%` | `+5.95%` / `7.62%` (`+0.127`) | ✅ Vượt baseline |
| **`C2_slots7_cap3.0`** *(7 suất Strong Bear, giữ `0.5%`/lệnh)* | **`+9.70%`** (`+0.391`) | **`+14.96%`** (`+2.304`) | **`+26.12%` / `5.98%` (`+0.659`)** | `-1.08%` / `+8.10%` | **`+6.94%` / `7.43%` (`+0.151`)** | ✅ **Chấp nhận** |
| `C2_slots8_cap3.5` *(độ nhạy)* | `+9.44%` (`+0.367`) | `+15.24%` (`+2.346`) | `+26.13%` / `6.22%` (`+0.634`) | `-1.50%` / `+8.32%` | `+6.69%` / `7.41%` (`+0.146`) | ✅ Vượt baseline |
| **`K1` (`A2_3.0 + C1`)** | `+10.41%` (`+0.444`) | `+14.92%` (`+2.325`) | `+26.88%` / `5.65%` (`+0.717`) | `-0.11%` / `+8.05%` | `+7.93%` / `7.84%` (`+0.163`) | ✅ Rất gọn |
| **`K2` (`A2_3.0 + C2_7`)** | `+12.72%` (`+0.515`) | `+15.16%` (`+2.333`) | `+29.81%` / `5.91%` (`+0.753`) | **`+1.26%`** / **`+8.26%`** | **`+9.62%` / `7.31%` (`+0.211`)** | ✅ **Vượt trội** |
| **`K3` (`A2_3.0 + C1 + C2_7`)** | **`+13.54%` (`+0.546`)** | **`+15.59%` (`+2.426`)** | **`+31.24%` / `5.91%` (`+0.785`)** | **`+1.80%`** / **`+8.58%`** | **`+10.54%` / `7.36%` (`+0.229`)** | 🏆 **Tốt nhất toàn diện** |

### 3.3. Lợi nhuận từng năm của tổ hợp `K2` vs `B0_baseline_g3` (không phụ thuộc 1 năm may mắn)
- **VIP6 (`B0` → `K2`):** `2020`: `+3.31% → +3.44%` · `2021`: `+2.40% → +5.51%` · `2022`: `+4.44% → +5.78%` · `2023`: `-2.35% → -2.35%` · `2024`: `+4.17% → +4.38%` · `2025`: `+9.72% → +10.33%`.
- **Stress `50 bps` (`B0` → `K2`):** `2020`: `+0.89% → +0.97%` · `2021`: **`-1.05% → +1.34%`** · `2022`: `+1.79% → +2.67%` · `2023`: `-3.62% → -3.62%` · `2024`: `+0.82% → +0.96%` · `2025`: `+6.71% → +7.24%`.

---

## 4. Khuyến Nghị Triển Khai

1. **Tích hợp bộ nâng cấp `K3` (`Strong Bear Opportunity Mode`)** vào `PortfolioMixer`, `Challenger v4.0.27` và `ExecutionEngine` (`Paper $10k`):
   - **Phát hiện chế độ `STRONG_BEAR` (chuẩn PIT, 0 lookahead):** `btc_weak = True` (cả 4H/1D `ewmac_16_64 <= 0`) **VÀ** `BTC 1D ewmac_16_64 <= -1.0`.
   - **Quy tắc `A2` (Chốt chặn G3 bất đối xứng):** Giữ ngưỡng dừng mở mới `BTC ATR >= 2.2×` trong điều kiện bình thường/tăng giá; nới lên **`3.0×`** trong `STRONG_BEAR` (vẫn khóa cứng ở `>= 3.0×` khi thanh lý cực đoan như mức `4.37×` sáng `05/12`).
   - **Quy tắc `C1` (Giải phóng suất rủi ro hòa vốn):** Các vị thế đã chạm `TP1` và khóa `SL <= entry` không còn chiếm hạn mức rủi ro dừng lỗ.
   - **Quy tắc `C2` (Mở rộng rổ đa dạng `5 → 7` suất trong `STRONG_BEAR`):** Giữ nguyên `0.5% NAV/lệnh`, nới trần danh mục từ `5` lên `7` vị thế (`riskcap 2.0% → 3.0%`) để rải rủi ro đều trên nhiều mã breakdown thay vì nhồi to vào 1 mã.
2. **Giữ nguyên tuyệt đối các khóa an toàn:** Không thay đổi 12 TK `paper_oos_v1` đã khóa SHA-256, giữ nguyên thang chốt lời `50/30/20`, giữ `orders_allowed: false` và `live_activated: false`.
