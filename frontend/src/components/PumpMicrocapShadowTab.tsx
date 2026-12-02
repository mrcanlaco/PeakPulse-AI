import React, { useCallback, useEffect, useState } from 'react';
import { Flame, Lock, RefreshCw, ShieldCheck, Database } from 'lucide-react';
import { useTranslation } from '../i18n/LanguageContext';
import { useCapital } from '../contexts/CapitalContext';
import { LiquidityCapacityBanner } from './LiquidityCapacityBanner';

interface ShadowOpenPosition {
  id: string;
  symbol: string;
  entry_utc: string;
  entry_price: number;
  mark_price: number;
  active_stop: number;
  tp1: number;
  tp2: number;
  tp1_hit?: boolean;
  sl_ratchet_state?: string;
  rem: number;
  qty: number;
  realized_pnl?: number;
  nav_pnl_pct?: number;
  nav_pnl_usd?: number;
  funding?: number;
  funding_events_count?: number;
  market_cap_usd?: number | null;
}

interface ShadowClosedTrade {
  id: string;
  symbol: string;
  entry_utc: string;
  exit_utc: string;
  entry_price: number;
  exit_price: number;
  nav_pnl_pct: number;
  fees_pct: number;
  slippage_pct: number;
  funding_pct: number;
  exit_reason: string;
}

interface ShadowAccountSummary {
  account_id: string;
  scenario_id: string;
  initial_equity?: number;
  equity: number;
  pnl_usd?: number;
  net_return_pct: number;
  max_dd_pct: number;
  open_positions_count: number;
  closed_trades_count: number;
  win_rate_pct: number | null;
  fees_pct: number;
  slippage_pct: number;
  funding_pct: number;
  rejected?: Record<string, number>;
  open_positions?: ShadowOpenPosition[];
  recent_closed_trades?: ShadowClosedTrade[];
}

interface PumpSnapshotData {
  updated_at?: string;
  orders_allowed?: boolean;
  pit_ledger?: {
    total_pit_records?: number;
    in_band_pit_records?: number;
    weakness_pit_records?: number;
    unique_symbols?: number;
  };
  shadow_paper?: {
    version?: string;
    started_at_utc?: string;
    updated_at_utc?: string;
    accounts?: ShadowAccountSummary[];
  };
}

function fmtPrice(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return '—';
  if (v >= 100) return `$${v.toFixed(2)}`;
  if (v >= 1) return `$${v.toFixed(4)}`;
  if (v >= 0.01) return `$${v.toFixed(5)}`;
  return `$${v.toFixed(6)}`;
}

function fmtTime(iso?: string): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('vi-VN', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export const PumpMicrocapShadowTab: React.FC<{
  onSelectCoin?: (symbol: string) => void;
  onOpenScanner?: () => void;
}> = ({ onSelectCoin, onOpenScanner }) => {
  const { language } = useTranslation();
  const { scaleEquityFromBase, pnlFromReturnPct, scaleUsdFromBase, formatUsd, tierLabel } = useCapital();
  const tr = (vi: string, en: string, zh: string, ko: string) =>
    language === 'en' ? en : language === 'zh' ? zh : language === 'ko' ? ko : vi;

  const [data, setData] = useState<PumpSnapshotData | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedScenario, setSelectedScenario] = useState<'standard_vip6' | 'stress_regular'>('standard_vip6');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch('/api/pump-microcap/snapshot', { cache: 'no-store' });
      if (res.ok) {
        setData((await res.json()) as PumpSnapshotData);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 30000);
    return () => window.clearInterval(timer);
  }, [load]);

  const accounts = data?.shadow_paper?.accounts ?? [];
  const activeAcc =
    accounts.find((a) => a.scenario_id === selectedScenario) || accounts[0] || null;
  const pit = data?.pit_ledger ?? {};
  const rejectedEntries = Object.entries(activeAcc?.rejected ?? {}).sort(
    (a, b) => Number(b[1]) - Number(a[1])
  );

  return (
    <div className="flex-1 min-h-0 overflow-y-auto pr-1 pb-16 space-y-4">
      {/* Header Strip — Clearly Track B */}
      <div className="rounded-xl border border-orange-500/30 bg-slate-900/80 px-4 py-3 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded-full border border-orange-500/40 bg-orange-500/15 px-2.5 py-0.5 text-[10px] font-bold text-orange-300">
              <Flame className="w-3 h-3" />
              {tr('Nhánh B · Pump-Dump ($10M–$500M)', 'Track B · Pump-Dump ($10M–$500M)', '分支 B · 小市值拉砸 ($10M–$500M)', '트랙 B · 펌프덤프 ($10M–$500M)')}
            </span>
            <span className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-950 px-2.5 py-0.5 text-[10px] font-mono text-slate-300">
              <Lock className="w-3 h-3 text-amber-400" />
              {tr('Shadow Paper Pha 2 · Không đặt lệnh thật', 'Phase 2 Shadow Paper · No Live Orders', '第二阶段影子纸盘 · 禁止实盘下单', '2단계 섀도우 페이퍼 · 실거래 잠금')}
            </span>
            <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/30 bg-cyan-950/40 px-2 py-0.5 text-[10px] font-mono text-cyan-300">
              <Database className="w-3 h-3" />
              PIT: {pit.total_pit_records ?? 0} ({pit.in_band_pit_records ?? 0} {tr('trong dải', 'in-band', '区间内', '구간 내')})
            </span>
          </div>
          <p className="text-xs text-slate-400 mt-1.5">
            {tr(
              'Sổ Shadow độc lập hoàn toàn với 12+2 tài khoản Fibo Short (Nhánh A). Quy tắc khóa trước: 5% NAV/lệnh · tối đa 4 vị thế · SL cứng +16% · Maker TP1 -10% (50% + hòa vốn) · TP2 -20% (50%) · hạn 48h · chặn Taker Buy > 48% & Funding < -5 bps.',
              'Completely isolated from Track A (Fibo Short 12+2 accounts). Pre-registered rules: 5% NAV/trade · max 4 positions · hard SL +16% · Maker TP1 -10% (50% + BE) · TP2 -20% (50%) · 48h horizon · blocks Taker Buy > 48% & Funding < -5 bps.',
              '与分支 A（Fibo Short 12+2 账户）完全隔离。预锁规则：单笔 5% NAV · 最多 4 仓 · 硬止损 +16% · 限价 TP1 -10%（平50%+保本）· TP2 -20%（平50%）· 48h 时限 · 拦截买盘 > 48% 与负资金费 < -5 bps。',
              '트랙 A(Fibo Short 12+2 계좌)와 완전 분리. 사전 잠금 규칙: 건당 5% NAV · 최대 4포지션 · 하드 SL +16% · 지정가 TP1 -10%(50%+본절) · TP2 -20%(50%) · 48시간 제한 · Taker Buy > 48% 및 펀딩 < -5 bps 차단.'
            )}
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {onOpenScanner && (
            <button
              type="button"
              onClick={onOpenScanner}
              className="px-2.5 py-1.5 rounded-lg border border-slate-800 bg-slate-950/80 hover:bg-slate-800 text-xs font-medium text-slate-300 transition cursor-pointer"
            >
              {tr('Mở bảng quét Nhánh B →', 'Open Track B Scanner →', '打开分支 B 扫描榜 →', '트랙 B 스캐너 열기 →')}
            </button>
          )}
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-800 bg-slate-950/80 hover:bg-slate-800 text-xs text-slate-300 transition cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-amber-400' : ''}`} />
            {tr('Làm mới', 'Refresh', '刷新', '새로고침')}
          </button>
        </div>
      </div>

      {/* Unified $10k Base / $50k L2 Liquidity Capacity Guard */}
      <LiquidityCapacityBanner track="B_PUMP" />

      {/* 2 Shadow Accounts Selector Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {accounts.map((acc) => {
          const isVip = acc.scenario_id === 'standard_vip6';
          const isSelected = activeAcc?.scenario_id === acc.scenario_id;
          const totalRej = Object.values(acc.rejected ?? {}).reduce((s, v) => s + Number(v || 0), 0);
          const scaledEq = scaleEquityFromBase(acc.equity, acc.initial_equity);
          const scaledPnl = pnlFromReturnPct(acc.net_return_pct);
          return (
            <button
              key={acc.account_id}
              type="button"
              onClick={() => setSelectedScenario(isVip ? 'standard_vip6' : 'stress_regular')}
              className={`text-left rounded-xl border p-4 transition cursor-pointer ${
                isSelected
                  ? 'border-orange-500/60 bg-slate-900/95 shadow-sm'
                  : 'border-slate-800 bg-slate-950/70 hover:border-slate-700'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${
                      isVip
                        ? 'bg-emerald-950/70 text-emerald-300 border-emerald-700/50'
                        : 'bg-rose-950/70 text-rose-300 border-rose-700/50'
                    }`}
                  >
                    {isVip ? 'B-VIP6 (2.5+15bps)' : 'B-Stress (5+50bps)'}
                  </span>
                  <span className="text-xs font-mono text-slate-200 font-semibold">
                    {formatUsd(scaledEq)}
                    <span className="ml-1 text-[10px] font-normal text-slate-500">({tierLabel})</span>
                  </span>
                </div>
                <div className="text-right font-mono">
                  <span
                    className={`block text-sm font-bold ${
                      acc.net_return_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                    }`}
                  >
                    {acc.net_return_pct >= 0 ? '+' : ''}
                    {acc.net_return_pct.toFixed(3)}%
                  </span>
                  <span className={`block text-[10px] ${scaledPnl >= 0 ? 'text-emerald-400/80' : 'text-rose-400/80'}`}>
                    {formatUsd(scaledPnl, { signed: true })}
                  </span>
                </div>
              </div>
              <div className="grid grid-cols-4 gap-2 mt-3 pt-2.5 border-t border-slate-800/80 text-[11px] font-mono">
                <div>
                  <span className="block text-[10px] text-slate-500">{tr('Đang mở', 'Open', '持仓', '보유')}</span>
                  <span className="text-amber-300 font-semibold">{acc.open_positions_count}/4</span>
                </div>
                <div>
                  <span className="block text-[10px] text-slate-500">{tr('Đã đóng', 'Closed', '已平', '종료')}</span>
                  <span className="text-slate-200 font-semibold">{acc.closed_trades_count}</span>
                </div>
                <div>
                  <span className="block text-[10px] text-slate-500">MaxDD</span>
                  <span className="text-rose-300">{acc.max_dd_pct.toFixed(2)}%</span>
                </div>
                <div>
                  <span className="block text-[10px] text-slate-500">{tr('Funding / Lọc', 'FR / Rej', '资金费 / 拦截', '펀딩 / 차단')}</span>
                  <span className="text-slate-300">
                    {acc.funding_pct >= 0 ? '+' : ''}
                    {acc.funding_pct.toFixed(3)}% · {totalRej}
                  </span>
                </div>
              </div>
            </button>
          );
        })}
      </div>

      {/* Open Positions Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <h3 className="text-xs font-bold uppercase tracking-wider text-orange-300 flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4" />
            {tr(
              `Vị thế Shadow đang mở (${activeAcc?.open_positions?.length ?? 0}/4) · ${activeAcc?.scenario_id === 'stress_regular' ? 'Stress' : 'VIP6'}`,
              `Open Shadow Positions (${activeAcc?.open_positions?.length ?? 0}/4) · ${activeAcc?.scenario_id === 'stress_regular' ? 'Stress' : 'VIP6'}`,
              `当前影子持仓 (${activeAcc?.open_positions?.length ?? 0}/4) · ${activeAcc?.scenario_id === 'stress_regular' ? 'Stress' : 'VIP6'}`,
              `보유 중인 섀도우 포지션 (${activeAcc?.open_positions?.length ?? 0}/4) · ${activeAcc?.scenario_id === 'stress_regular' ? 'Stress' : 'VIP6'}`
            )}
          </h3>
          <span className="text-[11px] font-mono text-slate-500">
            {tr('Cập nhật:', 'Updated:', '更新时间:', '업데이트:')} {fmtTime(data?.updated_at)}
          </span>
        </div>

        {!activeAcc?.open_positions?.length ? (
          <p className="py-6 text-center text-xs text-slate-500">
            {tr('Chưa có vị thế Nhánh B nào đang mở.', 'No open Track B shadow positions.', '暂无分支 B 影子持仓。', '보유 중인 트랙 B 섀도우 포지션이 없습니다.')}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                  <th className="py-2 px-2.5">Coin</th>
                  <th className="py-2 px-2.5">{tr('Vào lệnh', 'Entry Time', '入场时间', '진입 시각')}</th>
                  <th className="py-2 px-2.5 text-right">{tr('Entry → Mark', 'Entry → Mark', '入场 → 现价', '진입 → 현재가')}</th>
                  <th className="py-2 px-2.5 text-right">SL (+16%)</th>
                  <th className="py-2 px-2.5 text-right">TP1 / TP2</th>
                  <th className="py-2 px-2.5 text-right">Funding</th>
                  <th className="py-2 px-2.5 text-right">PnL (% NAV)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {activeAcc.open_positions.map((pos) => {
                  const baseEq = activeAcc.initial_equity ?? (activeAcc.equity < 500 ? 100 : 10000);
                  const unreal = pos.qty * pos.rem * (pos.entry_price - pos.mark_price);
                  const totalRaw = Number(pos.realized_pnl ?? 0) + unreal;
                  const navPnlPct = pos.nav_pnl_pct ?? (baseEq > 0 ? (totalRaw / baseEq) * 100 : 0);
                  const fundingUsd10k = (Number(pos.funding ?? 0) / baseEq) * 10000;
                  const movePct = pos.entry_price > 0 ? ((pos.mark_price - pos.entry_price) / pos.entry_price) * 100 : 0;
                  return (
                    <tr key={pos.id} className="hover:bg-slate-950/60">
                      <td className="py-2 px-2.5 whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => onSelectCoin?.(pos.symbol)}
                          className="font-bold text-amber-300 hover:underline cursor-pointer"
                        >
                          {pos.symbol}
                        </button>
                      </td>
                      <td className="py-2 px-2.5 text-slate-400 whitespace-nowrap">{fmtTime(pos.entry_utc)}</td>
                      <td className="py-2 px-2.5 text-right whitespace-nowrap">
                        <span className="text-slate-300">{fmtPrice(pos.entry_price)}</span>
                        <span className="text-slate-600"> → </span>
                        <span className="text-white font-semibold">{fmtPrice(pos.mark_price)}</span>
                        <span className={`ml-1.5 text-[10px] ${movePct <= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          ({movePct >= 0 ? '+' : ''}{movePct.toFixed(2)}%)
                        </span>
                      </td>
                      <td className="py-2 px-2.5 text-right text-rose-300 whitespace-nowrap">
                        {fmtPrice(pos.active_stop)}
                        {pos.sl_ratchet_state === 'BE_LOCKED' && (
                          <span className="ml-1 text-[10px] text-emerald-300">(BE)</span>
                        )}
                      </td>
                      <td className="py-2 px-2.5 text-right text-slate-300 whitespace-nowrap">
                        {fmtPrice(pos.tp1)} / {fmtPrice(pos.tp2)}
                      </td>
                      <td className="py-2 px-2.5 text-right text-slate-400 whitespace-nowrap">
                        {formatUsd(scaleUsdFromBase(fundingUsd10k), { signed: true })}
                      </td>
                      <td
                        className={`py-2 px-2.5 text-right font-bold whitespace-nowrap ${
                          navPnlPct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                        }`}
                      >
                        <div>{formatUsd(pnlFromReturnPct(navPnlPct), { signed: true })}</div>
                        <div className="text-[10px] font-normal opacity-80">
                          {navPnlPct >= 0 ? '+' : ''}
                          {navPnlPct.toFixed(3)}%
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Closed Trades + Rejection Diagnostics */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 rounded-xl border border-slate-800 bg-slate-900/80 p-4">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
            {tr('Lệnh đã đóng gần nhất (Nhánh B)', 'Recent Closed Trades (Track B)', '最近已平仓交易 (分支 B)', '최근 종료 거래 (트랙 B)')}
          </h3>
          {!activeAcc?.recent_closed_trades?.length ? (
            <p className="py-6 text-center text-xs text-slate-500">
              {tr('Chưa có lệnh nào đóng. Hệ thống tự ghi nhận khi chạm TP1/TP2, SL +16% hoặc hết hạn 48h.', 'No closed trades yet. Recorded automatically on TP1/TP2, +16% SL, or 48h horizon.', '暂无已平仓记录，触及 TP1/TP2、+16% 止损或 48h 到期将自动记账。', '종료된 거래가 아직 없습니다. TP1/TP2, +16% SL 또는 48시간 만료 시 자동 기록됩니다.')}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs font-mono text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                    <th className="py-2 px-2">Coin</th>
                    <th className="py-2 px-2">{tr('Lý do thoát', 'Exit', '平仓原因', '청산 사유')}</th>
                    <th className="py-2 px-2 text-right">Entry → Exit</th>
                    <th className="py-2 px-2 text-right">Funding</th>
                    <th className="py-2 px-2 text-right">PnL (% NAV)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {activeAcc.recent_closed_trades.slice().reverse().map((t) => (
                    <tr key={t.id}>
                      <td className="py-2 px-2 font-bold text-slate-100">{t.symbol}</td>
                      <td className="py-2 px-2 text-slate-400">{t.exit_reason}</td>
                      <td className="py-2 px-2 text-right text-slate-300 whitespace-nowrap">
                        {fmtPrice(t.entry_price)} → {fmtPrice(t.exit_price)}
                      </td>
                      <td className="py-2 px-2 text-right text-slate-400">
                        {t.funding_pct >= 0 ? '+' : ''}
                        {t.funding_pct.toFixed(3)}%
                      </td>
                      <td
                        className={`py-2 px-2 text-right font-bold ${
                          t.nav_pnl_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                        }`}
                      >
                        {t.nav_pnl_pct >= 0 ? '+' : ''}
                        {t.nav_pnl_pct.toFixed(3)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3">
            {tr('Chốt chặn sinh tồn đã lọc', 'Survival Gate Rejections', '生存门禁拦截统计', '생존 게이트 차단 통계')}
          </h3>
          {rejectedEntries.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-500">—</p>
          ) : (
            <ul className="space-y-2 text-xs font-mono">
              {rejectedEntries.map(([reason, count]) => (
                <li key={reason} className="flex items-center justify-between gap-2 border-b border-slate-800/60 pb-1.5">
                  <span className="text-slate-300 truncate">{reason}</span>
                  <span className="text-amber-300 font-bold shrink-0">{count}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
};
