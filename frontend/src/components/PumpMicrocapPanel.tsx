import { SnapshotTime } from './SnapshotTime';
import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Database, Flame, RefreshCw, ShieldAlert } from 'lucide-react';
import { useTranslation } from '../i18n/LanguageContext';
import { useCapital } from '../contexts/CapitalContext';
import { LiquidityCapacityBanner } from './LiquidityCapacityBanner';

interface PumpMicrocapItem {
  symbol: string;
  name?: string;
  cmc_url?: string | null;
  stage: 'WEAKNESS_OBSERVED' | 'OVERHEATED_PUMP' | 'WATCH_OUT_OF_BAND' | string;
  price: number;
  price_change_24h_pct: number;
  volume_24h_usd: number;
  market_cap_usd: number | null;
  fdv_usd: number | null;
  market_cap_band: 'IN_RANGE_10M_500M' | 'UNDER_10M' | 'OVER_500M' | 'UNKNOWN_MCAP' | string;
  market_cap_source: string;
  pump_pct_5d: number | null;
  drawdown_from_peak_pct: number | null;
  h1_return_pct: number | null;
  failed_bounce_below_peak: boolean | null;
  taker_buy_ratio_1h: number | null;
  oi_qty: number | null;
  oi_qty_change_1h_pct: number | null;
  spread_bps: number | null;
  bid_depth_usd_50bps: number | null;
  funding_rate_bps: number | null;
  funding_carry_warning: boolean;
}

interface ShadowAccount {
  account_id: string;
  scenario_id: string;
  initial_equity?: number;
  equity: number;
  net_return_pct: number;
  max_dd_pct: number;
  open_positions_count: number;
  closed_trades_count: number;
  win_rate_pct: number | null;
  fees_pct: number;
  slippage_pct: number;
  funding_pct: number;
  rejected?: Record<string, number>;
  open_positions?: Array<{
    id: string;
    symbol: string;
    entry_price: number;
    mark_price: number;
    active_stop: number;
    sl_ratchet_state?: string;
    tp1_hit?: boolean;
    rem?: number;
    realized_pnl?: number;
    qty?: number;
  }>;
}

interface PumpMicrocapSnapshot {
  status: string;
  updated_at: string | null;
  counts?: {
    gainers_scanned: number;
    in_band_10m_500m: number;
    weakness_observed: number;
    unknown_mcap: number;
  };
  pit_ledger?: {
    total_pit_records: number;
    in_band_pit_records: number;
    weakness_pit_records: number;
    unique_symbols: number;
  };
  shadow_paper?: {
    version?: string;
    orders_allowed?: boolean;
    accounts?: ShadowAccount[];
  } | null;
  items: PumpMicrocapItem[];
}

const fmtMcap = (val: number | null): string => {
  if (val == null || !Number.isFinite(val) || val <= 0) return 'N/A';
  if (val >= 1_000_000_000) return `$${(val / 1_000_000_000).toFixed(2)}B`;
  return `$${(val / 1_000_000).toFixed(1)}M`;
};

const fmtDepth = (val: number | null): string => {
  if (val == null || !Number.isFinite(val)) return '—';
  if (val >= 1_000_000) return `$${(val / 1_000_000).toFixed(1)}M`;
  if (val >= 1_000) return `$${(val / 1_000).toFixed(0)}K`;
  return `$${val.toFixed(0)}`;
};

const fmtPrice = (val: number): string => {
  if (!Number.isFinite(val) || val <= 0) return '—';
  if (val >= 100) return val.toFixed(2);
  if (val >= 1) return val.toFixed(4);
  if (val >= 0.01) return val.toFixed(5);
  return val.toFixed(6);
};

export const PumpMicrocapPanel: React.FC<{
  onSelectSymbol: (symbol: string) => void;
}> = ({ onSelectSymbol }) => {
  const { language } = useTranslation();
  const { scaleEquityFromBase, formatUsd, tierLabel, isScaledReference } = useCapital();
  const tr = (vi: string, en: string, zh: string, ko: string) =>
    language === 'en' ? en : language === 'zh' ? zh : language === 'ko' ? ko : vi;

  const [snapshot, setSnapshot] = useState<PumpMicrocapSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [onlyTargetBand, setOnlyTargetBand] = useState(true);

  const loadSnapshot = useCallback(async () => {
    try {
      const res = await fetch('/api/pump-microcap/snapshot');
      if (!res.ok) return;
      const data = (await res.json()) as PumpMicrocapSnapshot;
      setSnapshot(data);
    } catch {
      // Keep last valid snapshot on transient network hiccup
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSnapshot();
    const timer = window.setInterval(() => void loadSnapshot(), 30_000);
    return () => window.clearInterval(timer);
  }, [loadSnapshot]);

  const allItems = snapshot?.items || [];
  const visibleItems = onlyTargetBand
    ? allItems.filter((it) => it.market_cap_band === 'IN_RANGE_10M_500M')
    : allItems;

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 sm:p-4 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-1.5">
            <h2 className="flex items-center gap-2 text-sm font-bold text-slate-100 sm:text-base">
              <Flame className="w-4 h-4 text-orange-300" />
              {tr(
                'Nhánh B · Pump-Dump ($10M–$500M)',
                'Track B · Pump-Dump ($10M–$500M)',
                '独立分支 B · 小市值拉砸 ($10M–$500M)',
                '독립 트랙 B · 펌프덤프 ($10M–$500M)'
              )}
            </h2>
            <span className="rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] font-mono text-slate-300">
              {tr('Độc lập với Fibo Short', 'Isolated from Fibo Short', '独立于 Fibo 做空', 'Fibo 숏과 완전 분리')}
            </span>
            <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[10px] font-mono text-cyan-300">
              <Database className="w-3 h-3" />
              {tr(
                `Sổ PIT: ${snapshot?.pit_ledger?.total_pit_records ?? '—'} mẫu (${snapshot?.pit_ledger?.in_band_pit_records ?? '—'} trong dải)`,
                `PIT Ledger: ${snapshot?.pit_ledger?.total_pit_records ?? '—'} rows (${snapshot?.pit_ledger?.in_band_pit_records ?? '—'} in-band)`,
                `PIT 记录: ${snapshot?.pit_ledger?.total_pit_records ?? '—'} 条 (${snapshot?.pit_ledger?.in_band_pit_records ?? '—'} 区间内)`,
                `PIT 원장: ${snapshot?.pit_ledger?.total_pit_records ?? '—'}건 (${snapshot?.pit_ledger?.in_band_pit_records ?? '—'}건 범위 내)`
              )}
            </span>
            <SnapshotTime value={snapshot?.updated_at} />
          </div>
          <p className="mt-1.5 text-xs text-slate-400">
            {tr(
              'Quét dữ liệu thực đã đối chiếu giá (không dùng điểm ML V3.1 đang Drift) · Chỉ quan sát thủ công, chưa gửi lệnh hay Telegram tự động.',
              'Price-verified raw market data (no drifted V3.1 ML score) · Manual observation only; no auto orders or Telegram alerts.',
              '价格校验后的真实盘面数据（停用已漂移的 V3.1 ML 评分）· 仅人工观察，不自动下单或推送 Telegram。',
              '가격 검증된 실데이터 (드리프트된 V3.1 ML 점수 제외) · 수동 관찰 전용, 자동 주문 및 텔레그램 미발송.'
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-mono">
          <button
            type="button"
            aria-pressed={onlyTargetBand}
            onClick={() => setOnlyTargetBand(true)}
            className={`px-2.5 py-1 rounded-lg border transition cursor-pointer ${
              onlyTargetBand
                ? 'bg-orange-500/20 text-orange-200 border-orange-500/50 font-bold'
                : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-200'
            }`}
          >
            {tr(
              `Chỉ $10M–$500M (${snapshot?.counts?.in_band_10m_500m ?? 0})`,
              `$10M–$500M Only (${snapshot?.counts?.in_band_10m_500m ?? 0})`,
              `仅 $10M–$500M (${snapshot?.counts?.in_band_10m_500m ?? 0})`,
              `$10M–$500M만 (${snapshot?.counts?.in_band_10m_500m ?? 0})`
            )}
          </button>
          <button
            type="button"
            aria-pressed={!onlyTargetBand}
            onClick={() => setOnlyTargetBand(false)}
            className={`px-2.5 py-1 rounded-lg border transition cursor-pointer ${
              !onlyTargetBand
                ? 'bg-slate-800 text-white border-slate-600 font-bold'
                : 'bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-200'
            }`}
          >
            {tr(`Tất cả tăng nóng (${allItems.length})`, `All Gainers (${allItems.length})`, `全部涨幅榜 (${allItems.length})`, `전체 급등 (${allItems.length})`)}
          </button>
          <button
            type="button"
            onClick={() => void loadSnapshot()}
            className="p-1.5 rounded-lg border border-slate-800 bg-slate-900 text-slate-400 hover:text-white transition cursor-pointer"
            title={tr('Làm mới', 'Refresh', '刷新', '새로고침')}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {isScaledReference && <LiquidityCapacityBanner track="B_PUMP" />}

      {snapshot?.shadow_paper?.accounts && snapshot.shadow_paper.accounts.length > 0 && (
        <details className="rounded-lg border border-slate-800 bg-slate-900/50">
          <summary className="cursor-pointer px-3 py-2 text-xs font-semibold text-slate-300">
            {tr('Tài khoản Shadow Paper', 'Shadow paper accounts', '影子模拟账户', '섀도우 페이퍼 계좌')} ({snapshot.shadow_paper.accounts.length})
          </summary>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 px-2 pb-2">
            {snapshot.shadow_paper.accounts.map((acc) => {
              const isVip6 = acc.scenario_id === 'standard_vip6';
              const totalRej = Object.values(acc.rejected || {}).reduce((s, v) => s + Number(v || 0), 0);
              const rejTip = Object.entries(acc.rejected || {})
                .map(([k, v]) => `${k}: ${v}`)
                .join(' · ');
              return (
                <div
                  key={acc.account_id}
                  className="rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2 text-xs font-mono space-y-1"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-bold border ${
                          isVip6
                            ? 'bg-emerald-950/70 text-emerald-300 border-emerald-700/50'
                            : 'bg-rose-950/70 text-rose-300 border-rose-700/50'
                        }`}
                      >
                        {isVip6
                          ? tr('Shadow Paper · VIP6 (2.5+15bps)', 'Shadow Paper · VIP6 (2.5+15bps)', '模拟盘 · VIP6 (2.5+15bps)', '섀도우 페이퍼 · VIP6 (2.5+15bps)')
                          : tr('Shadow Paper · Stress (5+50bps)', 'Shadow Paper · Stress (5+50bps)', '模拟盘 · 压力 (5+50bps)', '섀도우 페이퍼 · 스트레스 (5+50bps)')}
                      </span>
                      <span className="text-[11px] text-slate-200 font-semibold">
                        {formatUsd(scaleEquityFromBase(acc.equity, acc.initial_equity))}
                        <span className="ml-1 text-[10px] font-normal text-slate-500">({tierLabel})</span>
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className={`font-bold ${acc.net_return_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {acc.net_return_pct >= 0 ? `+${acc.net_return_pct.toFixed(2)}%` : `${acc.net_return_pct.toFixed(2)}%`}
                      </span>
                      <span className="text-[10px] text-rose-300">DD {acc.max_dd_pct.toFixed(2)}%</span>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-400">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span>
                        {tr(`Mở: ${acc.open_positions_count}/4`, `Open: ${acc.open_positions_count}/4`, `持仓: ${acc.open_positions_count}/4`, `보유: ${acc.open_positions_count}/4`)}
                      </span>
                      {(acc.open_positions || []).map((pos) => (
                        <button
                          key={pos.id}
                          type="button"
                          onClick={() => onSelectSymbol(pos.symbol)}
                          className="px-1.5 py-0.5 rounded bg-amber-950/70 text-amber-300 border border-amber-700/40 hover:border-amber-400 cursor-pointer"
                        >
                          {pos.symbol}{pos.tp1_hit ? ' ✓TP1' : ''}
                        </button>
                      ))}
                    </div>
                    <div className="flex items-center gap-2" title={rejTip || undefined}>
                      <span>{tr(`Đóng: ${acc.closed_trades_count}`, `Closed: ${acc.closed_trades_count}`, `已平: ${acc.closed_trades_count}`, `종료: ${acc.closed_trades_count}`)}</span>
                      <span>FR {acc.funding_pct >= 0 ? '+' : ''}{acc.funding_pct.toFixed(3)}%</span>
                      <span>{tr(`Lọc: ${totalRej}`, `Filtered: ${totalRej}`, `拦截: ${totalRej}`, `차단: ${totalRej}`)}</span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </details>
      )}

      {visibleItems.length === 0 ? (
        <div className="rounded-lg border border-slate-800/80 bg-slate-900/50 p-4 text-xs text-slate-400 text-center">
          {loading
            ? tr('Đang tải dữ liệu Pump-Dump PIT…', 'Loading Pump-Dump PIT data…', '正在加载 PIT 扫描数据…', 'Pump-Dump PIT 데이터 불러오는 중…')
            : onlyTargetBand && allItems.length > 0
            ? tr(
                `Hiện chưa có mã bơm nóng ≥ 12%/24h nào nằm trong dải vốn hóa $10M–$500M (${allItems.length} mã khác đang ở ngoài dải hoặc chưa có MCap).`,
                `No ≥12%/24h gainers currently fall inside $10M–$500M (${allItems.length} other gainers are out of band or missing verified MCap).`,
                `当前没有涨幅 ≥12%/24h 且市值在 $10M–$500M 区间的币种（另有 ${allItems.length} 个在区间外或缺少已校验市值）。`,
                `현재 24h +12% 이상 급등 중 $10M–$500M 시총 구간에 해당하는 코인이 없습니다 (기타 ${allItems.length}개는 범위 외 또는 시총 미확인).`
              )
            : tr(
                'Đang chờ chu kỳ quét Pump-Dump đầu tiên hoàn tất (hoặc thị trường hiện không có mã bơm nóng ≥ 12%/24h).',
                'Waiting for the next Pump-Dump scan cycle (or no symbols currently exceed +12%/24h).',
                '等待下一轮小市值拉砸扫描（或当前无 24h 涨幅 ≥12% 的合约）。',
                '다음 펌프덤프 스캔 주기를 대기 중입니다 (또는 현재 24h +12% 이상 종목 없음).'
              )}
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-xs font-mono text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                <th scope="col" className="sticky left-0 bg-slate-950 py-2 px-2">Coin</th>
                <th className="py-2 px-2 text-right">{tr('Vốn hóa', 'MCap', '流通市值', '시총')}</th>
                <th className="py-2 px-2 text-right">{tr('Pump 5D / Từ đỉnh', '5D Pump / Off Peak', '5日涨幅 / 距顶', '5일 펌프 / 고점대비')}</th>
                <th className="py-2 px-2 text-right">{tr('Nến 1H', '1H Bar', '1H 涨跌', '1H 캔들')}</th>
                <th className="py-2 px-2 text-right">Funding</th>
                <th className="py-2 px-2 text-right">{tr('OI Qty 1H', 'OI Qty 1H', '持仓量 1H', 'OI 수량 1H')}</th>
                <th className="py-2 px-2 text-right">{tr('Spread / Depth', 'Spread / Depth', '点差 / 深度', '스프레드 / 호가')}</th>
                <th className="py-2 px-2 text-right">{tr('Trạng thái', 'Stage', '状态', '상태')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {visibleItems.map((it) => {
                const inBand = it.market_cap_band === 'IN_RANGE_10M_500M';
                return (
                  <tr
                    key={it.symbol}
                    onClick={() => onSelectSymbol(it.symbol)}
                    className="cursor-pointer hover:bg-slate-900/80 transition"
                  >
                    <td className="sticky left-0 bg-slate-950 py-2 px-2">
                      <button type="button" className="font-bold text-slate-100 hover:underline">{it.symbol}</button>
                      <div className="text-[10px] text-slate-500">
                        ${fmtPrice(it.price)} · +{it.price_change_24h_pct.toFixed(1)}% 24h
                      </div>
                    </td>
                    <td className="py-2 px-2 text-right">
                      <span
                        className={`px-1.5 py-0.5 rounded text-[11px] font-bold ${
                          inBand
                            ? 'bg-emerald-950/70 text-emerald-300 border border-emerald-700/40'
                            : 'text-slate-400'
                        }`}
                      >
                        {fmtMcap(it.market_cap_usd)}
                      </span>
                      {it.fdv_usd != null && (
                        <div className="text-[10px] text-slate-500 mt-0.5">FDV {fmtMcap(it.fdv_usd)}</div>
                      )}
                    </td>
                    <td className="py-2 px-2 text-right">
                      <div className="text-amber-300 font-bold">
                        {it.pump_pct_5d != null ? `+${it.pump_pct_5d.toFixed(1)}%` : '—'}
                      </div>
                      <div className="text-[10px] text-slate-400">
                        {it.drawdown_from_peak_pct != null ? `-${it.drawdown_from_peak_pct.toFixed(1)}%` : '—'}
                      </div>
                    </td>
                    <td className="py-2 px-2 text-right">
                      <span
                        className={
                          it.h1_return_pct == null
                            ? 'text-slate-500'
                            : it.h1_return_pct < 0
                            ? 'text-rose-300 font-bold'
                            : 'text-emerald-400'
                        }
                      >
                        {it.h1_return_pct != null
                          ? `${it.h1_return_pct >= 0 ? '+' : ''}${it.h1_return_pct.toFixed(2)}%`
                          : '—'}
                      </span>
                      {it.failed_bounce_below_peak && (
                        <div className="text-[9px] text-amber-300">H2 ↓</div>
                      )}
                    </td>
                    <td className="py-2 px-2 text-right">
                      <span
                        className={
                          it.funding_carry_warning
                            ? 'text-rose-300 font-bold inline-flex items-center gap-0.5'
                            : 'text-slate-300'
                        }
                      >
                        {it.funding_carry_warning && <AlertTriangle className="w-3 h-3" />}
                        {it.funding_rate_bps != null
                          ? `${it.funding_rate_bps >= 0 ? '+' : ''}${it.funding_rate_bps.toFixed(2)}bps`
                          : '—'}
                      </span>
                    </td>
                    <td className="py-2 px-2 text-right text-slate-300">
                      {it.oi_qty_change_1h_pct != null
                        ? `${it.oi_qty_change_1h_pct >= 0 ? '+' : ''}${it.oi_qty_change_1h_pct.toFixed(2)}%`
                        : '—'}
                    </td>
                    <td className="py-2 px-2 text-right text-[11px] text-slate-300">
                      <div>{it.spread_bps != null ? `${it.spread_bps.toFixed(1)} bps` : '—'}</div>
                      <div className="text-[10px] text-slate-500">{fmtDepth(it.bid_depth_usd_50bps)}</div>
                    </td>
                    <td className="py-2 px-2 text-right">
                      {it.stage === 'WEAKNESS_OBSERVED' ? (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-rose-950/80 text-rose-300 border border-rose-500/40">
                          {tr('Suy yếu sau đỉnh', 'Post-Peak Weakness', '见顶转弱', '고점 후 약세')}
                        </span>
                      ) : it.stage === 'OVERHEATED_PUMP' ? (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-950/80 text-amber-300 border border-amber-500/40">
                          {tr('Đang bơm nóng', 'Overheated Pump', '急拉过热', '과열 급등')}
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded text-[10px] bg-slate-900 text-slate-400 border border-slate-700">
                          {it.market_cap_band === 'UNKNOWN_MCAP'
                            ? tr('Chưa rõ MCap', 'Unknown MCap', '市值未知', '시총 미확인')
                            : tr('Ngoài dải MCap', 'Out of Band', '市值区间外', '시총 범위 외')}
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="flex items-center gap-1.5 text-[10px] text-slate-500 pt-1 border-t border-slate-800/70">
        <ShieldAlert className="w-3.5 h-3.5 text-amber-400 shrink-0" />
        <span>
          {tr(
            'Quy tắc Shadow Paper Pha 2: 5% NAV/lệnh · Tối đa 4 vị thế · TP1 -10% (50% + kéo SL hòa vốn) / TP2 -20% (50%) · SL cứng +16% · Hạn 48h · Yêu cầu Taker Sell ≥ 52% & Funding ≥ -5bps (tính funding settlement thực tế · không đặt lệnh tiền thật).',
            'Phase 2 Shadow Paper rules: 5% NAV/trade · Max 4 positions · TP1 -10% (50% + BE) / TP2 -20% (50%) · Hard SL +16% · 48h cap · Requires Taker Sell ≥ 52% & Funding ≥ -5bps (real funding settlements · no real orders).',
            '第二阶段模拟盘规则：单笔 5% NAV · 最多 4 仓 · TP1 -10% (50% + 保本) / TP2 -20% (50%) · 硬止损 +16% · 48h 限时 · 要求主动卖盘 ≥ 52% 且资金费率 ≥ -5bps（含真实资金费结算 · 无实盘下单）。',
            '2단계 섀도우 규칙: 건당 5% NAV · 최대 4포지션 · TP1 -10% (50% + 본절) / TP2 -20% (50%) · 고정 SL +16% · 48h 제한 · 매도 우위 ≥ 52% & 펀딩 ≥ -5bps 필수 (실제 펀딩 정산 반영 · 실거래 없음).'
          )}
        </span>
      </div>
    </section>
  );
};
