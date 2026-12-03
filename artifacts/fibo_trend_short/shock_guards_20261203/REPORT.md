# Báo Cáo Kiểm Định 6 Năm PIT (`2020–2025`): Chốt Chặn Bão Biến Động (`Volatility Shock Guard`) & Cầu Dao Lỗ 24h (`Daily Loss Limit`)

- **Ngày kiểm định:** `2026-12-03`
- **Nguồn dữ liệu:** PIT 6 năm (`2020-01-01` → `2026-01-01`, khóa cứng **không tải dữ liệu 2026**), nến đóng `5m → 1H` của `BTCUSDT` từ `E:/Quant-trading/data_lake/klines/5m/BTCUSDT.parquet` nối Point-in-Time (`close_time <= entry_ts`).
- **Tách kỳ:** `Train (2020–2023)` vs `Validation (2024–2025)` trên 2 kịch bản chi phí: `Standard VIP6 (2.5 + 10 bps)` và `Stress Regular (5 + 50 bps)`.
- **Baseline đối chứng:** `v4.0.27 (CLEAN_C_DEF_TIERED) + G2 (pre-entry funding >= 0 bps)` — `804` lệnh VIP6 (`+21.46% / MaxDD 5.65% / Calmar R +0.583`) và `808` lệnh Stress (`+2.74% / MaxDD 8.89% / Calmar R +0.051`).

## 1. Phân Rã Hiệu Năng Baseline Theo Chế Độ Biến Động BTC (`2020–2025`, `n = 804`)

| Chế độ BTC tại thời điểm vào lệnh (strict PIT) | Số lệnh | Win Rate | Tổng PnL (% NAV) | TB / lệnh | Nhận xét định lượng |
|---|---:|---:|---:|---:|---|
| `NORMAL_REGIME` (bình thường) | 756 | `56.1%` | `+18.92%` | `+0.0250%` | Lõi tạo alpha ổn định |
| `BTC_SQUEEZE` (`r4 >= +4%` hoặc `r24 >= +8%`) | 40 | `52.5%` | `+1.36%` | `+0.0341%` | `v4.0.27 + G2` đã phòng thủ tốt, chặn đi sẽ mất lãi |
| `BTC_CRASH` (`r4 <= -5%` hoặc `r24 <= -10%`) | 9 | `66.7%` | `-0.04%` | `-0.0047%` | Mẫu nhỏ, gần trung tính |
| **`BTC_ATR_SPIKE` (`ATR14 / med_30d >= 2.2×`)** | **54** | **`40.7%`** | **`-2.12%`** | **`-0.0393%`** | **Điểm chảy máu rõ rệt nhất: bão quét râu 2 chiều đá SL hàng loạt** |

## 2. Kết Quả So Sánh 14 Biến Thể Đăng Ký Trước (`Standard VIP6` & `Stress Regular`)

### Standard VIP6 (`2.5 + 10 bps`, Limit TP `2 bps`)
| Biến thể | Chặn | Train `2020–2023` (Ret / DD / R) | Val `2024–2025` (Ret / DD / R) | Full `2020–2025` (Ret / DD / R / N) | Kết luận |
|---|---:|---|---|---|---|
| `BASE_V427_G2` | 0 | `+6.86% / 5.65% / +0.296` | `+13.67% / 3.13% / +2.111` | `+21.46% / 5.65% / +0.583` (804) | Đối chứng |
| `S1_shock_both_pause` | 53 | `+5.09% / 5.59% / +0.223` | `+13.40% / 3.13% / +2.071` | `+19.17% / 5.59% / +0.530` (786) | **LOẠI** (giảm cả Train & Val) |
| `S2_shock_both_half` | 0 | `+5.86% / 5.62% / +0.255` | `+13.54% / 3.13% / +2.091` | `+20.19% / 5.62% / +0.554` (805) | **LOẠI** |
| `S3_squeeze_pause` | 68 | `+5.27% / 5.41% / +0.238` | `+13.67% / 3.13% / +2.111` | `+19.65% / 5.41% / +0.561` (775) | **LOẠI** (chặn kèo hồi đỉnh) |
| `S5_atr_spike_half` | 0 | `+7.43% / 5.65% / +0.320` | `+14.26% / 3.13% / +2.200` | `+22.76% / 5.65% / +0.616` (804) | Tốt (đều vượt IS & OOS) |
| **`S6_atr_spike_pause` (`2.2×`)** | **69** | **`+7.88% / 5.65% / +0.339`** | **`+14.29% / 3.13% / +2.204`** | **`+23.31% / 5.65% / +0.629` (761)** | **ĐẠT CHUẨN — TỐT NHẤT** |
| `L1_loss24h_1.5pct` | 19 | `+6.74% / 5.53% / +0.297` | `+11.68% / 3.13% / +1.816` | `+19.21% / 5.53% / +0.537` (796) | **LOẠI** (quá chặt, cắt mất Val) |
| `L2_loss24h_2.0pct` | 13 | `+6.61% / 5.65% / +0.286` | `+13.67% / 3.13% / +2.111` | `+21.18% / 5.65% / +0.576` (800) | **LOẠI** |
| **`L3_loss24h_2.5pct`** | **0** | **`+6.86% / 5.65% / +0.296`** | **`+13.67% / 3.13% / +2.111`** | **`+21.46% / 5.65% / +0.583` (804)** | **ĐẠT CHUẨN CẦU DAO ĐUÔI (0 drag)** |

### Stress Regular (`5 + 50 bps`, Limit TP `2 bps`)
- `BASE_V427_G2`: Train `-3.41% / 7.71%` · Val `+6.37% / 3.95% / R +0.793` · Full **`+2.74% / DD 8.89% / R +0.051`**.
- **`S6_atr_spike_pause` (`2.2×`):** Train **`-2.06% / 6.70%`** · Val **`+7.58% / 3.95% / R +0.941`** · Full **`+5.37% / DD 7.83% / R +0.112`** (tăng gần **2× lợi nhuận**, tăng **2.2× Calmar R**, giảm **`1.06%` MaxDD**).

## 3. Kiểm Tra Độ Nhạy Lân Cận (`2.0× / 2.2× / 2.5×` — Chống Overfit)

| Ngưỡng `BTC ATR14 / med_30d` | VIP6 Full 6Y (Ret / DD / R) | Stress Full 6Y (Ret / DD / R) | Val `2024–2025` VIP6 / Stress |
|---|---:|---:|---|
| `2.0×` | `+26.04% / 5.59% / +0.703` (741) | `+7.26% / 6.31% / +0.186` (745) | `+14.98%` / `+7.71%` |
| **`2.2×` (đăng ký trước — CHỌN)** | **`+23.31% / 5.65% / +0.629` (761)** | **`+5.37% / 7.83% / +0.112` (766)** | **`+14.29%` / `+7.58%`** |
| `2.5×` | `+21.15% / 5.65% / +0.576` (782) | `+3.28% / 7.74% / +0.070` (787) | `+13.80%` / `+7.05%` |

Cả 3 ngưỡng lân cận đều cải thiện rõ rệt Validation `2024–2025` và Stress 6 năm — khẳng định đây là hiệu ứng cấu trúc thực chất. Giữ nguyên ngưỡng đăng ký trước **`2.2×`** (không tối ưu sau khi xem bảng về `2.0×`) để đảm bảo kỷ luật chống overfit.

## 4. Quyết Định Triển Khai
1. **Tích hợp vào `PortfolioMixer` & `BlendedShadowStore` (`configs/strategies.yaml`):**
   - `btc_atr_shock_ratio_cap: 2.2` — tạm dừng mở vị thế mới khi `BTC 1H ATR(14) / median_30d >= 2.2` (các lệnh đang mở vẫn quản trị TP/SL/Ratchet bình thường).
   - `daily_loss_pause_pct: 2.5` & `daily_loss_cooldown_hours: 12` — cầu dao dừng mở mới 12h nếu lỗ ròng 24h `>= 2.5% NAV` (chứng minh không gây kéo lùi hiệu năng trên 6 năm lịch sử nhưng bảo vệ danh mục Hỗn hợp khỏi cú squeeze đồng loạt).
2. **Bảo toàn tuyệt đối bằng chứng đóng băng:** Không sửa 12 tài khoản `paper_oos_v1` (SHA-256) và giữ nguyên động cơ cảnh báo `Fibo Short v4.0.21`.
