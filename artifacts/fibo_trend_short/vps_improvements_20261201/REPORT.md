# Báo Cáo Kiểm Định Khóa Trước Cải Tiến P1 & P2 Trên 6 Năm Lịch Sử PIT (`2020–2025`)

- **Ngày thực hiện:** `2026-12-01`
- **Tài liệu khóa:** [PROTOCOL.md](PROTOCOL.md) · [study_p1_p2.py](study_p1_p2.py) · [study_clean_combos.py](study_clean_combos.py)
- **Kết quả đầy đủ:** [RESULTS.json](RESULTS.json) · [CLEAN_COMBOS.json](CLEAN_COMBOS.json)
- **Tách tập & Chống rò rỉ:** Train `2020–2023` (4 năm) · Validation hồi cứu `2024–2025` (2 năm) · **Test `2026` khóa tuyệt đối (`0` quan sát)**. Toàn bộ baseline `sniper_risk` và `elite_sniper_risk` tái lập khớp chính xác `< 1e-6` so với `research_v4_0_21/RESULTS.json`.

---

## 1. Kết Quả Kiểm Định Độc Lập 9 Cơ Chế P1 & P2

### Kịch bản chuẩn (`standard_vip6`: 2.5 bps fee + 10 bps slippage)

| Biến thể | Train `2020–2023` (Ret / MaxDD / R / Lệnh) | Val `2024–2025` (Ret / MaxDD / R / Lệnh) | Full `2020–2025` (Ret / MaxDD / R) | Kết luận |
|---|---|---|---|---|
| `BASE_sniper_risk` | `-3.59%` / `17.45%` / `-0.052` / 633 | `+18.80%` / `7.60%` / `+1.184` / 307 | `+14.54%` / `18.05%` / `+0.127` | Baseline |
| `BASE_elite_sniper_risk` | `+9.43%` / `15.33%` / `+0.149` / 531 | `+15.31%` / `6.30%` / `+1.172` / 259 | `+26.19%` / `15.33%` / `+0.258` | Baseline |
| `P1.1a_slot_release` | `-3.55%` / `17.41%` / `-0.052` / 644 | `+18.20%` / `7.76%` / `+1.123` / 313 | `+14.00%` / `17.93%` / `+0.123` | **LOẠI** (giảm Val & Full) |
| **`P1.1b_d1_priority`** | `-3.29%` / `17.41%` / `-0.048` / 633 | `+18.80%` / `7.60%` / `+1.184` / 307 | `+14.90%` / `17.77%` / `+0.132` | **ĐẠT** (cải thiện không rủi ro) |
| `P1.1c_d1_prio_cap4h2` | `-3.57%` / `17.41%` / `-0.052` / 624 | `+17.48%` / `7.60%` / `+1.104` / 303 | `+13.28%` / `17.41%` / `+0.121` | **LOẠI** (giảm Val & Full) |
| **`P1.2_maker_limit_tp`** | `-2.81%` / `17.37%` / `-0.041` / 633 | **`+19.37%`** / `7.54%` / **`+1.228`** / 307 | **`+16.02%`** / `17.62%` / **`+0.142`** | **ĐẠT TUYỆT ĐỐI** |
| **`P1.2_maker_tp_on_elite`** | **`+10.20%`** / `15.33%` / **`+0.160`** / 531 | **`+15.74%`** / `6.24%` / **`+1.215`** / 259 | **`+27.54%`** / `15.33%` / **`+0.270`** | **ĐẠT TUYỆT ĐỐI** |
| **`P1.3_first_attempt_only`** | `-2.89%` / **`15.18%`** / `-0.048` / 599 | **`+19.03%`** / `7.79%` / `+1.168` / 290 | **`+15.58%`** / **`15.47%`** / **`+0.158`** | **ĐẠT** (cắt `2.58%` MaxDD) |
| **`P2.1a_regime_switch`** | **`+8.04%`** / `16.21%` / **`+0.120`** / 546 | `+15.97%` / **`6.22%`** / **`+1.236`** / 265 | **`+25.30%`** / `16.21%` / **`+0.236`** | **ĐẠT MẠNH** |
| **`P2.1b_regime_defensive`** | **`+5.86%`** / **`12.87%`** / **`+0.111`** / 591 | `+12.16%` / **`4.14%`** / **`+1.425`** / 297 | `+18.73%` / **`12.87%`** / **`+0.226`** | **ĐẠT MẠNH** |
| `P2.2_tiered_top35_wick` | `-7.00%` / `13.91%` / `-0.129` / 731 | **`+21.80%`** / **`4.60%`** / **`+2.251`** / 349 | `+13.27%` / `13.99%` / `+0.150` | Đạt khi ghép `P2.1b` (Val bùng nổ) |

---

## 2. Kết Quả Tổ Hợp Tinh Khiết P1 + P2 (`CLEAN_COMBOS.json`)

| Tổ hợp | Train `20–23` `vip6` (Ret/DD/R/Exp) | Val `24–25` `vip6` (Ret/DD/R/Exp) | Full `20–25` `vip6` (Ret/DD/R) | Full `20–25` `stress 50bps` (Ret/DD/R) | Số năm dương (`vip6` / `stress`) |
|---|---|---|---|---|---|
| `BASE_sniper_risk` | `-3.59%` / `17.45%` / `-0.052` / 4.9% | `+18.80%` / `7.60%` / `+1.184` / 5.6% | `+14.54%` / `18.05%` / `+0.127` | `-23.05%` / `31.54%` / `-0.136` | `4/6` · `3/6` |
| `BASE_elite_sniper_risk` | `+9.43%` / `15.33%` / `+0.149` / 4.4% | `+15.31%` / `6.30%` / `+1.172` / 4.7% | `+26.19%` / `15.33%` / `+0.258` | `-14.48%` / `26.16%` / `-0.098` | `5/6` · `3/6` |
| **`CLEAN_ELITE_P1`** *(P1.1b + P1.2 + P1.3)* | **`+8.98%` / `12.30%` / `+0.177`** / 3.9% | `+15.38%` / `6.82%` / `+1.088` / 4.3% | **`+25.74%` / `12.30%` / `+0.317`** | **`-5.68%` / `19.55%` / `-0.050`** | `5/6` · `3/6` |
| **`CLEAN_A_REGIME_SWITCH`** *(P1 + P2.1a)* | `+7.88%` / `12.72%` / `+0.150` / 4.0% | `+16.37%` / `6.77%` / `+1.163` / 4.5% | **`+25.55%` / `12.72%` / `+0.304`** | `-7.71%` / `21.34%` / `-0.062` | `5/6` · `3/6` |
| **`CLEAN_B_REGIME_DEF`** *(P1 + P2.1b)* | `+5.42%` / `10.88%` / `+0.122` / 3.1% | `+12.79%` / `3.82%` / **`+1.623`** / 3.3% | `+18.91%` / `10.88%` / `+0.269` | `-5.52%` / `16.85%` / `-0.056` | `5/6` · `3/6` |
| **`CLEAN_C_DEF_TIERED`** *(P1 + P2.1b + P2.2)* | **`+6.07%` / `7.95%` / `+0.186`** / 2.5% | **`+12.02%` / `3.32%` / `+1.758`** / 2.6% | **`+18.81%` / `8.07%` / `+0.361`** | **`-1.42%` / `10.98%` / `-0.022`** | **`5/6` · `4/6`** |

### Phân rã từng năm của `CLEAN_C_DEF_TIERED` vs Baseline (`standard_vip6` / `stress_regular`)

| Tổ hợp | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---:|---:|---:|---:|---:|---:|
| `BASE_sniper_risk` (`vip6` / `stress`) | `+3.59%` / `-1.38%` | `-2.70%` / `-12.05%` | `+5.93%` / `+0.21%` | `-9.70%` / `-15.48%` | `+9.94%` / `+2.27%` | `+8.06%` / `+2.43%` |
| `BASE_elite_sniper_risk` (`vip6` / `stress`) | `+4.58%` / `-0.69%` | `+4.59%` / `-7.88%` | `+6.52%` / `+1.00%` | `-6.08%` / `-10.93%` | `+6.62%` / `+0.14%` | `+8.15%` / `+3.77%` |
| **`CLEAN_C_DEF_TIERED` (`vip6` / `stress`)** | **`+2.72%` / `+0.02%`** | **`+3.34%` / `-0.65%`** | **`+4.20%` / `+0.42%`** | **`-4.11%` / `-5.64%`** | **`+3.78%` / `+0.24%`** | **`+7.94%` / `+4.45%`** |

---

## 3. Quyết Định Tích Hợp

- **Đạt chuẩn & đã đóng gói vào `src/dao_vang/fibo_short/adaptive_policy_v427.py` + bật opt-in cho `ExecutionEngine` (`simulation`):**
  1. `P1.1b` (`prioritize_d1: true`): ưu tiên khung `1D` trước `4H`.
  2. `P1.2` (`enable_staged_tp: true`): Reduce-Only Limit TP `50/30/20` + BE/TP1 Ratchet.
  3. `P1.3` (`first_attempt_only_wave: true`): chặn vào muộn sau lần đủ chuẩn đầu tiên của sóng bị từ chối vì trần vốn.
  4. `P2.1b` (`adaptive_regime_sizing: true`): Bear (`btc_weak=True`) → `sniper_risk` (`1.0x`), Bull/Sideway (`btc_weak=False`) → yêu cầu `elite_sniper_risk` + `0.5x` risk phòng thủ.
  5. `P2.2` (`tiered_pit_sizing: true`): giảm `0.5x` risk và xếp sau hàng đợi slot đối với mã đuôi PIT (`rank > 35` hoặc `wick_p90 >= 2.4%`).
- **Loại bỏ (không đưa vào mã nguồn):** `P1.1a` (`risk_free_slot_release`) và `P1.1c` (`max_4h_positions = 2`).
- **Bảo toàn chốt chặn an toàn:** Không chỉnh sửa `paper_oos_v1` đã khóa SHA-256, không đổi ngưỡng Telegram `fibo_trend_short`, giữ nguyên `live_activated: false` và `live_signoff = NOT_GRANTED`.
