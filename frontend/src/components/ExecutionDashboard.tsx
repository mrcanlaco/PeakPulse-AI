import { useCallback, useEffect, useRef, useState } from 'react';
import { Activity, ArrowLeft, CheckCircle2, Circle, Clock3, Lock, RefreshCw, ShieldAlert, Wallet } from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useTranslation } from '../i18n/LanguageContext';
import { pulseWorkspaceLabel, type PulseWorkspaceLabel } from '../i18n/pulseWorkspaceLabels';
import { explainTrading, tradingMoney as money, tradingTime, type TradingSnapshot } from './tradingTypes';
import { LiquidityCapacityBanner } from './LiquidityCapacityBanner';

const panel = 'rounded-2xl border border-slate-800 bg-slate-950/80';
const button = 'rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-40 disabled:cursor-not-allowed';

export function ExecutionDashboard({
  onClose,
  isAdmin = false,
  onRequireAdmin,
  onOpenTrackBShadow,
}: {
  onClose?: () => void;
  isAdmin?: boolean;
  onRequireAdmin?: (reason?: string) => void;
  onOpenTrackBShadow?: () => void;
}) {
  const { language, t } = useTranslation();
  const label = (key: PulseWorkspaceLabel) => pulseWorkspaceLabel(language, key);
  const tr = (vi: string, en: string, zh: string, ko: string) => ({ vi, en, zh, ko })[language];
  const locale = language === 'zh' ? 'zh-CN' : language;
  const explain = (value?: string) => <span translate="no">{explainTrading(language, value)}</span>;
  const date = (value?: string | null) => tradingTime(locale, value);
  const [data, setData] = useState<TradingSnapshot | null>(null);
  const [period, setPeriod] = useState('7d');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [closing, setClosing] = useState<string | null>(null);
  const [tab, setTab] = useState<'positions' | 'history' | 'signals' | 'activity'>('positions');
  const [clock, setClock] = useState(Date.now());
  const request = useRef<AbortController | null>(null);
  const refresh = useCallback(async () => {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    try {
      const response = await fetch(`/api/execution/dashboard?period=${period}`, { signal: controller.signal });
      if (!response.ok) throw new Error(response.status === 401 ? 'Phiên đăng nhập đã hết hạn.' : `Không đọc được tài khoản (${response.status}).`);
      const snapshot = await response.json() as TradingSnapshot;
      if (!snapshot.totals || !snapshot.progress || !snapshot.setup || !Array.isArray(snapshot.trades) || !Array.isArray(snapshot.equity_curve)) throw new Error('Dữ liệu tài khoản chưa sẵn sàng.');
      if (controller.signal.aborted) return;
      setData(snapshot); setError(''); setClock(Date.now());
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Mất kết nối');
    } finally {
      if (request.current === controller) {
        request.current = null;
        setLoading(false);
      }
    }
  }, [period]);
  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => { void refresh(); }, 10000);
    const ticker = window.setInterval(() => setClock(Date.now()), 1000);
    return () => {
      request.current?.abort();
      request.current = null;
      window.clearInterval(timer);
      window.clearInterval(ticker);
    };
  }, [refresh]);
  const command = async (action: string, tradeId?: string) => {
    setBusy(true); setNotice('');
    try {
      const response = await fetch(`/api/execution/${action}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(tradeId ? { trade_id: tradeId, confirm: true } : {}) });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'Không gửi được yêu cầu');
      setNotice('Đã xếp hàng yêu cầu. Xem kết quả xử lý trong Nhật ký.'); setClosing(null);
      await refresh();
    } catch (err) { setError(err instanceof Error ? err.message : 'Lỗi thao tác'); }
    finally { setBusy(false); }
  };
  const active = data?.trades.filter(t => !['closed', 'rejected'].includes(t.status)) ?? [];
  const history = data?.trades.filter(t => ['closed', 'rejected'].includes(t.status)) ?? [];
  const age = data?.account?.at ? Math.max(0, (clock - Date.parse(data.account.at)) / 1000) : null;
  const stale = !data?.healthy || !data?.account_fresh || age == null || age > 60 || !!error;
  const environment = data ? { live: label('pulse_exec_live'), demo: 'BINANCE DEMO', simulation: label('pulse_exec_sim') }[data.environment] : label('pulse_exec_unknown');
  const actionable = !data?.read_only && !!data?.enabled && data.healthy && !stale && !busy;
  const metrics = [
    { label: data?.read_only ? tr("Tài sản USDT", "USDT equity", "USDT 权益", "USDT 자산") : tr("Tổng tài sản", "Total equity", "总权益", "총자산"), value: money(data?.account?.equity), hint: tr("Bao gồm lãi/lỗ chưa chốt", "Includes unrealized P&L", "含未实现盈亏", "미실현 손익 포함"), accent: true },
    { label: tr("Số dư khả dụng", "Available balance", "可用余额", "사용 가능 잔액"), value: money(data?.account?.available), hint: `${tr("Số dư ví:", "Wallet balance:", "钱包余额：", "지갑 잔액:")} ${money(data?.account?.wallet)}` },
    { label: tr("Lãi/lỗ chưa chốt", "Unrealized P&L", "未实现盈亏", "미실현 손익"), value: money(data?.account?.unrealized), hint: data?.read_only ? `${data.unmanaged_positions.length} ${tr("vị thế trên tài khoản", "account positions", "个账户持仓", "개 계좌 포지션")}` : `${active.length}/${data?.config.max_positions ?? 1} ${tr("vị thế bot", "bot positions", "个机器人持仓", "개 봇 포지션")}`, signed: data?.account?.unrealized },
    { label: tr("Giảm từ đỉnh", "Drawdown from peak", "峰值回撤", "고점 대비 낙폭"), value: data?.account ? `${(data.account.drawdown * 100).toFixed(2)}%` : '—', hint: `${tr("Đỉnh tài sản:", "Equity peak:", "权益峰值：", "자산 고점:")} ${money(data?.account?.peak)}` },
  ];
  if (loading && !data) {
    return <section aria-label={label('pulse_exec_aria')} data-testid="trading-dashboard" className="flex min-h-64 items-center justify-center gap-3 p-5 text-sm text-slate-400">
      <RefreshCw size={18} className="animate-spin" />
      <p role="status">{label('pulse_exec_loading')}</p>
    </section>;
  }
  return <section aria-label={label('pulse_exec_aria')} data-testid="trading-dashboard" className="min-w-0 space-y-4 p-2 sm:p-4 pb-16 text-sm text-slate-300">
    <header className="flex flex-col md:flex-row md:items-start md:justify-between gap-3 rounded-xl border border-slate-800/90 bg-slate-900/60 px-4 py-3">
      <div className="min-w-0 flex-1">
        {onClose && <button onClick={onClose} className="mb-2 flex items-center gap-1.5 text-xs text-slate-400 hover:text-white"><ArrowLeft size={14} /> {label('pulse_exec_back')}</button>}
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="rounded-lg bg-amber-400/10 p-2 text-amber-300 shrink-0"><Wallet size={18} /></span>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-bold text-amber-300">
                {label('pulse_track_a')}
              </span>
              <h1 className="text-base sm:text-lg font-bold text-white">{label(data?.environment === 'simulation' ? 'execution_simulation' : 'execution_account')}</h1>
              <span data-testid="trading-environment" className={`inline-flex rounded-full border px-2.5 py-0.5 text-[10px] font-bold tracking-wider ${data?.environment === 'live' ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' : 'border-amber-500/40 bg-amber-500/10 text-amber-300'}`}>{environment}{data?.read_only ? ` · ${label('pulse_exec_readonly')}` : ''}</span>
            </div>
            {data?.read_only ? (
              <p className="mt-0.5 text-xs text-slate-400">{label('pulse_exec_readonly_info')}</p>
            ) : (
              <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-400">
                {data?.config.capital != null && <span>{label('execution_capital')} {money(data.config.capital)}</span>}
                {data?.config.margin_type && <span>{data.config.margin_type}</span>}
                {data?.config.leverage != null && <span>×{data.config.leverage}</span>}
                {data?.config.signal_source && (
                  <span>{label('execution_source_short')} · {data.config.signal_source === 'fibo_short' ? 'Fibo v4.0.21' : data.config.signal_source}</span>
                )}
                {data?.config.margin != null && <span>{label('execution_margin')} {money(data.config.margin)}</span>}
              </div>
            )}
          </div>
        </div>
        {!data?.read_only && data?.config.execution_policy_version === 'v4.0.27' && (
          <p className="mt-2 text-[11px] text-slate-400">
            <span className="font-semibold text-emerald-300">v4.0.27:</span>{' '}
            {[
              data.config.risk_based_sizing && 'ATR sizing',
              data.config.enable_staged_tp && 'Limit TP 50/30/20 + BE',
              data.config.prioritize_d1 && 'Ưu tiên 1D',
              data.config.first_attempt_only_wave && 'Chống vào muộn',
              data.config.adaptive_regime_sizing && 'BTC 0.5x',
              data.config.tiered_pit_sizing && 'Top-35 · 0.5x',
              data.config.require_nonnegative_funding && 'G2 Funding ≥ 0',
              data.config.entry_order_mode === 'limit_pullback' && 'Limit Pullback',
            ].filter(Boolean).join(' · ')}
          </p>
        )}
        {!data?.read_only && (data?.microstructure_summary?.samples ?? 0) > 0 && (
          <p className="mt-1 text-[11px] font-mono text-slate-500">
            L1/L2 ({data?.microstructure_summary?.samples} mẫu): Spread {data?.microstructure_summary?.median_spread_bps?.toFixed(2) ?? '—'} bps · Trượt L2 {data?.microstructure_summary?.median_l2_impact_bps?.toFixed(2) ?? '—'} bps · Độ trễ {data?.microstructure_summary?.median_quote_latency_ms?.toFixed(0) ?? '—'} ms
          </p>
        )}
      </div>
      <div className="flex md:flex-col items-center md:items-end justify-between gap-2 shrink-0">
        <p className="text-[11px] text-slate-400">{!data?.account ? label('pulse_exec_unconnected') : stale ? label('pulse_exec_poll_stale') : label('pulse_exec_poll')}</p>
        <button onClick={() => void refresh()} disabled={loading} className={`${button} inline-flex items-center gap-1.5 whitespace-nowrap`}><RefreshCw size={13} className={loading ? 'animate-spin' : ''} /> {label('pulse_exec_refresh')}</button>
      </div>
    </header>
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800/90 bg-slate-950/70 px-3.5 py-2 text-xs">
      <div className="flex flex-wrap items-center gap-2 min-w-0">
        <span className="rounded-full border border-orange-500/35 bg-orange-500/10 px-2 py-0.5 text-[10px] font-bold text-orange-300">
          {t('ws_tab_radar')}
        </span>
        <span className="text-slate-400">
          {label('pulse_track_b_detached')} (<code className="text-slate-300">orders_allowed: false</code>)
        </span>
      </div>
      {onOpenTrackBShadow && (
        <button
          type="button"
          onClick={onOpenTrackBShadow}
          className="text-xs font-semibold text-orange-300 hover:text-orange-200 hover:underline shrink-0 cursor-pointer"
        >
          {label('pulse_track_b_shadow')}
        </button>
      )}
    </div>
    {error && <p role="alert" className="rounded-xl border border-rose-800/50 bg-rose-950/30 p-3 text-rose-300"><span translate="no">{error}</span> Dữ liệu còn hiển thị là lần nhận trước; các thao tác đóng/bật lại bị khóa.</p>}
    {notice && <p role="status" className="rounded-xl bg-sky-950/40 p-3 text-sky-300">{notice}</p>}
    {!data?.account && <div className={`${panel} p-5`} data-testid="trading-empty"><h2 className="font-semibold text-white">{label('pulse_exec_empty')}</h2><p className="mt-2 text-sm text-slate-400">{tr("Số dư sẽ xuất hiện sau khi kết nối tài khoản được xác minh. Trang này không kích hoạt giao dịch hoặc tự đặt lệnh.", "Balances appear once the account connection is verified. This page does not activate trading or place orders.", "账户连接验证成功后显示余额。此页面不会启用交易或自动下单。", "계좌 연결이 확인되면 잔액이 표시됩니다. 이 페이지는 거래를 활성화하거나 주문을 제출하지 않습니다.")}</p><div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-xs">{data && [[data.read_only ? tr("Chế độ theo dõi đã bật", "Monitoring enabled", "已启用监控", "모니터링 활성") : tr("Dịch vụ đã bật", "Worker enabled", "已启用服务", "서비스 활성"), data.setup.worker_enabled], [data.read_only ? tr("Chỉ đọc, không yêu cầu chiến lược", "Read-only, strategy optional", "只读，无需策略", "읽기 전용, 전략 불필요") : tr("Chiến lược đã nạp", "Strategy loaded", "策略已加载", "전략 로드됨"), data.read_only || data.setup.manifest_loaded], [data.environment === 'simulation' ? tr("Mô phỏng không cần khóa API", "Simulation needs no API key", "模拟模式无需 API 密钥", "모의 거래에 API 키 불필요") : tr("Khóa API đã cấu hình", "API key configured", "API 密钥已配置", "API 키 설정됨"), data.setup.credentials_present]].map(([label, ok]) => <span key={String(label)} className={`flex items-center gap-1.5 ${ok ? 'text-emerald-400' : 'text-slate-500'}`}>{ok ? <CheckCircle2 size={14} /> : <Circle size={14} />}{label}</span>)}</div></div>}
    {data?.account && stale && !error && <p role="status" className="rounded-xl border border-amber-700/40 bg-amber-950/20 p-3 text-amber-200">Bản ghi tài khoản đã cũ hoặc chưa xác minh độ mới. Cập nhật gần nhất: {date(data.account.at)}. Đây không phải số dư thời gian thực.</p>}
    {data?.read_only && <div className="rounded-xl border border-sky-800/40 bg-sky-950/20 p-4 text-xs text-sky-200" data-testid="readonly-connection">{data.account_fresh && data.healthy ? tr("Đã kết nối tài khoản Binance thật · Giao dịch tự động TẮT.", "Live Binance account connected · Automated trading off.", "Binance 实盘账户已连接 · 自动交易已关闭。", "바이낸스 실계좌 연결됨 · 자동 거래 꺼짐.") : data.connection_error ? explain(data.connection_error) : tr("Đang chờ lần đọc tài khoản đầu tiên.", "Waiting for the first account read.", "正在等待首次读取账户。", "첫 계좌 조회 대기 중입니다.")}<p className="mt-2 text-slate-400">{tr("Chỉ theo dõi tài sản USDT. Giữ nguyên mọi lệnh/vị thế đang có trên sàn. Mốc đỉnh tính từ lúc bắt đầu theo dõi, không phải lịch sử toàn tài khoản.", "Monitors USDT equity only. Existing orders and positions stay in place. The equity peak covers the monitoring period.", "仅监控 USDT 权益。现有订单和持仓保持原状。权益峰值从开始监控时计算。", "USDT 자산만 모니터링합니다. 거래소의 기존 주문과 포지션은 유지됩니다. 자산 고점은 모니터링을 시작한 시점부터 집계합니다.")}</p></div>}
    {!data?.read_only && <LiquidityCapacityBanner track="LIVE_PAPER" liveEquity10k={data?.account?.equity ?? null} />}
    {data && !data.read_only && (
      <div className={`${panel} px-4 py-3 flex flex-wrap justify-between items-center gap-2`}>
        <div>
          <p className="font-medium text-slate-100">
            {label('pulse_exec_new_orders')}{' '}
            {!data?.enabled
              ? label('pulse_exec_disabled')
              : data.pause.paused
                ? label('pulse_exec_paused')
                : !data.healthy || stale
                  ? label('pulse_exec_unverified')
                  : label('pulse_exec_strategy')}
          </p>
          <p className="text-xs text-slate-400 mt-1">
            {data?.pause.paused ? explain(data.pause.reason) : label('pulse_exec_observe')} {label('pulse_exec_pause_info')}
          </p>
        </div>
        {isAdmin ? (
          <div className="flex gap-2">
            <button
              disabled={busy || !data?.enabled}
              onClick={() => void command('pause')}
              className={`${button} border-amber-700/50 text-amber-300`}
            >
              {label('pulse_exec_pause')}
            </button>
            <button
              disabled={!actionable || !data?.pause.paused || (data.account?.drawdown ?? 1) >= 0.2}
              onClick={() => void command('resume')}
              className={button}
            >
              {label('pulse_exec_resume')}
            </button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-2.5 py-1.5 text-[11px] font-semibold text-sky-200">
              {label('pulse_exec_guest')}
            </span>
            {onRequireAdmin && (
              <button
                type="button"
                data-testid="execution-admin-login"
                onClick={() =>
                  onRequireAdmin(
                    label('pulse_exec_admin_info')
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 text-xs font-semibold text-amber-300 hover:bg-amber-500/20 transition cursor-pointer"
              >
                <Lock size={13} />
                <span>{label('pulse_exec_admin')}</span>
              </button>
            )}
          </div>
        )}
      </div>
    )}
    <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">{metrics.map(m => <article key={m.label} className={`${panel} p-4 ${m.accent ? 'border-amber-700/40 bg-gradient-to-br from-amber-950/20 to-slate-950' : ''}`}><p className="text-xs text-slate-400">{m.label}</p><p className={`mt-2 break-words text-lg sm:text-2xl font-semibold tabular-nums ${m.signed != null ? m.signed < 0 ? 'text-rose-300' : 'text-emerald-300' : 'text-slate-100'}`}>{m.value}</p><p className="mt-2 text-[11px] text-slate-500">{m.hint}</p></article>)}</div>
    <div className="grid xl:grid-cols-[minmax(0,1.65fr)_minmax(300px,1fr)] gap-4">
      <article className={`${panel} min-w-0 p-4`}>
        <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="font-semibold text-white">{label('pulse_exec_equity_chart')}</h2><p className="text-xs text-slate-500 mt-1">{data?.environment === 'live' ? tr("Tài sản USDT từ Binance thật", "USDT equity from live Binance", "Binance 实盘 USDT 权益", "바이낸스 실계좌 USDT 자산") : data?.environment === 'demo' ? tr("Từ tài khoản Binance Demo", "From Binance Demo", "来自 Binance 模拟交易账户", "바이낸스 데모 계좌 기준") : tr("Từ tài khoản mô phỏng", "From the simulated account", "来自模拟账户", "모의 계좌 기준")} · USDT</p></div><div className="flex gap-1">{[['24h', tr("24 giờ", "24 hours", "24 小时", "24시간")], ['7d', tr("7 ngày", "7 days", "7 天", "7일")], ['30d', tr("30 ngày", "30 days", "30 天", "30일")]].map(([key, label]) => <button key={key} aria-pressed={period === key} onClick={() => setPeriod(key)} className={`px-2.5 py-1.5 text-xs rounded-lg ${period === key ? 'bg-slate-700 text-white' : 'text-slate-400 hover:bg-slate-800'}`}>{label}</button>)}</div></div>
        <div className="h-56 mt-4" data-testid="equity-chart">{data && data.equity_curve.length > 1 ? <ResponsiveContainer width="100%" height="100%"><LineChart data={data.equity_curve} margin={{ left: -10, right: 8, top: 5, bottom: 5 }}><CartesianGrid stroke="#1e293b" strokeDasharray="3 3" /><XAxis dataKey="at" tickFormatter={v => new Date(v).toLocaleString(locale, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })} minTickGap={40} stroke="#64748b" fontSize={10} /><YAxis domain={['auto', 'auto']} stroke="#64748b" fontSize={10} /><Tooltip labelFormatter={v => date(String(v))} formatter={v => [money(Number(v)), tr("Tổng tài sản", "Total equity", "总权益", "총자산")]} contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 10, fontSize: 12 }} /><Line type="linear" dataKey="equity" stroke="#fbbf24" strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} /></LineChart></ResponsiveContainer> : <div className="h-full flex flex-col items-center justify-center gap-2 text-slate-500"><Activity size={30} className="text-slate-700" /><p>{label('pulse_exec_chart_empty')}</p></div>}</div>
        <p className="text-[10px] text-slate-500">{tr("Điểm cuối mỗi khoảng quan sát; không tái dựng biến động giữa các lần ghi. Thời gian theo thiết bị.", "End-of-interval observations. Moves between observations are unavailable. Times use your device zone.", "显示每个观测区间的终点数据。观测区间内的波动不可用。时间按设备时区显示。", "관찰 구간 마지막 기록을 표시합니다. 기록 사이 변동은 표시할 수 없습니다. 시각은 기기 시간대를 따릅니다.")}</p>
        <div className="mt-4 grid grid-cols-3 gap-2 border-t border-slate-800 pt-4">{[[tr("Lãi/lỗ lệnh đã đóng", "P&L on closed trades", "平仓盈亏", "종료 거래 손익"), money(data?.totals.closed_net_pnl)], [tr("Phí đã ghi nhận", "Recorded fees", "已记录手续费", "기록된 수수료"), money(data?.totals.recorded_fees)], [tr("Funding đã ghi nhận", "Recorded funding", "已记录资金费用", "기록된 펀딩비"), money(data?.totals.recorded_funding)]].map(([label, value]) => <div key={label}><p className="text-[10px] text-slate-500">{label}</p><p className="mt-1 text-xs sm:text-sm text-slate-200 break-words">{value}</p></div>)}</div><p className="text-[10px] text-slate-500 mt-2">{tr("Tổng từ sổ của môi trường này, không chỉ khung biểu đồ. “—” nghĩa là chưa có bản ghi; chưa xác nhận toàn bộ lịch sử Binance.", "Totals cover this environment’s ledger over all recorded periods. “—” indicates a missing record. Full Binance history is unverified.", "总计涵盖此环境账本的所有记录期间。“—”表示无记录。完整 Binance 历史尚未核实。", "합계는 이 환경 원장의 전체 기록 기간을 포함합니다. “—”는 기록 없음입니다. 바이낸스 전체 거래 이력은 미확인 상태입니다.")}</p>
      </article>
      <article className={`${panel} p-4 space-y-4`}>
        {data?.read_only ? <><h2 className="font-semibold text-white">{label('pulse_exec_connection')}</h2><p className="rounded-lg bg-sky-500/10 p-3 text-sky-200">{tr("CHỈ ĐỌC · Auto trading chưa bật", "READ-ONLY · Automated trading off", "只读 · 自动交易已关闭", "읽기 전용 · 자동 거래 꺼짐")}</p><p className="text-xs text-slate-400">{tr("Đọc số dư, vị thế và lệnh chờ mỗi 15 giây. Không gửi lệnh vào/thoát, không hủy TP, không đổi chế độ tài khoản.", "Reads balances, positions and open orders every 15 seconds. Never sends entry/exit orders, cancels take-profits or changes the account mode.", "每 15 秒读取余额、持仓和挂单。不会发送开平仓订单、撤销止盈单或更改账户模式。", "15초마다 잔액, 포지션 및 미체결 주문을 읽습니다. 진입·청산 제출, 익절 취소, 계좌 모드 변경은 하지 않습니다.")}</p><dl className="space-y-3 text-xs"><div><dt className="text-slate-500">{tr("Chế độ vị thế trên sàn", "Exchange position mode", "交易所持仓模式", "거래소 포지션 모드")}</dt><dd className="mt-1 text-slate-200">{data.account_mode?.hedge == null ? tr("Chưa đọc được", "Not yet read", "尚未读取", "읽기 전") : data.account_mode.hedge ? "Hedge" : "One-way"}</dd></div><div><dt className="text-slate-500">{tr("Chế độ tài sản trên sàn", "Exchange asset mode", "交易所资产模式", "거래소 자산 모드")}</dt><dd className="mt-1 text-slate-200">{data.account_mode?.multi_assets == null ? tr("Chưa đọc được", "Not yet read", "尚未读取", "읽기 전") : data.account_mode.multi_assets ? tr("Multi-Assets · các thẻ chỉ hiển thị USDT", "Multi-Assets · cards show USDT only", "多资产模式 · 卡片仅显示 USDT", "멀티에셋 · 카드는 USDT만 표시") : "Single-Asset"}</dd></div><div><dt className="text-slate-500">{tr("Lần đọc thành công", "Last successful read", "最近一次读取成功", "마지막 읽기 성공")}</dt><dd className="mt-1 text-slate-200">{date(data.account?.at)}</dd></div></dl><p className="text-xs text-slate-500">{tr("Dữ liệu tài khoản cá nhân không được tính thành bằng chứng hiệu quả của bot. Các điều kiện chạy thật chưa được mở khóa.", "Personal account data is excluded from bot performance evidence. Live trading remains gated.", "个人账户数据不作为机器人绩效证据。实盘交易条件尚未解锁。", "개인 계좌 데이터는 봇 성과 증거에 포함되지 않습니다. 실거래는 아직 잠겨 있습니다.")}</p></> : <>
        <div className="flex justify-between items-center"><h2 className="font-semibold text-white">{label('pulse_exec_progress')}</h2><Clock3 size={16} className="text-slate-500" /></div>
        <div className="flex gap-1 text-[10px]">{[['simulation', tr("1. Quan sát", "1. Observe", "1. 观察", "1. 관찰")], ['demo', tr("2. Demo", "2. Demo", "2. 模拟", "2. 데모")], ['live', tr("3. Tiền thật", "3. Live funds", "3. 实盘资金", "3. 실전 자금")]].map(([key, label]) => <span key={key} className={`flex-1 rounded-lg p-2 text-center ${data?.environment === key ? 'bg-amber-500/15 text-amber-300 border border-amber-600/30' : 'bg-slate-900 text-slate-500'}`}>{label}</span>)}</div>
        <p className="text-xs text-slate-400">{tr("Môi trường đang cấu hình; Demo và quan sát có thể chạy song song.", "Configured environment. Demo and observation can run in parallel.", "当前配置的环境。模拟交易与观察可并行运行。", "설정된 환경입니다. 데모와 관찰은 동시에 실행할 수 있습니다.")}</p>
        {[
          { id: 'duration', name: tr('Thời gian có bản ghi', 'Observed duration', '观察时长', '관찰 기간'), current: data?.progress.observed_days ?? 0, required: 28, unit: tr('ngày', 'days', '天', '일'), decimals: 1 },
          { id: 'events', name: tr('Sự kiện độc lập', 'Independent events', '独立事件', '독립 이벤트'), current: data?.progress.independent_events ?? 0, required: 100, unit: tr('tín hiệu', 'signals', '个信号', '개 시그널'), decimals: 0 },
          { id: 'windows', name: tr('Cửa sổ thời gian', 'Time windows', '时间窗口', '시간 구간'), current: data?.progress.time_windows ?? 0, required: 3, unit: tr('cửa sổ', 'windows', '个窗口', '개 구간'), decimals: 0 },
        ].map(({ id, name, current, required, unit, decimals }) => (
          <div key={id}>
            <div className="flex justify-between text-xs mb-2 gap-2">
              <span className="text-slate-400">{name}</span>
              <span className="text-slate-200">{current.toFixed(decimals)}/{required} {unit}</span>
            </div>
            <div role="progressbar" aria-label={name} aria-valuenow={current} aria-valuemin={0} aria-valuemax={required} className="h-1.5 overflow-hidden rounded-full bg-slate-800">
              <div className="h-full rounded-full bg-amber-400" style={{ width: `${Math.min(100, current / required * 100)}%` }} />
            </div>
          </div>
        ))}
        <p className="text-[11px] text-slate-500">{tr("Theo phiên bản chiến lược hiện tại. Thời gian là khoảng giữa các bản ghi; chưa chứng nhận dữ liệu liên tục hoặc lợi nhuận.", "For the current strategy version. Duration spans the observations; it does not certify uninterrupted data or returns.", "基于当前策略版本。时长为记录之间的跨度，不证明数据连续性或盈利能力。", "현재 전략 버전 기준입니다. 기간은 기록 간격이며 데이터 연속성이나 수익성을 입증하지 않습니다.")}</p>
        <div className="border-t border-slate-800 pt-3"><p className={`text-xs font-semibold ${data?.live_gate.eligible ? 'text-emerald-300' : 'text-amber-300'}`}>{data?.live_gate.eligible ? tr("Báo cáo đã qua bộ kiểm tra", "Report passed the checks", "报告通过检查", "보고서 검사 통과") : tr("Chưa đủ điều kiện tiền thật", "Live criteria not met", "尚未达到实盘条件", "실거래 기준 미충족")}</p><ul className="mt-2 space-y-1 text-xs text-slate-400">{data?.live_gate.reasons.slice(0, 5).map(reason => <li key={reason}>• {explain(reason)}</li>)}</ul><p className="mt-2 text-[11px] text-slate-500">{tr("Cần nghiệm thu hiệu quả sau chi phí, mức giảm tài sản và cận dưới tin cậy 95% > 0.", "Review performance after costs, drawdown and a 95% confidence lower bound above zero.", "需验证扣除成本后的表现、回撤及大于零的 95% 置信下限。", "비용 차감 후 성과, 낙폭 및 0보다 큰 95% 신뢰 하한을 검증해야 합니다.")}</p></div>
        </>}
      </article>
    </div>
    <article className={`${panel} overflow-hidden`}>
      <div role="tablist" aria-label={tr("Chi tiết giao dịch", "Trading details", "交易明细", "거래 상세")} className="flex overflow-x-auto border-b border-slate-800 px-2">{[['positions', `${tr("Vị thế", "Positions", "持仓", "포지션")} (${data?.read_only ? data.unmanaged_positions.length : active.length})`], ['history', `${tr("Lịch sử", "History", "历史", "거래 내역")} (${data?.totals.closed_count ?? 0})`], ['signals', tr("Tín hiệu", "Signals", "信号", "시그널")], ['activity', tr("Nhật ký", "Activity", "日志", "활동 기록")]].map(([key, label]) => <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key as typeof tab)} className={`whitespace-nowrap px-4 py-3 text-xs font-medium border-b-2 ${tab === key ? 'border-amber-400 text-amber-300' : 'border-transparent text-slate-400'}`}>{label}</button>)}</div>
      <div role="tabpanel" className="p-4 space-y-3">
        {tab === 'positions' && data?.read_only && <div className="space-y-3 text-xs"><h3 className="font-semibold text-slate-200">Lệnh chờ trên Binance ({data.open_orders?.length ?? 0})</h3>{!data.open_orders?.length && <p className="text-slate-500">{data.account ? 'Không có lệnh chờ thông thường trong lần đọc gần nhất.' : 'Chưa đọc được lệnh chờ.'}</p>}{data.open_orders?.map(order => <p key={order.orderId} className="text-slate-300 break-words">{order.symbol} · {order.side} · {order.type} · Giá {order.price} · {order.executedQty}/{order.origQty} · {explain(order.status)}</p>)}{data.account && !data.unmanaged_positions.length && <p className="text-slate-500">Không có vị thế đang mở trong lần đọc gần nhất.</p>}<p className="text-slate-500">Lệnh điều kiện/algo không nằm trong danh sách lệnh thông thường này.</p>{data.income_health?.healthy === false && <p className="text-amber-200">Phí/funding chưa cập nhật: {explain(data.income_health.error)}</p>}</div>}
        {tab === 'positions' && !!data?.unmanaged_positions.length && <div className="rounded-lg border border-amber-700/40 bg-amber-950/20 p-3 text-xs text-amber-200"><p className="font-semibold">{data.read_only ? "Vị thế hiện có trên Binance · chỉ xem" : "Vị thế ngoài sổ của bot · cần kiểm tra"}</p>{data.unmanaged_positions.map(p => <p key={`${p.symbol}-${p.side}`} className="mt-2">{p.symbol} · {p.side === "BOTH" ? (p.quantity ?? 0) < 0 ? "SHORT" : "LONG" : p.side} · Khối lượng: {p.quantity ?? "—"} · Chưa chốt: {money(p.unrealized).replace("USDT", p.margin_asset ?? "USDT")}</p>)}<p className="mt-2">Được tính trong tài sản tài khoản; không có thao tác đóng tự động tại đây.</p></div>}
        {tab === 'positions' && <>{!active.length && !data?.read_only && <p className="py-8 text-center text-slate-500">{label('pulse_exec_positions_empty')}</p>}{active.map(trade => <article key={trade.id} className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2"><div className="flex items-center gap-2"><strong className="text-white">{trade.symbol}</strong><span className="rounded bg-rose-500/10 px-2 py-0.5 text-[10px] text-rose-300">SHORT · x5</span><span className="text-xs text-slate-500">{explain(trade.status)}</span></div><p className={trade.unrealized != null && trade.unrealized < 0 ? 'text-rose-300' : 'text-slate-200'}>{tr("Chưa chốt:", "Unrealized:", "未实现：", "미실현:")} {money(trade.unrealized)}</p></div>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">{[[tr("Giá khớp", "Entry fill price", "入场成交价", "진입 체결가"), trade.entry_price ?? tr("Đang đối soát", "Reconciling", "正在对账", "대사 중")], [tr("Giá đánh dấu", "Mark price", "标记价格", "표시 가격"), trade.mark_price ?? '—'], [tr("Khối lượng còn lại", "Remaining quantity", "剩余数量", "남은 수량"), trade.remaining_qty ?? '—'], [tr("Giá TP dự kiến", "Target take-profit price", "计划止盈价", "예정 익절가"), trade.tp_price ?? tr("Chưa xác minh", "Unverified", "未验证", "미확인")], [tr("Mục tiêu ròng", "Net target", "净额目标", "순이익 목표"), money(trade.target)], ['Funding', money(trade.funding)], [tr("Thời điểm vào", "Entry time", "入场时间", "진입 시각"), date(trade.created_at)], [tr("Đã giữ", "Time held", "持仓时长", "보유 시간"), trade.created_at ? `${Math.max(0, (clock - Date.parse(trade.created_at)) / 3600000).toFixed(1)} ${tr("giờ", "h", "小时", "시간")}` : '—']].map(([label, value]) => <div key={String(label)}><p className="text-slate-500">{label}</p><p className="mt-1 text-slate-200 break-words">{value}</p></div>)}</div>
          <p className="text-xs text-slate-400">TP: {trade.tp_status ? explain(trade.tp_status) : tr("Chưa xác minh", "Unverified", "未验证", "미확인")} · {tr("Đối soát gần nhất:", "Last reconciliation:", "最近一次对账：", "마지막 대사:")} {date(trade.last_reconciled_at)}</p>
          <details className="text-xs text-slate-500"><summary className="cursor-pointer">{tr("Nguồn tín hiệu & đối soát", "Signal source and reconciliation", "信号来源与对账", "시그널 출처 및 대사")}</summary><div className="mt-2 space-y-1 break-all"><p>{tr("Sự kiện:", "Event:", "事件：", "이벤트:")} {trade.signal?.event_id ?? tr("Chưa có", "Unavailable", "暂无", "없음")}</p><p>{tr("Lệnh vào:", "Entry order:", "入场订单：", "진입 주문:")} {trade.entry_id ?? tr("Chưa có", "Unavailable", "暂无", "없음")}</p><p>{tr("Lệnh TP:", "Take-profit order:", "止盈订单：", "익절 주문:")} {trade.tp_id ?? tr("Chưa có", "Unavailable", "暂无", "없음")} · Có mã lệnh không đồng nghĩa đã được sàn xác nhận.</p><p>{tr("Phiên bản:", "Version:", "版本：", "버전:")} {trade.signal?.manifest_id ?? tr("Chưa có", "Unavailable", "暂无", "없음")}</p></div></details>
          {isAdmin ? (
            closing === trade.id ? (
              <div className="rounded-lg bg-rose-950/30 p-3 space-y-3">
                <p className="text-xs text-rose-200">
                  Đóng thị trường có thể chốt lỗ và phát sinh phí. Xác nhận đóng {trade.symbol}?
                </p>
                <div className="flex gap-3">
                  <button
                    disabled={!actionable}
                    onClick={() => void command('close', trade.id)}
                    className={`${button} bg-rose-900 border-rose-700`}
                  >
                    {tr("Xác nhận đóng", "Confirm close", "确认平仓", "청산 확인")}
                  </button>
                  <button disabled={busy} onClick={() => setClosing(null)} className={button}>
                    {tr("Hủy", "Cancel", "取消", "취소")}
                  </button>
                </div>
              </div>
            ) : (
              <button
                disabled={!actionable}
                onClick={() => setClosing(trade.id)}
                className="text-xs text-rose-300 disabled:opacity-40"
              >
                {tr("Đóng thủ công", "Close manually", "手动平仓", "수동 청산")}
              </button>
            )
          ) : (
            <button
              type="button"
              onClick={() =>
                onRequireAdmin?.(
                  `Đăng nhập Quản trị viên (Admin) để đóng thủ công vị thế ${trade.symbol}.`
                )
              }
              className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-amber-300 transition cursor-pointer"
            >
              <Lock size={12} />
              <span>{tr("Chỉ xem · Đăng nhập Admin để đóng lệnh", "Read-only · Sign in as admin to close positions", "只读 · 请以管理员身份登录以平仓", "읽기 전용 · 청산하려면 관리자로 로그인")}</span>
            </button>
          )}
        </article>)}</>}
        {tab === 'history' && <>{!history.length ? <p className="py-8 text-center text-slate-500">{data?.read_only ? "Chế độ chỉ đọc chưa nhập lịch sử khớp lệnh; không tạo giao dịch bot từ lịch sử tài khoản." : tr("Chưa có giao dịch đã kết thúc.", "No closed trades yet.", "暂无已平仓交易。", "종료된 거래가 없습니다.")}</p> : <div className="overflow-x-auto"><table className="w-full text-xs text-left whitespace-nowrap"><thead className="text-slate-500"><tr>{['Coin', tr("Kết quả", "Outcome", "结果", "결과"), tr("Giá vào", "Entry price", "入场价", "진입가"), tr("Lãi/lỗ ròng", "Net P&L", "净盈亏", "순손익"), 'Funding', tr("Kết thúc", "Closed at", "平仓时间", "종료 시각")].map(h => <th key={h} className="p-3 font-medium">{h}</th>)}</tr></thead><tbody>{history.map(t => <tr key={t.id} className="border-t border-slate-800"><td className="p-3 font-semibold text-slate-100">{t.symbol}</td><td className="p-3">{explain(t.status)}</td><td className="p-3">{t.entry_price ?? '—'}</td><td className={`p-3 ${(t.net_pnl ?? 0) < 0 ? 'text-rose-300' : 'text-emerald-300'}`}>{money(t.net_pnl)}</td><td className="p-3">{money(t.funding)}</td><td className="p-3">{date(t.closed_at)}</td></tr>)}</tbody></table></div>}{data?.trade_history_truncated && <p className="text-xs text-slate-500">Hiển thị 100 giao dịch kết thúc gần nhất; tổng tài khoản vẫn tính toàn bộ sổ.</p>}</>}
        {tab === 'signals' && <>{!data?.recent_signals.length && <p className="py-8 text-center text-slate-500">{tr("Chưa ghi nhận tín hiệu giao dịch.", "No execution signals recorded.", "暂无执行信号。", "기록된 실행 시그널이 없습니다.")}</p>}{data?.recent_signals.map((s, i) => <div key={`${s.event_id}-${i}`} className="border-b border-slate-800 pb-3 text-xs"><div className="flex justify-between gap-2"><strong className="text-slate-100">{s.symbol}</strong><span className="text-slate-500">{date(s.at)}</span></div><p className="mt-2 break-words">{explain(s.decision)}{s.reasons.length > 0 && <span translate="no"> · {s.reasons.map(reason => explainTrading(language, reason)).join(', ')}</span>}</p></div>)}</>}
        {tab === 'activity' && <><h3 className="font-medium text-slate-200 text-xs">{tr("Yêu cầu điều khiển", "Control requests", "控制请求", "제어 요청")}</h3>{!data?.commands.length && <p className="text-xs text-slate-500">{tr("Chưa có yêu cầu.", "No requests yet.", "暂无请求。", "요청이 없습니다.")}</p>}{data?.commands.map(c => <p key={c.id} className="text-xs break-words">{date(c.at)} · {explain(c.action)} · <span className={c.status.startsWith('failed') ? 'text-rose-300' : 'text-sky-300'}>{explain(c.status)}</span></p>)}<h3 className="font-medium text-slate-200 text-xs pt-3">{tr("Nhật ký vận hành", "Operational log", "运行日志", "운영 로그")}</h3>{!data?.activity.length && <p className="text-xs text-slate-500">{tr("Chưa có sự kiện vận hành.", "No operational events yet.", "暂无运行事件。", "운영 이벤트가 없습니다.")}</p>}{data?.activity.map(item => <p key={item.seq} className="text-xs text-slate-400 break-words">{date(item.at)} · {explain(item.kind)}{item.reason && <> · {explain(item.reason)}</>}</p>)}</>}
      </div>
    </article>
    <footer className="space-y-3 pb-4"><p className="flex items-start gap-2 rounded-xl border border-amber-900/40 bg-amber-950/20 p-3 text-xs text-amber-200/80"><ShieldAlert size={17} className="shrink-0" />{data?.read_only ? "Đang kết nối tài khoản thật để theo dõi. Quyền giao dịch của ứng dụng vẫn tắt; các lệnh đã có trên Binance giữ nguyên." : data?.config.stop_loss ? `Chế độ Paper Simulation an toàn (live_activated: false) · Cắt lỗ bảo vệ tự động tối đa ${money(data?.config.sl_max_loss ?? 50)}/lệnh (~0.5% NAV) + Trailing TP · Dừng mở lệnh mới khi giảm 20% từ đỉnh.` : tr("Không đặt stop-loss. Cross có thể sử dụng toàn bộ số dư Futures; dừng mở mới ở mức giảm 20% không giới hạn tổng thua lỗ ở 20%.", "No stop-loss is placed. Cross margin can draw on the entire Futures balance. Halting entries at 20% drawdown does not cap total losses at 20%.", "不会设置止损。全仓保证金可使用全部合约余额。回撤达 20% 时停止开仓并不会将总亏损限制在 20%。", "손절 주문을 설정하지 않습니다. 교차 증거금은 선물 잔액 전액을 사용할 수 있습니다. 낙폭 20%에서 신규 진입을 중단해도 총손실은 20%로 제한되지 않습니다.")}</p><p className="text-[10px] text-slate-500">{tr("Tự làm mới mỗi 10 giây · Tài khoản ghi nhận:", "Refreshes every 10 seconds · Account recorded at:", "每 10 秒刷新 · 账户记录时间：", "10초마다 새로고침 · 계좌 기록 시각:")} {date(data?.account?.at)} · {tr("Dịch vụ:", "Service:", "服务：", "서비스:")} {data?.healthy ? tr("Đang hoạt động", "Running", "运行中", "운영 중") : tr("Chưa xác minh", "Unverified", "未验证", "미확인")} · {tr("Nguồn tín hiệu:", "Signal source:", "信号来源：", "시그널 소스:")} {data?.source_health.healthy ? tr("Đang cập nhật", "Updating", "正在更新", "갱신 중") : tr("Chưa xác minh", "Unverified", "未验证", "미확인")}</p></footer>
  </section>;
}
