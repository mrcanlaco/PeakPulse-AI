import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Database, Flame, RefreshCw, ShieldAlert } from 'lucide-react';
import { useTranslation } from '../i18n/LanguageContext';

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
            <span className="inline-flex items-center gap-1 rounded-full border border-orange-500/40 bg-orange-500/15 px-2.5 py-0.5 text-[11px] font-bold text-orange-300">
              <Flame className="w-3 h-3" />
              {tr(
                'Nhánh B · Pump-Dump ($10M–$500M)',
                'Track B · Pump-Dump ($10M–$500M)',
                '独立分支 B · 小市值拉砸 ($10M–$500M)',
                '독립 트랙 B · 펌프덤프 ($10M–$500M)'
              )}
            </span>
            <span className="rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] font-mono text-slate-300">
              {tr('Độc lập với Fibo Short', 'Isolated from Fibo Short', '独立于 Fibo 做空', 'Fibo 숏과 완전 분리')}
            </span>
            <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[10px] font-mono text-cyan-300">
              <Database className="w-3 h-3" />
              {tr(
                `Sổ PIT: ${snapshot?.pit_ledger?.total_pit_records ?? 0} mẫu (${snapshot?.pit_ledger?.in_band_pit_records ?? 0} trong dải)`,
                `PIT Ledger: ${snapshot?.pit_ledger?.total_pit_records ?? 0} rows (${snapshot?.pit_ledger?.in_band_pit_records ?? 0} in-band)`,
                `PIT 记录: ${snapshot?.pit_ledger?.total_pit_records ?? 0} 条 (${snapshot?.pit_ledger?.in_band_pit_records ?? 0} 区间内)`,
                `PIT 원장: ${snapshot?.pit_ledger?.total_pit_records ?? 0}건 (${snapshot?.pit_ledger?.in_band_pit_records ?? 0}건 범위 내)`
              )}
            </span>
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
                <th className="py-2 px-2">Coin</th>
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
                    <td className="py-2 px-2">
                      <div className="font-bold text-slate-100">{it.symbol}</div>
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
            'Lưu ý an toàn: Coin $10M–$500M biến động mạnh và dễ short-squeeze; cần xác nhận suy yếu và dùng đòn bẩy thấp (≤ x2). Hệ thống đang ghi sổ PIT tự động phục vụ kiểm định Pha 2.',
            'Risk notice: $10M–$500M tokens carry high short-squeeze risk; wait for confirmed weakness and keep effective leverage low (≤ 2x). PIT snapshots are being recorded for Phase 2 validation.',
            '风险提示：$10M–$500M 币种极易发生轧空，务必等待转弱确认并保持低杠杆（≤ 2x）。系统正在自动记录 PIT 快照以供第二阶段验证。',
            '리스크 안내: $10M–$500M 종목은 숏 스퀴즈 위험이 매우 높으므로 약세 확인 후 저배율(≤ 2x)을 권장합니다. 2단계 검증을 위해 PIT 스냅샷을 자동 기록 중입니다.'
          )}
        </span>
      </div>
    </section>
  );
};
