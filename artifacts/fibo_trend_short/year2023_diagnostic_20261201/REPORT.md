# Báo Cáo Chẩn Đoán Năm 2023 & Kiểm Định Chốt Chặn Chống Short-Squeeze (`G2_funding_ge_0bps`)

- **Ngày thực hiện:** `2026-12-01`
- **Tập dữ liệu nghiên cứu:** Rolling PIT Top-50 (`2020-01-01` → `2025-12-31`, **tuyệt đối không chạm dữ liệu `2026`**)
  - **Train (In-Sample):** `2020–2023`
  - **Validation (Out-of-Sample):** `2024–2025` (tách riêng 2025+)
- **Nguồn tái lập:** [`diagnose_2023.py`](file:///e:/Coding/dao_vang/artifacts/fibo_trend_short/year2023_diagnostic_20261201/diagnose_2023.py) · Kết quả thô: [`DIAGNOSTIC_2023.json`](file:///e:/Coding/dao_vang/artifacts/fibo_trend_short/year2023_diagnostic_20261201/DIAGNOSTIC_2023.json)
- **Chiến lược gốc kiểm định:** `CLEAN_C_DEF_TIERED` (`v4.0.27` — ưu tiên D1, Maker Limit TP 50/30/20 + dời SL BE/TP1, chỉ vào lần đầu mỗi sóng, giảm nửa cỡ khi BTC mạnh & chỉ nhận `elite_sniper`, giảm nửa cỡ nhóm đuôi PIT `rank > 35` hoặc `wick_p90 ≥ 2.4%`)
- **2 kịch bản chi phí đầy đủ (có funding thực tế 8h):**
  - `standard_vip6`: Market Entry/SL `2.5 bps` phí + `10 bps` trượt giá; Maker Limit TP `2.0 bps` phí + `0 bps` trượt giá.
  - `stress_regular`: Market Entry/SL `5.0 bps` phí + `50 bps` trượt giá; Maker Limit TP `2.0 bps` phí + `0 bps` trượt giá.

---

## 1. Nguyên Nhân Năm 2023 Âm (`-4.11%` VIP6 / `-5.64%` Stress, `n = 103` lệnh)

Trong toàn chuỗi 6 năm PIT (`2020–2025`), `2023` là **năm duy nhất âm** của `CLEAN_C_DEF_TIERED`. Phân rã sổ lệnh cho thấy lỗ năm 2023 tập trung rõ vào 3 cấu phần:

1. **Bẫy hồi phục đầu chu kỳ (Short-Squeeze đầu & cuối năm):** Tháng `2023-01` (`-3.05%`, Win Rate `26.9%`) và `2023-12` (`-1.42%`, Win Rate `25.0%`) chiếm gần như toàn bộ mức sụt giảm cả năm khi altcoin bứt phá mạnh sau giai đoạn nén sâu.
2. **Khung H4 nhiễu hơn D1 trong sóng hồi tăng:** Khung `4h` đóng góp `-2.68%` (WR `23.5%`), trong khi các setup D1 có biên bảo vệ tốt hơn.
3. **Đám đông Short quá tải (Pre-entry Funding âm):** Các lệnh Short mở vào lúc tỷ lệ funding kỳ liền trước đã âm (`funding < 0`, đặc biệt `< -2 bps`: tổng `-1.14%`, trung bình `-0.114%`/lệnh) vừa phải **trả phí funding ngược chiều** vừa đứng trước nguy cơ bị quét thanh lý (short-squeeze) rất cao.

---

## 2. Kết Quả Kiểm Định 4 Chốt Chặn Đăng Ký Trước (`G1`–`G4`)

Tiêu chí chấp nhận nghiêm ngặt: **phải cải thiện đồng thời cả Train `2020–2023` lẫn Validation `2024–2025`, ở cả 2 kịch bản `standard_vip6` và `stress_regular`, không có tham số tối ưu hóa theo lịch sử.**

### Bảng 1: Kịch bản `standard_vip6` (2.5 bps phí + 10 bps trượt giá, Maker Limit TP)

| Cấu hình | Năm 2023 | Train 20–23 (Ret / DD / Calmar R) | Val 24–25 (Ret / DD / Calmar R) | Full 20–25 (Ret / DD / Calmar R) | Số lệnh Full | Kết luận |
| :--- | ---: | :---: | :---: | :---: | ---: | :--- |
| `BASE_CLEAN_C` | `-4.11%` | `+6.07%` / `7.95%` / `+0.187` | `+12.02%` / `3.32%` / `+1.758` | `+18.81%` / `8.07%` / `+0.361` | `900` | Cơ sở |
| `G1_funding_ge_-2bps` | `-3.73%` | `+4.36%` / `7.76%` / `+0.138` | `+13.09%` / `3.21%` / `+1.978` | `+18.02%` / `7.88%` / `+0.355` | `859` | **Loại** (giảm Train) |
| **`G2_funding_ge_0bps`** | **`-3.27%`** | **`+6.86%` / `5.65%` / `+0.296`** | **`+13.67%` / `3.13%` / `+2.111`** | **`+21.46%` / `5.65%` / `+0.583`** | **`804`** | **CHẤP NHẬN (Thắng tuyệt đối)** |
| `G3_d1_only_btc_strong` | `-2.41%` | `+8.19%` / `7.04%` / `+0.283` | `+9.19%` / `3.32%` / `+1.353` | `+18.13%` / `7.04%` / `+0.400` | `787` | **Loại** (giảm mạnh Val) |
| `G4_score_ge_65` | `-3.64%` | `+5.42%` / `8.05%` / `+0.165` | `+12.38%` / `3.32%` / `+1.809` | `+18.47%` / `8.05%` / `+0.356` | `888` | **Loại** (giảm Train) |

### Bảng 2: Kịch bản `stress_regular` (5.0 bps phí + 50 bps trượt giá, Maker Limit TP)

| Cấu hình | Năm 2023 | Train 20–23 (Ret / DD / Calmar R) | Val 24–25 (Ret / DD / Calmar R) | Full 20–25 (Ret / DD / Calmar R) | Số lệnh Full | Kết luận |
| :--- | ---: | :---: | :---: | :---: | ---: | :--- |
| `BASE_CLEAN_C` | `-5.64%` | `-5.85%` / `10.16%` / `-0.147` | `+4.70%` / `3.53%` / `+0.659` | `-1.42%` / `10.99%` / `-0.022` | `900` | Cơ sở |
| `G1_funding_ge_-2bps` | `-5.17%` | `-6.39%` / `10.28%` / `-0.159` | `+5.67%` / `3.39%` / `+0.825` | `-1.08%` / `10.99%` / `-0.017` | `862` | **Loại** |
| **`G2_funding_ge_0bps`** | **`-4.70%`** | **`-3.41%` / `7.71%` / `-0.112`** | **`+6.37%` / `3.95%` / `+0.793`** | **`+2.74%` / `8.89%` / `+0.051`** | **`808`** | **CHẤP NHẬN (Lãi ròng 6 năm ở Stress 50 bps!)** |
| `G3_d1_only_btc_strong` | `-3.90%` | `-3.17%` / `8.56%` / `-0.094` | `+2.69%` / `3.69%` / `+0.362` | `-0.57%` / `10.29%` / `-0.009` | `787` | **Loại** |
| `G4_score_ge_65` | `-5.17%` | `-6.18%` / `10.30%` / `-0.154` | `+5.11%` / `3.53%` / `+0.715` | `-1.39%` / `10.79%` / `-0.022` | `888` | **Loại** |

### Lợi nhuận từng năm của `G2_funding_ge_0bps` (`standard_vip6`)
- `2020`: `+2.24%` · `2021`: `+3.24%` · `2022`: `+4.66%` · `2023`: `-3.27%` · `2024`: `+4.30%` · `2025`: **`+8.98%`**
- Thu nhập ròng từ Funding tăng từ `+1.28%` lên **`+2.02%`** (chuyển sang đứng phía nhận funding dương thay vì trả funding âm), đồng thời giảm MaxDD toàn chuỗi từ `8.07%` xuống chỉ còn **`5.65%`** và nâng Calmar `R` từ `+0.361` lên **`+0.583`** (+61.5%).
- Đặc biệt ở kịch bản khắc nghiệt `stress_regular` (50 bps trượt giá mỗi chiều Market), **`G2_funding_ge_0bps` là cấu hình đầu tiên trong toàn bộ lịch sử dự án đạt lãi ròng dương toàn chuỗi 6 năm (`+2.74%`, MaxDD `8.89%`, riêng `2025` đạt `+5.41%`)**.

---

## 3. Quyết Định Tích Hợp

- **Chấp nhận duy nhất `G2_funding_ge_0bps`** (`require_nonnegative_funding: true` — chặn vào lệnh Short khi tỷ lệ Funding kỳ gần nhất `< 0`, 0 tham số tự do, cơ chế kinh tế rõ ràng: tránh đám đông Short đông đúc & né trả phí Funding ngược).
- **Bác bỏ `G1`, `G3`, `G4`** vì không vượt qua chuẩn cải thiện đồng thời cả Train & Validation.
- Triển khai đồng bộ vào:
  - [`adaptive_policy_v427.py`](file:///e:/Coding/dao_vang/src/dao_vang/fibo_short/adaptive_policy_v427.py)
  - [`scanner_lane.py`](file:///e:/Coding/dao_vang/src/dao_vang/fibo_short/scanner_lane.py) (nạp `lastFundingRate` từ `/fapi/v1/premiumIndex`)
  - [`sources.py`](file:///e:/Coding/dao_vang/src/dao_vang/execution/sources.py) & [`engine.py`](file:///e:/Coding/dao_vang/src/dao_vang/execution/engine.py)
  - [`challenger_v427_shadow.py`](file:///e:/Coding/dao_vang/src/dao_vang/fibo_short/challenger_v427_shadow.py)
  - Giữ nguyên khóa an toàn `live_activated: false`, `live_signoff = NOT_GRANTED`, và không chạm tới 12 tài khoản đóng băng của `paper_oos_v1`.
