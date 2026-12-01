/**
 * Single Source of Truth for PeakPulse AI / Đảo Vàng operational & quant glossary.
 *
 * To add a new term in future releases: append one entry below with its category,
 * version tag, search aliases, and 4-language (vi/en/zh/ko) translations.
 * Both `GlossaryModal` and the inline Glossary section in `TabHelpModal` read
 * directly from this file.
 */

export type GlossaryCategory = 'architecture' | 'signals' | 'execution' | 'validation';

export type GlossaryLang = 'vi' | 'en' | 'zh' | 'ko';

export interface GlossaryText {
  vi: string;
  en: string;
  zh: string;
  ko: string;
}

export interface GlossaryEntry {
  id: string;
  category: GlossaryCategory;
  version: string;
  aliases: string[];
  term: GlossaryText;
  desc: GlossaryText;
}

export const GLOSSARY_CATEGORIES: Array<{
  id: 'all' | GlossaryCategory;
  label: GlossaryText;
}> = [
  {
    id: 'all',
    label: {
      vi: 'Tất cả',
      en: 'All',
      zh: '全部',
      ko: '전체',
    },
  },
  {
    id: 'architecture',
    label: {
      vi: 'Kiến trúc 3 tầng',
      en: '3-Tier System',
      zh: '三层架构',
      ko: '3단계 구조',
    },
  },
  {
    id: 'signals',
    label: {
      vi: 'Tín hiệu Fibo',
      en: 'Fibo Signals',
      zh: 'Fibo 信号',
      ko: 'Fibo 신호',
    },
  },
  {
    id: 'execution',
    label: {
      vi: 'Thực thi v4.0.27',
      en: 'Execution v4.0.27',
      zh: '执行 v4.0.27',
      ko: '실행 v4.0.27',
    },
  },
  {
    id: 'validation',
    label: {
      vi: 'Đánh giá & An toàn',
      en: 'Validation & Safety',
      zh: '评估与安全',
      ko: '검증 & 안전',
    },
  },
];

export const GLOSSARY_ENTRIES: GlossaryEntry[] = [
  // ── 1. Kiến trúc 3 tầng ───────────────────────────────────────────────────
  {
    id: 'fibo-short-v421',
    category: 'architecture',
    version: 'v4.0.21',
    aliases: ['fibo short', 'n3', 'sniper', 'tang 2', 'tier 2', 'telegram'],
    term: {
      vi: 'Fibo Short v4.0.21 (Tầng 2 — Động cơ chính)',
      en: 'Fibo Short v4.0.21 (Tier 2 — Primary Engine)',
      zh: 'Fibo Short v4.0.21（第二层 — 主力引擎）',
      ko: 'Fibo Short v4.0.21 (2단계 — 메인 엔진)',
    },
    desc: {
      vi: 'Động cơ phát tín hiệu Short chính thức và gửi cảnh báo Telegram 24/7. Chỉ chọn kèo sau khi coin đã sập nhịp đầu rõ ràng, hồi kỹ thuật lên vùng Fibonacci rồi xác nhận gãy đáy cấu trúc H1.',
      en: 'Primary actionable Short engine and official 24/7 Telegram alert source. Triggers only after a clean downward impulse, shallow Fibonacci retracement, and a closed H1 structure-break candle.',
      zh: '主力可交易做空引擎及官方 24/7 Telegram 警报源。仅在币种完成清晰下跌脉冲、浅幅斐波那契反弹并出现 H1 收盘破底确认后触发。',
      ko: '공식 24/7 텔레그램 알림 및 메인 숏 시그널 엔진. 뚜렷한 하락 임펄스 이후 얕은 피보나치 되돌림과 H1 종가 저점 이탈이 확인될 때만 진입합니다.',
    },
  },
  {
    id: 'v31-radar',
    category: 'architecture',
    version: 'V3.1',
    aliases: ['radar', 'v3.1', 'shadow', 'distribution', 'san dinh', 'tang 1'],
    term: {
      vi: 'Radar Sớm V3.1 (Tầng 1 — Chỉ theo dõi Web)',
      en: 'V3.1 Early Radar (Tier 1 — Web UI Only)',
      zh: 'V3.1 早期雷达（第一层 — 仅网页观察）',
      ko: 'V3.1 조기 레이더 (1단계 — 웹 UI 전용)',
    },
    desc: {
      vi: 'Bộ quét phát hiện sớm các đồng coin bơm quá nhiệt và lệch mạnh Funding/OI. Hiện chạy ở chế độ shadow (không gửi Telegram), dùng để quan sát bối cảnh — không Short ngược sóng khi chưa có xác nhận gãy H1.',
      en: 'Early overheating detector tracking extreme pumps, Funding, and OI spikes. Runs in shadow mode (no Telegram alerts) for market context only — never short directly into a pump without H1 confirmation.',
      zh: '早期过热扫描器，用于追踪暴涨与资金费率/持仓量异常。当前运行于影子模式（不发 Telegram），仅供盘面参考，未破 H1 结构前勿逆势做空。',
      ko: '과열 급등 및 펀딩/OI 급증을 조기 포착하는 레이더. 섀도우 모드(텔레그램 미발송)로 동작하며 H1 이탈 확인 전 역추세 숏 진입 용도가 아닙니다.',
    },
  },
  {
    id: 'execution-v427',
    category: 'architecture',
    version: 'v4.0.27',
    aliases: ['execution', 'live', 'paper 10000', 'v4.0.27', 'tang 3'],
    term: {
      vi: 'Thực thi Tự động v4.0.27 (Tầng 3 — Paper $10,000)',
      en: 'Adaptive Execution Engine v4.0.27 (Tier 3 — $10,000 Paper)',
      zh: '自适应执行引擎 v4.0.27（第三层 — $10,000 模拟盘）',
      ko: '적응형 실행 엔진 v4.0.27 (3단계 — $10,000 모의 계좌)',
    },
    desc: {
      vi: 'Bộ máy khớp lệnh giả lập theo giá thật Binance Futures, áp dụng đầy đủ định cỡ theo rủi ro ATR, chốt lời Limit 50/30/20 + dời hòa vốn BE, phòng thủ BTC 0.5x và chặn Funding âm G2. Hiện khóa an toàn tiền thật (live_activated: false).',
      en: 'Forward paper execution engine on real Binance Futures quotes using ATR risk sizing, 50/30/20 Limit TP + BE ratchet, BTC 0.5x defense, and G2 non-negative funding guard. Real-money orders remain locked (live_activated: false).',
      zh: '基于币安真实盘口的前向模拟执行引擎，集成 ATR 风险定仓、50/30/20 限价止盈+保本、BTC 防御 0.5x 与 G2 负资金费率拦截。实盘下单保持安全锁定。',
      ko: '바이낸스 실시간 호가 기반 모의 실행 엔진으로 ATR 리스크 사이징, 50/30/20 지정가 분할 익절+본절, BTC 0.5x 방어, G2 가드를 적용합니다. 실거래 주문은 잠겨 있습니다.',
    },
  },
  {
    id: 'paper-oos-vs-challenger',
    category: 'architecture',
    version: 'v4.0.27',
    aliases: ['paper oos', 'challenger', '12 tk', 'n1-n6', 'shadow live'],
    term: {
      vi: 'Paper OOS v1 (12 TK gốc) vs Shadow Challenger v4.0.27',
      en: 'Paper OOS v1 (12 Frozen Accounts) vs Shadow Challenger v4.0.27',
      zh: 'Paper OOS v1（12个冻结基准账户）vs Shadow Challenger v4.0.27',
      ko: 'Paper OOS v1 (기존 12개 동결 계좌) vs Shadow Challenger v4.0.27',
    },
    desc: {
      vi: '12 tài khoản gốc (6 nhánh N1–N6 × 2 mức phí) bị khóa mã băm SHA-256 làm thước đo đối chứng bất biến. 2 tài khoản Shadow Challenger v4.0.27 chạy trên sổ SQLite độc lập ngay phía dưới để so trực tiếp hiệu quả bản nâng cấp trong cùng điều kiện thị trường.',
      en: '12 original accounts (6 branches N1–N6 × 2 cost tiers) are SHA-256 frozen as an immutable benchmark. 2 isolated Shadow Challenger v4.0.27 accounts run alongside in a separate SQLite ledger for live apples-to-apples comparison.',
      zh: '12 个基准账户（N1–N6 六分支 × 两种成本）经 SHA-256 冻结保持不变；2 个独立的 v4.0.27 挑战者账户在独立 SQLite 账本中并行运行，用于实时公平对比。',
      ko: '기존 12개 계좌(N1–N6 × 2개 비용)는 SHA-256으로 동결된 기준선이며, 2개의 v4.0.27 챌린저 계좌가 별도 SQLite 원장에서 병렬 실행되어 실시간 성능을 직접 비교합니다.',
    },
  },

  // ── 2. Tín hiệu Fibo ──────────────────────────────────────────────────────
  {
    id: 'pit-top50',
    category: 'signals',
    version: 'v4.0.21',
    aliases: ['pit', 'top50', 'top 50', 'point in time', 'rank', '0.5x', 'tail'],
    term: {
      vi: 'PIT Top-50 (Point-in-Time) & Phân tầng Top-35 (0.5x)',
      en: 'PIT Top-50 (Point-in-Time) & Top-35 Tiered Sizing (0.5x)',
      zh: 'PIT Top-50（时点快照）与 Top-35 分层仓位 (0.5x)',
      ko: 'PIT Top-50 (시점 스냅샷) & Top-35 계층 사이징 (0.5x)',
    },
    desc: {
      vi: 'Rổ 50 đồng thanh khoản cao nhất được chốt đúng theo dữ liệu tại thời điểm giao dịch (chống gian lận nhìn trước tương lai). Trong bản v4.0.27, nhóm đuôi (Rank > 35 hoặc Wick p90 ≥ 2.4%) được gắn nhãn 0.5x để tự giảm một nửa cỡ lệnh.',
      en: 'Monthly top-50 liquid futures roster constructed strictly from data available at that point in time (no survivorship/lookahead bias). In v4.0.27, tail symbols (Rank > 35 or Wick p90 ≥ 2.4%) are tagged 0.5x for half risk.',
      zh: '严格按当时历史可得数据滚动生成的 Top-50 流动性币池（杜绝幸存者与未来函数偏差）。v4.0.27 对尾部标的（排名 > 35 或影线 p90 ≥ 2.4%）标记 0.5x 自动减半仓位。',
      ko: '해당 시점에 실제로 알 수 있던 데이터만으로 구성한 유동성 상위 50개 종목(미래 참조 편향 차단). v4.0.27에서는 하위권(순위 > 35 또는 꼬리 p90 ≥ 2.4%)에 0.5x를 붙여 리스크를 절반으로 줄입니다.',
    },
  },
  {
    id: 'wick-p90',
    category: 'signals',
    version: 'v4.0.21',
    aliases: ['wick', 'p90', 'rau nen', 'upper wick', '3.2%', '2.4%'],
    term: {
      vi: 'Wick p90 (Độ dài râu nến phân vị 90%)',
      en: 'Wick p90 (90th-Percentile Upper Wick)',
      zh: 'Wick p90（上影线 90 分位长度）',
      ko: 'Wick p90 (상위 90% 윗꼬리 길이)',
    },
    desc: {
      vi: 'Thước đo mức độ "hay giật râu quét cắt lỗ Short" của một đồng coin. Rổ PIT Top-50 chỉ giữ các mã có Wick p90 ≤ 3.2%; các mã từ 2.4% trở lên được hạ xuống nửa cỡ lệnh (0.5x).',
      en: 'Measures how often a coin spikes upper wicks that sweep Short stops. The PIT Top-50 roster caps Wick p90 at ≤ 3.2%, and v4.0.27 halves risk (0.5x) for symbols at ≥ 2.4%.',
      zh: '衡量币种向上插针扫空头止损的频繁程度。PIT Top-50 仅保留 Wick p90 ≤ 3.2% 的币种，≥ 2.4% 者在 v4.0.27 中自动降为 0.5x 风险。',
      ko: '숏 손절을 털어내는 윗꼬리 급등 빈도를 측정합니다. PIT Top-50은 3.2% 이하 종목만 허용하며, 2.4% 이상은 v4.0.27에서 리스크를 0.5x로 축소합니다.',
    },
  },
  {
    id: 'btc-regime-ewmac',
    category: 'signals',
    version: 'v4.0.27',
    aliases: ['btc', 'btc_weak', 'ewmac', 'ewmac_16_64', 'phong thu', 'defensive', 'regime'],
    term: {
      vi: 'Chế độ vĩ mô BTC (ewmac_16_64 · 1.0x / Phòng thủ 0.5x)',
      en: 'BTC Macro Regime (ewmac_16_64 · 1.0x / 0.5x Defensive)',
      zh: 'BTC 宏观状态（ewmac_16_64 · 1.0x / 防御 0.5x）',
      ko: 'BTC 매크로 레짐 (ewmac_16_64 · 1.0x / 방어 0.5x)',
    },
    desc: {
      vi: 'Chỉ báo xu hướng trung hạn của BTCUSDT trên khung 4H và 1D. Khi ≤ 0 (BTC Yếu), thị trường thuận chiều Short nên đi đủ 1.0x. Khi > 0 (BTC Phòng Thủ), bot tự giảm một nửa rủi ro (0.5x) và chỉ cho phép kèo chuẩn cao nhất (Elite Sniper).',
      en: 'Medium-term BTCUSDT trend gauge on closed 4H/1D candles. When ≤ 0 (BTC Weak), standard 1.0x risk applies; when > 0 (BTC Defensive), risk is halved to 0.5x and only Elite Sniper signals are admitted.',
      zh: '基于 BTCUSDT 收盘 4H/1D K 线的中期趋势指标。≤ 0（BTC 弱势）按 1.0x 仓位运行；> 0（BTC 防御）自动减半至 0.5x 且仅接受 Elite Sniper 信号。',
      ko: 'BTCUSDT 4H/1D 종가 기준 중기 추세 지표입니다. 0 이하(BTC 약세)면 1.0x, 0 초과(BTC 방어)면 리스크를 0.5x로 낮추고 Elite Sniper 신호만 허용합니다.',
    },
  },
  {
    id: 'funding-g2-guard',
    category: 'signals',
    version: 'v4.0.27',
    aliases: ['fr', 'funding', 'bps', 'g2', 'short squeeze', 'funding am'],
    term: {
      vi: 'Funding Rate (FR · bps) & Chốt chặn G2 (FR ≥ 0)',
      en: 'Funding Rate (FR · bps) & G2 Guard (FR ≥ 0)',
      zh: '资金费率（FR · bps）与 G2 防轧空拦截（FR ≥ 0）',
      ko: '펀딩비 (FR · bps) & G2 음수 차단 가드 (FR ≥ 0)',
    },
    desc: {
      vi: 'Phí giữ lệnh Futures mỗi 8 giờ, đo bằng bps (1 bps = 0.01%). Khi FR âm (< 0), phe Short đang quá đông, vừa phải trả phí ngược vừa dễ bị kéo short-squeeze. Chốt chặn G2 tự động chặn Short lúc FR < 0 — giúp chiến lược dương ròng cả 6 năm ngay cả ở bài test trượt giá 50 bps.',
      en: '8-hour perpetual swap fee measured in bps (1 bps = 0.01%). Negative funding (< 0) signals crowded Shorts paying Longs and high short-squeeze risk. The G2 guard blocks Shorts when FR < 0, lifting 6-year 50 bps stress returns into net positive (+2.74%).',
      zh: '每 8 小时结算的永续资金费率（1 bps = 0.01%）。负费率说明空头拥挤且易遭轧空。G2 过滤器在 FR < 0 时拦截做空，使 6 年 50 bps 压力测试首次实现正收益（+2.74%）。',
      ko: '8시간마다 정산되는 선물 펀딩비(1 bps = 0.01%). 음수 펀딩은 숏 쏠림과 숏 스퀴즈 위험을 뜻합니다. G2 가드는 FR < 0일 때 숏을 차단해 6년 50 bps 스트레스 테스트를 순이익(+2.74%)으로 전환했습니다.',
    },
  },
  {
    id: 'ker-impulse',
    category: 'signals',
    version: 'v4.0.21',
    aliases: ['ker', 'impulse', 'f2', 'f1b', '0.50', 'hieu suat'],
    term: {
      vi: 'KER (Kaufman Efficiency Ratio · Tầng F1B & F2)',
      en: 'KER (Kaufman Efficiency Ratio · Gates F1B & F2)',
      zh: 'KER（考夫曼效率比率 · F1B 与 F2 门禁）',
      ko: 'KER (카우프만 효율성 비율 · F1B & F2 게이트)',
    },
    desc: {
      vi: 'Chỉ số từ 0 đến 1 đo độ "thẳng và dứt khoát" của sóng giá. Impulse KER ≥ 0.50 đảm bảo nhịp giảm đầu tiên là lực xả thật (rơi gọn, ít nến giật ngược), loại bỏ các nhịp giảm nhiễu.',
      en: 'Measures trend straightness from 0 to 1. Impulse KER ≥ 0.50 confirms the initial drop is a clean institutional sell-off rather than choppy overlapping candles.',
      zh: '0 到 1 之间衡量价格运动效率的指标。Impulse KER ≥ 0.50 确保首轮下跌干脆利落而非震荡拉锯，过滤假跌信号。',
      ko: '0~1 사이 값으로 파동의 직선성과 깔끔함을 측정합니다. Impulse KER ≥ 0.50이면 횡보성 잡음이 아닌 뚜렷한 투매 파동임을 확인합니다.',
    },
  },
  {
    id: 'fibo-golden-pocket-sl0886',
    category: 'signals',
    version: 'v4.0.21',
    aliases: ['fibo', 'golden pocket', '0.500', '0.618', '0.786', '0.886', 'sl', 'moc 6'],
    term: {
      vi: 'Vùng Golden Pocket (0.500–0.618) & SL Fibo 0.886',
      en: 'Golden Pocket (0.500–0.618) & Fibo 0.886 Stop-Loss',
      zh: '黄金口袋回撤区 (0.500–0.618) 与 Fibo 0.886 止损',
      ko: '골든 포켓 (0.500–0.618) & Fibo 0.886 손절선',
    },
    desc: {
      vi: 'Vùng giá hồi tối ưu để canh Short sau nhịp sập đầu (giới hạn hồi tối đa ≤ 0.786). Cắt lỗ chuẩn Mốc 6 được đặt trên mốc Fibo 0.886 (+ đệm ATR) thay vì đỉnh 1.0 cũ để cải thiện tỷ lệ R:R và siết rủi ro.',
      en: 'Optimal retracement zone to prepare a trend-following Short (capped at ≤ 0.786). Milestone-6 Stop-Loss sits above Fibo 0.886 (+ ATR buffer) instead of the full 1.0 swing high to tighten risk and boost R:R.',
      zh: '首轮下跌后理想的做空反弹区间（最大反弹不超 0.786）。M6 止损设在 Fibo 0.886 + ATR 缓冲位，相比传统 1.0 顶点更紧凑并显著提升盈亏比。',
      ko: '1차 하락 후 추세 추종 숏 진입을 노리는 핵심 되돌림 구간(최대 0.786). M6 손절선은 기존 1.0 고점 대신 Fibo 0.886(+ATR 버퍼)에 배치해 손익비를 개선합니다.',
    },
  },
  {
    id: 'h1-cond2-break',
    category: 'signals',
    version: 'v4.0.21',
    aliases: ['h1', 'cond2', 'pha day', 'xac nhan', 'dk2', 'n3', 'elite sniper'],
    term: {
      vi: 'Xác nhận H1 Phá Đáy (ĐK2 · N3 Sniper & N4 Elite)',
      en: 'H1 Structure Break (Cond 2 · N3 Sniper & N4 Elite)',
      zh: 'H1 破前低确认（条件2 · N3 狙击与 N4 精英）',
      ko: 'H1 저점 이탈 확인 (조건2 · N3 스나이퍼 & N4 엘리트)',
    },
    desc: {
      vi: 'Nến H1 phải đóng đỏ và phá xuống dưới đáy nến H1 liền trước mới chính thức kích hoạt kèo (N3 Sniper). Nhánh N4 Elite Sniper yêu cầu thêm xung lượng Carver PST đảo chiều thực sự để dùng khi BTC không yếu.',
      en: 'A closed red H1 candle breaking below the prior H1 low triggers N3 Sniper. N4 Elite Sniper adds Carver PST momentum collapse confirmation, required whenever BTC is not weak.',
      zh: '需 H1 收阴且跌破前一根 H1 低点才正式触发 N3 狙击；N4 精英版额外要求 Carver PST 动能衰竭确认，用于 BTC 非弱势行情。',
      ko: 'H1 음봉이 직전 H1 저점을 하향 돌파 마감해야 N3 스나이퍼가 발동합니다. N4 엘리트는 Carver PST 모멘텀 꺾임까지 요구합니다.',
    },
  },
  {
    id: 'rr-ratio',
    category: 'signals',
    version: 'v4.0.21',
    aliases: ['r:r', 'rr', 'risk reward', 'ty le loi lo', 'n6'],
    term: {
      vi: 'Tỷ lệ R:R (Risk : Reward)',
      en: 'R:R Ratio (Risk-to-Reward)',
      zh: '盈亏比（R:R）',
      ko: '손익비 (R:R)',
    },
    desc: {
      vi: 'Tỷ lệ giữa khoảng lợi nhuận kỳ vọng và khoảng cắt lỗ (ví dụ R:R 1:2 nghĩa là chịu mất 1 đồng để kỳ vọng ăn 2 đồng). Nhánh N6 yêu cầu ngay TP1 đã đạt R:R ≥ 1.0.',
      en: 'Ratio of expected reward to stop-loss distance (e.g., 1:2 risks 1 unit to target 2). Branch N6 requires TP1 alone to offer at least 1:1.0 R:R.',
      zh: '预期盈利空间与止损距离之比（如 1:2 表示用 1 份风险博取 2 份收益）。N6 分支强制要求第一目标 TP1 盈亏比 ≥ 1.0。',
      ko: '손절 폭 대비 기대 수익 폭의 비율(예: 1:2는 1의 리스크로 2의 수익 목표). N6 브랜치는 TP1만으로 R:R ≥ 1.0을 요구합니다.',
    },
  },

  // ── 3. Thực thi v4.0.27 ───────────────────────────────────────────────────
  {
    id: 'atr-risk-sizing',
    category: 'execution',
    version: 'v4.0.27',
    aliases: ['atr', 'risk sizing', '0.5% nav', '50 usd', 'di von', 'co lenh'],
    term: {
      vi: 'Đi vốn theo rủi ro ATR (0.5% NAV / Tối đa $50)',
      en: 'ATR Risk-Based Sizing (0.5% NAV / $50 Max Loss)',
      zh: 'ATR 风险动态定仓（0.5% NAV / 单笔最大亏 $50）',
      ko: 'ATR 리스크 기반 사이징 (0.5% NAV / 최대 손실 $50)',
    },
    desc: {
      vi: 'Tự động tính khối lượng lệnh ngược với độ biến động ATR: nếu dính SL, lỗ tối đa luôn bị ghim ở 0.5% NAV ($50 trên tài khoản $10,000). Coin giật mạnh (ATR cao) sẽ tự vào nhỏ hơn để giữ khoảng thở SL đủ rộng, tránh bị quét oan.',
      en: 'Sizes every position inversely to volatility so hitting Stop-Loss caps loss at 0.5% NAV ($50 on $10,000). Volatile coins automatically get smaller size so SL stays wide enough to avoid premature wicks.',
      zh: '根据 ATR 波动率反向计算仓位，确保触发止损时单笔亏损严格封顶于 0.5% NAV（$10,000 账户即 $50）。高波动币种自动缩仓以保留合理止损空间。',
      ko: '변동성(ATR)에 반비례해 수량을 자동 조절하여 손절 시 손실을 0.5% NAV($10,000 기준 $50)로 고정합니다. 변동성이 큰 종목은 수량을 줄여 여유 있는 손절 폭을 확보합니다.',
    },
  },
  {
    id: 'staged-limit-tp-be',
    category: 'execution',
    version: 'v4.0.27',
    aliases: ['tp1', 'tp2', 'tp3', '50/30/20', 'be', 'breakeven', 'ratchet', 'hoa von', 'limit tp'],
    term: {
      vi: 'Limit TP 50/30/20 + Dời cắt lỗ Hòa vốn (BE Ratchet)',
      en: 'Staged Maker Limit TP (50/30/20) + Breakeven Ratchet',
      zh: '限价分批止盈 50/30/20 + 保本移动止损 (BE)',
      ko: '지정가 분할 익절 50/30/20 + 본절 이동 (BE)',
    },
    desc: {
      vi: 'Đặt sẵn 3 lệnh Limit Reduce-Only chờ chốt lời từng phần để hưởng phí Maker (2 bps, 0 trượt giá): chạm TP1 chốt 50% và kéo SL về giá vào (BE — hết rủi ro lỗ gốc); chạm TP2 chốt 30% và kéo SL về TP1; thả 20% chạy tới TP3.',
      en: 'Places 3 Reduce-Only Maker Limit take-profit legs (2 bps fee, 0 slippage): TP1 closes 50% and ratchets SL to entry (Breakeven); TP2 closes 30% and ratchets SL to TP1; final 20% runs to TP3.',
      zh: '预设 3 档只减仓限价止盈单（Maker 费率 2 bps、零滑点）：触达 TP1 平 50% 并将止损移至开仓价保本；触达 TP2 平 30% 并移至 TP1 锁利；剩余 20% 博取 TP3。',
      ko: '3단계 Reduce-Only 지정가 익절(메이커 2 bps, 슬리피지 0): TP1 도달 시 50% 청산 후 손절을 진입가(본절)로 이동, TP2에서 30% 청산 후 TP1로 이동, 나머지 20%는 TP3까지 유지합니다.',
    },
  },
  {
    id: 'prioritize-d1-first-attempt',
    category: 'execution',
    version: 'v4.0.27',
    aliases: ['1d', '4h', 'first attempt', 'vao muon', 'p1.1', 'p1.3', 'uu tien'],
    term: {
      vi: 'Ưu tiên khung 1D & Chống vào muộn sóng (First-Attempt)',
      en: '1D Timeframe Priority & First-Attempt-Only Wave Rule',
      zh: '1D 周期优先与首轮确认入场规则',
      ko: '1D 타임프레임 우선 & 첫 시그널 전용 진입 규칙',
    },
    desc: {
      vi: 'Khi tối đa 5 vị thế cùng lúc bị cạnh tranh suất, kèo khung ngày (1D) luôn được ưu tiên vào trước 4H. Nếu một con sóng đã bị bỏ lỡ ở lần xác nhận đầu tiên (do đầy suất), bot sẽ bỏ qua sóng đó thay vì đuổi giá vào muộn.',
      en: 'When competing for the 5-position cap, 1D setups always take priority over 4H. If a wave is missed on its first qualified confirmation (e.g., slots full), it is permanently skipped rather than chased late.',
      zh: '在最多 5 个并发仓位竞争名额时，1D 周期优先于 4H。若某波段在首次达标确认时因满仓错过，系统直接放弃该波段而绝不追空。',
      ko: '최대 5포지션 한도 경쟁 시 1D 신호가 4H보다 우선합니다. 슬롯 포화로 첫 진입 기회를 놓친 파동은 뒤늦게 추격 매도하지 않고 영구 건너뜁니다.',
    },
  },
  {
    id: 'l1-l2-microstructure',
    category: 'execution',
    version: 'v4.0.27',
    aliases: ['l1', 'l2', 'spread', 'slippage', 'impact', 'orderbook', 'so lenh', 'maker', 'taker', 'latency'],
    term: {
      vi: 'Đo lường sổ lệnh L1/L2 (Spread, Trượt giá, Maker/Taker)',
      en: 'L1/L2 Orderbook Telemetry (Spread, Slippage, Maker/Taker)',
      zh: 'L1/L2 盘口微结构遥测（点差、滑点、Maker/Taker）',
      ko: 'L1/L2 오더북 텔레메트리 (스프레드, 슬리피지, 메이커/테이커)',
    },
    desc: {
      vi: 'Ghi đo trực tiếp tại thời điểm mở lệnh: Spread (chênh lệch Bid–Ask), L2 Impact (mức trượt giá khi lệnh ăn sâu xuống sổ lệnh) và độ trễ quote (ms). Lệnh Maker (Limit treo sổ) rẻ hơn và không trượt giá so với lệnh Taker (Market khớp ngay).',
      en: 'Logs live orderbook quality at exact entry time: L1 Bid–Ask spread, L2 VWAP market impact (slippage across depth levels), and quote latency (ms). Maker Limit orders avoid slippage and pay lower fees than Taker Market orders.',
      zh: '在下单瞬间记录盘口质量：L1 买卖点差、L2 深度成交冲击滑点及报价延迟（毫秒）。Maker 限价挂单比 Taker 市价单费率更低且无滑点。',
      ko: '진입 시점의 호가창 품질을 기록합니다: L1 매수·매도 스프레드, L2 호가 깊이 충격(슬리피지), 호가 지연(ms). Maker 지정가는 Taker 시장가보다 수수료가 낮고 슬리피지가 없습니다.',
    },
  },
  {
    id: 'limit-pullback-ttl',
    category: 'execution',
    version: 'v4.0.27',
    aliases: ['limit pullback', 'ttl', 'limit_entry_expired', 'entry_order_mode'],
    term: {
      vi: 'Chế độ vào lệnh Limit Pullback & Hạn TTL',
      en: 'Limit Pullback Entry Mode & TTL Expiration',
      zh: '限价回调入场模式与 TTL 超时取消',
      ko: '지정가 되돌림 진입 모드 & TTL 만료',
    },
    desc: {
      vi: 'Tùy chọn treo lệnh Limit bán cao hơn giá Ask một biên nhỏ để hưởng phí Maker khi vào lệnh; nếu quá thời hạn chờ (TTL) mà giá không hồi lên khớp thì tự hủy sạch. Hiện giữ mặc định an toàn là Market cho tới khi đủ mẫu đo L1/L2.',
      en: 'Optional entry mode placing a Maker Limit SELL slightly above Ask; if unfilled after TTL seconds, it cancels cleanly without chasing. Kept off (Market default) until sufficient live L1/L2 telemetry samples are collected.',
      zh: '可选入场模式：在卖一价上方挂限价空单以争取 Maker 成交，超过 TTL 时限未成交自动撤销。当前保持安全默认市价入场，待 L1/L2 遥测样本充足后再评估开启。',
      ko: '매도 호가 살짝 위에 지정가 숏을 걸어 메이커 체결을 노리는 옵션 모드로, TTL 시간 내 미체결 시 깔끔하게 취소됩니다. 충분한 L1/L2 실측 전까지 기본값은 시장가입니다.',
    },
  },

  // ── 4. Đánh giá & An toàn ─────────────────────────────────────────────────
  {
    id: 'nav-maxdd-calmar',
    category: 'validation',
    version: 'v4.0.21',
    aliases: ['nav', 'maxdd', 'drawdown', 'calmar', 'cagr', 'sut giam'],
    term: {
      vi: 'NAV, MaxDD (Sụt giảm đỉnh-đáy) & Calmar R',
      en: 'NAV, MaxDD (Maximum Drawdown) & Calmar R',
      zh: '净值 NAV、最大回撤 MaxDD 与卡尔玛比率 R',
      ko: 'NAV, 최대 낙폭(MaxDD) & 칼마 비율(Calmar R)',
    },
    desc: {
      vi: 'NAV là giá trị tài sản quy chuẩn về gốc 100 (105 = lãi +5%). MaxDD là mức sụt giảm sâu nhất từ đỉnh xuống đáy (càng thấp càng êm). Calmar R = Lợi nhuận bình quân năm / MaxDD — đo mức sinh lời trên mỗi 1% rủi ro sụt tài khoản.',
      en: 'NAV normalizes account equity to 100 (105 = +5% gain). MaxDD is the deepest peak-to-trough drop (lower is smoother). Calmar R = annualized return ÷ MaxDD, measuring return earned per unit of drawdown pain.',
      zh: 'NAV 将账户净值归一化为 100（105 即盈利 +5%）。MaxDD 为峰谷最大回撤（越低越稳健）。Calmar R = 年化收益 ÷ 最大回撤，衡量每承受 1% 回撤换取的收益。',
      ko: 'NAV는 자산을 기준 100으로 정규화한 값(105 = +5% 수익)입니다. MaxDD는 고점 대비 최대 하락폭이며, Calmar R은 연환산 수익률을 MaxDD로 나눈 위험 대비 수익 지표입니다.',
    },
  },
  {
    id: 'is-val-oos',
    category: 'validation',
    version: 'v4.0.21',
    aliases: ['is', 'val', 'oos', 'in-sample', 'out-of-sample', 'overfit', 'walk-forward', 'embargo'],
    term: {
      vi: 'Tách bạch IS / Val / OOS (Chống Overfitting)',
      en: 'IS / Validation / OOS Split (Anti-Overfitting)',
      zh: 'IS / 验证集 / OOS 样本外隔离（防过拟合）',
      ko: 'IS / 검증 / OOS 분리 (과적합 방지)',
    },
    desc: {
      vi: 'Nghiên cứu chỉ dùng dữ liệu Train (2020–2023) và Validation (2024–2025), khóa chặt không chạm dữ liệu 2026+. Paper OOS chạy tiến về phía trước trên thị trường thực để chứng minh chiến lược không phải "học vẹt" quá khứ.',
      en: 'Strategy design is strictly restricted to Train (2020–2023) and Validation (2024–2025), keeping 2026+ untouched. Live Paper OOS observes forward unseen market data to verify real edge without hindsight bias.',
      zh: '研究严格限定在训练集（2020–2023）与验证集（2024–2025），彻底封存 2026+ 数据。实盘 Paper OOS 在未知未来行情中前向验证，杜绝过拟合。',
      ko: '전략 연구는 학습(2020–2023)과 검증(2024–2025) 구간으로 엄격히 제한하며 2026년 이후 데이터는 건드리지 않습니다. Paper OOS는 실제 미래 장세에서 전진 검증을 수행합니다.',
    },
  },
  {
    id: 'vip6-vs-stress',
    category: 'validation',
    version: 'v4.0.21',
    aliases: ['vip6', 'stress', 'cost scenario', 'chi phi', '50bps', '10bps'],
    term: {
      vi: '2 Kịch bản chi phí: VIP6 vs Stress (50 bps)',
      en: 'Dual Cost Scenarios: VIP6 vs Stress (50 bps)',
      zh: '双成本场景：VIP6 标准 vs Stress 压力 (50 bps)',
      ko: '2가지 비용 시나리오: VIP6 vs 스트레스 (50 bps)',
    },
    desc: {
      vi: 'VIP6 (2.5 bps phí + 10 bps trượt giá) mô phỏng giao dịch thực tế ổn định. Stress (5 bps phí + 50 bps trượt giá mỗi chiều Market) là bài thử cực khắc nghiệt để kiểm tra sức sống của phương pháp khi thị trường trượt giá mạnh.',
      en: 'VIP6 (2.5 bps fee + 10 bps slip) reflects normal execution costs. Stress (5 bps fee + 50 bps slip per market leg) intentionally applies 5× harsher slippage to test strategy survival under poor liquidity.',
      zh: 'VIP6（2.5 bps 手续费 + 10 bps 滑点）模拟常规实盘成本；Stress（5 bps 手续费 + 50 bps 市价滑点）以 5 倍严苛滑点测试策略在极端流动性下的生存能力。',
      ko: 'VIP6(수수료 2.5 bps + 슬리피지 10 bps)는 일반 실거래 비용이며, Stress(5 bps + 50 bps)는 유동성이 나쁜 극한 장세에서의 생존력을 시험합니다.',
    },
  },
  {
    id: 'sha256-live-gate',
    category: 'validation',
    version: 'v4.0.27',
    aliases: ['sha-256', 'sha256', 'live_gate', 'not_granted', 'live_activated', 'fail-closed', 'manifest'],
    term: {
      vi: 'Khóa SHA-256, Fail-Closed & Cổng Tiền Thật (Live Gate)',
      en: 'SHA-256 Lock, Fail-Closed Serving & Live Promotion Gate',
      zh: 'SHA-256 锁定、故障闭锁与实盘晋级门禁',
      ko: 'SHA-256 잠금, Fail-Closed & 실전 승격 게이트',
    },
    desc: {
      vi: 'SHA-256 là dấu vân tay số niêm phong cấu hình để đảm bảo bằng chứng kiểm nghiệm không bị sửa lén. Fail-Closed nghĩa là thiếu dữ liệu hoặc lệch mã băm thì hệ thống từ chối vào lệnh thay vì đoán mò. Cổng tiền thật chỉ mở sau khi đủ 28 ngày quan sát, ≥ 100 sự kiện độc lập và độ tin cậy thống kê 95% > 0.',
      en: 'SHA-256 hashes seal strategy rules and model bundles against silent tampering. Fail-Closed refuses entries whenever data is stale or hashes mismatch. Live Gate requires ≥ 28 observed days, ≥ 100 independent events, and positive 95% lower confidence bound before unlocking real capital.',
      zh: 'SHA-256 哈希封印策略规则与模型包以防篡改；Fail-Closed 在数据缺失或校验不匹配时强制拒单；实盘门禁要求至少 28 天观测、≥ 100 次独立事件及 95% 置信下界 > 0 才允许解锁实盘。',
      ko: 'SHA-256 해시는 규칙 변조를 방지하고, Fail-Closed는 데이터 누락·지연 시 진입을 거부합니다. 실전 게이트는 28일 이상 관측, 100건 이상 독립 이벤트, 95% 신뢰 하한 > 0 충족 전까지 실거래를 잠급니다.',
    },
  },
  {
    id: 'derivatives-oi-taker',
    category: 'signals',
    version: 'V3.1',
    aliases: ['oi', 'open interest', 'taker', 'distribution', 'brier', 'precision', 'recall'],
    term: {
      vi: 'Open Interest (OI) & Tỷ lệ Taker Sell / Buy (Radar V3.1)',
      en: 'Open Interest (OI) & Taker Sell / Buy Ratio (V3.1 Radar)',
      zh: '未平仓合约 (OI) 与主动卖单比率（V3.1 雷达）',
      ko: '미결제약정 (OI) & 테이커 매도 비율 (V3.1 레이더)',
    },
    desc: {
      vi: 'OI là tổng khối lượng hợp đồng phái sinh đang mở; OI tăng mạnh nhưng giá chững lại kèm Taker Sell chủ động chiếm ưu thế là dấu hiệu dòng tiền lớn đang phân phối hàng trên tab Radar V3.1.',
      en: 'OI tracks total open futures contracts; surging OI while price stalls alongside dominant Taker Sell market orders indicates institutional distribution on the V3.1 Radar tab.',
      zh: 'OI 为全市场未平仓期货合约总量；OI 飙升但价格滞涨且主动卖单占优，是 V3.1 雷达上典型的资金派发信号。',
      ko: 'OI는 전체 선물 미결제약정 규모이며, 가격 정체 속 OI 급증과 테이커 매도 우위는 V3.1 레이더의 전형적인 분산(물량 출회) 징후입니다.',
    },
  },
];
