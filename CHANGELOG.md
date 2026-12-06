# Changelog

All notable changes to the Đảo Vàng project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added & Fixed — Vá Lỗi Bỏ Lỡ Tín Hiệu `ExecutionEngine` (`source_id` Theo Nến H1), Chống Vào Muộn Trên `Blended` & Đồng Bộ Parity `H1c (SL ≤ 25%)`
- **Vá lỗi `INSERT OR IGNORE` khóa vĩnh viễn sóng trên `ExecutionEngine` (`src/dao_vang/execution/sources.py`):** Gắn dấu thời gian nến H1 đã đóng vào `TradeSignal.source_id` (`f"{sig_id}:{observed_ts}"`) trong khi giữ nguyên `event_id = sig_id`. Chấm dứt hiện tượng tín hiệu hợp lệ mới (như `LTCUSDT 4h` lúc `15:00 VN 06/12` khi funding đảo sang dương) bị bỏ qua im lặng chỉ vì cây nến H1 trước đó của cùng sóng từng bị từ chối tạm thời bởi `negative_funding_short_squeeze_guard` hay `h1_break_failed`, trong khi vẫn chặn tuyệt đối không bao giờ mở trùng 2 lệnh cho cùng 1 sóng.
- **Chống vào muộn tín hiệu cũ trên Danh mục Hỗn hợp (`src/dao_vang/strategies/adapters/fibo_short_adapter.py`):** Bổ sung lọc độ tươi nến H1 (`max_signal_age_sec = 7200s`) để `Blended A+B+C` không nhảy vào các tín hiệu nguội nhiều giờ trước sau khi `BTC ATR Shock Guard` mở khóa — đồng bộ hoàn toàn với bằng chứng 6 năm PIT (`H3: consume_on_atr_pause = True`).
- **Kiểm định 6 năm PIT & 3 tháng VPS (`artifacts/fibo_trend_short/post_crash_refinements_20261206/REPORT.md`) + Đồng bộ Parity `H1c (SL ≤ 25%)` (`adaptive_policy_v427.py`, `challenger_v427_shadow.py`, `execution/sources.py`, `execution/engine.py`, `fibo_short_adapter.py`):** Phát hiện `detector.py` khóa cứng `SL ≤ 12%` làm loại ~30% tín hiệu hợp lệ sau các đợt sập biến động cao, trong khi backtest 6 năm PIT & 12 TK đóng băng `paper_oos_v1` không áp trần `12%`. Triển khai `H1c (SL ≤ 25%)` riêng cho 3 động cơ Shadow/Paper dùng `0.5% NAV` risk sizing (tự co nhỏ notional để rủi ro tối đa mỗi lệnh vẫn đúng `0.5% NAV = $50`, nâng VIP6 `+22.59% → +29.60%`, Validation `+13.09% → +16.22%`, Stress `+5.08% → +8.52%` với **Stress MaxDD thấp nhất toàn bảng `6.93%`**); giữ nguyên 100% quy tắc `sl_within_cap ≤ 12%` của kênh Telegram công khai `v4.0.21` và 12 TK đóng băng `paper_oos_v1`. Trung thực bác bỏ nới `G2 funding` (`H2`), không tiêu hủy sóng ATR (`H3`) và thêm ATR guard cho Nhánh B độc lập (`H4`).

### Added — Kiểm Định 6 Năm PIT & Tích Hợp Chế Độ Cơ Hội Thị Trường Sập Mạnh (`Strong Bear Mode · K3: A2 + C1 + C2`)
- **Kiểm định định lượng 6 năm PIT (`2020–2025`, 0% dữ liệu `2026`, `artifacts/fibo_trend_short/bear_opportunity_20261205/REPORT.md`):** Chạy 20 biến thể đăng ký trước (15 biến thể Fibo Short + 5 biến thể chiến lược Breakdown Short độc lập trên 114 mã PIT Core Top-35) kèm lưới kiểm định độ nhạy chống overfit `3×3`. Trung thực bác bỏ chiến lược Breakdown Short độc lập (âm 5/5 trên Stress `50 bps`), bác bỏ tăng risk/lệnh (`1.25×/1.50×`) và bác bỏ dời trọng số runner TP (đều làm giảm Validation `2024–2025` Calmar R). Chấp nhận tổ hợp **`K3 = A2 + C1 + C2`** (100% điểm lưới vượt baseline trên cả Train, Validation, VIP6 và Stress): nâng lãi 6 năm **VIP6 `+23.30% → +31.24%` (`R +0.629 → +0.785`)**, **Stress 50 bps `+5.36% → +10.54%` (`R +0.112 → +0.229`, lần đầu dương cả Train `+1.80%` lẫn Validation `+8.58%` trong khi giảm Stress MaxDD `7.83% → 7.36%`)**.
- **Tích hợp đồng bộ `A2 + C1 + C2` trên 3 động cơ Shadow & Paper (`adaptive_policy_v427.py`, `configs/strategies.yaml`, `registry.py`, `mixer.py`, `shadow_ledger.py`, `service.py`, `stability_audit.py`, `challenger_v427_shadow.py`, `scanner_lane.py`, `execution/contracts.py`, `sources.py`, `engine.py`):**
  - **`A2` (Chốt chặn BTC ATR bất đối xứng):** Giữ trần `2.2×` trong thị trường thường để tránh nhiễu 2 chiều, tự động nới lên `3.0×` khi xác nhận `STRONG_BEAR` chuẩn PIT (`btc_weak=True` & `BTC 1D ewmac_16_64 <= -1.0`), vẫn chặn capitulation cực đoan `>= 3.0×`.
  - **`C1` (Giải phóng slot không rủi ro):** Các vị thế đã khớp TP1 và kéo SL về hòa vốn/khóa lãi (`active_stop <= entry` / `BE_LOCKED` / `TP1_LOCKED`) được giải phóng khỏi hạn mức rủi ro & slot active (giữ trần tổng cứng `+3` vị thế).
  - **`C2` (Mở rộng độ rộng danh mục trong Strong Bear):** Mở thêm `+2` slot vị thế (`5 → 7` trên Challenger & Execution Paper `$10k`; `8 → 10` trên Blended A+B+C) và tăng trần stop-risk tổng (`2% → 3%` trên Challenger; `3% → 4%` trên Blended) trong khi **giữ nguyên tuyệt đối `0.5% NAV/lệnh`** và thang `50/30/20` Maker Limit TP.
- **Hiển thị 4 ngôn ngữ & Thư viện nghiên cứu (`BlendedPortfolioTab.tsx`, `api_server.py`, `deploy_oracle_server.py`):** Bổ sung huy hiệu **`STRONG BEAR (K3)`** (`vi/en/zh/ko`) hiển thị trần ATR động, số slot hiệu lực và trạng thái `BE release` trên tab `Hỗn hợp (A+B+C)` (không tăng kích thước `index.js`), cập nhật kiểm toán 8h và xuất bản báo cáo `pit_2020_2025_bear_opportunity_k3` tại `/api/research/reports`. Giữ nguyên vẹn 100% 12 tài khoản đóng băng `paper_oos_v1`, `pump_microcap`, `orders_allowed: false` và `live_activated: false`.

### Fixed — Vá Lỗi Làm Tròn Dust `TP3` (IEEE-754) Trên `ExecutionEngine` & Lỗi `heartbeat_age_sec == 0.0` Ở Watchdog
- **Loại bỏ dư `1 step_size` dust khi khớp sạch 3 chặng Limit TP (`src/dao_vang/execution/contracts.py`, `paper.py`, `engine.py`):** Chuyển phép tính phần dư chặng `tp3` (`filled_qty - q1 - q2`) và phép cộng/trừ `positionAmt` trong `PaperBroker` sang `Decimal` chính xác tuyệt đối, bổ sung dung sai IEEE-754 (`<= 1e-9` bước) cho `floor_step`, đồng thời thêm cơ chế tự thanh lý sạch phần dư `<= 1.5 × step_size` (nếu còn sót từ lệnh cũ) thay vì kẹt `reconciliation_required` trong khi vẫn khóa an toàn fail-closed với mọi sai lệch vị thế thực sự.
- **Sửa lỗi truthy `0.0 or 9999.0` ở Watchdog (`scripts/shadow_hourly_watchdog.py`):** Phân biệt rõ `heartbeat_age_sec == 0.0` (nhịp tim vừa cập nhật tức thời) với `None` để chấm dứt hoàn toàn việc khởi động lại nhầm `daovang-oracle-paper_oos`.

### Fixed — Tối Ưu Singleton `PaperReader` (~100× Nhanh Hơn) & Chống Restart Nhầm `paper_oos` Ở Watchdog
- **Loại bỏ tái quét toàn bộ SQLite `112 MB` mỗi lượt gọi `/api/fibo-short/paper-oos` (`src/dao_vang/web/api_server.py`):** Chuyển từ khởi tạo mới `PaperReader()` (quét lại từ `seq = 1` đến `14,671+` trên mỗi request, tốn `~1.94s` và chạm ngưỡng `11.5s` lúc đầu giờ) sang **singleton tăng dần `_get_paper_oos_reader`** kèm single-flight cache `5 giây` và xử lý sạch `BrokenPipeError`; giữ nguyên 100% kiểm chứng chuỗi `SHA-256` tăng dần mà không sửa bất kỳ dữ liệu nào của 12 TK `paper_oos_v1`.
- **Chống khởi động lại nhầm daemon khỏe & tránh giờ đóng nến `:00` (`scripts/shadow_hourly_watchdog.py`, `scripts/deploy_oracle_server.py`):** Nâng timeout HTTP watchdog lên `20s` (kèm retry), bổ sung đối chiếu trực tiếp `STATUS.json` trên đĩa để tuyệt đối không restart `daovang-oracle-paper_oos` khi chỉ do timeout phía web, và dời lịch cron watchdog từ `:00` sang `:02` sau thời điểm đóng nến giờ.

### Added — Kiểm Định 6 Năm PIT & Tích Hợp Chốt Chặn Sốc Biến Động BTC ATR (`2.2×`) + Cầu Dao Lỗ 24h (`2.5% / 12h`)
- **Kiểm định định lượng 6 năm PIT (`2020–2025`, `artifacts/fibo_trend_short/shock_guards_20261203/REPORT.md`):** Chạy 14 biến thể đăng ký trước tách biệt Train (`2020–2023`) và Validation (`2024–2025`, không chạm dữ liệu `2026`) trên `804` lệnh chuẩn hóa. Trung thực bác bỏ các biến thể dừng lệnh theo % giá BTC (`S1/S2/S3`) và cầu dao quá chặt (`1.5%/2.0%`) do làm giảm lãi ròng; chấp nhận **`G3 · BTC 1H ATR Spike >= 2.2×` trung vị 30 ngày** (vượt baseline cả Train & Validation trên cả 3 mức kiểm tra độ nhạy `2.0×/2.2×/2.5×`, nâng VIP6 `+21.46% → +23.31%` và **nhân đôi lãi ròng Stress 50 bps `+2.74% → +5.37%`, Calmar R tăng 2.2×**) cùng **Cầu dao lỗ cuốn chiếu 24h `2.5% / nghỉ 12h`** (0% độ trễ trên 6 năm bình thường, chặn đuôi rủi ro squeeze đồng loạt).
- **Tích hợp vào `PortfolioMixer`, `BlendedShadowStore`, Kiểm toán 8h & Giao diện 4 ngôn ngữ (`configs/strategies.yaml`, `registry.py`, `mixer.py`, `shadow_ledger.py`, `service.py`, `stability_audit.py`, `api_server.py`, `BlendedPortfolioTab.tsx`):** Tự động tính `BTC 1H Wilder ATR(14)% / median_30d(720h)` chuẩn PIT (loại nến chưa đóng, cache theo giờ) và theo dõi mức lỗ cuốn chiếu 24h; tạm dừng mở vị thế mới khi vượt ngưỡng nhưng **luôn giữ nguyên luồng thoát lệnh (`EXIT`, TP/SL)** để không bao giờ kẹt vị thế; hiển thị trực tiếp trạng thái 2 chốt chặn trên thanh tiêu đề `Hỗn hợp (A+B+C)` đủ 4 ngôn ngữ (`vi/en/zh/ko`), trong bản tin kiểm toán 8h và xuất bản báo cáo nghiên cứu tại `/api/research/reports`.

### Added & Fixed — Vá Lỗi Múi Giờ Adapter A, Cooldown Chống Whipsaw Blended & Kiểm Toán Độ Ổn Định / Bất Thường Định Kỳ 8 Giờ
- **Vá lỗi múi giờ `signal_time` Nhánh A (`fibo_short_adapter.py`):** Chuyển đổi chuỗi `signal_time` dạng naive từ `scanner_lane.py` theo đúng `SYSTEM_TIMEZONE` (`Asia/Ho_Chi_Minh`, UTC+7) sang UTC trước khi đưa vào `PortfolioMixer`, chấm dứt hoàn toàn `245` lượt từ chối nhầm `future_signal_timestamp` giúp Nhánh A nạp lệnh đều đặn vào Danh mục Hỗn hợp (`A+B+C`).
- **Cải tiến phương pháp chống whipsaw sau SL (`portfolio/shadow_ledger.py`):** Bổ sung `cooldown_until_ms` theo từng cặp `(strategy_id, symbol)` (`12 giờ` sau `stop_loss`, `4 giờ` sau lý do thoát thường) nhằm ngăn hiện tượng 1 mã bị quét SL liên tiếp trong cùng ngày như `AGTUSDT` đã ghi nhận thực tế.
- **Hệ thống Kiểm toán Độ ổn định & Phát hiện Bất thường định kỳ 8 giờ (`portfolio/stability_audit.py`, `portfolio/service.py`, `shadow_hourly_watchdog.py`, `/api/portfolio/stability-audit`, `BlendedPortfolioTab.tsx` 4 ngôn ngữ):** Tự động chạy mỗi 8 giờ (`00:00 · 08:00 · 16:00` giờ VN — khớp chu kỳ funding Binance Futures) với 2 lớp bảo vệ (scanner + cron watchdog), phát hiện sớm 8 nhóm bất thường (lỗi từ chối kỹ thuật, nhánh bị đói tín hiệu, trùng mã dính SL 48h, funding âm bào mòn, độ lệch trượt giá VIP6/Stress, vượt độ sâu L2, drawdown cao, snapshot trễ), lưu lịch sử `stability_audit_8h.jsonl`, gửi báo cáo kèm gợi ý cải tiến phương pháp về kênh Telegram nội bộ `shadow_chat_id` và hiển thị ngay trên tab `Shadow Live → Hỗn hợp (A+B+C)`.

### Added — Cầu Nối Xuất Bản Chiến Lược FreqPilot (`freqpilot_handoff_v1`) & Biểu Đồ 4 Đường NAV + Chỉ Số Đa Dạng Hóa
- **Chuẩn hóa Handoff Bundle giữa `freqpilot.dev` và `pulse.freqpilot.dev` (`src/dao_vang/strategies/handoff.py`, `configs/handoffs/dikibagast_ema_rsi_1h.handoff.json`, `configs/strategies.yaml`, `tests/unit/strategies/test_handoff_parity.py`):** Cài đặt bộ nạp và kiểm chứng mật mã fail-closed cho gói `freqpilot_handoff_v1` (xuất từ `E:/FreqPilot/freqpilot/tools/export_handoff_bundle.py`), tự động kiểm tra `handoff_sha256` + `run_id` khi nạp `strategies.yaml` và đối chiếu tự động **30/30 lệnh (100% parity)** cho Nhánh C `DikibagastEmaRsi1h`.
- **Biểu đồ 4 đường NAV chồng lớp, Chỉ số Đa dạng hóa & Đo trượt giá L1/L2 thực (`src/dao_vang/portfolio/shadow_ledger.py`, `BlendedPortfolioTab.tsx`, `DikibagastDocPanel.tsx`):** Bổ sung `build_nav_comparison()` trả chuỗi `nav_curve` (A · B · C · Mix A+B+C) và `diversification_ratio` (mở khóa đủ 14 ngày trùng nhau, tuyệt đối không nội suy); bổ sung `fetch_l1_l2_execution_probe()` và bảng SQLite `blended_l1_l2_samples` tự động ghi nhận `spread_bps`, trượt giá VWAP sổ lệnh thực cho cả kích thước `$10k` và `$50k` ngay tại thời điểm mở lệnh hỗn hợp; hiển thị đồng bộ 4 ngôn ngữ kèm huy hiệu xác thực `Handoff SHA-256`.

### Changed — Chuẩn Hóa Nền Vốn Cơ Sở `$10,000 USD` Xuyên Suốt Shadow · Live · Backtest & Bộ Chuyển `$10k / $50k` Kèm Cảnh Báo Thanh Khoản L2
- **Đồng nhất nền vốn `$10,000.00 USD` ở Backend (`configs/strategies.yaml`, `challenger_v427_shadow.py`, `pump_microcap/shadow_ledger.py`, `portfolio/shadow_ledger.py`, `api_server.py`, `scanner_lane.py`):** Nâng `BASE_EQUITY` từ `100.0` lên `10,000.0` USD kèm cơ chế tự động chuyển đổi idempotent dữ liệu SQLite cũ (giữ nguyên 100% `% NAV`, `MaxDD`, lịch sử đóng lệnh, vị thế mở và chuỗi `daily_nav_series`); giữ nguyên vẹn tuyệt đối DB đóng băng SHA-256 của 12 TK `paper_oos_v1` và quy đổi tuyến tính chính xác `equity = nav × 100` ngay tại API; đồng thời vá chuẩn hóa khóa `funding_time`/`funding_rate` trong `BlendedShadowStore`.
- **Bộ chuyển quy mô vốn toàn cục `$10k | $50k` & Cảnh báo Sức chứa Thanh khoản L2 (`CapitalContext.tsx`, `CapitalTierToggle.tsx`, `Header.tsx`, 4 ngôn ngữ):** Cho phép người dùng chuyển nhanh giữa vốn chuẩn `$10,000` và chế độ tham chiếu `$50,000` đồng bộ xuyên suốt `Hỗn hợp A+B+C`, `Paper OOS (12+2)`, `Pump-Dump Shadow`, `Kiểm toán Backtest 6 năm`, `Tài liệu Nhánh C` và `Paper $10k Thực thi` — kèm cảnh báo trung thực theo độ sâu sổ lệnh L2 thực tế của từng nhánh (đặc biệt cảnh báo nghẽn thanh khoản cho Nhánh B đơn lẻ ở mức `$50k`, đồng thời giữ nguyên sổ Paper `$10k` đang chạy trên VPS).

### Added — Kiến Trúc Đa Chiến Lược Hỗn Hợp (`PortfolioMixer`), Nhánh C (`DikibagastEmaRsi1h` · Parity 100% FreqPilot) & Sổ Shadow A+B+C
- **Hợp đồng chiến lược & Sổ đăng ký dùng chung (`configs/strategies.yaml`, `src/dao_vang/strategies/`, `docs/MULTI_STRATEGY_ARCHITECTURE.md`):** Chuẩn hóa giao tiếp đa chiến lược qua `StrategyIntent` (fail-closed) và `StrategiesManifest` (`orders_allowed: false`); bổ sung 2 adapter không xâm lấn cho **Nhánh A (`fibo_short_v421`, 50%)** và **Nhánh B (`pump_microcap_v1`, 20%)**, giữ nguyên vẹn tuyệt đối 12 TK `paper_oos_v1`, Challenger `v4.0.27` và `pump_microcap/shadow_paper.sqlite3`.
- **Port Nhánh C từ FreqPilot (`src/dao_vang/strategies/dikibagast_ema_rsi_1h/`, 30%):** Chiến lược hai chiều **LONG + SHORT** trên `BTCUSDT` & `ETHUSDT` khung `1H` (`EMA 50/100 + RSI 14 + ATR 14`, SL cứng `-25%`, thoát tín hiệu EMA/RSI), cài đặt thuần NumPy (không cần TA-Lib C), vượt qua kiểm thử đối chiếu **30/30 = 100% chính xác từng cây nến** (`17/17` BTC + `13/13` ETH) so với gói đóng băng Freqtrade `2026.9` (`run_id: b9f8eb39c3`, `SHA-256: 355afab9d5`) và kiểm thử nghiêm ngặt chống lookahead.
- **Bộ trộn `PortfolioMixer` & Sổ `BlendedShadowStore` (`src/dao_vang/portfolio/`, `data_live/portfolio/blended_shadow.sqlite3`):** Định cỡ theo Risk-Budget (`1.0% NAV`), cộng gộp cùng chiều theo SL bảo thủ nhất (`capped_stack`), bù trừ ngược chiều LONG/SHORT (`net_exposure`), trần rủi ro tổng `3.0%` + trần hướng `80%` + cầu dao dừng mở mới khi DD `≥ 12%`; chạy song song **2 tài khoản Hỗn hợp (`VIP6` & `Stress`)**, **2 tài khoản đơn lẻ Nhánh C**, ghi nhận **Attribution PnL** từng chiến lược, funding settlement 8h thực tế và **Ma trận tương quan 4×4** (mở khóa khi đủ ≥ 14 ngày trùng nhau).
- **Tích hợp vận hành, API & Giao diện 4 ngôn ngữ (`daemon.py`, `api_server.py`, `scanner_lane.py`, `BlendedPortfolioTab.tsx`, `DikibagastDocPanel.tsx`):** Gắn pha portfolio vào vòng quét scanner daemon, mở 2 API chỉ đọc `/api/portfolio/snapshot` & `/api/strategies/registry`, bổ sung dòng `🔀 Hỗn hợp (A+B+C)` trong bản tin vận hành 08:00 VN gửi riêng vào `shadow_chat_id`, thêm tab **`Shadow Live → Hỗn hợp (A+B+C)`** và tài liệu kiểm toán **`Phương pháp → C · Dikibagast EMA-RSI (FreqPilot)`** đồng bộ đủ 4 ngôn ngữ (`vi/en/zh/ko`).

### Changed — Tách Bạch Xuyên Suốt 2 Nhánh (A · Fibo Short vs B · Pump-Dump) Ở Doc, Shadow Live & Thực Thi
- **Tách rạch ròi `Shadow Live` (`PumpMicrocapShadowTab.tsx`, `WorkspaceTabBar.tsx`, `translations.ts` 4 ngôn ngữ):** Đưa sổ Shadow Paper của Nhánh B lên thẳng khu vực `Shadow Live` dưới tab **`B · Pump-Dump Shadow (2 TK)`** ngay cạnh **`A · Fibo Paper OOS (12+2)`** và **`A · Đối chiếu Nhánh`**, hiển thị đầy đủ 2 tài khoản VIP6/Stress, bảng vị thế mở, lịch sử đóng lệnh và thống kê chốt chặn sinh tồn.
- **Tách bạch `Phương pháp & Kiểm toán` (`PumpMicrocapDocPanel.tsx`, `MainWorkspace.tsx`, `ModelsDocTab.tsx`):** Chia thành 3 mục ngang hàng **`A · Fibo Short (Kiểm toán 6 năm)`**, **`B · Pump-Dump ($10M–$500M)`** (tóm tắt kiểm định 3 tháng VPS `1,025` sự kiện, bộ quy tắc sinh tồn Pha 2 & bảng so sánh A vs B) và **`Kiến trúc 2 Nhánh & Thư viện`** (thay khung 3 tầng cũ bằng kiến trúc 2 nhánh độc lập, gập di sản V1–V3.1 cũ vào khung đóng/mở).
- **Làm rõ ranh giới ở `Thực thi` (`ExecutionDashboard.tsx`):** Gắn huy hiệu **`Nhánh A · Fibo Short`** trên sổ `Paper $10k` và bổ sung dải trạng thái khóa an toàn cho **Nhánh B** (`orders_allowed: false`, liên kết 1 bấm sang `B · Pump-Dump Shadow`).

### Changed — Tinh Gọn Giao Diện Theo Phong Cách Quiet Financial Terminal (4 Ngôn Ngữ)
- **Làm sạch thanh Header & sửa lỗi đè chữ (`Header.tsx`):** Gỡ nút cam `TOP TĂNG GIÁ` V3.1 (chuyển gọn vào menu `⚙️`) và nút đỏ nhấp nháy `Radar [90]` vốn đè chồng lên nhau ở màn hình laptop; bỏ cờ emoji lặp `VN VI` trên Windows; thống nhất bảng màu trầm gọn cho nút `Vị thế Theo dõi` và thanh tìm kiếm coin.
- **Thu mỏng thanh điều hướng 2 tầng & hạ tông màu (`WorkspaceTabBar.tsx`, `translations.ts`):** Đổi 4 trụ cột từ 2 dòng cao + 4 màu nền sáng chói sang 1 dòng thanh lịch với 1 tông nhấn duy nhất; bỏ pill coin bị lặp lần 2; đồng bộ tên trụ cột/tab `Thực thi` (`Paper $10k & Thực thi`) đủ 4 ngôn ngữ `vi/en/zh/ko` để khớp với trạng thái `MÔ PHỎNG` bên trong.
- **Cắt gọn Hero, tách khỏi `Paper OOS`, thoáng thẻ coin & vá đè chữ (`FiboShortWorkspace.tsx`):** Thu khối Hero `Fibo Short` (~330px → ~78px) và ẩn hoàn toàn khỏi `Paper OOS` / `Đối chiếu Nhánh` để bảng `12+2` tài khoản hiện ngay đầu màn hình; vá lỗi badge đè lên tiêu đề `Quản Trị Rủi Ro`; tối giản thẻ coin cột trái còn 1 badge trạng thái + 4 chip cổng `F1/F2/F3/H1` không bị cắt chữ; thêm `whitespace-nowrap` để cột `Đang Mở` bảng Paper OOS không bị rớt dòng.
- **Căn chỉnh đầu trang Thực thi & thu gọn nút AI (`ExecutionDashboard.tsx`, `FloatingAiAssistant.tsx`):** Gộp trạng thái `MÔ PHỎNG` + nút `Làm mới` lên góc phải cùng hàng tiêu đề, thu gọn 8 chip `v4.0.27` thành 1 dòng ngắn; chuyển nút Trợ lý AI từ bóng vàng 56px che dữ liệu sang pill trầm gọn `AI` (`h-9`).

### Changed — Tối Ưu Vận Hành VPS, Bản Tin 08:00 Hai Nhánh & Gọn Menu Legacy
- **Tự động dọn rác DuckDB trên VPS & giảm tải V3.1 cũ (`scripts/shadow_hourly_watchdog.py`, `configs/live.yaml`, `scripts/deploy_oracle_server.py`):** Bổ sung `_cleanup_stale_duckdb_copies()` vào watchdog chạy hàng giờ để tự động dọn các tệp `.live.duckdb.*.ro_copy`, `.ro_copy.tmp` và thư mục `live.duckdb.read-snapshot-*` quá hạn trong khi tuyệt đối bảo vệ `live.duckdb`, `live.duckdb.wal`, snapshot đang hoạt động và bản `.ro_copy` mới nhất; tắt `self_learning` cũ và giãn `candidate_comparison.decision_interval_minutes` từ `15` lên `60` phút để giảm tải CPU/RAM nền.
- **Gộp bản tin vận hành 08:00 VN hằng ngày cho cả 2 nhánh (`src/dao_vang/fibo_short/scanner_lane.py`):** Mở rộng `format_shadow_daily_telegram_report()` và `evaluate_and_report_shadow_health()` để báo cáo tổng hợp **Nhánh A** (`Fibo v4.0.21`, `Paper OOS 12 TK`, `Challenger v4.0.27 + G2`, `Paper $10k + L1/L2`) và **Nhánh B** (`Pump-Dump $10M–$500M Shadow Paper + PIT`), kèm dung lượng ổ đĩa trống VPS — vẫn khóa tuyệt đối chỉ gửi vào kênh riêng `shadow_chat_id`, không bao giờ gửi ra kênh công khai.
- **Thu gọn menu V3.1 cũ & đồng bộ Roadmap 2 nhánh đủ 4 ngôn ngữ (`WorkspaceTabBar.tsx`, `VersionHistoryTab.tsx`):** Ẩn các tab V3.1 ít dùng (`RANKING`, `MARKET`, `FORWARD`, và dev `BACKTEST`/`MULTISCAN`) sau nút `Mở rộng ▾ / Thu gọn ▴`, đặt `Pump-Dump ($10M–$500M)` ngay cạnh `Fibo Short` trong nhóm Tín hiệu, đồng thời nối số liệu thực tế của Nhánh B (`PIT`, vị thế mở/đóng) vào Chặng 3–4 của Roadmap.

### Added — Pha 2 Nhánh B (`Pump-Dump $10M–$500M`): Kiểm Định 3 Tháng Lịch Sử VPS & Sổ Shadow Paper Độc Lập
- **Kiểm định hồi cứu 3 tháng dữ liệu thực VPS (`artifacts/pump_microcap/historical_audit_20261202/REPORT.md`):** Phân tích `105,061` bản ghi đã chấm (`1,025` sự kiện độc lập 24h trên `236` coin giai đoạn `2026-09` → `2026-11`), cho thấy vào sớm ngây thơ có `p90 MAE = 39.7%` và kỳ vọng âm cả 3/3 tháng, trong khi lọc `taker_sell_ratio >= 0.52` cắt `p90 MAE` xuống `28.7%` và giảm một nửa tỷ lệ bị squeeze `>= +30%` (`23.5% → 9.8%`).
- **Sổ Shadow Paper độc lập (`src/dao_vang/pump_microcap/shadow_ledger.py`, `data_live/pump_microcap/shadow_paper.sqlite3`):** Chạy 2 tài khoản đối chứng (`standard_vip6` `2.5+15 bps` và `stress_regular` `5+50 bps`) với quy tắc sinh tồn khóa trước (`5% NAV`/lệnh, tối đa 4 vị thế, SL cứng `+16%`, Maker Limit TP1 `-10%` chốt 50% + kéo SL hòa vốn, TP2 `-20%` chốt 50%, hạn `48h`, cooldown `24h`, chặn `taker_buy > 0.48` & `funding < -5 bps`, cộng/trừ funding settlement thực từ `/fapi/v1/fundingRate`).
- **Hiển thị tối giản (`PumpMicrocapPanel.tsx` đủ 4 ngôn ngữ):** Bổ sung dải 2 thẻ Shadow Paper gọn ngay trên bảng `Pump-Dump ($10M–$500M)` mà không thêm tab mới.

### Added — Tách Rạch Ròi 2 Chiến Lược Độc Lập Trong 1 Repo (Pha 1 · `pump_microcap`)
- **Kiến trúc 1 Repo · 2 Module Chiến lược Độc lập:** Tách biệt hoàn toàn **Nhánh A (`Fibo Short · Top-50`)** và **Nhánh B (`Pump-Dump Micro-Cap $10M–$500M`)** về vũ trụ coin, quy tắc, dữ liệu SQLite và giao diện, đồng thời dùng chung hạ tầng Binance client, đo lường L1/L2, `PaperBroker` và hệ thống VPS.
- **Vá triệt để lỗi map nhầm Market Cap (`coinmarketcap.py`, `binance_agent_os.py`, `api_server.py`):** Bổ sung đối chiếu giá đơn vị hợp đồng Binance Futures (kể cả hệ số `1000`/`1M`, biên `[0.5x, 2.0x]`) và bỏ hành vi `max(marketCap)` mù quáng ở Binance Agent OS (nguyên nhân khiến micro-cap như `BTWUSDT` bị gắn nhầm vốn hóa `17.4B USD`); thiếu dữ liệu giữ `null`/`N/A`, không bịa số.
- **Module mới `src/dao_vang/pump_microcap/` + API `/api/pump-microcap/snapshot`:** Quét tự động các mã bơm nóng (`>= 12%/24h`, `>= $3M vol`), phân loại dải vốn hóa lưu hành `$10M–$500M` + FDV, tách OI theo **số lượng hợp đồng (`oi_qty`)**, đo `spread_bps` + độ sâu bên mua 50 bps, theo dõi nến 1H suy yếu (`h1_return_pct < 0`, `H2`) & cảnh báo Funding carry âm, và ghi lịch sử PIT sạch vào SQLite riêng (`data_live/pump_microcap/pit_snapshots.sqlite3`).
- **Giao diện tối giản (`PumpMicrocapPanel.tsx`, `MainWorkspace.tsx`, `translations.ts` 4 ngôn ngữ `vi/en/zh/ko`):** Không thêm tab mới — đổi nhãn tab `RADAR` thành **`Pump-Dump ($10M–$500M)`** hiển thị bảng dữ liệu thực PIT ngay đầu trang và thu gọn lịch sử Radar ML V3.1 cũ (`Drift CRITICAL`) vào khung đóng/mở bên dưới.

### Added — Chuẩn Hóa Từ Điển Thuật Ngữ, Tài Liệu 3 Tầng & Theo Dõi Tiến Triển Hệ Thống (`Roadmap`)
- **Từ điển Thuật ngữ 4 ngôn ngữ từ nguồn duy nhất (`frontend/src/data/glossaryData.ts`):** Bổ sung đầy đủ 22 thuật ngữ thực chiến (`Fibo Short v4.0.21`, `PIT Top-50`, `Wick p90`, `BTC ewmac 0.5x`, `Funding G2`, `KER`, `ATR Risk Sizing`, `Limit TP 50/30/20 + BE`, `L1/L2 Telemetry`, `NAV/MaxDD/Calmar`, `Paper OOS` vs `Challenger`, `SHA-256`), tìm kiếm theo từ viết tắt, lọc 4 nhóm và tích hợp ngay thành mục `6. Từ điển Thuật ngữ` trong nút `? Trợ giúp`.
- **Theo dõi mức độ hoàn thiện hệ thống (`Hệ thống → Cập nhật → Roadmap`):** Bổ sung khung 4 chặng tự động kéo số liệu thực tế từ `/api/ready`, `/api/execution/dashboard` và `/api/fibo-short/paper-oos` (số ngày quan sát, sự kiện độc lập, tuần Paper OOS, mẫu đo `L1/L2`, điều kiện còn thiếu của `Live Gate`), cập nhật đầy đủ `MILESTONES` tới `v4.0.27` với 3 trạng thái (`Hoàn thành` / `Đang chạy` / `Kế hoạch`) và sửa liên kết repo về `PeakPulse-AI`.
- **Đồng bộ tài liệu & báo cáo kiểm định:** Cập nhật hướng dẫn 3 tab chính trong `TabHelpModal`, khung Kiến trúc 3 tầng trong `ModelsDocTab`, nối 2 báo cáo PIT `2020–2025` mới nhất (`P1/P2` và `G2` năm 2023) vào `/api/research/reports`, và tạo chỉ mục [`docs/INDEX.md`](docs/INDEX.md).

### Changed — Hoàn Thiện 4 Ưu Tiên Thực Chiến (`v4.0.27+`)
- **Ưu tiên 0 — Nối dữ liệu thật `btc_weak` & PIT metadata từ Scanner (`scanner_lane.py`, `sources.py`):** Tính trực tiếp `ewmac_16_64 <= 0` trên nến đóng `BTCUSDT` (`4h`/`1d`, đồng nhất 100% chuẩn PIT `research_v407.py`), gắn vào `snapshot.json` (`btc_context` + `alpha_layers.btc_weak`) và đọc thẳng `pit_top50_rank`/`wick_p90_pct` từ `alpha_layers` để kích hoạt trọn vẹn P2.1 & P2.2 trên VPS.
- **Ưu tiên 1 — Chẩn đoán năm 2023 & Chốt chặn Chống Short-Squeeze `G2_funding_ge_0bps` (`require_nonnegative_funding: true`):** Kiểm định 6 năm PIT (`2020–2025`, Train `2020–2023` / Val `2024–2025`, không chạm `2026`) trên 4 chốt chặn đăng ký trước (`G1`–`G4`); loại `G1/G3/G4` và tích hợp `G2` (chặn Short khi `lastFundingRate < 0`, 0 tham số tự do), nâng hiệu năng 6 năm `standard_vip6` lên `+21.46% / MaxDD 5.65% / Calmar R +0.583` và lần đầu tiên đưa kịch bản `stress_regular` (50 bps trượt giá) lên dương ròng 6 năm (`+2.74%`).
- **Ưu tiên 2 — Đo lường sổ lệnh L1/L2 thời gian thực & Tùy chọn vào lệnh `limit_pullback` (`engine.py`, `paper.py`, `execution_dashboard.py`):** Ghi nhật ký `execution_microstructure` tại thời điểm quyết định lệnh (`spread_bps`, `l2_vwap_sell_price`, `l2_market_impact_bps`, `reference_to_bid_slip_bps`, `quote_latency_ms`), tổng hợp vào `/api/execution/dashboard`, đồng thời hỗ trợ chế độ vào lệnh `limit_pullback` kèm TTL (mặc định an toàn giữ `entry_order_mode: market`).
- **Ưu tiên 3 — Sổ Shadow Challenger `v4.0.27` độc lập (`challenger_v427_shadow.py`, `api_server.py`):** Theo dõi song song 2 tài khoản (`v427_def_tiered__standard_vip6` và `v427_def_tiered__stress_regular`) trong tệp SQLite riêng biệt (`challenger_v427_shadow.sqlite3`), gắn vào `/api/fibo-short/snapshot` và `/api/fibo-short/paper-oos` mà tuyệt đối không chạm tới hay khởi động lại 12 tài khoản `paper_oos_v1` đã khóa SHA-256.

### Changed — Nâng Cấp Thực Thi Paper `$10,000` & Kiểm Định P0–P2 (`v4.0.27`)
- **Định cỡ vị thế theo rủi ro ATR (`risk_based_sizing`):** Tự động giảm khối lượng trên các mã biến động cao (`ATR >= 2.3%`) để giữ đủ khoảng thở Stop-Loss `3 ATR` / Fibo `0.886` trong khi vẫn giới hạn lỗ tối đa `50 USD/lệnh`, khắc phục tình trạng bị quét SL sớm trên coin râu dài.
- **Chốt lời từng phần bằng lệnh Limit 3 chặng (`50% / 30% / 20%`) & Dời SL bảo vệ lợi nhuận (`enable_staged_tp`):** Thay cơ chế chốt 1 lệnh gần + `trailing_tp` cắt non bằng thang Limit Reduce-Only tại `TP1` (50%, tự động kéo SL về điểm hòa vốn), `TP2` (30%, tự động kéo SL về `TP1`) và `TP3` (20%) nhằm giảm trượt giá và giữ phần lợi nhuận của nhịp giảm sâu.
- **Bộ lọc thích ứng P1 + P2 đã kiểm định trên 6 năm dữ liệu PIT (`2020–2025`, `adaptive_policy_v427.py`):**
  - Ưu tiên khung **`1D`** đứng trước `4H` khi cạnh tranh suất lệnh (`prioritize_d1`).
  - Chỉ vào đúng lần xác nhận đủ chuẩn đầu tiên của mỗi sóng, chặn vào muộn sau khi bỏ lỡ suất (`first_attempt_only_wave`).
  - Tự động chuyển chế độ theo xu hướng vĩ mô BTC (`adaptive_regime_sizing`): giữ `sniper_risk` (`1.0x`) khi BTC suy yếu và siết về `elite_sniper_risk` kèm giảm một nửa rủi ro (`0.5x`) khi BTC không ở xu hướng giảm.
  - Phân tầng rủi ro theo thanh khoản & độ nhiễu râu PIT Top-50 (`tiered_pit_sizing`): giảm `0.5x` rủi ro và xếp sau hàng đợi đối với nhóm đuôi `Rank 36–50` hoặc `wick_p90 >= 2.4%`.
- **Sửa 3 lỗi đo lường & hiển thị vận hành:** Khôi phục bộ đếm tiến độ `progress.manifest_loaded` và số ngày quan sát cho tài khoản paper `fibo_short`; đồng bộ trạng thái `drift_guardian` giữa `/api/alpha-lab/summary` và `/api/alpha-lab/drift`; sửa logic đánh giá thứ tự chạm TP/SL theo thời gian trong `/api/models/comparison-matrix`.
- **An toàn vận hành:** Giữ nguyên `live_activated: false`, `live_signoff = NOT_GRANTED` và giữ liền mạch 12 tài khoản `paper_oos_v1`.

### Fixed — Dữ liệu tài khoản Live tải chậm
- Dashboard không còn hủy yêu cầu đang tải ở mỗi nhịp làm mới 10 giây; chỉ hủy khi đổi khung thời gian hoặc rời màn hình. Phản hồi chậm vẫn cập nhật số dư, biểu đồ và vị thế.
- Hiển thị trạng thái đang tải ở lần đầu thay vì báo chưa có tài khoản khi API chưa phản hồi.

### Fixed — Tách kênh Telegram vận hành Shadow/Paper OOS
- `evaluate_and_report_shadow_health()` chỉ gửi báo cáo hằng ngày tới `telegram.shadow_chat_id` (`DAO_VANG_TELEGRAM__SHADOW_CHAT_ID`), không dùng `chat_id` công khai làm dự phòng. Thiếu kênh riêng hoặc hai ID trùng nhau thì bỏ qua gửi; vẫn lưu kết quả kiểm tra sức khỏe.
- Giữ nguyên chặn research, kill switch, bật/tắt Telegram và lịch gửi; chỉ đánh dấu đã gửi sau khi Telegram xác nhận thành công.
- Luồng Fibo Short đã xác nhận vẫn dùng `chat_id`. Báo cáo Shadow/Paper OOS chứa cả lệnh chưa phát nên không phải tổng kết kèo công khai; chưa bổ sung tính năng tổng kết riêng cho các kèo đã phát.

### Added — Footer FreqPilot cho cảnh báo Telegram
- Thêm liên kết FreqPilot có UTM riêng cho cảnh báo phân phối, cảnh báo chấm điểm, tổng hợp radar và tín hiệu hai tầng `FIRED`; không thay đổi điều kiện gửi tín hiệu.
- Footer mặc định bật; đặt biến môi trường `FREQPILOT_UTM_FOOTER=0` để tắt. Cấu hình Telegram hiện vẫn chỉ nhận `vi`/`en`; hàm tạo footer có thêm bản dịch `zh`/`ko`.


### Fixed — Fibo Short v4.0.21 Downtrend Telegram Qualification & Monthly Paper OOS Rollover
- **Downtrend Sniper Telegram Qualification (`src/dao_vang/fibo_short/scanner_lane.py`, `src/dao_vang/config/settings.py`, `configs/live.yaml`, `configs/dev.yaml`)**:
  - Aligned `telegram_min_prior_pump_pct` (`0.05`) with `detector.py` `min_prior_pump_pct` (`0.05`) and restored all 4 Sniper policies (`elite_sniper_risk`, `sniper_rr1_horizon24`, `sniper_risk`, `sniper_horizon24`) so valid 4-Factor Sniper Short setups during market-wide downtrends (+8% to +29% lower-high bounces followed by >=6% impulse drops with `Impulse KER >= 0.50` and H1 structure break) are no longer suppressed as `unqualified_short`.
  - Updated `FiboStateStore.is_already_fired` so waves that initially triggered as `watch_only` (`telegram_sent == 0`) dispatch to Telegram when a subsequent H1 candle upgrades them to a qualified Sniper policy, while keeping original fired `entry_price`/`stop_loss`/`tp1..3`/`signal_time` and `outcome` strictly immutable in the shadow comparison ledger.
- **Paper OOS Monthly Universe Rollover (`scripts/fibo_research/run_paper_oos_daemon.py`)**:
  - Added graceful fallback when `OBSERVED_VIEWS.json` is absent on Linux servers so newly admitted monthly PIT Top-50 symbols (`QNTUSDT`, `AEROUSDT` in `2026-11`) warm up directly from Binance 1H klines without blocking `signal_decision` deadlines.

### Changed — Public Guest Read-Only Access & Admin Privilege Gate (`https://pulse.freqpilot.dev`)
- **2-Role Access Model (`src/dao_vang/web/api_server.py`, `frontend/src/App.tsx`, `LockScreen.tsx`, `Header.tsx`, `MainWorkspace.tsx`, `ExecutionDashboard.tsx`, `FloatingAiAssistant.tsx`)**:
  - **Public Guest (No Login Required):** Immediate read-only access to all 4 workspace pillars (`Fibo Short v4.0.21`, `Biểu đồ & Lệnh`, `Shadow Live 12 Paper OOS`, `Live Paper 10,000 USD & Binance Account Read-Only`, `Phương pháp & Kiểm toán 6 năm`, `Phiên bản & Hạ tầng`), deep-link support (`#coin=SYMBOL`), 15-second thread-safe kline response caching, and browser-local personal watchlist (`localStorage` `dao_vang_guest_tracking_watchlist_v1`) with client-side paper trade simulation.
  - **Administrator (`🔑 Admin` inline modal + signed `HttpOnly` session cookie):** Required only for AI Quant Assistant / LLM queries (`/api/ai/*`), System Configuration (`Cài đặt Hệ thống`), manual scan/watchlist mutations, Telegram dispatches, server-persisted tracking ledger, and Live execution controls (`Dừng / Bật lại / Đóng thủ công`).
### Changed — Official 2-Tier Production Deployment (`Fibo Short v4.0.21` + `V3.1 UI Radar`)
- **2-Tier Production Signal Routing (`configs/live.yaml`, `configs/dev.yaml`, `docs/PRODUCTION_DEPLOYMENT_GUIDE.md`)**:
  - Promoted **`Fibo Short v4.0.21`** (`rolling_pit_top50`, policies `elite_sniper_risk` & `sniper_rr1_horizon24`) to the **Primary Actionable Signal & Official Telegram Alert Engine**.
  - Assigned **`V3.1 Săn Đỉnh`** (`frozen_20260906_105716_bc3c369b`) to **Tier-1 Early Overheating UI Radar** (`operating_mode: shadow`, `shadow_telegram_enabled: false`) so early top-picking alerts no longer fire directly to Telegram.
  - Retained `ExecutionEngine` locked at `enabled: false, live_activated: false` while `paper_oos_v1` accumulates live forward OOS observations.
- **Production Hardening for `dao_vang.fibo_short`**:
  - Enforced `operating_mode == "research"` and `KillSwitch` blocks inside `dispatch_fibo_telegram_signal()` (double-locked in `configs/dev.yaml` with `operating_mode: research` and `fibo_trend_short.telegram_enabled: false`).
  - Wired `fibo_trend_short` cycle health into `scanner_heartbeat.json`, `inspect_heartbeat()`, and `GET/HEAD /api/ready` (`HTTP 503` with `reason: fibo_trend_short_failed` on lane failure).
  - Added thread-safe closed-candle caching (`fetch_closed_klines`) keyed by expected latest closed `H1/H4/D1` candle timestamp, cutting redundant 5-minute Binance kline REST requests by >96%.

- **Oracle Cloud (OCI) Infrastructure Cutover (`.github/workflows/deploy.yml`, `scripts/deploy_oracle_server.py`, `docs/DEPLOYMENT_ENVIRONMENT.md`)**:
  - Migrated CI/CD deployment workflow and manual deploy tooling from retired GCP (`136.110.29.208`) to **Oracle Cloud (`161.118.250.182` / `opc`, `ORACLE_SSH_KEY`, `ORACLE_HOST`, `ORACLE_USER`, `ORACLE_APP_DIR`)**.
  - Replaced hardcoded `/home/ubuntu/dao_vang` defaults across `backup_to_gdrive.sh`, `restore_from_gdrive.sh`, `install_production_cron.sh`, `prepare_runtime_permissions.sh`, and `prune_old_data.sh` with dynamic script-relative repository root resolution.
## [2.1.0] - 2026-10-16

### Added — Fibonacci Trend Short (`dao_vang.fibo_short`) & 6-Pillar Alpha Research Portal (`v4.0.0`)
- **4-Factor Orthogonal Alpha Engine (`src/dao_vang/fibo_short/`)**:
  - **Factor #1 (`L1` Macro & Prior Pump):** `Prior Pump >= 50%` (`F1A`), `pysystemtrade` multi-speed EWMAC (`8/32`, `16/64`, `32/128`) & vol-adjusted carry (`F1B`), and 5-Repo Benchmark (`KER(10) >= 0.35`, `Freqtrade squeeze <= 1.25`, `Hummingbot NATR <= 5.5%`, `VectorBT Sortino <= 0.8`) (`F1C`).
  - **Factor #2 (`L2` Impulse Quality):** `Impulse Drop >= 6%` combined with `Impulse KER >= 0.50` (`ALPHA-F2-IMPULSE-KER`) to filter out noisy overlapping drops and lock in institutional dump waves (`Mốc 4A` / `Mốc 4B`).
  - **Factor #3 (`L3` Pullback & Trigger):** H1 structural break (`Close < Low[-1]`) inside the shallow Fibonacci zone `0.236–0.786` (`ALPHA-F3-H1-BREAK-SHALLOW`) (`Mốc 5A` / `Mốc 5B`).
  - **Factor #4 (`L4` Dynamic Execution & Sizing):** Tightened structural Stop-Loss at `Fibo 0.886 + 0.25 ATR` (`ALPHA-F4A-SL0886`), Staged Exit (`40% TP1 @ Fibo 0.0 + Breakeven SL`, `30% TP2 @ Ext 1.272`, `30% TP3 @ Ext 1.618`), and Conviction Score (`0–100`) dynamic position sizing (`0.80x / 1.15x / 1.50x`) (`Mốc 6B` Toàn Diện, `Mốc 6A` Sniper Mở Rộng, `Mốc 6S` Sniper Tinh Hoa).
- **7-Year Multi-Cycle Validation (`2020–2025` IS + `2026` True Forward OOS)**:
  - Verified across 6 individual calendar years (`2020` to `2025`) and `2026` OOS (`01/2026–09/2026`).
  - `Mốc 4A` (`649` IS trades, `+2,051.5%`, `PF 2.41` + `22` OOS trades, `+98.3%`, `PF 6.60`) and `Mốc 6S` (`318` IS trades, `+807.1%`, `PF 2.09` + `11` OOS trades, `+66.6%`, `PF 7.36`) achieved **7/7 profitable calendar years (`2020–2026`)**, including the `2021` parabolic altcoin mania.
- **6-Pillar MECE Interactive Alpha Wiki (`artifacts/fibo_trend_short/fibo_alpha_research_2025.html`)**:
  - Reorganized into 6 non-overlapping pillars (`Schema v4.0.0`): (1) Executive Playbook & 3-Horizon Summary, (2) 9 Alpha Passports & Collinearity Matrix, (3) Factor Lab `F1→F4` & Visual Analogies, (4) 7-Year Cycle Analysis (`2020→2026`) & 4 Core Discoveries, (5) 14-Symbol & `H4/D1` Timeframe Anatomy, and (6) Independent AI Audit Dossier.
- **Independent AI Red-Team Audit Dossier (`artifacts/fibo_trend_short/CHATGPT_INDEPENDENT_AUDIT_DOSSIER.md`)**:
  - Complete mathematical specification, 26-parameter Degrees-of-Freedom disclosure, `0→40 bps` fee & slippage stress test (with `Break-Even Fee bps` of `162.8–202.8 bps` on 6-year IS and `472.3–551.0 bps` on 2026 OOS), and chronological portfolio concurrency & tail-risk distribution (`independent_audit_study.json`).
- **Web Dashboard & Scanner Integration**:
  - Added `FiboShortWorkspace.tsx` frontend workspace and `/api/fibo-short/*` API endpoints (`api_server.py`) plus 13 reproducible research scripts in `scripts/fibo_research/`.

### Added (Earlier Unreleased)
- `dao_vang.nostop`: no-stop-loss strategy research harness (4h panel of 116 USD-M perpetuals, causal engine with Cross liquidation, funding and liquidity-tiered costs). Train 2020–2023 / validation 2024–2025 / test 2026 enforced by SHA-256 sealed freeze and lock files; 31 locked candidates, results in `docs/NOSTOP_CANDIDATES_20261006.md`, protocol in `docs/NOSTOP_RESEARCH_PROTOCOL_20261006.md`.
- `dao_vang.nostop.shadow`: local light-weight shadow paper trading (one shared 4h feed, ~120 public kline calls per bar, deterministic replay per shadow) and a dashboard on `127.0.0.1:8890`. See `docs/NOSTOP_SHADOW.md`.

## [2.0.0-rc.2] - 2026-08-27

### Changed
- Synchronized backend, frontend, and version-history reporting on the `2.0.0-rc.2` release candidate.
- Disabled live Git updates by default and removed automatic destructive checkout recovery.
- Updated the CI frontend job to use Node 22, the lockfile cache, and `npm ci`.

### Security
- Replaced plaintext password headers, query parameters, localStorage persistence, and cookies with a short-lived signed `HttpOnly` session cookie.
- Added opt-in CORS allowlisting and baseline response security headers.
- Added login attempt throttling and fail-closed behavior when no access password is configured.

### Model contract
- The active frozen bundle remains `frozen_20260811_082824_96df7ec9` with `distribution_short_v1`, 24-hour horizon, 25 serving features, and 0.60 high-confidence / 0.45 watch thresholds.
- Bundles using `identity_v1` calibration now fail closed for alerting until a fitted calibration artifact is supplied and validated.

## [1.0.0-rc.1] - 2026-08-01

### Added
- **M1 (Raw Data Collection)**: Binance collectors for K-lines, Funding Rates, Global Accounts, and Top Accounts.
- **M2 (Data Normalization)**: DuckDB-based timeline alignment without pandas/polars.
- **M3 (Label Generation)**: Fixed-horizon, fixed-stop, and dynamic ATR labeling engine.
- **M4 (Feature Engineering)**: Price, Open Interest, Funding, and Taker features calculated via SQL.
- **M5 (Target Validation)**: Baseline rules, Logistic Regression walk-forward, calibration metrics, and leakage tests.
- **M6 (Shell Orchestration)**: CLI application using `typer` to orchestrate data, labels, features, experiments, and reports.

### Changed
- Refactored all pipelines to use pure Python + DuckDB.
- Maintained zero dependency on Pandas/Polars throughout the codebase.

### Fixed
- Fixed data leakage in target generation and timeline stitching by using deterministic `ASOF` joins and shifted metrics.
