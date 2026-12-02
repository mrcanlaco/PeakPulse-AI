import React from 'react';
import { AlertTriangle, CheckCircle2, Info, ShieldAlert } from 'lucide-react';
import { useCapital } from '../contexts/CapitalContext';
import { useTranslation } from '../i18n/LanguageContext';

export type CapacityTrack = 'A_FIBO' | 'B_PUMP' | 'C_DIKIBAGAST' | 'BLENDED' | 'LIVE_PAPER';

interface LiquidityCapacityBannerProps {
  track: CapacityTrack;
  /** Optional actual $10k equity for LIVE_PAPER reference notice */
  liveEquity10k?: number | null;
}

export const LiquidityCapacityBanner: React.FC<LiquidityCapacityBannerProps> = ({
  track,
  liveEquity10k,
}) => {
  const { capitalUsd, formatUsd } = useCapital();
  const { language } = useTranslation();

  const pick = (vi: string, en: string, zh: string, ko: string) =>
    language === 'en' ? en : language === 'zh' ? zh : language === 'ko' ? ko : vi;

  if (capitalUsd === 10000) {
    if (track === 'LIVE_PAPER') return null;
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-1.5 text-[11px] text-slate-400">
        <div className="flex items-center gap-1.5">
          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
          <span>
            {pick(
              'Nền cơ sở chuẩn $10,000 USD (đồng nhất Shadow · Live Paper · Backtest · FreqPilot).',
              'Unified $10,000 USD base (consistent across Shadow · Live Paper · Backtest · FreqPilot).',
              '统一 $10,000 USD 基准资金（影子盘 · 模拟实盘 · 回测 · FreqPilot 同口径）。',
              '통합 $10,000 USD 기준 자본 (섀도우 · 실전 페이퍼 · 백테스트 · FreqPilot 동일 기준).'
            )}
          </span>
        </div>
        <span className="font-mono text-[10px] text-slate-500">
          {pick(
            'Chuyển $50k ở thanh trên để xem quy đổi & sức chứa L2',
            'Switch to $50k in header for scaled sizing & L2 capacity check',
            '可在顶部切换 $50k 查看缩放仓位与 L2 承载力',
            '상단에서 $50k로 전환하여 스케일 및 L2 용량 확인'
          )}
        </span>
      </div>
    );
  }

  if (track === 'B_PUMP') {
    return (
      <div className="flex items-start gap-2 rounded-lg border border-rose-500/40 bg-rose-950/25 px-3 py-2 text-[11px] text-rose-200">
        <ShieldAlert className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
        <div className="space-y-0.5">
          <div className="font-semibold text-rose-300">
            {pick(
              'Cảnh báo sức chứa thanh khoản L2 ở mức $50,000 (Nhánh B · Pump-Dump đơn lẻ)',
              'L2 Liquidity Capacity Warning at $50,000 (Standalone Track B · Pump-Dump)',
              '$50,000 规模 L2 流动性容量警告（独立分支 B · 小市值拉砸）',
              '$50,000 규모 L2 유동성 용량 경고 (단독 트랙 B · 펌프덤프)'
            )}
          </div>
          <p className="text-rose-200/85 leading-relaxed">
            {pick(
              'Số liệu dưới đây quy đổi tuyến tính 5× từ nền $10,000 (5% vốn = $2,500/lệnh). Tuy nhiên sổ lệnh thực micro-cap ($10M–$500M) chỉ có độ sâu 50 bps khoảng $10k–$25k, nên lệnh thị trường $2,500 có thể nuốt 10–25% sổ lệnh và tăng trượt giá mạnh. Với vốn $50k nên giới hạn trần lệnh $500–$1,000, nâng lọc bid50 ≥ $50k, hoặc phân bổ qua Danh mục Hỗn hợp (A+B+C).',
              'Figures below scale 5× linearly from the $10,000 base (5% NAV = $2,500/trade). Actual micro-cap ($10M–$500M) L2 bid depth within 50 bps often sits at $10k–$25k, so a $2,500 market short consumes 10–25% of depth and spikes slippage. At $50k, cap standalone B to $500–$1,000/trade, raise bid50 ≥ $50k, or allocate via Blended (A+B+C).',
              '以下数值基于 $10,000 按 5× 线性折算（单笔 5% = $2,500）。但小市值合约 50 bps 内买盘深度常仅 $10k–$25k，单笔 $2,500 市价空单会吃掉 10–25% 深度并放大滑点。$50k 资金建议单笔封顶 $500–$1,000、提高深度阈值至 $50k，或通过混合组合 (A+B+C) 配置。',
              '아래 수치는 $10,000 기준의 5배 선형 환산(5% = $2,500/건)입니다. 소형주 50bps 호가 깊이가 $10k–$25k 수준인 경우가 많아 $2,500 시장가 숏은 슬리피지를 급증시킵니다. $50k 자본에서는 건당 $500–$1,000 상한, bid50 ≥ $50k 상향 또는 혼합 포트폴리오(A+B+C) 배분을 권장합니다.'
            )}
          </p>
        </div>
      </div>
    );
  }

  if (track === 'A_FIBO') {
    return (
      <div className="flex items-start gap-2 rounded-lg border border-amber-500/35 bg-amber-950/20 px-3 py-2 text-[11px] text-amber-200">
        <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
        <div className="space-y-0.5">
          <div className="font-semibold text-amber-300">
            {pick(
              'Chế độ tham chiếu $50,000 (5× từ nền $10k) · Sức chứa L2: Tốt ở Top-35, thận trọng Top 36–50',
              '$50,000 Reference Mode (5× from $10k base) · L2 Capacity: Strong on Top-35, moderate on Rank 36–50',
              '$50,000 参考模式（基于 $10k 折算 5×）· L2 承载力：Top-35 良好，第 36–50 名需关注滑点',
              '$50,000 참조 모드 ($10k 기준 5×) · L2 용량: Top-35 양호, 36–50위 슬리피지 유의'
            )}
          </div>
          <p className="text-amber-200/85 leading-relaxed">
            {pick(
              'Quy mô 1 lệnh ở $50k là $3,000–$10,000 (lỗ SL tối đa $250 = 0.5% NAV). Nhóm Top-35 tải tốt; nhóm đuôi Rank 36–50 (đã giảm size 0.5× còn $1,500–$5,000) có thể trượt giá thực thêm ~3–10 bps so với $10k — khuyến nghị ưu tiên lệnh Limit Pullback.',
              'Per-trade notional at $50k is $3,000–$10,000 (max SL $250 = 0.5% NAV). Top-35 pairs absorb this cleanly; Rank 36–50 tail pairs (already halved to $1,500–$5,000) may see +3–10 bps extra L2 impact vs $10k — prefer Limit Pullback entries.',
              '$50k 下单笔名义仓位为 $3,000–$10,000（最大止损 $250 = 0.5% NAV）。Top-35 承载良好；第 36–50 名尾部币种（已减半至 $1,500–$5,000）实盘滑点可能比 $10k 多 3–10 bps，建议优先使用限价回踩入场。',
              '$50k 기준 건당 포지션은 $3,000–$10,000(최대 손절 $250 = 0.5% NAV)입니다. Top-35는 원활하나 36–50위 종목(0.5× 축소 적용)은 $10k 대비 3–10bps 추가 슬리피지가 발생할 수 있어 지정가 진입을 권장합니다.'
            )}
          </p>
        </div>
      </div>
    );
  }

  if (track === 'BLENDED' || track === 'C_DIKIBAGAST') {
    return (
      <div className="flex items-start gap-2 rounded-lg border border-emerald-500/35 bg-emerald-950/20 px-3 py-2 text-[11px] text-emerald-200">
        <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
        <div className="space-y-0.5">
          <div className="font-semibold text-emerald-300">
            {track === 'BLENDED'
              ? pick(
                  'Chế độ tham chiếu $50,000 (5× từ nền $10k) · Sức chứa L2: Tải tốt cho Danh mục Hỗn hợp A+B+C',
                  '$50,000 Reference Mode (5× from $10k base) · L2 Capacity: Healthy for Blended Portfolio A+B+C',
                  '$50,000 参考模式（基于 $10k 折算 5×）· L2 承载力：混合组合 A+B+C 承载良好',
                  '$50,000 참조 모드 ($10k 기준 5×) · L2 용량: 혼합 포트폴리오 A+B+C 적합'
                )
              : pick(
                  'Chế độ tham chiếu $50,000 (5× từ nền $10k) · Sức chứa L2: Dư dả trên BTC & ETH',
                  '$50,000 Reference Mode (5× from $10k base) · L2 Capacity: Deep liquidity on BTC & ETH',
                  '$50,000 参考模式（基于 $10k 折算 5×）· L2 承载力：BTC 与 ETH 深度充裕',
                  '$50,000 참조 모드 ($10k 기준 5×) · L2 용량: BTC & ETH 유동성 충분'
                )}
          </div>
          <p className="text-emerald-200/85 leading-relaxed">
            {track === 'BLENDED'
              ? pick(
                  'Nhờ chia tỷ trọng 50/20/30, ở vốn $50k kích thước lệnh mỗi nhánh là A ~$2.5k–$5k · B ~$500–$1,250 · C ~$7.5k–$12.5k (BTC/ETH). Lệnh micro-cap Nhánh B vẫn nhỏ gọn nằm trong độ sâu L2, giúp danh mục hỗn hợp mở rộng vốn lên $50k mượt hơn nhiều so với đánh đơn lẻ.',
                  'With 50/20/30 weights at $50k, per-trade notionals stay balanced: A ~$2.5k–$5k · B ~$500–$1,250 · C ~$7.5k–$12.5k (BTC/ETH). Keeping Track B small inside the blend preserves L2 execution quality far better than scaling Track B standalone.',
                  '按 50/20/30 权重分配，$50k 下各分支单笔规模为 A ~$2.5k–$5k · B ~$500–$1,250 · C ~$7.5k–$12.5k (BTC/ETH)，小市值单笔依然可控，扩容至 $50k 明显优于单策略运行。',
                  '50/20/30 비중 배분 덕분에 $50k에서도 건당 규모가 A ~$2.5k–$5k · B ~$500–$1,250 · C ~$7.5k–$12.5k(BTC/ETH)로 균형을 이루어 단독 운용보다 훨씬 안정적으로 확장할 수 있습니다.'
                )
              : pick(
                  'Chiến lược chỉ giao dịch BTCUSDT và ETHUSDT (~$15k–$25k/lệnh ở mức $50k) nên tác động sổ lệnh gần như bằng 0 (~0–2 bps), kết quả quy đổi tuyến tính rất sát thực tế.',
                  'Trades only BTCUSDT and ETHUSDT (~$15k–$25k/trade at $50k), where L2 orderbook impact stays near 0–2 bps, making 5× linear scaling highly realistic.',
                  '仅交易 BTCUSDT 与 ETHUSDT（$50k 下单笔约 $15k–$25k），盘口冲击仅 0–2 bps，5× 线性折算高度贴近实盘。',
                  'BTCUSDT 및 ETHUSDT만 거래($50k 기준 건당 $15k–$25k)하므로 L2 충격이 0–2bps 수준으로 5× 선형 환산이 실전과 매우 유사합니다.'
                )}
          </p>
        </div>
      </div>
    );
  }

  const scaledEq = liveEquity10k != null ? liveEquity10k * 5 : null;
  const scaledPnl = liveEquity10k != null ? (liveEquity10k - 10000) * 5 : null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-sky-500/35 bg-sky-950/20 px-3 py-2 text-[11px] text-sky-200">
      <div className="flex items-start gap-2">
        <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
        <span>
          {pick(
            'Sổ Paper VPS đang chạy thực tế trên vốn gốc $10,000 (SL tối đa $50/lệnh, không sửa số dư gốc).',
            'The live VPS Paper account executes on its real $10,000 base wallet ($50 max SL/trade; raw ledger untouched).',
            'VPS 模拟实盘账户实际运行于 $10,000 基准资金（单笔最大止损 $50，原始账本保持不变）。',
            'VPS 페이퍼 계좌는 실제 $10,000 기준 자본으로 실행 중입니다(건당 최대 손절 $50, 원장 변경 없음).'
          )}
        </span>
      </div>
      {scaledEq != null && scaledPnl != null && (
        <span className="font-mono font-semibold text-sky-300">
          {pick('Quy đổi $50k: ', '$50k Ref: ', '$50k 折算: ', '$50k 환산: ')}
          {formatUsd(scaledEq)} ({formatUsd(scaledPnl, { signed: true })} · SL $250)
        </span>
      )}
    </div>
  );
};
