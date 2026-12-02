# Chỉ Mục Tài Liệu — PeakPulse AI (`dao_vang`)

Tài liệu của dự án được tách rõ thành **3 nhóm** để dễ tra cứu và cập nhật theo từng phiên bản mới mà không bị lẫn với kho nghiên cứu lịch sử.

---

## 1. Tài Liệu Vận Hành & Kiến Trúc Hiện Hành (Nguồn Tham Chiếu Chính)

| Tài liệu | Vai trò | Khi nào cập nhật |
| :--- | :--- | :--- |
| [`CHANGELOG.md`](../CHANGELOG.md) | Nhật ký phát hành chính thức (hiện thị trực tiếp trên tab `Hệ thống → Cập nhật → Changelog`) | Mỗi bản phát hành / nâng cấp |
| [`docs/ARCHITECTURE.md`](./ARCHITECTURE.md) | Tổng quan kiến trúc 3 tầng (`V3.1 Radar` → `Fibo Short v4.0.21` → `Execution v4.0.27`) | Khi thay đổi kiến trúc / luồng dữ liệu |
| [`docs/MULTI_STRATEGY_ARCHITECTURE.md`](./MULTI_STRATEGY_ARCHITECTURE.md) | Đặc tả kiến trúc Nền tảng Đa Chiến Lược 4 tầng (`StrategyIntent` · `PortfolioMixer` · `Blended Shadow` · Nhánh C `DikibagastEmaRsi1h` từ FreqPilot) | Khi mở rộng chiến lược hoặc chỉnh quy tắc trộn danh mục |
| [`docs/PRODUCTION_MODEL.md`](./PRODUCTION_MODEL.md) | Hợp đồng mô hình, chốt chặn an toàn & chính sách đang bật trên production | Khi đổi model đóng băng hoặc policy |
| [`docs/PRODUCTION_DEPLOYMENT_GUIDE.md`](./PRODUCTION_DEPLOYMENT_GUIDE.md) | Quy trình triển khai lên Oracle Cloud (OCI Dokploy + Cloudflare Tunnel) | Khi đổi hạ tầng / dịch vụ Docker |
| [`docs/DEPLOYMENT_ENVIRONMENT.md`](./DEPLOYMENT_ENVIRONMENT.md) | Bản đồ máy chủ, cổng, biến môi trường & container đang chạy | Khi thay đổi hạ tầng |
| [`docs/OPERATIONS_RUNBOOK.md`](./OPERATIONS_RUNBOOK.md) | Sổ tay xử lý sự cố 24/7, kiểm tra sức khỏe và khôi phục sao lưu | Khi thêm chốt chặn / dịch vụ mới |
| [`docs/DEV_LIVE_SETUP.md`](./DEV_LIVE_SETUP.md) | Hướng dẫn thiết lập môi trường phát triển nội bộ & chạy thử an toàn | Khi đổi cấu hình dev |
| [`docs/DEVELOPER_GUIDE.md`](./DEVELOPER_GUIDE.md) | Quy ước mã nguồn, kiểm thử và cấu trúc thư mục | Khi thêm module lớn |

---

## 2. Nguồn Tài Liệu Tích Hợp Trực Tiếp Trên Giao Diện Web (`pulse.freqpilot.dev`)

- **Từ điển Thuật ngữ chuẩn (4 ngôn ngữ `vi/en/zh/ko`):** [`frontend/src/data/glossaryData.ts`](../frontend/src/data/glossaryData.ts) — nguồn duy nhất phục vụ cả `GlossaryModal` lẫn mục `6. Từ điển Thuật ngữ` trong nút `? Trợ giúp`.
- **Hướng dẫn theo Tab & Quy tắc rủi ro:** [`frontend/src/components/TabHelpModal.tsx`](../frontend/src/components/TabHelpModal.tsx).
- **Lộ trình & Mức độ hoàn thiện hệ thống (`Roadmap` 4 chặng live):** [`src/dao_vang/web/version_history.py`](../src/dao_vang/web/version_history.py) + [`frontend/src/components/VersionHistoryTab.tsx`](../frontend/src/components/VersionHistoryTab.tsx).
- **Danh mục báo cáo nghiên cứu trên web (`/api/research/reports`):**
  - Báo cáo kiểm định `v4.0.27` (`P1/P2` PIT 6 năm 2020–2025): [`artifacts/fibo_trend_short/vps_improvements_20261201/REPORT.md`](../artifacts/fibo_trend_short/vps_improvements_20261201/REPORT.md)
  - Báo cáo chẩn đoán năm 2023 & chốt chặn `G2` (`Funding ≥ 0`): [`artifacts/fibo_trend_short/year2023_diagnostic_20261201/REPORT.md`](../artifacts/fibo_trend_short/year2023_diagnostic_20261201/REPORT.md)

---

## 3. Kho Lưu Trữ Nghiên Cứu Lịch Sử (Chỉ Tham Khảo, Không Đại Diện Production)

Các tệp có hậu tố ngày tháng từ tháng `08–10/2026` trong thư mục `docs/` (ví dụ `V3_*`, `OPEN_PROFIT_*`, `ANNUAL_PROFIT_*`, `NOSTOP_*`, `ACCOUNT_*`, `GCP_RECOVERY_*`) và `docs/research/01..06*.md` là **ảnh chụp thí nghiệm lịch sử** được giữ lại để truy vết nguồn gốc quyết định, **không phản ánh hiệu năng hay cấu hình production hiện tại**.
