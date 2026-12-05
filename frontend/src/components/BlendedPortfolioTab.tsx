import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, GitMerge, Lock, RefreshCw, ShieldCheck, Layers, TrendingUp } from 'lucide-react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useTranslation } from '../i18n/LanguageContext';
import { useCapital } from '../contexts/CapitalContext';
import { LiquidityCapacityBanner } from './LiquidityCapacityBanner';

interface AttributionLeg {
  strategy_id: string;
  track_code: string;
  share: number;
  allocated_risk_pct: number;
  notional_pct: number;
}

interface BlendedPosition {
  id: string;
  symbol: string;
  side: 'LONG' | 'SHORT';
  timeframe: string;
  entry_utc: string;
  entry_price: number;
  mark_price: number;
  active_stop: number;
  notional_pct: number;
  stop_risk_pct: number;
  funding: number;
  nav_pnl_pct: number;
  conflict_resolution: string;
  attributions: AttributionLeg[];
}

interface ConflictItem {
  timestamp_utc: string;
  symbol: string;
  resolution: string;
  strategy_ids: string[];
  details: string;
}

interface BlendedAccount {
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
  attribution_pnl: Record<string, number>;
  rejected: Record<string, number>;
  conflicts_count: number;
  recent_conflicts: ConflictItem[];
  open_positions: BlendedPosition[];
}

interface StrategyRegItem {
  strategy_id: string;
  display_name: string;
  track_code: string;
  enabled: boolean;
  sides: string[];
  weight: number;
  provenance_sha256: string;
  handoff_verified?: boolean;
  handoff_run_id?: string;
  handoff_sha256?: string;
}

interface NavCurvePoint {
  date_utc: string;
  A_fibo_pct?: number | null;
  B_pump_pct?: number | null;
  C_dikibagast_pct?: number | null;
  BLENDED_pct?: number | null;
  A_fibo_usd?: number | null;
  B_pump_usd?: number | null;
  C_dikibagast_usd?: number | null;
  BLENDED_usd?: number | null;
}

interface SeriesStatItem {
  days: number;
  latest_equity_10k: number;
  return_pct: number;
  max_dd_pct: number;
  return_to_dd: number | null;
  daily_vol_pct: number | null;
}

interface PortfolioSnapshot {
  status?: string;
  orders_allowed?: boolean;
  updated_at_utc?: string | null;
  manifest?: {
    portfolio?: {
      max_single_symbol_risk_pct?: number;
      max_portfolio_stop_risk_pct?: number;
      max_open_positions?: number;
      conflict_policy?: string;
      drawdown_pause_pct?: number;
      btc_atr_shock_ratio_cap?: number;
      daily_loss_pause_pct?: number;
      daily_loss_cooldown_hours?: number;
    };
    strategies?: StrategyRegItem[];
  };
  market_guards?: {
    btc_atr_ratio: number | null;
    btc_atr14_pct: number | null;
    btc_med30d_atr_pct: number | null;
    btc_ret_4h_pct: number | null;
    btc_ret_24h_pct: number | null;
    btc_bar_close_utc: string | null;
    strong_bear_active?: boolean;
    btc_ewmac_d1?: number | null;
    strong_bear_ewmac_d1_threshold?: number;
    btc_atr_shock_cap: number;
    btc_atr_shock_cap_normal?: number;
    btc_atr_shock_cap_strong_bear?: number;
    effective_max_positions?: number;
    risk_free_slot_release?: boolean;
    atr_shock_active: boolean;
    daily_loss_pause_pct: number;
    daily_loss_cooldown_hours: number;
    daily_loss_24h_pct: number;
    daily_loss_pause_active: boolean;
    daily_loss_pause_until_utc: string | null;
  };
  accounts?: BlendedAccount[];
  track_c_standalone?: BlendedAccount[];
  correlation?: {
    series: string[];
    min_days_required: number;
    observed_return_days: number;
    ready: boolean;
    matrix: Record<string, Record<string, number | null>>;
  };
  nav_curve?: NavCurvePoint[];
  diversification?: {
    observed_days: number;
    min_days_for_ratio: number;
    diversification_ratio: number | null;
    series_stats?: Record<string, SeriesStatItem>;
  };
  microstructure_summary?: {
    samples: number;
    median_spread_bps: number | null;
    median_l2_impact_10k_bps: number | null;
    median_l2_impact_50k_bps: number | null;
    p95_l2_impact_50k_bps: number | null;
    median_depth_50bps_usd: number | null;
    median_quote_latency_ms: number | null;
    depth_exhausted_50k_count: number;
    latest?: {
      recorded_at_utc: string;
      symbol: string;
      side: string;
      tracks: string;
      spread_bps: number;
      l2_impact_10k_bps: number;
      l2_impact_50k_bps: number;
      depth_50bps_usd: number;
    } | null;
  };
}

function fmtPrice(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return '—';
  if (v >= 100) return `$${v.toFixed(2)}`;
  if (v >= 1) return `$${v.toFixed(4)}`;
  return `$${v.toFixed(5)}`;
}

const TRACK_BADGE: Record<string, string> = {
  A: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
  B: 'bg-orange-500/15 text-orange-300 border-orange-500/40',
  C: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/40',
};

const SERIES_LABEL: Record<string, string> = {
  A_fibo: 'A · Fibo',
  B_pump: 'B · Pump',
  C_dikibagast: 'C · Diki',
  BLENDED: 'Mix A+B+C',
};

interface StabilityAnomaly {
  code: string;
  severity: 'CRITICAL' | 'WARN' | 'INFO' | string;
  track: string;
  title_vi: string;
  detail: string;
  suggestion_vi: string;
}

interface StabilityAuditRecord {
  audit_id: string;
  slot_vn: string;
  checked_at_vn: string;
  status: 'GREEN' | 'YELLOW' | 'RED' | string;
  anomalies: StabilityAnomaly[];
  anomaly_counts: { critical: number; warn: number; info: number };
  suggestions: string[];
  telegram_sent?: boolean;
}

interface StabilityAuditPayload {
  status?: string;
  latest?: StabilityAuditRecord | null;
  history?: StabilityAuditRecord[];
}

export const BlendedPortfolioTab: React.FC<{
  onSelectCoin?: (symbol: string) => void;
}> = ({ onSelectCoin }) => {
  const { language } = useTranslation();
  const { scaleEquityFromBase, pnlFromReturnPct, formatUsd, tierLabel } = useCapital();
  const tr = (vi: string, en: string, zh: string, ko: string) =>
    language === 'en' ? en : language === 'zh' ? zh : language === 'ko' ? ko : vi;

  const [data, setData] = useState<PortfolioSnapshot | null>(null);
  const [audit8h, setAudit8h] = useState<StabilityAuditPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [scenario, setScenario] = useState<'standard_vip6' | 'stress_regular'>('standard_vip6');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [res, auditRes] = await Promise.all([
        fetch('/api/portfolio/snapshot', { cache: 'no-store' }),
        fetch('/api/portfolio/stability-audit', { cache: 'no-store' }).catch(() => null),
      ]);
      if (res.ok) {
        setData((await res.json()) as PortfolioSnapshot);
      }
      if (auditRes && auditRes.ok) {
        setAudit8h((await auditRes.json()) as StabilityAuditPayload);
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

  const accounts = data?.accounts ?? [];
  const activeAcc = accounts.find((a) => a.scenario_id === scenario) || accounts[0] || null;
  const trackC = (data?.track_c_standalone ?? []).find((a) => a.scenario_id === scenario) || null;
  const strategies = data?.manifest?.strategies ?? [];
  const portCfg = data?.manifest?.portfolio ?? {};
  const corr = data?.correlation;
  const navCurve = data?.nav_curve ?? [];
  const divInfo = data?.diversification;
  const seriesStats = divInfo?.series_stats ?? {};
  const micro = data?.microstructure_summary;
  const guards = data?.market_guards;

  return (
    <div className="flex-1 min-h-0 overflow-y-auto pr-1 pb-16 space-y-4">
      {/* Header Strip */}
      <div className="rounded-xl border border-cyan-500/30 bg-slate-900/80 px-4 py-3 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/40 bg-cyan-500/15 px-2.5 py-0.5 text-[10px] font-bold text-cyan-300">
              <GitMerge className="w-3 h-3" />
              {tr('Danh Mục Hỗn Hợp (A + B + C)', 'Blended Multi-Strategy (A + B + C)', '多策略混合组合 (A + B + C)', '멀티 전략 혼합 포트폴리오 (A + B + C)')}
            </span>
            <span className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-950 px-2.5 py-0.5 text-[10px] font-mono text-slate-300">
              <Lock className="w-3 h-3 text-amber-400" />
              {tr('Blended Shadow · Không đặt lệnh thật', 'Blended Shadow · orders_allowed: false', '混合影子盘 · 禁止实盘下单', '혼합 섀도우 · 실거래 잠금')}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2 mt-2 text-[11px] font-mono">
            {strategies.map((s) => (
              <span
                key={s.strategy_id}
                title={
                  s.handoff_verified
                    ? `FreqPilot Handoff Verified · run=${(s.handoff_run_id || '').slice(0, 10)} · sha256=${(s.handoff_sha256 || '').slice(0, 12)}`
                    : undefined
                }
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded border ${TRACK_BADGE[s.track_code] || 'bg-slate-900 text-slate-300 border-slate-700'}`}
              >
                <span>{s.track_code} · {(s.weight * 100).toFixed(0)}% ({s.sides.join('/')})</span>
                {s.handoff_verified && (
                  <CheckCircle2 className="w-3 h-3 text-emerald-400 shrink-0" />
                )}
              </span>
            ))}
            <span className="text-slate-500">
              SL Cap {portCfg.max_portfolio_stop_risk_pct ?? 3.0}% · Netting · DD Pause {portCfg.drawdown_pause_pct ?? 12.0}%
            </span>
          </div>
          {guards && (
            <div className="flex flex-wrap items-center gap-2 mt-2 text-[10px] font-mono">
              {guards.strong_bear_active && (
                <span
                  title={
                    guards.btc_ewmac_d1 != null
                      ? `BTC 1D ewmac_16_64 = ${guards.btc_ewmac_d1.toFixed(2)} <= ${guards.strong_bear_ewmac_d1_threshold ?? -1.0} · K3 Strong Bear Mode (6Y PIT validated)`
                      : 'K3 Strong Bear Opportunity Mode (6Y PIT validated)'
                  }
                  className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded border border-cyan-500/50 bg-cyan-950/60 text-cyan-200 font-semibold"
                >
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400" />
                  <span>
                    {tr('STRONG BEAR (K3)', 'STRONG BEAR (K3)', '强熊模式 (K3)', '강세 하락장 (K3)')}
                  </span>
                  <span className="text-cyan-300/90">
                    {tr(
                      `trần ${guards.btc_atr_shock_cap.toFixed(1)}× · ${guards.effective_max_positions ?? 10} vị thế · BE mở slot`,
                      `cap ${guards.btc_atr_shock_cap.toFixed(1)}× · ${guards.effective_max_positions ?? 10} slots · BE release`,
                      `阈值 ${guards.btc_atr_shock_cap.toFixed(1)}× · ${guards.effective_max_positions ?? 10} 仓位 · 保本释槽`,
                      `상한 ${guards.btc_atr_shock_cap.toFixed(1)}× · ${guards.effective_max_positions ?? 10} 슬롯 · BE 해제`,
                    )}
                  </span>
                </span>
              )}
              <span
                title={
                  guards.btc_atr14_pct != null && guards.btc_med30d_atr_pct != null
                    ? `BTC 1H ATR(14)=${guards.btc_atr14_pct.toFixed(2)}% vs 30d med=${guards.btc_med30d_atr_pct.toFixed(2)}% (6Y PIT validated)`
                    : undefined
                }
                className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded border ${
                  guards.atr_shock_active
                    ? 'border-amber-500/50 bg-amber-950/50 text-amber-300 font-semibold'
                    : 'border-slate-700/80 bg-slate-950/70 text-slate-300'
                }`}
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    guards.atr_shock_active ? 'bg-amber-400 animate-pulse' : 'bg-emerald-400'
                  }`}
                />
                <span>
                  {tr('Sốc BTC ATR:', 'BTC ATR Shock:', 'BTC ATR 冲击:', 'BTC ATR 쇼크:')}{' '}
                  {guards.btc_atr_ratio != null ? `${guards.btc_atr_ratio.toFixed(2)}×` : '—'} / {guards.btc_atr_shock_cap.toFixed(1)}×
                </span>
                <span className={guards.atr_shock_active ? 'text-amber-200 uppercase' : 'text-emerald-400'}>
                  {guards.atr_shock_active
                    ? tr('Tạm dừng mở mới', 'ENTRIES PAUSED', '暂停新开仓', '신규진입 정지')
                    : tr('Bình thường', 'Normal', '正常', '정상')}
                </span>
              </span>
              <span
                title={
                  guards.daily_loss_pause_until_utc
                    ? `Paused until ${guards.daily_loss_pause_until_utc}`
                    : undefined
                }
                className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded border ${
                  guards.daily_loss_pause_active
                    ? 'border-rose-500/50 bg-rose-950/50 text-rose-300 font-semibold'
                    : 'border-slate-700/80 bg-slate-950/70 text-slate-300'
                }`}
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    guards.daily_loss_pause_active ? 'bg-rose-400 animate-pulse' : 'bg-emerald-400'
                  }`}
                />
                <span>
                  {tr('Lỗ 24h:', '24h Loss Cap:', '24h 亏损熔断:', '24h 손실 차단:')}{' '}
                  {guards.daily_loss_24h_pct.toFixed(2)}% / {guards.daily_loss_pause_pct.toFixed(1)}%
                </span>
                {guards.daily_loss_pause_active && (
                  <span className="text-rose-200 uppercase">
                    {tr(`Nghỉ ${guards.daily_loss_cooldown_hours}h`, `COOLDOWN ${guards.daily_loss_cooldown_hours}H`, `冷却 ${guards.daily_loss_cooldown_hours}h`, `${guards.daily_loss_cooldown_hours}h 휴식`)}
                  </span>
                )}
              </span>
            </div>
          )}
        </div>
        <button
          type="button"
          onClick={() => void load()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-800 bg-slate-950/80 hover:bg-slate-800 text-xs text-slate-300 transition cursor-pointer shrink-0 disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-amber-400' : ''}`} />
          {tr('Làm mới', 'Refresh', '刷新', '새로고침')}
        </button>
      </div>

      {/* Unified $10k Base / $50k L2 Liquidity Capacity Banner */}
      <LiquidityCapacityBanner track="BLENDED" />

      {/* Top Row: Blended VIP6 + Blended Stress + Track C Standalone */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {accounts.map((acc) => {
          const isVip = acc.scenario_id === 'standard_vip6';
          const isSelected = activeAcc?.scenario_id === acc.scenario_id;
          const scaledEq = scaleEquityFromBase(acc.equity, acc.initial_equity);
          const scaledPnl = pnlFromReturnPct(acc.net_return_pct);
          return (
            <button
              key={acc.account_id}
              type="button"
              onClick={() => setScenario(isVip ? 'standard_vip6' : 'stress_regular')}
              className={`text-left rounded-xl border p-4 transition cursor-pointer ${
                isSelected
                  ? 'border-cyan-500/60 bg-slate-900/95 shadow-sm'
                  : 'border-slate-800 bg-slate-950/70 hover:border-slate-700'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${
                    isVip
                      ? 'bg-emerald-950/70 text-emerald-300 border-emerald-700/50'
                      : 'bg-rose-950/70 text-rose-300 border-rose-700/50'
                  }`}
                >
                  {isVip ? 'Mix-VIP6 (2.5+10bps)' : 'Mix-Stress (5+50bps)'}
                </span>
                <span className={`text-sm font-mono font-bold ${acc.net_return_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {acc.net_return_pct >= 0 ? '+' : ''}
                  {acc.net_return_pct.toFixed(3)}%
                </span>
              </div>
              <div className="grid grid-cols-4 gap-2 mt-3 pt-2.5 border-t border-slate-800/80 text-[11px] font-mono">
                <div className="col-span-1">
                  <span className="block text-[10px] text-slate-500">{tr(`Tài sản (${tierLabel})`, `Equity (${tierLabel})`, `权益 (${tierLabel})`, `자산 (${tierLabel})`)}</span>
                  <span className="text-slate-100 font-semibold">{formatUsd(scaledEq)}</span>
                  <span className={`block text-[10px] ${scaledPnl >= 0 ? 'text-emerald-400/80' : 'text-rose-400/80'}`}>
                    {formatUsd(scaledPnl, { signed: true })}
                  </span>
                </div>
                <div>
                  <span className="block text-[10px] text-slate-500">{tr('Mở/Đóng', 'Open/Cls', '持/平', '보유/종료')}</span>
                  <span className="text-amber-300 font-semibold">{acc.open_positions_count}/{acc.closed_trades_count}</span>
                </div>
                <div>
                  <span className="block text-[10px] text-slate-500">MaxDD</span>
                  <span className="text-rose-300">{acc.max_dd_pct.toFixed(2)}%</span>
                </div>
                <div>
                  <span className="block text-[10px] text-slate-500">{tr('Xung đột', 'Netted', '冲突', '충돌')}</span>
                  <span className="text-cyan-300">{acc.conflicts_count}</span>
                </div>
              </div>
            </button>
          );
        })}

        {/* Standalone Track C (Dikibagast BTC/ETH) Card */}
        <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold border bg-cyan-950/70 text-cyan-300 border-cyan-700/50">
              C · Dikibagast 1H (BTC/ETH)
            </span>
            <span
              className={`text-sm font-mono font-bold ${
                (trackC?.net_return_pct ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
              }`}
            >
              {(trackC?.net_return_pct ?? 0) >= 0 ? '+' : ''}
              {(trackC?.net_return_pct ?? 0).toFixed(3)}%
            </span>
          </div>
          <div className="grid grid-cols-3 gap-2 mt-3 pt-2.5 border-t border-slate-800/80 text-[11px] font-mono">
            <div>
              <span className="block text-[10px] text-slate-500">{tr(`Tài sản (${tierLabel})`, `Equity (${tierLabel})`, `权益 (${tierLabel})`, `자산 (${tierLabel})`)}</span>
              <span className="text-slate-100 font-semibold">
                {formatUsd(scaleEquityFromBase(trackC?.equity ?? 10000, trackC?.initial_equity))}
              </span>
              <span className={`block text-[10px] ${(trackC?.net_return_pct ?? 0) >= 0 ? 'text-emerald-400/80' : 'text-rose-400/80'}`}>
                {formatUsd(pnlFromReturnPct(trackC?.net_return_pct ?? 0), { signed: true })}
              </span>
            </div>
            <div>
              <span className="block text-[10px] text-slate-500">{tr('Mở/Đóng', 'Open/Cls', '持/平', '보유/종료')}</span>
              <span className="text-amber-300 font-semibold">
                {trackC?.open_positions_count ?? 0}/{trackC?.closed_trades_count ?? 0}
              </span>
            </div>
            <div>
              <span className="block text-[10px] text-slate-500">MaxDD</span>
              <span className="text-rose-300">{(trackC?.max_dd_pct ?? 0).toFixed(2)}%</span>
            </div>
          </div>
        </div>
      </div>

      {/* 4-Series NAV Overlay Curve & Diversification Benefit */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-300 flex items-center gap-1.5">
            <TrendingUp className="w-4 h-4" />
            {tr(
              `Đường Cong Tài Sản 4 Nhánh (A · B · C · Mix A+B+C) & Lợi Ích Đa Dạng Hóa (${tierLabel})`,
              `4-Series NAV Overlay (A · B · C · Mix A+B+C) & Diversification Benefit (${tierLabel})`,
              `四分支净值对比曲线 (A · B · C · Mix A+B+C) 与分散化收益 (${tierLabel})`,
              `4개 트랙 NAV 비교 곡선 (A · B · C · Mix A+B+C) 및 분산 효과 (${tierLabel})`
            )}
          </h3>
          <div className="flex items-center gap-2 text-[11px] font-mono">
            <span className="px-2 py-0.5 rounded border border-slate-700 bg-slate-950 text-slate-300">
              {tr('Tỷ số Đa dạng hóa:', 'Diversification Ratio:', '分散化比率:', '분산 비율:')}{' '}
              <strong className={divInfo?.diversification_ratio && divInfo.diversification_ratio > 1 ? 'text-emerald-400' : 'text-slate-400'}>
                {divInfo?.diversification_ratio != null
                  ? `${divInfo.diversification_ratio.toFixed(2)}×`
                  : `${divInfo?.observed_days ?? navCurve.length}/${divInfo?.min_days_for_ratio ?? 14}d`}
              </strong>
            </span>
          </div>
        </div>

        {/* 4-Track Live Snapshot Comparison Strip */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2 font-mono text-xs">
          {(
            [
              { id: 'A_fibo', label: 'A · Fibo (50%)', accent: 'border-amber-500/35 text-amber-300' },
              { id: 'B_pump', label: 'B · Pump (20%)', accent: 'border-orange-500/35 text-orange-300' },
              { id: 'C_dikibagast', label: 'C · Diki (30%)', accent: 'border-cyan-500/35 text-cyan-300' },
              { id: 'BLENDED', label: 'Mix A+B+C', accent: 'border-emerald-500/45 text-emerald-300 bg-emerald-950/15' },
            ] as const
          ).map((item) => {
            const st = seriesStats[item.id];
            const eqScaled = scaleEquityFromBase(st?.latest_equity_10k ?? 10000, 10000);
            const ret = st?.return_pct ?? 0;
            const dd = st?.max_dd_pct ?? 0;
            return (
              <div key={item.id} className={`rounded-lg border bg-slate-950/75 px-3 py-2 ${item.accent}`}>
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[10px] font-bold">{item.label}</span>
                  <span className={`text-[11px] font-bold ${ret >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                    {ret >= 0 ? '+' : ''}
                    {ret.toFixed(2)}%
                  </span>
                </div>
                <div className="flex items-center justify-between gap-1 mt-1 text-[10px] text-slate-400">
                  <span className="text-slate-200 font-semibold">{formatUsd(eqScaled)}</span>
                  <span>DD {dd.toFixed(2)}%</span>
                </div>
              </div>
            );
          })}
        </div>

        {/* 4-Line Overlay Chart */}
        {navCurve.length >= 2 ? (
          <div className="h-52 w-full pt-1">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={navCurve} margin={{ left: -8, right: 10, top: 6, bottom: 2 }}>
                <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                <XAxis dataKey="date_utc" stroke="#64748b" fontSize={10} />
                <YAxis stroke="#64748b" fontSize={10} tickFormatter={(v) => `${Number(v).toFixed(1)}%`} />
                <ReferenceLine y={0} stroke="#475569" strokeDasharray="2 2" />
                <Tooltip
                  formatter={(v, name) => {
                    const num = Number(v);
                    if (!Number.isFinite(num)) return ['—', String(name)];
                    return [`${num >= 0 ? '+' : ''}${num.toFixed(3)}% (${formatUsd(pnlFromReturnPct(num), { signed: true })})`, String(name)];
                  }}
                  contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 10, fontSize: 11 }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="A_fibo_pct" name="A · Fibo" stroke="#fbbf24" strokeWidth={1.6} dot={false} connectNulls isAnimationActive={false} />
                <Line type="monotone" dataKey="B_pump_pct" name="B · Pump" stroke="#fb923c" strokeWidth={1.6} dot={false} connectNulls isAnimationActive={false} />
                <Line type="monotone" dataKey="C_dikibagast_pct" name="C · Diki" stroke="#22d3ee" strokeWidth={1.6} dot={false} connectNulls isAnimationActive={false} />
                <Line type="monotone" dataKey="BLENDED_pct" name="Mix A+B+C" stroke="#34d399" strokeWidth={2.5} dot={false} connectNulls isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 px-3 py-2.5 text-[11px] text-slate-400">
            {tr(
              `Đã ghi nhận mốc NAV ngày đầu tiên (${navCurve.length}/2 ngày tối thiểu). Biểu đồ chồng lớp 4 đường (A · B · C · Mix A+B+C) sẽ tự động vẽ từ ngày quan sát thứ 2 trở đi; Tỷ số Đa dạng hóa mở khóa cùng Ma trận tương quan ở ngày thứ 14.`,
              `Recorded Day-1 NAV baseline (${navCurve.length}/2 minimum days). The 4-line overlay chart (A · B · C · Mix A+B+C) renders automatically starting Day 2; Diversification Ratio unlocks alongside the Correlation Matrix on Day 14.`,
              `已记录首日净值基准 (${navCurve.length}/2 天)。四分支叠加曲线 (A · B · C · Mix A+B+C) 将于第 2 个观察日自动绘制，分散化比率将在第 14 天与相关性矩阵同步解锁。`,
              `1일차 NAV 기준점이 기록되었습니다 (${navCurve.length}/2일). 4개 트랙 비교 곡선은 2일차부터 자동 렌더링되며, 분산 비율은 14일차에 상관행렬과 함께 활성화됩니다.`
            )}
          </div>
        )}
      </div>

      {/* Real L1/L2 Orderbook Slippage Telemetry ($10k vs $50k) */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/75 px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-[11px] font-mono">
        <div className="flex items-center gap-2 text-slate-300">
          <span className="font-bold uppercase tracking-wider text-cyan-300">
            {tr('Đo L1/L2 Thực Khi Mở Lệnh', 'Live Entry L1/L2 Telemetry', '开仓实时 L1/L2 盘口遥测', '진입 시 실시간 L1/L2 측정')}
          </span>
          <span className="px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-slate-400">
            {micro?.samples ?? 0} {tr('mẫu', 'samples', '样本', '샘플')}
          </span>
        </div>
        {micro && micro.samples > 0 ? (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-slate-300">
            <span>
              Spread: <strong className="text-slate-100">{micro.median_spread_bps?.toFixed(2) ?? '—'} bps</strong>
            </span>
            <span>
              L2 ($10k): <strong className="text-emerald-400">{micro.median_l2_impact_10k_bps?.toFixed(2) ?? '—'} bps</strong>
            </span>
            <span>
              L2 ($50k): <strong className={(micro.median_l2_impact_50k_bps ?? 0) > 15 ? 'text-amber-300' : 'text-emerald-300'}>{micro.median_l2_impact_50k_bps?.toFixed(2) ?? '—'} bps</strong>
              {micro.p95_l2_impact_50k_bps != null && (
                <span className="text-slate-500"> (p95 {micro.p95_l2_impact_50k_bps.toFixed(1)})</span>
              )}
            </span>
            {micro.latest && (
              <span className="text-slate-400">
                {tr('Gần nhất:', 'Latest:', '最新:', '최근:')} <strong className="text-amber-300">{micro.latest.symbol}</strong> ({micro.latest.tracks})
              </span>
            )}
          </div>
        ) : (
          <span className="text-slate-500 font-sans">
            {tr(
              'Tự động đo Spread & trượt giá L2 thực ($10k và $50k) ngay khi có lệnh hỗn hợp mới mở để đối chứng VIP6 vs Stress.',
              'Automatically captures live Bid–Ask spread & L2 VWAP impact ($10k & $50k) on each new blended entry to validate VIP6 vs Stress.',
              '每次混合组合新开仓时自动采集实时价差与 $10k/$50k L2 冲击滑点，用于验证 VIP6 与 Stress 假设。',
              '신규 혼합 진입 시 실시간 스프레드 및 $10k/$50k L2 충격을 자동 측정하여 VIP6/Stress 가정을 검증합니다.'
            )}
          </span>
        )}
      </div>

      {/* Blended Open Positions Table with Strategy Attribution */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300 flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4" />
            {tr(
              `Vị thế Danh mục Hỗn hợp đang mở (${activeAcc?.open_positions?.length ?? 0}/${portCfg.max_open_positions ?? 8})`,
              `Open Blended Positions (${activeAcc?.open_positions?.length ?? 0}/${portCfg.max_open_positions ?? 8})`,
              `混合组合当前持仓 (${activeAcc?.open_positions?.length ?? 0}/${portCfg.max_open_positions ?? 8})`,
              `혼합 포트폴리오 보유 포지션 (${activeAcc?.open_positions?.length ?? 0}/${portCfg.max_open_positions ?? 8})`
            )}
          </h3>
          <span className="text-[11px] font-mono text-slate-500">
            {data?.updated_at_utc ? new Date(data.updated_at_utc).toLocaleString('vi-VN') : '—'}
          </span>
        </div>

        {!activeAcc?.open_positions?.length ? (
          <p className="py-6 text-center text-xs text-slate-500">
            {tr(
              'Chưa có vị thế hỗn hợp nào đang mở. Danh mục sẽ tự nạp lệnh ngay khi Nhánh A, B hoặc C phát tín hiệu đạt chuẩn.',
              'No open blended positions yet. Entries are admitted automatically once Track A, B, or C fires a validated intent.',
              '暂无混合持仓。分支 A、B 或 C 产生合规信号后将自动入账。',
              '보유 중인 혼합 포지션이 없습니다. 트랙 A, B 또는 C에서 검증된 신호가 발생하면 자동 기록됩니다.'
            )}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                  <th className="py-2 px-2">Coin</th>
                  <th className="py-2 px-2">{tr('Chiều', 'Side', '方向', '방향')}</th>
                  <th className="py-2 px-2">{tr('Nguồn (Attribution)', 'Attribution', '策略来源', '전략 귀속')}</th>
                  <th className="py-2 px-2 text-right">Entry → Mark</th>
                  <th className="py-2 px-2 text-right">SL</th>
                  <th className="py-2 px-2 text-right">Notional</th>
                  <th className="py-2 px-2 text-right">PnL (% NAV)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {activeAcc.open_positions.map((pos) => (
                  <tr key={pos.id} className="hover:bg-slate-950/60">
                    <td className="py-2 px-2 whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => onSelectCoin?.(pos.symbol)}
                        className="font-bold text-amber-300 hover:underline cursor-pointer"
                      >
                        {pos.symbol}
                      </button>
                    </td>
                    <td className="py-2 px-2 whitespace-nowrap">
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-bold border ${
                          pos.side === 'LONG'
                            ? 'bg-emerald-950/70 text-emerald-300 border-emerald-700/50'
                            : 'bg-rose-950/70 text-rose-300 border-rose-700/50'
                        }`}
                      >
                        {pos.side}
                      </span>
                    </td>
                    <td className="py-2 px-2">
                      <div className="flex flex-wrap gap-1">
                        {pos.attributions.map((leg) => (
                          <span
                            key={`${pos.id}-${leg.strategy_id}`}
                            className={`px-1.5 py-0.2 rounded text-[10px] border ${
                              TRACK_BADGE[leg.track_code] || 'bg-slate-900 text-slate-300 border-slate-700'
                            }`}
                          >
                            {leg.track_code} {(leg.share * 100).toFixed(0)}%
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="py-2 px-2 text-right whitespace-nowrap">
                      <span className="text-slate-400">{fmtPrice(pos.entry_price)}</span> →{' '}
                      <span className="text-white font-semibold">{fmtPrice(pos.mark_price)}</span>
                    </td>
                    <td className="py-2 px-2 text-right text-rose-300 whitespace-nowrap">{fmtPrice(pos.active_stop)}</td>
                    <td className="py-2 px-2 text-right text-slate-300 whitespace-nowrap">{pos.notional_pct.toFixed(1)}%</td>
                    <td className={`py-2 px-2 text-right font-bold whitespace-nowrap ${pos.nav_pnl_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                      <div>{formatUsd(pnlFromReturnPct(pos.nav_pnl_pct), { signed: true })}</div>
                      <div className="text-[10px] font-normal opacity-80">
                        {pos.nav_pnl_pct >= 0 ? '+' : ''}
                        {pos.nav_pnl_pct.toFixed(3)}%
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Bottom 2-Column: Strategy Attribution & Conflicts | 4x4 Correlation Matrix */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300 flex items-center gap-1.5">
            <Layers className="w-4 h-4 text-amber-400" />
            {tr('Hạch toán đóng góp & Nhật ký Xung đột', 'Strategy Attribution & Conflict Log', '收益归因与冲突日志', '전략 기여도 & 충돌 로그')}
          </h3>
          <div className="grid grid-cols-3 gap-2 font-mono text-xs">
            {strategies.map((s) => {
              const val = Number(activeAcc?.attribution_pnl?.[s.strategy_id] ?? 0);
              return (
                <div key={s.strategy_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                  <div className="text-[10px] text-slate-400 truncate">
                    {s.track_code} · {(s.weight * 100).toFixed(0)}%
                  </div>
                  <div className={`font-bold mt-1 ${val >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                    {val >= 0 ? '+' : ''}
                    {val.toFixed(3)}%
                  </div>
                  <div className="text-[10px] text-slate-400 mt-0.5">
                    {formatUsd(pnlFromReturnPct(val), { signed: true })}
                  </div>
                </div>
              );
            })}
          </div>
          <div className="border-t border-slate-800 pt-2.5">
            <div className="text-[11px] text-slate-400 mb-1.5">
              {tr('Xử lý gộp / triệt tiêu cùng mã gần đây:', 'Recent same-symbol netting / stacking:', '近期同币种轧差/叠加记录:', '최근 동일 종목 상계/중첩 기록:')}
            </div>
            {!activeAcc?.recent_conflicts?.length ? (
              <p className="text-xs text-slate-500">
                {tr('Chưa phát sinh xung đột giữa 3 nhánh.', 'No cross-strategy conflicts recorded yet.', '暂未发生跨策略冲突。', '아직 전략 간 충돌이 없습니다.')}
              </p>
            ) : (
              <ul className="space-y-1.5 text-[11px] font-mono">
                {activeAcc.recent_conflicts.slice(-5).reverse().map((c, idx) => (
                  <li key={`${c.timestamp_utc}-${idx}`} className="flex items-center justify-between gap-2 text-slate-300">
                    <span className="truncate">
                      <strong className="text-amber-300">{c.symbol}</strong> · {c.resolution}
                    </span>
                    <span className="text-slate-500 truncate max-w-[210px]">{c.details}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
              {tr('Ma trận Tương quan Lợi nhuận Ngày (A × B × C)', 'Daily Return Correlation Matrix (A × B × C)', '日收益相关性矩阵 (A × B × C)', '일간 수익률 상관행렬 (A × B × C)')}
            </h3>
            <span className="text-[10px] font-mono text-slate-400">
              {corr?.observed_return_days ?? 0}/{corr?.min_days_required ?? 14} {tr('ngày', 'days', '天', '일')}
            </span>
          </div>
          {!corr?.ready ? (
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 text-xs text-slate-400 leading-relaxed">
              {tr(
                `Đang tích lũy chuỗi NAV hằng ngày (${corr?.observed_return_days ?? 0}/${corr?.min_days_required ?? 14} ngày). Ma trận Pearson 4×4 sẽ tự mở khóa ngay khi đủ ${corr?.min_days_required ?? 14} ngày quan sát thực tế (tuyệt đối không nội suy hay bịa số).`,
                `Collecting daily NAV observations (${corr?.observed_return_days ?? 0}/${corr?.min_days_required ?? 14} days). The 4×4 Pearson matrix unlocks automatically once ${corr?.min_days_required ?? 14} overlapping return days are recorded.`,
                `正在积累每日 NAV 序列 (${corr?.observed_return_days ?? 0}/${corr?.min_days_required ?? 14} 天)。满足 ${corr?.min_days_required ?? 14} 个真实交易日后将自动解锁 4×4 相关性矩阵。`,
                `일간 NAV 데이터를 수집 중입니다 (${corr?.observed_return_days ?? 0}/${corr?.min_days_required ?? 14}일). 실제 ${corr?.min_days_required ?? 14}일 데이터가 쌓이면 4×4 피어슨 상관행렬이 자동 표시됩니다.`
              )}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-[11px] font-mono text-right border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="py-1.5 text-left" />
                    {corr.series.map((s) => (
                      <th key={s} className="py-1.5 px-2">{SERIES_LABEL[s] || s}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {corr.series.map((r) => (
                    <tr key={r}>
                      <td className="py-1.5 text-left text-slate-300 font-semibold">{SERIES_LABEL[r] || r}</td>
                      {corr.series.map((c) => {
                        const val = corr.matrix?.[r]?.[c];
                        return (
                          <td
                            key={`${r}-${c}`}
                            className={`py-1.5 px-2 ${
                              val == null
                                ? 'text-slate-600'
                                : r === c
                                  ? 'text-slate-500'
                                  : val < 0.2
                                    ? 'text-emerald-400 font-bold'
                                    : val > 0.6
                                      ? 'text-rose-400'
                                      : 'text-amber-300'
                            }`}
                          >
                            {val == null ? '—' : val.toFixed(2)}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* 8-Hour System Stability, Anomaly Detection & Method Improvement Panel */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200 flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-emerald-400" />
              {tr(
                'Kiểm toán Độ ổn định & Phát hiện Bất thường định kỳ 8 giờ (00h · 08h · 16h VN)',
                '8-Hour Stability & Trading Anomaly Audit (00h · 08h · 16h VN)',
                '每 8 小时系统稳定性与异常信号审计 (00h · 08h · 16h VN)',
                '8시간 주기 시스템 안정성 및 이상 신호 감사 (00h · 08h · 16h VN)'
              )}
            </h3>
            {audit8h?.latest && (
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-bold border ${
                  audit8h.latest.status === 'RED'
                    ? 'bg-rose-950/70 text-rose-300 border-rose-500/40'
                    : audit8h.latest.status === 'YELLOW'
                      ? 'bg-amber-950/70 text-amber-300 border-amber-500/40'
                      : 'bg-emerald-950/70 text-emerald-300 border-emerald-500/40'
                }`}
              >
                {audit8h.latest.status} · {audit8h.latest.slot_vn}
              </span>
            )}
          </div>
          <span className="text-[11px] font-mono text-slate-500">
            {audit8h?.latest?.checked_at_vn ??
              tr('Đang chờ kỳ kiểm toán 8h đầu tiên', 'Awaiting first 8h checkpoint', '等待首次 8h 审计', '첫 8시간 감사 대기 중')}
          </span>
        </div>

        {!audit8h?.latest ? (
          <p className="text-xs text-slate-500">
            {tr(
              'Hệ thống tự động kiểm toán sức khỏe hạ tầng, nhật ký từ chối adapter, lặp SL, funding âm và độ lệch trượt giá VIP6/Stress mỗi 8 giờ (đồng bộ chu kỳ funding Binance) và gửi báo cáo về kênh Telegram nội bộ.',
              'Automatically audits infrastructure freshness, adapter rejections, repeat stop-losses, funding bleed, and VIP6/Stress slippage drift every 8 hours (aligned with Binance funding cycles) and dispatches private Telegram digests.',
              '系统每 8 小时自动审计基础设施新鲜度、适配器拒单、重复止损、资金费损耗与 VIP6/Stress 滑点偏差，并向内部 Telegram 频道推送报告。',
              '8시간마다 인프라 상태, 어댑터 거부, 반복 손절, 펀딩 손실, VIP6/Stress 슬리피지 격차를 자동 감사하여 내부 텔레그램으로 보고합니다.'
            )}
          </p>
        ) : (
          <div className="space-y-3">
            {audit8h.latest.anomalies.length === 0 ? (
              <div className="rounded-lg border border-emerald-500/25 bg-emerald-950/15 px-3 py-2 text-xs text-emerald-300">
                {tr(
                  'Không phát hiện tín hiệu hay hành vi bất thường nào trong kỳ 8h gần nhất. Toàn bộ 3 nhánh A/B/C và bộ trộn hoạt động ổn định.',
                  'No anomalies detected in the latest 8h window. All 3 tracks (A/B/C) and PortfolioMixer are operating normally.',
                  '最近 8 小时周期未发现任何异常信号，A/B/C 三条策略分支与混合器运行稳定。',
                  '최근 8시간 동안 이상 신호가 감지되지 않았습니다. A/B/C 3개 트랙과 믹서가 정상 작동 중입니다.'
                )}
              </div>
            ) : (
              <div className="space-y-2">
                {audit8h.latest.anomalies.map((anom, idx) => (
                  <div
                    key={`${anom.code}-${idx}`}
                    className={`rounded-lg border px-3 py-2 text-xs space-y-1 ${
                      anom.severity === 'CRITICAL'
                        ? 'border-rose-500/40 bg-rose-950/20 text-rose-200'
                        : anom.severity === 'WARN'
                          ? 'border-amber-500/35 bg-amber-950/15 text-amber-200'
                          : 'border-slate-700 bg-slate-950/70 text-slate-300'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold">
                        [{anom.track}] {anom.title_vi}
                      </span>
                      <span className="font-mono text-[10px] opacity-80">{anom.detail}</span>
                    </div>
                    <p className="text-[11px] opacity-90">
                      → {anom.suggestion_vi}
                    </p>
                  </div>
                ))}
              </div>
            )}

            {(audit8h.history?.length ?? 0) > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-800/80 text-[10px] font-mono">
                <span className="text-slate-500 mr-1">
                  {tr('Lịch sử các kỳ 8h:', '8h Checkpoints:', '近期 8h 检查点:', '최근 8시간 체크포인트:')}
                </span>
                {(audit8h.history ?? []).slice(-12).map((h) => (
                  <span
                    key={h.slot_vn}
                    title={`${h.slot_vn} · ${h.status} · anomalies=${h.anomalies?.length ?? 0}`}
                    className={`px-1.5 py-0.5 rounded border ${
                      h.status === 'RED'
                        ? 'bg-rose-950/70 text-rose-300 border-rose-500/40'
                        : h.status === 'YELLOW'
                          ? 'bg-amber-950/70 text-amber-300 border-amber-500/40'
                          : 'bg-emerald-950/50 text-emerald-300 border-emerald-600/35'
                    }`}
                  >
                    {h.slot_vn.slice(5)}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
