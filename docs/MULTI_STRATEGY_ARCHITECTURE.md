# Đặc Tả Kiến Trúc Nền Tảng Đa Chiến Lược & Trộn Danh Mục Hỗn Hợp (`Multi-Strategy Portfolio Architecture`)

> **Phiên bản đặc tả:** `v1.0.0` · **Ngày lập:** `2026-12-02`  
> **Phạm vi:** PeakPulse AI (`E:/Coding/dao_vang` · `https://pulse.freqpilot.dev`) kết nối xưởng R&D FreqPilot (`E:/FreqPilot/freqpilot` · `https://freqpilot.dev`)  
> **Trạng thái:** Sẵn sàng triển khai theo 4 pha nguyên tử (Spec-Driven Development)

---

## 1. Mục Tiêu & Ranh Giới An Toàn Bất Biến

### 1.1. Mục tiêu
Tiến hóa nền tảng PeakPulse AI từ mô hình **2 nhánh chạy song song** (`Fibo Short` + `Pump-Dump`) sang **Nền tảng Đa Chiến Lược 4 Tầng (`Multi-Strategy Portfolio Platform`)**, cho phép:
1. Cắm thêm chiến lược mới (Nhánh C, D, E...) theo 1 hợp đồng plugin duy nhất (`StrategyContract` → `StrategyIntent`) mà **không cần tạo thêm bot/container riêng hay phình thanh tab giao diện**.
2. Trộn (mix) nhiều chiến lược khác tương quan (Short Altcoin + Short Micro-cap + Long/Short BTC-ETH Trend) thành **1 Danh mục Hỗn hợp (`Blended Portfolio`)** có kiểm soát xung đột cùng coin (*Netting* / *Capped Stacking*), kiểm soát rủi ro toàn cục và hạch toán đóng góp (*Strategy Attribution*).
3. Dùng **FreqPilot Studio (`freqpilot.dev`)** làm Xưởng R&D 11 bước (Lookahead, Recursive, Walk-Forward, Sensitivity 2D, đóng băng `SHA-256`) và nạp chiến lược tinh hoa sang PeakPulse thông qua **Parity Test 100%**.
4. Triển khai mẫu ngay **Nhánh C (`DikibagastEmaRsi1h`)** — chiến lược có độ bền mẫu & kiểm định OOS tốt nhất từ FreqPilot — để cân bằng vế **Long** cho 2 nhánh Short hiện có.

### 1.2. Ranh giới an toàn bất biến (Non-Negotiable Boundaries)
- **KHÔNG ĐƯỢC LÀM (Never):**
  - Không thay đổi bất kỳ quy tắc giao dịch, ngưỡng lọc hay SQLite của **Nhánh A (`Fibo Short v4.0.21` / `paper_oos_v1` 12 TK khóa SHA-256 / `challenger_v427_shadow.sqlite3`)**.
  - Không thay đổi quy tắc sinh tồn hay SQLite của **Nhánh B (`data_live/pump_microcap/shadow_paper.sqlite3`)**.
  - Không bật đặt lệnh tiền thật (`live_activated: false`, `live_signoff = NOT_GRANTED`, `orders_allowed: false` cho mọi sổ Shadow mới).
  - Không gửi báo cáo Shadow/Portfolio ra kênh Telegram công khai (`telegram.chat_id`), chỉ dùng `telegram.shadow_chat_id`.
  - Không để lọt thông tin tương lai (lookahead bias) — mọi indicator chỉ tính trên nến đã đóng.
- **LUÔN LÀM (Always):**
  - Fail-closed: thiếu dữ liệu, nến cũ quá ngưỡng, hoặc sai cấu hình → bỏ qua tín hiệu, không dùng giá trị mặc định.
  - Mọi chiến lược port từ FreqPilot phải qua **Parity Test** bằng `pytest` trước khi bật `enabled: true` trong `configs/strategies.yaml`.
  - Đồng bộ đủ 4 ngôn ngữ (`vi`, `en`, `zh`, `ko`) cho mọi thay đổi giao diện.

---

## 2. Kiến Trúc Tổng Thể 4 Tầng

```mermaid
flowchart TD
    L1["Tầng 1 · Shared Data & PIT Core<br/>Binance Futures OHLCV · Funding 8h · OI Qty · L1/L2 Depth · Price-Verified MCap · BTC Regime"]
    
    subgraph L2["Tầng 2 · Strategy Plugins (src/dao_vang/strategies/)"]
        SA["Nhánh A · fibo_short_v421<br/>PIT Top-50 · Short · H4/D1→H1"]
        SB["Nhánh B · pump_microcap_v1<br/>$10M–$500M · Short · 1H Weakness"]
        SC["Nhánh C · dikibagast_ema_rsi_1h<br/>BTC/ETH · Long+Short · 1H Trend<br/>(Port từ FreqPilot SHA-256)"]
    end

    L3["Tầng 3 · Portfolio Mixer & Risk Overlay (src/dao_vang/portfolio/)<br/>Risk Budget Weighting → Same-Symbol Netting/Cap → Portfolio Guard → Attribution"]

    subgraph L4["Tầng 4 · Shadow & Execution Runtime"]
        SH["Blended Shadow OOS Ledger<br/>blended_shadow.sqlite3 (VIP6 + Stress)<br/>+ Ma trận Tương quan A/B/C"]
        EX["Unified Execution Engine<br/>Paper $10k (Live Locked)"]
    end

    L1 --> SA & SB & SC
    SA -->|"StrategyIntent"| L3
    SB -->|"StrategyIntent"| L3
    SC -->|"StrategyIntent"| L3
    L3 -->|"PortfolioDecision"| SH
    L3 -.->|"Giai đoạn sau khi đạt OOS"| EX
```

---

## 3. Cấu Trúc Thư Mục & Lệnh Kiểm Định

### 3.1. Cấu trúc mã nguồn mở rộng (giữ nguyên toàn bộ module cũ)
```text
configs/
  strategies.yaml                        # Sổ đăng ký chiến lược & tỷ trọng Portfolio Mixer

src/dao_vang/
  fibo_short/                            # (Giữ nguyên 100% — Nhánh A gốc)
  pump_microcap/                         # (Giữ nguyên 100% — Nhánh B gốc)
  strategies/                            # MỚI — Lớp Plugin chuẩn hóa
    __init__.py
    base.py                              # StrategyIntent, StrategyExitIntent, StrategyContract
    registry.py                          # Nạp configs/strategies.yaml & quản lý plugin
    adapters/
      fibo_short_adapter.py              # Bọc snapshot Nhánh A -> list[StrategyIntent]
      pump_microcap_adapter.py           # Bọc snapshot Nhánh B -> list[StrategyIntent]
    dikibagast_ema_rsi_1h/               # MỚI — Nhánh C port chuẩn từ FreqPilot
      __init__.py
      indicators.py                      # SMA-seeded EMA + Wilder RMA RSI/ATR (khớp TA-Lib 100%)
      strategy.py                        # DikibagastEmaRsi1hStrategy (StrategyContract)
  portfolio/                             # MỚI — Bộ Trộn Danh Mục Hỗn Hợp
    __init__.py
    models.py                            # PortfolioConfig, ApprovedAllocation, ConflictRecord
    mixer.py                             # Weighting, Netting, Capped Stacking, Risk Guards
    shadow_ledger.py                     # BlendedShadowStore (VIP6 + Stress + Attribution + Correlation)
    service.py                           # Điều phối 1 chu kỳ chạy Blended Portfolio

tests/
  unit/strategies/
    test_strategy_contract.py            # Kiểm tra fail-closed validation của StrategyIntent
    test_dikibagast_parity.py            # Parity Test 100% khớp FreqPilot TA-Lib & trade log
  unit/portfolio/
    test_portfolio_mixer.py              # Kiểm tra Netting, Capped Stacking, Risk Caps, Circuit Breaker
    test_blended_shadow_ledger.py        # Kiểm tra hạch toán Attribution & Correlation Matrix
```

### 3.2. Bộ lệnh kiểm định bắt buộc
```powershell
$env:PYTHONIOENCODING="utf-8"
.venv\Scripts\ruff.exe check src/dao_vang/strategies src/dao_vang/portfolio tests/unit/strategies tests/unit/portfolio
.venv\Scripts\python.exe -m pytest tests/unit/strategies tests/unit/portfolio tests/unit/fibo_short/test_fibo_short.py tests/unit/pump_microcap tests/qa/test_live_release_contract.py -q
npm --prefix frontend run build
npm --prefix frontend run check:bundle
```

---

## 4. Hợp Đồng Dữ Liệu Cốt Lõi (`src/dao_vang/strategies/base.py`)

Mọi chiến lược — bất kể là rule-based, ML, hay port từ FreqPilot — **chỉ giao tiếp với phần còn lại của hệ thống qua `StrategyIntent`**.

```python
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol

Side = Literal["LONG", "SHORT"]
ActionType = Literal["ENTER", "EXIT"]
ExitMode = Literal["price_ladder", "signal_exit"]


@dataclass(frozen=True)
class TakeProfitLeg:
    price: float
    fraction: float  # Tổng các leg <= 1.0 (vd: 0.50, 0.30, 0.20)
    ratchet_sl_to: float | None = None  # Giá dời SL sau khi khớp leg này


@dataclass(frozen=True)
class StrategyIntent:
    """Đơn vị tín hiệu chuẩn hóa duy nhất từ mọi Strategy Plugin gửi vào PortfolioMixer."""

    intent_id: str                  # Khóa chống trùng lặp (vd: f"{strategy_id}|{symbol}|{side}|{bar_ts}")
    strategy_id: str                # Định danh trong configs/strategies.yaml
    symbol: str                     # Cặp Binance Futures USDT-M (vd: "BTCUSDT")
    side: Side                      # "LONG" hoặc "SHORT"
    action: ActionType              # "ENTER" hoặc "EXIT"
    signal_time_utc: datetime       # Thời điểm đóng nến sinh tín hiệu (bắt buộc UTC, strictly causal)
    reference_price: float          # Giá tham chiếu tại thời điểm đóng nến
    conviction: float               # Điểm tin cậy chuẩn hóa trong [0.0, 1.0] (dùng làm trọng số tương đối)
    stop_loss: float | None         # Bắt buộc > 0 với action="ENTER" (fail-closed nếu thiếu)
    exit_mode: ExitMode             # "price_ladder" (Fibo/Pump) hoặc "signal_exit" (Dikibagast)
    tp_legs: tuple[TakeProfitLeg, ...] = ()
    horizon_hours: int | None = None
    suggested_risk_pct: float = 0.5 # % NAV rủi ro đề xuất nếu đánh đơn lẻ (trước khi nhân weight)
    max_notional_pct: float = 20.0  # Trần notional % NAV của riêng chiến lược
    timeframe: str = "1h"
    provenance_sha256: str = ""     # Mã băm phiên bản quy tắc / gói FreqPilot
    metadata: dict[str, Any] = field(default_factory=dict)


class StrategyContract(Protocol):
    strategy_id: str
    version: str
    provenance_sha256: str

    def evaluate(self, *, now_utc: datetime, context: dict[str, Any]) -> list[StrategyIntent]:
        """Sinh danh sách StrategyIntent theo kỷ luật PIT; fail-closed khi thiếu dữ liệu."""
        ...
```

### Quy tắc kiểm tra Fail-Closed (`validate_intent`)
1. `reference_price > 0` và hữu hạn (`math.isfinite`).
2. `0.0 < conviction <= 1.0`.
3. Với `action == "ENTER"`:
   - Bắt buộc có `stop_loss > 0`.
   - Nếu `side == "LONG"` thì `stop_loss < reference_price`; nếu `side == "SHORT"` thì `stop_loss > reference_price`.
   - Nếu `exit_mode == "price_ladder"` thì tổng `leg.fraction` trong `(0, 1.0001]` và giá TP phải thuận chiều (`tp < entry` cho Short, `tp > entry` cho Long).
4. `signal_time_utc` phải có timezone UTC và độ trễ `(now_utc - signal_time_utc)` không vượt quá `max_signal_age_sec` cấu hình cho từng khung thời gian.

---

## 5. Sổ Đăng Ký Chiến Lược (`configs/strategies.yaml`)

```yaml
version: "1.0"
portfolio:
  base_equity: 100.0
  orders_allowed: false                    # Khóa an toàn tuyệt đối cho Blended Shadow
  portfolio_risk_budget_pct: 1.0           # Tổng ngân sách rủi ro chuẩn hóa cho mỗi chu kỳ
  max_single_symbol_risk_pct: 0.75         # Trần rủi ro SL trên cùng 1 mã (sau khi gộp nhiều nhánh)
  max_single_symbol_notional_pct: 25.0     # Trần notional trên cùng 1 mã
  max_portfolio_stop_risk_pct: 3.0         # Trần tổng rủi ro SL toàn bộ vị thế đang mở
  max_open_positions: 8                    # Tổng số vị thế tối đa toàn danh mục hỗn hợp
  max_net_short_notional_pct: 80.0         # Trần lệch hướng Short ròng
  max_net_long_notional_pct: 80.0          # Trần lệch hướng Long ròng
  conflict_policy: "net_exposure"          # "net_exposure" | "highest_conviction" | "stand_aside"
  min_net_conviction: 0.15                 # Nếu sau trừ ròng quá nhỏ -> đứng ngoài (tránh tốn phí)
  drawdown_pause_pct: 12.0                 # Tạm dừng mở mới nếu Blended NAV giảm >= 12% từ đỉnh
  diversification_multiplier: 1.0          # Bảo thủ 1.0 ở Pha 1 (tăng sau khi có >= 60 ngày correlation thực)

strategies:
  fibo_short_v421:
    display_name: "Nhánh A · Fibo Short (Top-50)"
    track_code: "A"
    enabled: true
    mode: "shadow_blended"
    sides: ["SHORT"]
    universe: "rolling_pit_top50"
    weight: 0.50
    risk_per_trade_pct: 0.50
    max_positions: 4
    source: "dao_vang.fibo_short"
    provenance_sha256: "3b394d2dc14e001a"

  pump_microcap_v1:
    display_name: "Nhánh B · Pump-Dump ($10M–$500M)"
    track_code: "B"
    enabled: true
    mode: "shadow_blended"
    sides: ["SHORT"]
    universe: "microcap_10m_500m"
    weight: 0.20
    risk_per_trade_pct: 0.40
    max_positions: 3
    source: "dao_vang.pump_microcap"
    provenance_sha256: "pump_microcap_shadow_v1"

  dikibagast_ema_rsi_1h:
    display_name: "Nhánh C · Dikibagast EMA-RSI 1H (BTC/ETH)"
    track_code: "C"
    enabled: true
    mode: "shadow_blended"
    sides: ["LONG", "SHORT"]
    universe: ["BTCUSDT", "ETHUSDT"]
    weight: 0.30
    risk_per_trade_pct: 0.50
    max_positions: 2
    source: "freqpilot:DikibagastEmaRsi1h"
    provenance_sha256: "355afab9d5"         # Gói FreqPilot 10k run_id=b9f8eb39c3
```

---

## 6. Bộ Trộn Danh Mục & Quản Trị Rủi Ro (`src/dao_vang/portfolio/`)

### 6.1. Pipeline xử lý mỗi chu kỳ (`PortfolioMixer.mix`)
1. **Lọc hợp lệ (Fail-Closed):** Chạy `validate_intent()` trên mọi `StrategyIntent`; loại bỏ mọi intent hỏng và ghi lý do vào `rejected_counts`.
2. **Xử lý `EXIT` trước `ENTER`:** Nếu chiến lược nào phát `action="EXIT"` (như `DikibagastEmaRsi1h` khi `EMA50 < EMA100` hoặc `RSI >= 80`), giải phóng phần đóng góp (*attribution leg*) của đúng chiến lược đó trên vị thế mở trước khi xét lệnh mới.
3. **Tính quy mô mục tiêu theo trọng số (Risk-Budgeted Sizing):**
   - Với mỗi `ENTER` intent của chiến lược $i$:
     $$\text{stop\_dist} = \frac{|\text{entry} - \text{sl}|}{\text{entry}}, \quad \text{alloc\_risk}_i = w_i \times \text{IDM} \times \text{risk\_per\_trade\_pct}_i$$
     $$\text{notional\_pct}_i = \min\left(\frac{\text{alloc\_risk}_i}{\text{stop\_dist}}, \; w_i \times \text{max\_notional\_pct}_i\right)$$
4. **Giải quyết xung đột cùng mã (`resolve_symbol_conflicts`):**
   - Gom tất cả intent `ENTER` theo `symbol`.
   - **Trường hợp 1 — Cùng chiều (vd: Nhánh A và Nhánh C cùng `SHORT` `ETHUSDT`):**
     - Cộng tổng `alloc_risk` và `notional_pct`, cắt trần tại `max_single_symbol_risk_pct` (`0.75% NAV`) và `max_single_symbol_notional_pct` (`25% NAV`).
     - Chọn `stop_loss` bảo thủ nhất (gần giá vào nhất) để không vượt trần rủi ro.
     - Ghi nhận danh sách `attributions = [(strategy_id, share_pct), ...]` để chia PnL chính xác khi đóng lệnh.
   - **Trường hợp 2 — Ngược chiều (vd: Nhánh A `SHORT` `ETHUSDT` vs Nhánh C `LONG` `ETHUSDT`):**
     - Tính **rủi ro ròng có dấu**: $R_{\text{net}} = \sum R_{\text{LONG}} - \sum R_{\text{SHORT}}$.
     - Nếu $|R_{\text{net}}| < \text{min\_net\_conviction} \times 0.5\%$ → **ĐỨNG NGOÀI** (ghi log `netted_to_flat`, tiết kiệm 100% phí + trượt giá 2 đầu).
     - Ngược lại mở vị thế duy nhất theo chiều thắng thế với quy mô đúng bằng $|R_{\text{net}}|$.
5. **Áp 4 chốt chặn cấp Danh mục:**
   - Kiểm tra **Cầu dao Drawdown** (`current_dd_pct >= drawdown_pause_pct` → chặn toàn bộ `ENTER`, vẫn cho phép `EXIT`).
   - Kiểm tra **Tổng vị thế mở** (`<= max_open_positions`) và **Trần riêng từng chiến lược** (`<= strategy.max_positions`).
   - Kiểm tra **Tổng rủi ro SL mở** (`sum(open_stop_risk) + new_risk <= max_portfolio_stop_risk_pct`).
   - Kiểm tra **Trần lệch hướng ròng** (`net_short_notional <= 80%`, `net_long_notional <= 80%`).

### 6.2. Sổ Shadow Danh Mục Hỗn Hợp (`blended_shadow.sqlite3`)
- Chạy song song **2 kịch bản chi phí thực tế**:
  - `blended_vip6`: `2.5 bps` taker fee + `10 bps` slippage (`2.0 bps` / `0` slip cho Maker TP) + Funding 8h thực.
  - `blended_stress`: `5.0 bps` taker fee + `50 bps` slippage + Funding 8h thực.
- Lưu 3 bảng SQLite cốt lõi:
  1. `blended_state`: NAV, Peak, MaxDD, vị thế đang mở (kèm `attributions` theo từng `strategy_id`), lịch sử lệnh đóng.
  2. `daily_nav_series`: Chuỗi lợi nhuận ngày của **Danh mục Hỗn hợp** và từng chiến lược thành phần (`A`, `B`, `C`) để tính **Ma trận Tương quan (Pearson Correlation Matrix)** trực tiếp trên UI.
  3. `conflict_log`: Nhật ký các lần gộp (*stacked*) hoặc triệt tiêu (*netted*) giữa các nhánh.

---

## 7. Đặc Tả Chiến Lược C Được Chọn Từ FreqPilot: `DikibagastEmaRsi1h`

### 7.1. Cơ sở định lượng chọn `DikibagastEmaRsi1h` (vượt qua 14 ứng viên khác)
Từ bảng kiểm toán chuẩn vốn `10.000 USDT` trên Freqtrade `2026.9` tại [`E:/FreqPilot/freqpilot/docs/SCANNED-STRATEGIES-TRIAL.md`](file:///E:/FreqPilot/freqpilot/docs/SCANNED-STRATEGIES-TRIAL.md):

| Tiêu chí thẩm định | `DikibagastEmaRsi1h` **(ĐƯỢC CHỌN — Nhánh C)** | `TarsisVolTargetSma501h` *(Dự bị — Nhánh D)* | `RocketHunterSma501h` |
| :--- | :--- | :--- | :--- |
| Gói đóng băng `10k` (`run_id` / `SHA-256`) | `b9f8eb39c3` (`355afab9d5`) | `f29c4c1d9a` (`d3a223a86a`) | `fd368e3110` (`a97bd2aa06`) |
| Số lệnh (6,7 tháng `5m`) | **`30` lệnh** *(đạt ngưỡng mẫu tối thiểu)* | `8` lệnh *(mẫu còn nhỏ)* | `8` lệnh *(mẫu còn nhỏ)* |
| Lợi nhuận ròng / MaxDD / PF | **`+4,79%` / `0,86%` / `PF 3,69`** | `+6,48%` / `0,51%` / `PF 13,49` | `+7,21%` / `0,51%` / `PF 14,90` |
| Độ nhạy 2D (`3×3`) | **`9/9` ô dương** (`+279,89 → +497,65 USDT`) | `9/9` ô dương | Chưa chạy 2D |
| Walk-Forward & Sealed Holdout | **Baseline `+94,44 USDT` (`PF 3,29`) thắng áp đảo Hyperopt (`-50,85`)** | Baseline `+9,50 USDT` (`2` lệnh) | — |
| Lookahead / Recursive | `has_bias=false` / `ok` | `has_bias=false` / `ok` | `has_bias=false` / `ok` |
| **Giá trị ghép danh mục với A & B** | **Rất cao:** Giao dịch **2 chiều Long + Short** trên **BTC & ETH (`1h`)** — bổ sung vế **Long** & tài sản vốn hóa lớn để giảm tương quan với 2 nhánh Short Altcoin/Micro-cap. | Trung bình-Cao (chỉ Long `1d`, tần suất rất thưa). | Tần suất quá thưa. |

### 7.2. Công thức chính xác 100% từ mã nguồn gốc (`DikibagastEmaRsi1h.py`)
Nguồn tham chiếu: [`E:/FreqPilot/freqpilot/work/msi-backup-20261028/strategies/DikibagastEmaRsi1h.py`](file:///E:/FreqPilot/freqpilot/work/msi-backup-20261028/strategies/DikibagastEmaRsi1h.py) (Baseline không tối ưu):
- **Khung thời gian:** `1h` (nến đã đóng), `startup_candle_count >= 125`, cặp `BTCUSDT` & `ETHUSDT`.
- **Tham số cố định (Baseline đã thắng Holdout):**
  - `ema_short = 50`, `ema_long = 100`, `slope_lookback = 21`
  - `atr_period = 14`, `rsi_period = 14`, `sep_mult = 2.0`
  - `rsi_entry_offset = 10` (`60` / `40`), `rsi_exit_offset = 30` (`80` / `20`)
  - `hard_stoploss_pct = 0.25` (`-25%` theo gốc; khi đưa vào `PortfolioMixer`, quy mô vị thế tự động co theo `alloc_risk / 0.25` hoặc dùng ATR stop quy đổi tương đương — giữ nguyên `-25%` trong **Parity Test** để khớp 100% với FreqPilot).
- **Yêu cầu khớp toán học với TA-Lib (không cần cài C-library TA-Lib):**
  - `EMA(period)`: Khởi tạo phần tử đầu tiên tại chỉ số `period - 1` bằng `SMA(close[:period])`, sau đó lặp $\text{EMA}_t = \alpha \cdot C_t + (1 - \alpha) \cdot \text{EMA}_{t-1}$ với $\alpha = \frac{2}{\text{period} + 1}$.
  - `ATR(14)` & `RSI(14)`: Dùng **Wilder's RMA** ($\alpha = \frac{1}{14}$), khởi tạo bằng `SMA` trên 14 mẫu đầu tiên.
- **Điều kiện sinh `StrategyIntent` tại nến đóng gần nhất $t$ (`volume_t > 0`):**
  - `slope = ema_long[t] - ema_long[t - 21]`
  - `sep = abs(ema_short[t] - ema_long[t]) >= 2.0 * atr14[t]`
  - **`ENTER` `LONG`:** `ema_short > ema_long` AND `slope > 0` AND `sep` AND `60 < rsi14 < 80`
  - **`ENTER` `SHORT`:** `ema_short < ema_long` AND `slope < 0` AND `sep` AND `20 < rsi14 < 40`
  - **`EXIT` `LONG`:** `ema_short < ema_long` OR `rsi14 >= 80`
  - **`EXIT` `SHORT`:** `ema_short > ema_long` OR `rsi14 <= 20`

### 7.3. Quy trình Parity Test 100% (`tests/unit/strategies/test_dikibagast_parity.py`)
1. Tạo fixture chuẩn (hoặc đọc trực tiếp chuỗi OHLCV `1h` của `BTCUSDT`/`ETHUSDT` từ kho dữ liệu FreqPilot) kèm vector tham chiếu sinh bởi `DikibagastEmaRsi1h` gốc.
2. Kiểm tra sai số chỉ báo: `max(|ema50_ours - ema50_talib|) < 1e-8`, tương tự cho `ema100`, `rsi14`, `atr14`.
3. Kiểm tra khớp tín hiệu: tập hợp timestamp `(enter_long, enter_short, exit_long, exit_short)` phải **trùng khớp 100% (0 tín hiệu thừa, 0 tín hiệu thiếu)**.
4. Kiểm tra tính nhân quả (No Lookahead): cắt chuỗi tại nến $t$ rồi chạy lại → giá trị tại $t$ không được thay đổi dù dữ liệu sau $t$ biến động bất kỳ.

---

## 8. Thiết Kế API & Giao Diện (Không Phình Tab)

### 8.1. API Backend mới (read-only)
- `GET /api/portfolio/snapshot`: Trả về trạng thái `BlendedShadowStore` (`blended_vip6`, `blended_stress`), vị thế đang mở kèm `attributions`, lịch sử xung đột (`conflict_log`), đóng góp từng nhánh (`A`, `B`, `C`), và `correlation_matrix` (3×3).
- `GET /api/strategies/registry`: Trả về cấu hình `configs/strategies.yaml` đã chuẩn hóa (trạng thái, tỷ trọng `weight`, chế độ `mode`, `provenance_sha256`).

### 8.2. Nâng cấp Giao diện (giữ đúng 4 trụ cột hiện tại, đủ 4 ngôn ngữ `vi/en/zh/ko`)
- **`Shadow Live`:** Thêm tab **`Hỗn hợp (A+B+C)`** đặt làm tổng quan đầu tiên (cạnh `A · Fibo Paper OOS`, `A · Đối chiếu Nhánh`, `B · Pump-Dump Shadow`):
  - 2 thẻ `Blended VIP6` & `Blended Stress` đối chiếu trực tiếp với từng nhánh chạy lẻ.
  - Bảng vị thế đang mở có cột **Nguồn chiến lược (`Attribution`: A / B / C)** và nhật ký **Xung đột đã xử lý (Netted / Capped)**.
  - Bảng **Ma trận Tương quan 3×3 (`A × B × C`)** (hiện `Chờ đủ ≥ 14 ngày` khi mới khởi chạy, không bịa số).
- **`Phương pháp & Kiểm toán`:** Bổ sung mục **`C · Dikibagast EMA-RSI (FreqPilot)`** ngang hàng với Nhánh A và Nhánh B (hiển thị bằng chứng 30 lệnh, 9/9 độ nhạy 2D, Holdout +94,44 USDT và mã `SHA-256`).
- **Bản tin 08:00 VN (`shadow_chat_id`):** Thêm 1 dòng tóm tắt `🔀 Danh mục Hỗn hợp (A+B+C): VIP6 / Stress · Mở / Đóng · Netted`.

---

## 9. Kế Hoạch Triển Khai 4 Pha Nguyên Tử & Tiêu Chí Nghiệm Thu

| Pha | Phạm vi triển khai | File chính | Tiêu chí nghiệm thu (`Acceptance Criteria`) |
| :--- | :--- | :--- | :--- |
| **Pha 1 · Core Contract & Registry** | Dựng `StrategyIntent`, `StrategyContract`, `StrategyRegistry`, `configs/strategies.yaml`, và 2 adapter mỏng cho Nhánh A & B (không đụng logic gốc). | `src/dao_vang/strategies/base.py`, `registry.py`, `adapters/*.py`, `configs/strategies.yaml` | `pytest tests/unit/strategies/test_strategy_contract.py` pass 100%; `tests/qa/test_live_release_contract.py` & `fibo_short` / `pump_microcap` không đổi hành vi. |
| **Pha 2 · Nhánh C (`DikibagastEmaRsi1h`) + Parity Test** | Implement `EMA/RSI/ATR` khớp TA-Lib và plugin `DikibagastEmaRsi1hStrategy` + bài kiểm định Parity & No-Lookahead. | `src/dao_vang/strategies/dikibagast_ema_rsi_1h/*`, `tests/unit/strategies/test_dikibagast_parity.py` | Sai số indicator `< 1e-8`; khớp 100% tín hiệu Long/Short/Exit; vượt qua test chống lookahead. |
| **Pha 3 · Portfolio Mixer, Blended Shadow & API** | Dựng `PortfolioMixer` (Weighting, Netting, Capped Stacking, 4 Risk Guards), `BlendedShadowStore`, nối vào chu kỳ scanner + `/api/portfolio/snapshot` + 1 dòng trong digest 08:00. | `src/dao_vang/portfolio/*`, `src/dao_vang/web/api_server.py`, `scanner_lane.py`, `tests/unit/portfolio/*` | Pass 100% unit test cho Netting, Capped Stacking, Drawdown Pause, Attribution, Correlation; `orders_allowed: false` được khóa cứng. |
| **Pha 4 · UI Hỗn Hợp (4 Ngôn Ngữ) & Triển Khai VPS** | Tạo `BlendedPortfolioTab.tsx` trong `Shadow Live`, bổ sung doc Nhánh C trong `Phương pháp`, đồng bộ `vi/en/zh/ko`, build + triển khai Oracle VPS + kiểm chứng trực tuyến. | `frontend/src/components/BlendedPortfolioTab.tsx`, `WorkspaceTabBar.tsx`, `MainWorkspace.tsx`, `translations.ts` | `npm --prefix frontend run build` & `check:bundle` pass `0` lỗi; `pulse.freqpilot.dev` live xanh, `zombies=0`, xác minh ảnh chụp trên trình duyệt. |
