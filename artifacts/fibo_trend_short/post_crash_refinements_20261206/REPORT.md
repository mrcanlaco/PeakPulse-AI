# Kiểm Định 6 Năm PIT (`2020–2025`) & 3 Tháng VPS: Chuẩn Hóa Sau Cú Sập Mạnh (H1 · H2 · H3 · H4)

- **Ngày thực hiện:** `2026-12-06`
- **Bối cảnh thực chiến:** Phát sinh trực tiếp từ dữ liệu vận hành thực tế 30 giờ đầu tiên của chế độ `Strong Bear Opportunity Mode (K3)` trên Oracle Cloud VPS (`2026-12-05 → 2026-12-06`, BTC sập `-15.4%/24h`, ATR vọt `4.35×` rồi hạ về `2.65×`).
- **Kỷ luật dữ liệu (Zero Leakage):**
  - **Nhánh A (`H1 / H2 / H3`):** Tách biệt hoàn toàn **Train (`2020–2023`)** và **Validation (`2024–2025`)** trên tập PIT Top-50 đóng băng, **tuyệt đối không chạm dữ liệu `2026`**, kiểm tra song song 2 kịch bản chi phí **VIP6 (`2.5 + 10 bps`)** và **Stress (`5.0 + 50 bps`)**.
  - **Nhánh B (`H4`):** Kiểm chứng trên `111,350` bản ghi `materialized` (`1,085` sự kiện độc lập 24h) trong `live.duckdb` VPS (`2026-09 → 2026-12`) ghép strict-PIT `BTC 1H ATR(14)% / median_30d(720h)`.
- **Bằng chứng số liệu thô:** [`RESULTS_PART_A_REFINEMENTS.json`](RESULTS_PART_A_REFINEMENTS.json) · [`study_post_crash_refinements.py`](study_post_crash_refinements.py)

---

## 1. Bảng Kết Quả 6 Năm PIT (`2020–2025`) — 16 Biến Thể Đăng Ký Trước (Nhánh A)

### 1.1. Phân rã hiệu suất theo khoảng cách Stop-Loss (`K3_backtest_no_slcap`, VIP6 `2020–2025`)

| Nhóm khoảng cách `SL Mốc 6` | Số lệnh (`n`) | Win Rate | Tổng PnL (% NAV) | Trung bình / lệnh |
| :--- | ---: | ---: | ---: | ---: |
| `SL ≤ 8%` | `253` | `58.1%` | `+14.10%` | `+0.0557%` |
| `SL (8%, 12%]` | `266` | `59.4%` | `+11.57%` | `+0.0435%` |
| `SL (12%, 15%]` | `118` | `57.6%` | `+0.35%` | `+0.0030%` |
| `SL (15%, 20%]` | `114` | `50.0%` | `-0.54%` | `-0.0047%` |
| **`SL > 20%`** *(parabolic 1D/4H)* | **`61`** | **`63.9%`** | **`+2.77%`** | **`+0.0455%`** |

### 1.2. So sánh 16 biến thể trên nền `K3 (A2 + C1 + C2)`

| Biến thể | VIP6 Train (`20–23`) | VIP6 Val (`24–25`) | VIP6 Full / MaxDD (`Calmar R`, `n`) | Stress Train | Stress Val | Stress Full / MaxDD (`Calmar R`) | Kết luận |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| **`K3_live_sl12`** *(trạng thái live `SL ≤ 12%`)* | `+8.41%` (`0.306`) | `+13.09%` (`1.898`) | `+22.59% / 6.66%` (`0.518`, `660`) | `-1.93%` | `+7.15%` | `+5.08% / 7.54%` (`0.110`) | Baseline live |
| `K3_backtest_no_slcap` *(parity gốc 6Y PIT)* | `+13.54%` (`0.546`) | `+15.59%` (`2.426`) | **`+31.24% / 5.91%`** (`0.785`, `812`) | `+1.80%` | `+8.58%` | **`+10.54% / 7.36%`** (`0.229`) | Tham chiếu gốc |
| `H1a_sl15_all` (`SL ≤ 15%`) | `+11.14%` (`0.412`) | `+12.38%` (`1.799`) | `+24.89% / 6.50%` (`0.581`, `733`) | `+0.23%` | `+6.29%` | `+6.53% / 7.25%` (`0.146`) | Kém `H1c` |
| `H1b_sl18_all` (`SL ≤ 18%`) | `+12.46%` (`0.496`) | `+14.07%` (`2.083`) | `+28.28% / 6.01%` (`0.705`, `775`) | `+0.98%` | `+7.01%` | `+8.05% / 6.99%` (`0.186`) | Tốt |
| **`H1c_sl25_all` (`SL ≤ 25%`)** | **`+11.51%`** (`0.458`) | **`+16.22%`** (`2.389`) | **`+29.60% / 6.03%`** (`0.733`, `801`) | **`+0.22%`** | **`+8.29%`** | **`+8.52% / 6.93%`** (`0.198`) | **CHẤP NHẬN** |
| `H1d_sl12_norm_sl18_sb` | `+10.37%` (`0.408`) | `+14.22%` (`2.220`) | `+26.07% / 6.12%` (`0.643`, `694`) | `-0.55%` | `+7.66%` | `+7.07% / 7.61%` (`0.150`) | Kém `H1c` |
| `H1e_sl12_norm_nosl_sb` | `+11.45%` (`0.461`) | `+15.09%` (`2.174`) | `+28.27% / 5.96%` (`0.711`, `714`) | `+0.22%` | `+8.16%` | `+8.40% / 7.66%` (`0.177`) | Kém `H1c` |
| `H2a_sb_fr_m0.5_sl12` (`SB fr ≥ -0.5 bps`) | `+9.31%` (`0.338`) | `+14.53%` (`2.507`) | `+25.19% / 6.66%` (`0.573`, `671`) | `-2.01%` | `+8.43%` | `+6.25% / 7.75%` (`0.131`) | BÁC BỎ (DD tăng) |
| `H2b_sb_fr_m1.0_sl12` (`SB fr ≥ -1.0 bps`) | `+8.64%` (`0.286`) | `+14.53%` (`2.421`) | `+24.43% / 7.33%` (`0.506`, `683`) | `-2.76%` | `+8.42%` | `+5.43% / 9.01%` (`0.098`) | BÁC BỎ |
| `H2c_sb_fr_m2.0_sl12` (`SB fr ≥ -2.0 bps`) | `+7.45%` (`0.210`) | `+13.98%` (`2.323`) | `+22.47% / 8.63%` (`0.398`, `696`) | `-4.10%` | `+7.90%` | `+3.48% / 10.55%` (`0.054`) | BÁC BỎ |
| `H2d_sb_fr_m3.0_sl12` (`SB fr ≥ -3.0 bps`) | `+5.79%` (`0.150`) | `+13.61%` (`2.264`) | `+20.18% / 9.46%` (`0.329`, `701`) | `-5.59%` | `+7.56%` | `+1.55% / 11.46%` (`0.022`) | BÁC BỎ |
| `H2e_sb_fr_m1.0_nosl` | `+13.31%` (`0.475`) | `+15.40%` (`2.342`) | `+30.76% / 6.75%` (`0.678`, `836`) | `+1.17%` | `+8.93%` | `+10.21% / 9.28%` (`0.176`) | BÁC BỎ |
| `H2f_sb_fr_m2.0_nosl` | `+12.15%` (`0.379`) | `+15.10%` (`2.291`) | `+29.08% / 7.75%` (`0.561`, `849`) | `-0.18%` | `+8.65%` | `+8.45% / 10.34%` (`0.132`) | BÁC BỎ |
| `H2g_sb_fr_m3.0_nosl` | `+11.75%` (`0.349`) | `+14.86%` (`2.255`) | `+28.35% / 8.14%` (`0.522`, `856`) | `-0.67%` | `+8.41%` | `+7.69% / 10.78%` (`0.115`) | BÁC BỎ |
| `H3a_no_consume_atr_sl12` | `+7.42%` (`0.271`) | `+13.09%` (`1.898`) | `+21.47% / 6.66%` (`0.495`, `667`) | `-2.94%` | `+7.15%` | `+4.00% / 7.77%` (`0.084`) | BÁC BỎ |
| `H3b_no_consume_atr_nosl` | `+12.11%` (`0.491`) | `+15.52%` (`2.415`) | `+29.50% / 5.91%` (`0.746`, `829`) | `+0.35%` | `+7.90%` | `+8.28% / 7.82%` (`0.171`) | BÁC BỎ |

---

## 2. Kết Quả Kiểm Định 3 Tháng VPS Cho Nhánh B (`H4 · BTC ATR Shock`, `1,085` Sự Kiện)

| Phân tầng theo `BTC 1H ATR / med30d` | Số sự kiện (`n`) | Median Drop 24h | Median MAE 24h | `p90 MAE` | `MAE ≥ 16%` | `Drop ≥ 10%` | Gross EV (SL16) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Toàn bộ (`2026-09 → 2026-12`) | `1,085` | `9.23%` | `9.79%` | `39.52%` | `33.9%` | `46.2%` | `-1.01%` |
| `BTC ATR < 1.5×` *(yên tĩnh)* | `945` | `9.09%` | `9.49%` | `39.28%` | `34.1%` | `45.2%` | `-1.12%` |
| `BTC ATR [1.5×, 2.2×)` | `104` | `10.28%` | `12.18%` | `38.81%` | `36.5%` | `51.9%` | `-0.92%` |
| `2026-11` khi `ATR ≥ 2.2×` *(giật 2 chiều)* | `16` | `6.43%` | `8.67%` | `51.54%` | `25.0%` | `25.0%` | `-2.25%` |
| `2026-12` khi `ATR ≥ 2.2×` *(sập 1 chiều)* | `20` | `14.85%` | `6.41%` | `28.52%` | `20.0%` | `80.0%` | `+4.50%` |

- **Kết luận trung thực `H4`:** Tổng cộng chỉ có **`36`** sự kiện rơi vào vùng `BTC ATR ≥ 2.2×` (tháng 9 và 10 có `n = 0`) và kết quả phân cực hoàn toàn giữa tháng 11 (`-2.25%`) với tháng 12 (`+4.50%`). **Tuyệt đối không overfit theo 2 lệnh thua gần nhất (`STRKUSDT`, `ZKUSDT`)** — giữ nguyên quy tắc sổ độc lập Nhánh B `pump_microcap/shadow_ledger.py` để tích lũy tiếp dữ liệu forward sạch.

---

## 3. Quyết Định Triển Khai & Hai Bản Vá Kỹ Thuật Thực Chiến

1. **Chấp nhận `H1c` (`SL ≤ 25%` parity cho 3 động cơ Shadow & Paper dùng `0.5% NAV` risk sizing):**
   - Phát hiện lệch parity nghiêm trọng: bộ backtest 6 năm PIT và 12 tài khoản đóng băng `paper_oos_v1` không khóa cứng `SL ≤ 12%`, nhưng `detector.py` đang cắt `sl_within_cap <= 12.0` khiến 30% tín hiệu (đặc biệt sau cú sập mạnh khi biên độ sóng nở lên `12–20%`) bị loại sạch.
   - `H1c (SL ≤ 25%)` thắng toàn diện trên cả Train (`+8.41% → +11.51%`), Validation (`+13.09% → +16.22%`), VIP6 Full (`+22.59% → +29.60%`, `R 0.518 → 0.733`), và Stress `50 bps` (`+5.08% → +8.52%`, đưa Stress Train từ `-1.93%` lên `+0.22%` và hạ Stress MaxDD xuống mức thấp nhất toàn bảng **`6.93%`**), đồng thời vẫn giữ trần cứng `25%` chống dị biệt và **giữ nguyên tuyệt đối `0.5% NAV/lệnh` (`\$50`)**.
   - **Bảo toàn ranh giới Tầng 2:** Giữ nguyên `sl_within_cap <= 12.0` cho kênh Telegram công khai `v4.0.21` và không chạm vào 12 TK đóng băng `paper_oos_v1`.
2. **Bác bỏ trung thực `H2` & `H3`:**
   - Giữ chặt **`G2 funding_rate >= 0.0 bps`** (mọi mức nới `-0.5 / -1 / -2 / -3 bps` đều làm tăng DD Stress từ `7.36%` lên `9.28–10.78%` và giảm Calmar).
   - Giữ chặt **`consume_on_atr_pause = True`** (không tiêu hủy sóng khi bị ATR chặn làm tụt cả VIP6 lẫn Stress).
3. **Hai bản vá kỹ thuật bắt tận tay từ dữ liệu thực tế `2026-12-06`:**
   - **Fix #1 (`execution/sources.py`):** Đổi `source_id` của `TradeSignal` sang `f"{sig_id}:{int(observed_at.timestamp())}"` (giữ nguyên `event_id = sig_id`) để mỗi cây nến H1 mới của cùng 1 sóng được đánh giá lại khi `funding` đảo dương hoặc nến mới phá đáy (sửa lỗi `ExecutionEngine` bỏ lỡ `LTCUSDT` lúc `15:00 VN 06/12`), đồng thời vẫn chặn trùng 100% nếu sóng đã mở lệnh.
   - **Fix #2 (`strategies/adapters/fibo_short_adapter.py`):** Bổ sung lọc độ tươi nến H1 (`max_signal_age_sec = 7200s`) để `Blended A+B+C` không vào muộn các tín hiệu cũ 11 giờ trước khi ATR shock mở khóa, đồng bộ hoàn toàn với bằng chứng `H3`.
