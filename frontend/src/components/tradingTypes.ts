import type { Language } from '../i18n/translations';

export type Trade = {
  id: string; symbol: string; status: string; created_at: string; closed_at?: string;
  entry_price?: number; remaining_qty?: number; filled_qty?: number; target: number;
  tp_price?: number; funding?: number; entry_fee?: number; exit_fee?: number;
  net_pnl?: number; unrealized?: number | null; mark_price?: number | null;
  liquidation_price?: number | null; entry_id?: string; tp_id?: string;
  tp_status?: string; last_reconciled_at?: string;
  signal?: { event_id?: string; manifest_id?: string };
};
export type TradingSnapshot = {
  read_only?: boolean; connection_error?: string;
  account_mode?: { hedge?: boolean; multi_assets?: boolean };
  income_health?: { healthy?: boolean; error?: string };
  open_orders?: { orderId: number; symbol: string; side: string; type: string; price: string; origQty: string; executedQty: string; status: string }[];
  environment: 'simulation' | 'demo' | 'live'; enabled: boolean; healthy: boolean;
  account_fresh: boolean; account_age_seconds: number | null; generated_at: string;
  config: {
    max_positions: number;
    capital?: number;
    margin?: number;
    max_position_usd?: number;
    leverage?: number;
    margin_type?: string;
    stop_loss?: boolean;
    sl_max_loss?: number;
    signal_source?: string;
    execution_policy_version?: string;
    risk_based_sizing?: boolean;
    enable_staged_tp?: boolean;
    prioritize_d1?: boolean;
    first_attempt_only_wave?: boolean;
    adaptive_regime_sizing?: boolean;
    tiered_pit_sizing?: boolean;
    require_nonnegative_funding?: boolean;
    entry_order_mode?: string;
  };
  microstructure_summary?: {
    samples: number;
    median_spread_bps: number | null;
    median_l2_impact_bps: number | null;
    p95_l2_impact_bps: number | null;
    median_ref_to_bid_slip_bps: number | null;
    median_quote_latency_ms: number | null;
    limit_entries_attempted: number;
    limit_entries_expired: number;
  }; account: {
    equity: number; wallet: number; available: number; unrealized: number;
    peak: number; drawdown: number; at: string; maintenance_margin?: number;
  } | null;
  pause: { paused?: boolean; reason?: string }; trades: Trade[]; manifest_id: string | null;
  live_gate: { eligible: boolean; reasons: string[] }; source_health: { healthy?: boolean };
  equity_curve: { at: string; equity: number | null; drawdown: number | null }[];
  totals: { recorded_fees: number | null; recorded_funding: number | null; closed_count: number;
    wins: number; closed_net_pnl: number | null; equity_change: number | null; observed_since: string | null };
  progress: { manifest_loaded: boolean; observed_days: number; independent_events: number;
    time_windows: number; required_days: number; required_events: number; required_windows: number };
  setup: { credentials_present: boolean; manifest_loaded: boolean; worker_enabled: boolean; account_observed: boolean };
  activity: { seq: number; at: string; kind: string; reason?: string }[];
  commands: { id: string; at: string; action: string; status: string }[];
  recent_signals: { event_id: string; symbol: string; at: string; eligible: boolean; decision: string; reasons: string[] }[];
  trade_history_truncated: boolean;
  unmanaged_positions: { symbol: string; quantity: number | null; unrealized: number | null; mark_price: number | null; entry_price?: number | null; side?: string; margin_asset?: string }[];
};

const messages: Record<string, Record<Language, string>> = {
  "user_paused": { vi: "Bạn đã dừng mở lệnh mới", en: "You paused new entries", zh: "您已暂停新开仓", ko: "신규 진입을 일시정지했습니다" },
  "drawdown_20_percent": { vi: "Tài sản giảm 20% từ đỉnh", en: "Equity fell 20% from its peak", zh: "权益较峰值下跌 20%", ko: "자산이 고점 대비 20% 하락했습니다" },
  "live_gate_failed": { vi: "Chưa đạt điều kiện tiền thật", en: "Live trading criteria were not met", zh: "未达到实盘交易条件", ko: "실거래 조건 미충족" },
  "live_not_activated": { vi: "Chưa kích hoạt tiền thật", en: "Live trading is inactive", zh: "实盘交易未启用", ko: "실거래 비활성" },
  "evidence_required": { vi: "Chưa có báo cáo nghiệm thu", en: "Validation report missing", zh: "缺少验收报告", ko: "검증 보고서 없음" },
  "pinned_evidence_required": { vi: "Thiếu báo cáo đã xác minh", en: "Verified report missing", zh: "缺少已验证的报告", ko: "확인된 보고서 없음" },
  "financial_evidence_unverified": { vi: "Chưa xác minh kết quả sau chi phí", en: "Net results unverified", zh: "扣除成本后的结果未经验证", ko: "비용 차감 후 결과 미확인" },
  "source_unverified": { vi: "Chưa xác minh nguồn dữ liệu", en: "Data source unverified", zh: "数据来源未经验证", ko: "데이터 출처 미확인" },
  "forward_period_too_short": { vi: "Chưa đủ 28 ngày quan sát", en: "Fewer than 28 observation days", zh: "观察不足 28 天", ko: "관찰 기간 28일 미만" },
  "independent_events_insufficient": { vi: "Chưa đủ 100 sự kiện độc lập", en: "Fewer than 100 independent events", zh: "独立事件不足 100 个", ko: "독립 이벤트 100건 미만" },
  "positive_lower_confidence_bound_required": { vi: "Chưa chứng minh lợi thế với độ tin cậy 95%", en: "Edge unproven at 95% confidence", zh: "未能在 95% 置信水平证明优势", ko: "95% 신뢰 수준에서 우위 미입증" },
  "net_equity_not_positive": { vi: "Tài sản ròng chưa cao hơn vốn ban đầu", en: "Net equity has not exceeded starting capital", zh: "净权益尚未超过初始资本", ko: "순자산이 초기 자본을 넘지 못했습니다" },
  "drawdown_gate_failed": { vi: "Mức giảm tài sản chưa đạt yêu cầu", en: "Drawdown criterion not met", zh: "回撤未达到要求", ko: "낙폭 조건 미충족" },
  "service_error": { vi: "Dịch vụ gặp lỗi; cần kiểm tra", en: "Service error; investigation needed", zh: "服务出错，需要检查", ko: "서비스 오류 확인 필요" },
  "reconciliation_required": { vi: "Cần đối soát với sàn", en: "Exchange reconciliation required", zh: "需要与交易所对账", ko: "거래소 대사 필요" },
  "tp_status_unknown": { vi: "Chưa xác minh trạng thái TP", en: "Take-profit status unverified", zh: "止盈状态未经验证", ko: "익절 상태 미확인" },
  "restored_requires_review": { vi: "Cần kiểm tra sau phục hồi", en: "Review required after recovery", zh: "恢复后需要检查", ko: "복구 후 확인 필요" },
  "unmanaged_position": { vi: "Có vị thế ngoài sổ của bot", en: "Position outside the bot ledger", zh: "存在机器人账本之外的仓位", ko: "봇 원장에 없는 포지션" },
  "scanner_source_unavailable": { vi: "Nguồn tín hiệu chưa sẵn sàng", en: "Signal source unavailable", zh: "信号源不可用", ko: "시그널 소스 사용 불가" },
  "open": { vi: "Đang mở", en: "Open", zh: "持仓中", ko: "보유 중" },
  "closed": { vi: "Đã đóng", en: "Closed", zh: "已平仓", ko: "종료" },
  "rejected": { vi: "Bị từ chối", en: "Rejected", zh: "已拒绝", ko: "거부됨" },
  "intent": { vi: "Đã lưu ý định", en: "Intent recorded", zh: "已记录意图", ko: "의도 기록됨" },
  "submitted": { vi: "Đã gửi lệnh", en: "Order submitted", zh: "订单已提交", ko: "주문 제출됨" },
  "pending": { vi: "Đang chờ", en: "Pending", zh: "待处理", ko: "대기 중" },
  "done": { vi: "Đã xử lý", en: "Processed", zh: "已处理", ko: "처리됨" },
  "paused": { vi: "Dừng mở mới", en: "Entries paused", zh: "已暂停开仓", ko: "신규 진입 일시정지" },
  "signal_decision": { vi: "Xử lý tín hiệu", en: "Signal decision", zh: "信号处理", ko: "시그널 판단" },
  "command_result": { vi: "Kết quả thao tác", en: "Command result", zh: "指令结果", ko: "명령 결과" },
  "reconcile_error": { vi: "Lỗi đối soát", en: "Reconciliation error", zh: "对账错误", ko: "대사 오류" },
  "user_resumed": { vi: "Bật lại mở mới", en: "Entries resumed", zh: "已恢复开仓", ko: "신규 진입 재개" },
  "pause": { vi: "Dừng mở mới", en: "Pause new entries", zh: "暂停新开仓", ko: "신규 진입 일시정지" },
  "resume": { vi: "Bật lại", en: "Resume", zh: "恢复", ko: "재개" },
  "close": { vi: "Đóng thủ công", en: "Close manually", zh: "手动平仓", ko: "수동 청산" },
  "NEW": { vi: "Đang chờ khớp", en: "Awaiting fill", zh: "待成交", ko: "체결 대기" },
  "PARTIALLY_FILLED": { vi: "Khớp một phần", en: "Partially filled", zh: "部分成交", ko: "부분 체결" },
  "FILLED": { vi: "Đã khớp", en: "Filled", zh: "已成交", ko: "체결됨" },
  "CANCELED": { vi: "Đã hủy", en: "Canceled", zh: "已撤单", ko: "취소됨" },
  "EXPIRED": { vi: "Đã hết hạn", en: "Expired", zh: "已过期", ko: "만료됨" },
  "REJECTED": { vi: "Sàn từ chối", en: "Rejected by exchange", zh: "交易所拒绝", ko: "거래소에서 거부됨" },
  "account_read_only": { vi: "Chỉ theo dõi tài khoản, giao dịch đang tắt", en: "Account monitoring only; trading disabled", zh: "仅监控账户，交易已关闭", ko: "계좌 모니터링 전용, 거래 비활성" },
  "monitor_credentials_missing": { vi: "Chưa nhập khóa API Binance thật trên máy", en: "Live Binance API key missing on host", zh: "主机缺少 Binance 实盘 API 密钥", ko: "호스트에 바이낸스 실계좌 API 키 없음" },
  "binance_error_-2015": { vi: "Khóa API, quyền đọc Futures hoặc IP chưa được Binance chấp nhận", en: "Binance rejected the API key, Futures read permission or IP", zh: "Binance 未接受 API 密钥、合约读取权限或 IP", ko: "바이낸스가 API 키, 선물 읽기 권한 또는 IP를 거부했습니다" },
  "binance_error_-1021": { vi: "Đồng hồ máy lệch so với Binance; cần đồng bộ thời gian", en: "Host clock outside Binance tolerance; synchronize time", zh: "主机时钟与 Binance 偏差过大，请同步时间", ko: "호스트 시계가 바이낸스 허용 범위를 벗어났습니다. 시간을 동기화하세요" },
  "binance_error_-1022": { vi: "Binance chưa chấp nhận chữ ký; kiểm tra API Secret HMAC", en: "Binance rejected the signature; check the HMAC API secret", zh: "Binance 拒绝签名，请检查 HMAC API 密钥", ko: "바이낸스가 서명을 거부했습니다. HMAC API 비밀 키를 확인하세요" },
  "account_monitor_unavailable": { vi: "Chưa đọc được tài khoản; kiểm tra kết nối", en: "Account unreadable; check connection", zh: "账户读取失败，请检查连接", ko: "계좌를 읽을 수 없습니다. 연결을 확인하세요" },
  "wave_first_attempt_missed": { vi: "Đã bỏ qua sóng do lỡ lần xác nhận đầu (P1.3)", en: "Wave skipped after missing the first confirmation (P1.3)", zh: "错过首次确认，跳过该波段（P1.3）", ko: "첫 확인을 놓쳐 파동을 건너뜀 (P1.3)" },
  "regime_requires_elite_sniper": { vi: "BTC chưa suy yếu · yêu cầu chuẩn Elite Sniper (P2.1)", en: "BTC has not weakened; Elite Sniper required (P2.1)", zh: "BTC 尚未转弱，需要 Elite Sniper（P2.1）", ko: "BTC 약세 미확인, Elite Sniper 필요 (P2.1)" },
  "negative_funding_short_squeeze_guard": { vi: "Chặn Short khi Funding âm (chống short-squeeze · G2)", en: "Short blocked at negative funding (short-squeeze guard · G2)", zh: "负资金费率时拦截做空（防逼空 · G2）", ko: "펀딩비 음수에서 숏 차단 (숏 스퀴즈 방어 · G2)" },
  "limit_entry_expired": { vi: "Hủy lệnh Limit vào muộn hết hạn TTL", en: "Late limit entry canceled after TTL expired", zh: "延迟限价入场单因 TTL 到期而撤销", ko: "TTL 만료로 지연 지정가 진입 취소" },
};
export const explainTrading = (language: Language, value?: string) => {
  if (!value) return '—';
  return Object.hasOwn(messages, value) ? messages[value][language] : value;
};
export const tradingMoney = (value?: number | null) => value == null || !Number.isFinite(value) ? '—' : `${value.toFixed(2)} USDT`;
export const tradingTime = (locale: string, value?: string | null) =>
  value ? new Date(value).toLocaleString(locale) : '—';
