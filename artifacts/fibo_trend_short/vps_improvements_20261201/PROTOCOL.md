# Giao Thức Kiểm Định Cải Tiến Từ Dữ Liệu Thực VPS (P1 & P2)

- **Ngày đăng ký:** `2026-12-01`
- **Nguồn dữ liệu khóa:** `artifacts/fibo_trend_short/research_v4_0_21/` (`PATH_MANIFEST.json`, `funding/MANIFEST.json`, `RESULTS.json`, `MEMBERSHIP.json`), kiểm tra đầy đủ SHA-256 trước khi chạy.
- **Tách tập nghiêm ngặt:**
  - **Train:** `2020–2023` (4 năm, dùng để chấm & chọn cơ chế đạt chuẩn).
  - **Validation:** `2024–2025` (2 năm, đối chiếu độc lập; đã từng quan sát trong nghiên cứu lịch sử v4.0.21 nên báo cáo minh bạch là retrospective validation).
  - **Test `2026`:** **KHÓA TUYỆT ĐỐI**, không tải bất kỳ nến hay funding nào của năm `2026`.
- **Baseline trung tâm:** `sniper_risk` (72h, 0.5% NAV risk, SL 0.886 Ratchet) và `elite_sniper_risk` (72h, Carver PST + Sniper).
- **Kịch bản chi phí:**
  - `standard_vip6`: 2.5 bps fee + 10 bps slippage mỗi lượt khớp Market.
  - `stress_regular`: 5.0 bps fee + 50 bps slippage mỗi lượt khớp Market.
  - Riêng cơ chế `P1.2 (maker_limit_tp_exit)`: chỉ các lượt khớp Limit TP (`TP1`, `TP2`, `TP3`) chịu 2.0 bps maker fee + 0 bps slippage; toàn bộ Entry, Stop-Loss, Ratchet Stop và Horizon Time-Exit vẫn chịu đủ taker fee + full slippage của kịch bản tương ứng.
- **Các cơ chế kiểm định độc lập:**
  1. `P1.1a` (`risk_free_slot_release`): vị thế đã `BE_LOCKED`/`TP1_LOCKED` (`active <= entry`) không tính vào giới hạn `5` suất rủi ro (trần tổng vị thế mở `<= 8`, tổng notional `<= 1.4x NAV`, tổng stop risk giữ nguyên `<= 2.0%`).
  2. `P1.1b` (`d1_priority`): ưu tiên khung `1d` đứng trước `4h` trong cùng giờ quyết định.
  3. `P1.1c` (`d1_priority_cap4h2`): ưu tiên `1d` + giới hạn tối đa `2` vị thế `4h` đồng thời.
  4. `P1.2` (`maker_limit_tp_exit`): đặt Limit Reduce-Only cho TP1/TP2/TP3.
  5. `P1.3` (`first_attempt_only`): mỗi sóng `(symbol, tf, wave_key)` chỉ xét đúng lần đủ chuẩn đầu tiên; bị `portfolio_cap` từ chối sẽ không vào muộn ở giờ sau.
  6. `P2.1a` (`regime_adaptive_switch`): `btc_weak == True` → `sniper_risk`; `btc_weak == False` → `elite_sniper_risk`.
  7. `P2.1b` (`regime_adaptive_defensive`): như `P2.1a` nhưng khi `btc_weak == False` giảm risk còn `0.25% NAV` (`0.5x`).
  8. `P2.2` (`tiered_sizing_top35_wick`): mã PIT tháng hiện tại có `rank > 35` hoặc `wick_p90_pct >= 2.4%` giảm risk còn `0.5x` (`0.25% NAV`) và xếp sau nhóm `Top 1–35 & wick < 2.4%`.
- **Tiêu chí đạt chuẩn để promote vào mã nguồn / Shadow Challenger:**
  - Cải thiện đồng thời **Return/CAGR** và **Calmar `R = CAGR / MaxDD`** trên **Train `2020–2023`** ở cả `standard_vip6` và `stress_regular`, đồng thời giữ cải thiện tích cực (không sụp đổ) trên **Validation `2024–2025`** và cải thiện ở đa số năm (`>= 3/4` năm train hoặc nâng rõ R cùng phơi nhiễm).
