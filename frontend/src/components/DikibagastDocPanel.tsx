import React, { useEffect, useState } from 'react';
import { GitMerge, CheckCircle2, BarChart3, Lock, ShieldCheck } from 'lucide-react';
import { useTranslation } from '../i18n/LanguageContext';
import { useCapital } from '../contexts/CapitalContext';
import { LiquidityCapacityBanner } from './LiquidityCapacityBanner';

interface HandoffRegInfo {
  handoff_verified?: boolean;
  handoff_run_id?: string;
  handoff_sha256?: string;
  handoff_summary?: {
    reference_entries_count?: number;
    archive_sha256?: string;
  } | null;
}

export const DikibagastDocPanel: React.FC = () => {
  const { language } = useTranslation();
  const { scaleUsdFromBase, formatUsd, tierLabel, isScaledReference } = useCapital();
  const [handoff, setHandoff] = useState<HandoffRegInfo | null>(null);

  useEffect(() => {
    let active = true;
    fetch('/api/strategies/registry')
      .then((res) => (res.ok ? res.json() : null))
      .then((json) => {
        if (!active || !json?.strategies) return;
        const found = (json.strategies as Array<{ strategy_id: string } & HandoffRegInfo>).find(
          (s) => s.strategy_id === 'dikibagast_ema_rsi_1h'
        );
        if (found) setHandoff(found);
      })
      .catch(() => {
        // fallback to frozen static metadata
      });
    return () => {
      active = false;
    };
  }, []);

  const tr = (vi: string, en: string, zh: string, ko: string) =>
    language === 'en' ? en : language === 'zh' ? zh : language === 'ko' ? ko : vi;
  const handoffShortSha = handoff?.handoff_sha256 ? handoff.handoff_sha256.slice(0, 12) : 'af4af28e7c9d';
  const refCount = handoff?.handoff_summary?.reference_entries_count ?? 30;

  return (
    <div className="flex-1 min-h-0 overflow-y-auto pr-1 pb-16 space-y-4 text-xs text-slate-300">
      <LiquidityCapacityBanner track="C_DIKIBAGAST" />
      {/* Header */}
      <div className="rounded-xl border border-cyan-500/30 bg-slate-900/80 p-4">
        <div className="flex flex-wrap items-center gap-2 mb-2">
          <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/40 bg-cyan-500/15 px-2.5 py-0.5 text-[10px] font-bold text-cyan-300">
            <GitMerge className="w-3 h-3" />
            {tr('Nhánh C · Port từ FreqPilot (freqpilot.dev)', 'Track C · Ported from FreqPilot (freqpilot.dev)', '分支 C · 源自 FreqPilot (freqpilot.dev)', '트랙 C · FreqPilot 검증 전략 이식')}
          </span>
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-mono text-emerald-300">
            <CheckCircle2 className="w-3 h-3" />
            Parity {refCount}/{refCount} (100%) · Handoff SHA {handoffShortSha}
          </span>
          <span className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-950 px-2.5 py-0.5 text-[10px] font-mono text-slate-300">
            <Lock className="w-3 h-3 text-amber-400" />
            Blended Shadow (30% Weight)
          </span>
        </div>
        <h2 className="text-base font-bold text-slate-100">
          {tr(
            'DikibagastEmaRsi1h — Chiến Lược Xu Hướng 2 Chiều Long/Short Trên BTC & ETH (1H)',
            'DikibagastEmaRsi1h — Dual-Direction Long/Short Trend Strategy on BTC & ETH (1H)',
            'DikibagastEmaRsi1h — BTC/ETH 1小时多空双向趋势策略',
            'DikibagastEmaRsi1h — BTC/ETH 1시간 롱·숏 양방향 추세 전략'
          )}
        </h2>
        <p className="text-slate-400 mt-1 leading-relaxed">
          {tr(
            'Được tuyển chọn từ 15 chiến lược đã kiểm toán trên FreqPilot Studio (Freqtrade 2026.9, vốn chuẩn $10,000, Isolated 1x). Nhánh C bổ sung vế LONG và tài sản thanh khoản sâu nhất (BTCUSDT & ETHUSDT) nhằm triệt tiêu rủi ro tương quan khi thị trường tăng mạnh bất lợi cho Nhánh A & Nhánh B.',
            'Selected from 15 audited strategies on FreqPilot Studio (official Freqtrade 2026.9, $10,000 standard wallet, 1x Isolated). Track C adds a LONG leg on deep-liquidity majors (BTCUSDT & ETHUSDT) to diversify and balance Tracks A & B (both Short-only).',
            '从 FreqPilot Studio 15 个审计策略中精选而出（官方 Freqtrade 2026.9，$10,000 标准本金，1x 逐仓）。分支 C 补充了 BTC/ETH 的做多与双向趋势腿，用于对冲分支 A/B 纯做空在强牛行情下的同向风险。',
            'FreqPilot Studio에서 감사된 15개 전략 중 선별(공식 Freqtrade 2026.9, 표준 $10,000, 1x 격리). 트랙 C는 BTC/ETH 롱·숏 양방향 추세로 트랙 A·B(숏 전용)의 상승장 상관 리스크를 분산합니다.'
          )}
        </p>
      </div>

      {/* Audit Evidence */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
        <div className="flex items-center gap-2 text-amber-300 font-bold uppercase tracking-wider text-xs">
          <BarChart3 className="w-4 h-4" />
          {tr('1. Bằng Chứng Kiểm Định Đóng Băng Từ FreqPilot (run b9f8eb39c3 · 6,7 Tháng)', '1. Frozen FreqPilot Audit Evidence (run b9f8eb39c3 · 6.7 Months)', '1. FreqPilot 冻结审计证据 (run b9f8eb39c3 · 6.7个月)', '1. FreqPilot 동결 감사 증거 (run b9f8eb39c3 · 6.7개월)')}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 font-mono">
          <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-3">
            <div className="text-[10px] text-slate-500">
              {tr(`Kỳ 6,7 tháng (${tierLabel} · 5m)`, `6.7m Audit (${tierLabel} · 5m)`, `6.7个月审计 (${tierLabel} · 5m)`, `6.7개월 감사 (${tierLabel} · 5m)`)}
            </div>
            <div className="text-sm font-bold text-emerald-400 mt-1">
              +4.79% ({formatUsd(scaleUsdFromBase(478.54), { signed: true })})
            </div>
            <div className="text-[11px] text-slate-400 mt-0.5">
              30 {tr('lệnh', 'trades', '笔', '건')} · MaxDD 0.86% · PF 3.69{isScaledReference ? ' · 5× ref' : ''}
            </div>
          </div>
          <div className="rounded-lg border border-emerald-900/50 bg-emerald-950/15 p-3">
            <div className="text-[10px] text-emerald-300">{tr('Ma trận Độ nhạy 2D (3×3)', '2D Sensitivity Matrix (3×3)', '二维敏感度矩阵 (3×3)', '2D 민감도 행렬 (3×3)')}</div>
            <div className="text-sm font-bold text-emerald-300 mt-1">9/9 {tr('ô đều dương', 'cells positive', '格全正', '셀 모두 플러스')}</div>
            <div className="text-[11px] text-slate-400 mt-0.5">
              {formatUsd(scaleUsdFromBase(279.89), { signed: true })} → {formatUsd(scaleUsdFromBase(497.65), { signed: true })} · DD 0.40%–1.91%
            </div>
          </div>
          <div className="rounded-lg border border-cyan-900/50 bg-cyan-950/15 p-3">
            <div className="text-[10px] text-cyan-300">{tr('Holdout niêm phong & Parity', 'Sealed Holdout & Parity', '封存样本外与一致性', '홀드아웃 & 패리티')}</div>
            <div className="text-sm font-bold text-cyan-300 mt-1">
              Baseline {formatUsd(scaleUsdFromBase(94.44), { signed: true })} (PF 3.29)
            </div>
            <div className="text-[11px] text-slate-400 mt-0.5">Lookahead=false · Parity 30/30 (17 BTC + 13 ETH)</div>
          </div>
        </div>
      </div>

      {/* Exact Rules */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-2.5">
        <div className="flex items-center gap-2 text-emerald-300 font-bold uppercase tracking-wider text-xs">
          <ShieldCheck className="w-4 h-4" />
          {tr('2. Công Thức Tham Số Gốc (Baseline — Không Tối Ưu Overfit)', '2. Exact Baseline Rules (Unoptimized — Holdout Winner)', '2. 原始基线规则（未过拟合调参）', '2. 기준선 규칙 (과최적화 배제)')}
        </div>
        <ul className="space-y-1.5 text-slate-300 list-disc pl-4 leading-relaxed">
          <li>
            <strong>{tr('Chỉ báo chuẩn TA-Lib:', 'TA-Lib Exact Indicators:', 'TA-Lib 精确指标:', 'TA-Lib 일치 지표:')}</strong>{' '}
            <code className="text-cyan-300">EMA(50)</code>, <code className="text-cyan-300">EMA(100)</code> (khởi tạo SMA), độ dốc 21 nến{' '}
            <code className="text-cyan-300">slope = EMA100 - EMA100[t-21]</code>,{' '}
            <code className="text-cyan-300">ATR(14)</code> &amp; <code className="text-cyan-300">RSI(14)</code> (Wilder RMA), tách biệt{' '}
            <code className="text-cyan-300">|EMA50 - EMA100| &ge; 2.0 × ATR14</code>.
          </li>
          <li>
            <strong>{tr('Vào LONG:', 'Enter LONG:', '做多入场:', '롱 진입:')}</strong>{' '}
            <code className="text-emerald-300">EMA50 &gt; EMA100</code> &amp; <code className="text-emerald-300">slope &gt; 0</code> &amp;{' '}
            <code className="text-emerald-300">sep</code> &amp; <code className="text-emerald-300">60 &lt; RSI14 &lt; 80</code>.
          </li>
          <li>
            <strong>{tr('Vào SHORT:', 'Enter SHORT:', '做空入场:', '숏 진입:')}</strong>{' '}
            <code className="text-rose-300">EMA50 &lt; EMA100</code> &amp; <code className="text-rose-300">slope &lt; 0</code> &amp;{' '}
            <code className="text-rose-300">sep</code> &amp; <code className="text-rose-300">20 &lt; RSI14 &lt; 40</code>.
          </li>
          <li>
            <strong>{tr('Thoát lệnh (Signal Exit + SL phòng thiên nga đen):', 'Exit Rules (Signal Exit + Catastrophe SL):', '离场规则 (信号离场 + 极端止损):', '청산 규칙 (신호 청산 + 안전 손절):')}</strong>{' '}
            Thoát LONG khi <code className="text-amber-300">EMA50 &lt; EMA100</code> hoặc <code className="text-amber-300">RSI14 &ge; 80</code>; thoát SHORT khi{' '}
            <code className="text-amber-300">EMA50 &gt; EMA100</code> hoặc <code className="text-amber-300">RSI14 &le; 20</code>; SL cứng bảo vệ <code className="text-rose-300">-25%</code>.
          </li>
        </ul>
      </div>
    </div>
  );
};
