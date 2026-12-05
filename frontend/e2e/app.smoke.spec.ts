import { expect, test, type Page, type Route } from '@playwright/test';
import { tradingFixture } from './tradingFixture';

interface ApiState {
  authenticated: boolean;
  scannerTriggers: number;
  candidateRefreshes?: number;
  candidates?: unknown[];
  signals?: unknown[];
}

const statusFixture = {
  scanner_status: 'ONLINE',
  scanner_mode: 'shadow',
  heartbeat: '2026-09-13T01:30:37+07:00',
  scanned_coins_count: 150,
  active_signals_count: 0,
  top_risk_symbol: '',
  model_version: 'v2',
  model_id: 'frozen_test',
  telegram_connected: true,
  threshold: 0.25,
};

const telemetryFixture = {
  scanner_engine_status: 'ONLINE',
  last_scan_timestamp: '2026-09-13T01:30:37+07:00',
  next_scan_in_seconds: 240,
  poll_interval_minutes: 5,
  api_endpoint: 'Binance USD-M',
  average_api_latency_ms: 42,
  active_scan_mode: 'volatile',
  active_scan_modes: ['volatile'],
  scanned_pairs_count: 150,
  signals_triggered_count: 0,
  stablecoins_excluded_count: 8,
  runtime_state: { status: 'running' },
  model_id: 'frozen_test',
  cycle: 2,
  max_coins: 150,
  logs: [],
  telegram_dispatches: [],
};

const auditFixture = {
  report_available: true,
  report_generated_at: '2026-09-12T10:00:00Z',
  report_matches_current_model: true,
  model_name: 'frozen_test',
  horizon: '24h',
  target_drawdown: '-8%',
  mae_allowed: '+4%',
  sample_size: 25,
  total_alerts: 30,
  has_enough_data: true,
  metrics: {
    precision: 0.36,
    walk_forward_precision: 0.4,
    ci_95_lower: 0.31,
    ci_95_upper: 0.49,
    brier_score: 0.18,
    ece: 0.03,
  },
  precision_by_risk_level: {
    HIGH: { n_judged: 25, n_hit: 9, precision: 0.36 },
  },
  lead_time: {
    mean_hours: 2.5,
    median_hours: 2.2,
    min_hours: 0.5,
    max_hours: 8,
  },
  quality_gates: { precision_gate: true },
  validation_checks: {
    walk_forward_status: 'passed',
    leakage_test: 'passed',
    embargo_period: '24h',
    point_in_time_verified: true,
  },
};

async function mockApi(page: Page, state: ApiState) {
  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    let body: unknown = {};
    let status = 200;

    if (
      !state.authenticated &&
      (pathname === '/api/ai/config' ||
        pathname === '/api/tracking-watchlist' ||
        (request.method() !== 'GET' &&
          !pathname.startsWith('/api/auth/') &&
          pathname !== '/api/tracking-usage'))
    ) {
      await route.fulfill({
        status: 401,
        contentType: 'application/json',
        body: JSON.stringify({ error: 'Unauthorized', auth_required: true }),
      });
      return;
    }

    if (pathname === '/api/auth/status') {
      body = {
        auth_required: false,
        admin_auth_required: true,
        authenticated: state.authenticated,
        role: state.authenticated ? 'admin' : 'guest',
      };
    } else if (pathname === '/api/auth/verify') {
      const payload = request.postDataJSON() as { password?: string };
      state.authenticated = payload.password === 'smoke-password';
      body = state.authenticated ? { ok: true } : { error: 'invalid password' };
      if (!state.authenticated) {
        await route.fulfill({
          status: 401,
          contentType: 'application/json',
          body: JSON.stringify(body),
        });
        return;
      }
    } else if (pathname === '/api/status') {
      body = statusFixture;
    } else if (pathname === '/api/signals') {
      body = state.signals ?? [];
    } else if (pathname === '/api/candidates/compare') {
      body = null;
    } else if (pathname === '/api/candidates/refresh') {
      state.candidateRefreshes = (state.candidateRefreshes ?? 0) + 1;
      status = 202;
      body = { status: 'queued' };
    } else if (pathname === '/api/candidates') {
      body = (state.candidates ?? []).map((candidate) => ({
        ...(candidate as Record<string, unknown>),
        ...((state.candidateRefreshes ?? 0) > 0 ? { scan_time: '2026-09-13T01:35:37+07:00' } : {}),
      }));
    } else if (pathname === '/api/audit') {
      body = auditFixture;
    } else if (pathname === '/api/market') {
      body = null;
    } else if (pathname === '/api/watchlist') {
      body = { active_modes: ['volatile'], manual_watchlist: [], presets: [] };
    } else if (pathname === '/api/tracking-watchlist') {
      body = [];
    } else if (pathname === '/api/scanner/telemetry') {
      body = telemetryFixture;
    } else if (pathname === '/api/models') {
      body = {
        models: [],
        total: 0,
        current_scanner_model_id: 'frozen_test',
      };
    } else if (pathname === '/api/scanner/trigger') {
      state.scannerTriggers += 1;
      body = { ok: true, accepted: true };
    } else if (pathname === '/api/fibo-short/snapshot') {
      body = {
        status: 'ok',
        branch: 'fibo_trend_short',
        updated_at: '2026-11-01T06:28:05Z',
        scanned_symbols_count: 50,
        total_signals: 0,
        fired_count: 0,
        qualified_fired_count: 0,
        armed_count: 2,
        watching_count: 5,
        items: [],
      };
    } else if (pathname === '/api/fibo-short/paper-oos') {
      body = {
        health: { code: 'OBSERVING', severity: 'ok', headline: 'Paper OOS v1 Đang Quan Sát', detail: '12 tài khoản NAV 100', heartbeat_age_sec: 5, engine_lag_sec: 10, orders_allowed: false, live_signoff: 'NOT_GRANTED' },
        study: { version: 'paper_oos_v1', protocol_sha256: 'abc123', protocol_verified: true, start_utc: '2026-10-18T04:00:00Z', end_utc: '2028-10-16T00:00:00Z', engine_clock_utc: '2026-11-01T06:28:00Z', completed_full_weeks: 2, target_full_weeks: 104, remaining_full_weeks: 102, progress_pct: 1.9, membership_month: '2026-10', membership_count: 50, active_signal_universe_count: 50, pending_signals_count: 0, open_positions_count: 0, closed_trades_count: 0 },
        accounts: [],
      };
    } else if (pathname === '/api/fibo-short/backtest') {
      body = {
        status: 'ok',
        in_sample_window: { end_utc: '2025-12-31T23:59:59+00:00', oos_reserved_from_utc: '2026-01-01T00:00:00+00:00', oos_touched: false },
        overall: { total_trades: 790, win_rate_pct: 58.2, avg_net_return_pct: 1.2, total_net_return_pct: 26.19, profit_factor: 1.85, avg_r_multiple: 0.45, tp1_hit_rate_pct: 62.0, tp2_hit_rate_pct: 38.0, tp3_hit_rate_pct: 19.0, sl_hit_rate_pct: 31.0, avg_hold_hours: 22.4 },
      };
    } else if (pathname === '/api/execution/dashboard') {
      body = tradingFixture();
    } else if (pathname.startsWith('/api/coin/')) {
      body = pathname.endsWith('/deep-analysis')
        ? {}
        : {
            symbol: pathname.split('/')[3],
            current_price: 1.25,
            probability: 0.82,
            risk_level: 'CRITICAL',
            metrics: {},
            chart_data: [],
          };
    }

    await route.fulfill({
      status,
      contentType: 'application/json',
      body: JSON.stringify(body),
    });
  });
}

test('guest browses public dashboard without login, saves browser tracking, gates AI/Settings, and Admin login unlocks privileges', async ({ page }) => {
  const state: ApiState = { authenticated: false, scannerTriggers: 0 };
  await page.addInitScript(() => {
    localStorage.setItem('dao_vang_app_language', 'vi');
  });
  await mockApi(page, state);
  await page.goto('/');

  // Public dashboard opens immediately without blocking lock screen
  await expect(page.getByTestId('main-workspace')).toBeVisible();
  await expect(page.getByTestId('admin-login-trigger')).toBeVisible();
  await expect(page.getByTestId('admin-login-modal')).toHaveCount(0);

  // Guest personal tracking saves locally in browser without hitting 401 server route
  await page.getByTestId('open-tracking').click();
  await page.getByLabel('Coin muốn theo dõi').fill('SOL');
  await page.getByRole('button', { name: 'Thêm coin theo dõi' }).click();
  await expect(page.getByTestId('tracking-SOLUSDT')).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => localStorage.getItem('dao_vang_guest_tracking_watchlist_v1') || ''))
    .toContain('SOLUSDT');

  // Live 10k / Execution tab opens Read-Only for Guest with Admin control gate
  await page.getByTestId('workspace-pillar-live').click();
  await expect(page.getByTestId('trading-dashboard')).toContainText('CHẾ ĐỘ KHÁCH · CHỈ XEM');
  await expect(page.getByTestId('execution-admin-login')).toBeVisible();

  // System Settings shows Admin Gate Card for Guest
  await page.getByTestId('workspace-system-menu').click();
  await page.getByTestId('workspace-tab-settings').click();
  await expect(page.getByTestId('settings-admin-gate')).toBeVisible();

  // Clicking Floating AI Assistant opens dismissible Admin Login Modal; signing in unlocks Admin
  await page.getByTestId('floating-ai-button').click();
  await expect(page.getByTestId('admin-login-modal')).toBeVisible();
  await page.getByTestId('login-password').fill('smoke-password');
  await page.getByTestId('login-submit').click();

  await expect.poll(() => state.authenticated).toBe(true);
  await expect(page.getByTestId('admin-role-badge')).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => localStorage.getItem('dao_vang_authenticated')))
    .toBe('1');
  await expect
    .poll(() => page.evaluate(() => JSON.stringify(localStorage)))
    .not.toContain('smoke-password');
  const locale = page.getByTestId('locale-selector').filter({ visible: true });
  for (const [code, toggle] of [['zh', '启用 AI 助手'], ['ko', 'AI 어시스턴트 활성화']]) {
    await locale.click();
    await page.getByTestId(`locale-option-${code}`).filter({ visible: true }).click();
    await expect(page.getByRole('checkbox', { name: toggle, exact: true })).toBeVisible();
  }
});

test('authenticated dashboard loads the release-critical API chain', async ({ page }) => {
  const state: ApiState = { authenticated: true, scannerTriggers: 0 };
  const requestedPaths = new Set<string>();
  page.on('request', (request) => {
    const pathname = new URL(request.url()).pathname;
    if (pathname.startsWith('/api/')) requestedPaths.add(pathname);
  });
  await mockApi(page, state);
  await page.goto('/');

  await expect(page.getByTestId('main-workspace')).toBeVisible();
  await expect(page.getByTestId('workspace-tab-decision')).toBeVisible();
  await expect.poll(() => requestedPaths.has('/api/status')).toBe(true);
  await expect.poll(() => requestedPaths.has('/api/scanner/telemetry')).toBe(true);
  await expect.poll(() => requestedPaths.has('/api/audit')).toBe(true);
});

test('scanner trigger and model audit report remain operable', async ({ page }) => {
  const state: ApiState = { authenticated: true, scannerTriggers: 0 };
  await page.addInitScript(() => {
    localStorage.setItem('peakpulse_dev_mode', 'true');
  });
  await mockApi(page, state);
  await page.goto('/');
  await expect(page.getByTestId('main-workspace')).toBeVisible();

  await page.getByTestId('workspace-system-menu').click();
  await page.getByTestId('workspace-tab-telemetry').click();
  await page.getByTestId('scanner-trigger').click();
  await expect.poll(() => state.scannerTriggers).toBe(1);
  await expect(page.getByText(/Đã ghi nhận yêu cầu quét|Scan requested/)).toBeVisible();

  await page.getByTestId('workspace-system-menu').click();
  await page.getByTestId('workspace-tab-audit').click();
  await expect(page.getByTestId('model-audit-report')).toBeVisible();
  await expect(page.getByTestId('model-audit-report')).toContainText('frozen_test');
  await expect(page.getByTestId('model-audit-report')).toContainText('36.0%');
});

test('V1 candidate actions, stale analysis, and refresh feedback remain operable', async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem('dao_vang_app_language', 'vi');
  });
  const candidateBase = {
    price: 1.25,
    score: 82.5,
    risk: 'CRITICAL',
    oi_24h: '+12.5%',
    funding: '+0.120%',
    taker_ratio: 0.68,
    volume_24h: '$12.0M',
    age: '2m ago',
    recommendation: 'HIGH_CONFIDENCE',
    calibrated_probability: 0.82,
    data_quality_score: 0.96,
    quality_status: 'valid',
    stage: 'DISTRIBUTION',
  };
  const state: ApiState = {
    authenticated: true,
    scannerTriggers: 0,
    candidateRefreshes: 0,
    candidates: [
      {
        ...candidateBase,
        symbol: 'TESTUSDT',
        scan_time: '2026-09-13T01:30:37+07:00',
        alertable: true,
        is_stale: false,
        market_cap_usd: 2_250_000_000,
        market_cap_str: '$2.3B',
        market_cap_tier: 'MID',
        market_cap_source: 'binance_agent_os',
        market_cap_is_estimate: false,
      },
      { ...candidateBase, symbol: 'OLDUSDT', scan_time: '2026-09-12T01:30:37+07:00', alertable: false, is_stale: true },
    ],
    signals: [{
      id: 'TESTUSDT-signal',
      symbol: 'TESTUSDT',
      name: 'TEST',
      probability: 0.82,
      risk_level: 'CRITICAL',
      two_tier_state: 'FIRED',
      signal_time: '2026-09-13T01:30:37+07:00',
      signal_price: 1.25,
      target_drawdown: -8,
      target_price: 1.15,
      validity_hours_left: 12,
      lead_time_avg_hours: 2,
      oi_change_24h: '+12.5%',
      taker_sell_ratio: 0.68,
      funding_rate: '+0.120%',
      rsi_divergence: true,
      trade_setup: { entry_price: 1.25, stop_loss: 1.3, tp1: 1.18, tp2: 1.12 },
    }],
  };
  const requestedPaths: string[] = [];
  page.on('request', request => requestedPaths.push(new URL(request.url()).pathname));
  await mockApi(page, state);
  await page.goto('/');

  await page.getByRole('button', { name: 'Mở rộng ▾' }).click();
  await page.getByTestId('workspace-tab-ranking').click();
  await expect(page.getByTestId('candidate-ranking')).toBeVisible();
  await expect(page.getByText('V1 · Bản chính duy nhất')).toBeVisible();
  await expect(page.getByText('Dữ liệu 96% · 2m ago').first()).toBeVisible();
  await expect(page.getByTestId('candidate-market-cap-TESTUSDT')).toHaveText('⚡$2.3B');
  await expect(page.getByTestId('candidate-market-cap-OLDUSDT')).toHaveCount(0);
  expect(requestedPaths).not.toContain('/api/candidates/compare');

  await page.getByTestId('candidate-action-TESTUSDT').click();
  await expect(page.getByText('SHORT SETUP')).toBeVisible();
  await page.getByTestId('order-modal-close').click();

  await page.getByTestId('workspace-tab-ranking').click();
  await expect(page.getByTestId('candidate-action-OLDUSDT')).toBeEnabled();
  await expect(page.getByTestId('candidate-action-OLDUSDT')).toHaveText('Phân tích');

  await page.getByTestId('candidate-refresh').click();
  await expect.poll(() => state.candidateRefreshes).toBe(1);
  await expect(page.getByTestId('candidate-refresh-status')).toContainText('Đã cập nhật', { timeout: 10_000 });
  await expect(page.getByTestId('candidate-refresh')).toBeEnabled();
});

test('4 top-level pillars (Signals, Shadow Live, Live, System) switch cleanly across sub-tabs', async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem('dao_vang_app_language', 'vi');
  });
  const state: ApiState = { authenticated: true, scannerTriggers: 0 };
  await mockApi(page, state);
  await page.goto('/');

  // Pillar 1: Tín hiệu (Default landing on FIBO_SHORT, plus Phương pháp & Kiểm toán)
  await expect(page.getByTestId('workspace-pillar-signals')).toBeVisible();
  await expect(page.getByTestId('workspace-tab-fibo_short')).toBeVisible();
  await page.getByTestId('workspace-tab-models').click();
  await expect(page.getByRole('button', { name: /A · Fibo Short \(Kiểm toán 6 năm\)/ })).toBeVisible();

  // Pillar 2: Shadow Live (Paper OOS v1 + Đối chiếu Phiên bản)
  await page.getByTestId('workspace-pillar-shadow_live').click();
  await expect(page.getByTestId('workspace-tab-paper_oos')).toBeVisible();
  await expect(page.getByTestId('workspace-tab-shadow_compare')).toBeVisible();
  await page.getByTestId('workspace-tab-shadow_compare').click();

  // Pillar 3: Live (Real Binance Account ExecutionDashboard + Vị thế Theo dõi)
  await page.getByTestId('workspace-pillar-live').click();
  await expect(page.getByTestId('workspace-tab-live_account')).toBeVisible();
  await expect(page.getByTestId('trading-dashboard')).toBeVisible();
  await page.getByTestId('workspace-tab-watchlist').click();

  // Pillar 4: Hệ thống (Cài đặt + Hạ tầng & Trạng thái)
  await page.getByTestId('workspace-system-menu').click();
  await expect(page.getByTestId('workspace-tab-settings')).toBeVisible();
  await expect(page.getByTestId('workspace-tab-telemetry')).toBeVisible();
});

test('Live displays an account response slower than the polling interval', async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem('dao_vang_app_language', 'vi');
  });
  await mockApi(page, { authenticated: false, scannerTriggers: 0 });
  let pending: Route | undefined;
  await page.route('**/api/execution/dashboard?*', route => {
    pending ??= route;
  });
  await page.goto('/');
  await page.clock.install();
  await page.getByTestId('workspace-pillar-live').click();
  const dashboard = page.getByTestId('trading-dashboard');
  await expect(dashboard.getByRole('status')).toHaveText('Đang tải dữ liệu tài khoản…');
  await expect(dashboard.getByText('Chưa có dữ liệu tài khoản', { exact: true })).toHaveCount(0);
  await expect.poll(() => pending !== undefined).toBe(true);
  await page.clock.runFor(21000);
  await pending!.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify(tradingFixture()),
  });
  await expect(dashboard.getByText('480.00 USDT', { exact: true })).toBeVisible();
  await expect(dashboard.getByText('ABCUSDT', { exact: true })).toBeVisible();
});

test('non-FIRED Fibo setup handoff renders ML probability as N/A without fabricating an actionable alert', async ({ page }) => {
  const state: ApiState = { authenticated: true, scannerTriggers: 0 };
  await mockApi(page, state);
  await page.route('**/api/fibo-short/snapshot', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        status: 'ok',
        branch: 'fibo_trend_short',
        updated_at: '2026-11-01T06:28:05Z',
        scanned_symbols_count: 50,
        total_signals: 1,
        fired_count: 0,
        qualified_fired_count: 0,
        armed_count: 1,
        watching_count: 0,
        items: [
          {
            id: 'fibo_sol_armed',
            symbol: 'SOLUSDT',
            higher_timeframe: '4h',
            confirm_timeframe: '1h',
            stage: 'ARMED_IN_FIBO_ZONE',
            score: 64,
            conviction_tier: 'B',
            signal_time: '2026-11-01T06:00:00Z',
            current_price: 142.5,
            wave: {
              symbol: 'SOLUSDT',
              timeframe: '4h',
              prior_low_price: 90,
              prior_low_time: '2026-10-20T00:00:00Z',
              prior_pump_pct: 0.65,
              swing_high_price: 148.5,
              swing_high_time: '2026-10-29T00:00:00Z',
              reversal_candle_time: '2026-10-29T04:00:00Z',
              reversal_candle_open: 147,
              reversal_candle_close: 141,
              reversal_candle_bearish: true,
              impulse_low_price: 134,
              impulse_low_time: '2026-10-31T00:00:00Z',
              impulse_drop_pct: 0.097,
              bars_since_swing_high: 18,
              bars_since_impulse_low: 6,
              wave_ker: 0.48,
              impulse_ker: 0.56,
              pst_pass: true,
            },
            fibo_levels: {
              level_1000: 148.5,
              level_0886: 146.85,
              level_0786: 145.4,
              level_0618: 142.96,
              level_0500: 141.25,
              level_0382: 139.54,
              level_0236: 137.42,
              level_0000: 134,
              ext_1272: 130.06,
              ext_1618: 125.04,
              wave_range: 14.5,
            },
            h1_confirmation: {
              candle_time: '2026-11-01T06:00:00Z',
              open: 141.8,
              high: 142.9,
              low: 141.5,
              close: 142.5,
              is_red_candle: false,
              no_gain_1h: false,
              price_ret_1h: 0.0049,
              touched_fibo_zone: true,
              max_pullback_fibo_ratio: 0.614,
              current_fibo_ratio: 0.586,
              cond1_bearish_pattern: false,
              pattern_name: 'NONE',
              pattern_name_vi: 'Chưa có',
              cond2_break_prev_low: false,
              break_description_vi: 'Chưa phá đáy H1',
              confirmed: false,
              confirmation_tier: 'UNCONFIRMED',
              reason_vi: 'Đang hồi trong vùng Fibo, chờ nến H1 đóng đỏ phá đáy.',
            },
            trade_setup: {
              entry_price: 142.5,
              entry_zone_low: 141.25,
              entry_zone_high: 142.96,
              entry_zone: '$141.25 - $142.96',
              stop_loss: 149.2,
              stop_loss_pct: 4.7,
              sl_m6: 147.2,
              sl_m6_pct: 3.3,
              tp1: 134.0,
              tp1_pct: 5.96,
              tp2: 130.06,
              tp2_pct: 8.73,
              tp3: 125.04,
              tp3_pct: 12.25,
              rr_ratio: 2.65,
              rr_tp1: 1.8,
              rr_tp2: 2.65,
              rr_tp3: 3.71,
              rr_m6_tp1: 1.8,
              rr_m6_tp2: 2.65,
              atr_1h: 1.4,
              sl_within_cap: true,
              recommended_notional_pct: 15.1,
            },
            matched_policies: [],
            primary_policy: 'watch_only',
            explanation_vi: ['Đang chờ xác nhận H1'],
          },
        ],
      }),
    });
  });
  await page.route('**/api/coin/SOLUSDT*', async (route) => {
    const p = new URL(route.request().url()).pathname;
    if (p.endsWith('/klines')) {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ klines: [] }) });
      return;
    }
    if (p.endsWith('/deep-analysis')) {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({}) });
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        symbol: 'SOLUSDT',
        name: 'Solana',
        current_price: 142.5,
        probability: null,
        risk_level: null,
        metrics: {},
        chart_data: [],
      }),
    });
  });

  const intervals: string[] = [];
  let delayed: Route | undefined;
  await page.route('**/api/coin/SOLUSDT/klines?*', async route => {
    const interval = new URL(route.request().url()).searchParams.get('interval')!;
    intervals.push(interval);
    if (interval === '1m') {
      delayed = route;
      return;
    }
    await route.fulfill({ json: { symbol: 'SOLUSDT', interval, klines: [
      { time: 1796151600000, open: 141, high: 143, low: 140, close: 142, volume: 1000 },
    ] } });
  });

  await page.goto('/');
  const locale = page.getByTestId('locale-selector').filter({ visible: true });
  const detail = page.getByTestId('fibo-signal-detail');
  const bar = [
    ['en', 'Timeframe 1H', 'Grade B', 'VERDICT: STAND ASIDE', '64 pts · B'],
    ['zh', '周期 1H', '评级 B', '结论：暂不入场', '64 分 · B'],
    ['ko', '시간봉 1H', '등급 B', '판정: 진입 보류', '64점 · B'],
    ['vi', 'Khung 1H', 'Hạng B', 'KẾT LUẬN: ĐỨNG NGOÀI', '64đ · B'],
  ] as const;
  await expect(detail).toHaveAttribute('data-signal-stage', 'ARMED_IN_FIBO_ZONE');
  const signalId = await detail.getAttribute('data-signal-id');
  const source = 'Đang hồi trong vùng Fibo, chờ nến H1 đóng đỏ phá đáy.';
  for (const [code, timeframe, grade, verdict, score] of bar) {
    await locale.click();
    await page.getByTestId(`locale-option-${code}`).filter({ visible: true }).click();
    await expect(detail).toHaveAttribute('data-signal-id', signalId!);
    await expect(detail.getByRole('button', { name: timeframe, exact: true })).toBeVisible();
    await expect(detail).toContainText(grade);
    await expect(detail).toContainText(verdict);
    await expect(page.getByText(score, { exact: true })).toBeVisible();
    await expect(page.getByText(source, { exact: true })).toHaveAttribute('translate', 'no');
    if (code === 'ko') {
      await page.reload();
      await expect(locale).toHaveAttribute('data-locale', 'ko');
      await expect(detail).toHaveAttribute('data-signal-id', signalId!);
      await expect(detail).toContainText(verdict);
    }
  }
  await page.setViewportSize({ width: 390, height: 844 });
  const chart = page.getByTestId('fibo-chart');
  const toolbar = chart.getByTestId('chart-toolbar');
  const gear = toolbar.getByRole('button', { name: 'Cài đặt', exact: true });
  await toolbar.getByRole('button', { name: '4h', exact: true }).click();
  await expect.poll(() => intervals.at(-1)).toBe('4h');
  await expect(chart.locator('canvas').first()).toBeVisible();
  await gear.focus();
  await page.keyboard.press('Enter');
  const volume = chart.getByRole('button', { name: 'Khối lượng', exact: true });
  await expect(volume).toHaveAttribute('aria-pressed', 'true');
  await volume.click();
  await expect(volume).toHaveAttribute('aria-pressed', 'false');
  await page.keyboard.press('Escape');
  await expect(gear).toBeFocused();
  await expect(gear).toHaveAttribute('aria-expanded', 'false');

  await toolbar.getByRole('button', { name: '1m', exact: true }).click();
  await expect.poll(() => Boolean(delayed)).toBe(true);
  await expect(chart.getByRole('status')).toContainText('Đang tải biểu đồ');
  await expect(chart.locator('canvas')).toHaveCount(0);
  await toolbar.getByRole('button', { name: '5m', exact: true }).click();
  await expect.poll(() => intervals.at(-1)).toBe('5m');
  await expect(toolbar.getByRole('button', { name: '5m', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await expect(chart.locator('canvas').first()).toBeVisible();
  await delayed!.fulfill({ json: { symbol: 'SOLUSDT', interval: '1m', klines: [] } });
  await expect(chart.getByRole('status')).toHaveCount(0);
  await expect(chart.locator('canvas').first()).toBeVisible();

  for (const interval of ['15m', '1d']) {
    await toolbar.getByRole('button', { name: interval, exact: true }).click();
    await expect.poll(() => intervals.at(-1)).toBe(interval);
    await expect(toolbar.getByRole('button', { name: interval, exact: true })).toHaveAttribute('aria-pressed', 'true');
    await expect(chart.locator('canvas').first()).toBeVisible();
  }
  await page.setViewportSize({ width: 1440, height: 900 });

  await page.getByTestId('fibo-open-decision').click();

  const banner = page.getByTestId('fibo-provenance-banner');
  await expect(banner).toBeVisible();
  await expect(banner).toContainText('ARMED_IN_FIBO_ZONE');
  await expect(banner).toContainText('Chỉ xem biểu đồ, không tạo lệnh');
  await expect(banner).toContainText('N/A');

  // Ensure no fabricated 78% ML probability, FIRED state, or actionable trade setup card exists
  await expect(page.getByTestId('main-workspace')).not.toContainText('78.0%');
  await expect(page.getByTestId('main-workspace')).not.toContainText('78%');
  await expect(page.getByText('SHORT SETUP')).toHaveCount(0);
});

test('guest switches mobile sections, reads snapshot and safety state, and opens guarded controls', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const protectedPosts: string[] = [];
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (request.method() === 'POST' && (path === '/api/fibo-short/scan' || path.startsWith('/api/execution/'))) {
      protectedPosts.push(path);
    }
  });
  await mockApi(page, { authenticated: false, scannerTriggers: 0 });
  await page.goto('/');
  const main = page.getByTestId('main-workspace');
  const nav = page.getByTestId('mobile-bottom-nav');
  await expect(nav).toBeVisible();
  await expect(page.getByTestId('workspace-pillar-signals')).toBeHidden();
  await expect(main.locator('time').first()).toHaveText('2026-11-01 13:28:05 UTC+7');
  await main.getByRole('button', { name: 'Quét Fibo' }).click();
  await expect(page.getByTestId('admin-login-modal')).toBeVisible();
  await page.getByTestId('admin-login-close').click();

  await nav.getByRole('button', { name: 'Shadow Live' }).click();
  await expect(main.getByText('NOT_GRANTED', { exact: true })).toBeInViewport();
  await expect(main.getByText('Cho phép đặt lệnh · Không')).toBeInViewport();
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  await nav.getByRole('button', { name: 'Thực thi' }).click();
  const dashboard = page.getByTestId('trading-dashboard');
  await expect(dashboard.getByTestId('execution-admin-login')).toBeInViewport();
  await expect(dashboard.getByRole('button', { name: 'Dừng mở mới' })).toHaveCount(0);
  await dashboard.getByTestId('execution-admin-login').click();
  await expect(page.getByTestId('admin-login-modal')).toBeVisible();
  expect(protectedPosts).toEqual([]);
});

test('classic mobile keeps section navigation and the exchange read-only fixture has no execution controls', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => localStorage.setItem('dao_vang_gui_version', 'v1'));
  await mockApi(page, { authenticated: true, scannerTriggers: 0 });
  await page.route('**/api/execution/dashboard?*', route => route.fulfill({
    json: { ...tradingFixture(), environment: 'live', read_only: true },
  }));
  await page.goto('/');
  await expect(page.getByTestId('mobile-bottom-nav')).toHaveCount(0);
  await page.getByTestId('workspace-pillar-live').click();
  await expect(page.getByTestId('trading-environment')).toContainText('CHỈ ĐỌC');
  await expect(page.getByTestId('readonly-connection')).toBeInViewport();
  await expect(page.getByRole('button', { name: 'Dừng mở mới' })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Bật lại mở mới' })).toHaveCount(0);
});

for (const [language, signoff] of [['en', 'Live sign-off'], ['zh', '实盘批准'], ['ko', '실거래 승인']]) {
  test(`Paper OOS retains incoming safety status after localization in ${language}`, async ({ page }) => {
    await page.addInitScript(lang => localStorage.setItem('dao_vang_app_language', lang), language);
    await mockApi(page, { authenticated: false, scannerTriggers: 0 });
    let pending: Route | undefined;
    await page.route('**/api/fibo-short/paper-oos', route => { pending = route; });
    await page.goto('/#paper-oos');
    const gate = page.getByText(new RegExp(signoff));
    await expect(gate).toHaveText(signoff + ' · —');
    await expect.poll(() => Boolean(pending)).toBe(true);
    const nextPaint = () => page.evaluate(() => new Promise<void>(done => {
      requestAnimationFrame(() => requestAnimationFrame(() => done()));
    }));
    await nextPaint();
    await pending!.fulfill({ json: {
      health: { code: 'OBSERVING', headline: 'Paper OOS', orders_allowed: false, live_signoff: 'NOT_GRANTED' },
    } });
    await expect(page.getByText('OBSERVING', { exact: true })).toBeVisible();
    await nextPaint();
    await expect(gate).toContainText(signoff);
    await expect(gate.getByText('NOT_GRANTED', { exact: true })).toBeVisible();
  });
}


const pulseLocaleCases = [
  { code: 'en', html: 'en', badge: 'EN', system: 'System', settings: 'Settings', admin: 'Administrator Area', fibo: 'A · Fibo Short (Top-50)', guide: 'Select a trading pair on the left', armed: '2 armed', help: '1. Purpose', close: 'Close', pump: 'B · Pump-Dump', paper: 'Open positions by account', exec: 'New entries:', paperFields: ['Entry:', 'Remaining quantity:', 'Fees + slippage:'], units: ['12.0/28 days', '42/100 signals', '0.0 h'], empty: 'Simulation needs no API key' },
  { code: 'zh', html: 'zh-CN', badge: 'ZH-CN', system: '系统', settings: '设置', admin: '管理员专区', fibo: 'A · Fibo 做空 (Top-50)', guide: '选择左侧交易对', armed: '2 待命', help: '1. 用途', close: '关闭', pump: 'B · 小市值拉砸', paper: '按账户查看持仓明细', exec: '新开仓：', paperFields: ['入场：', '剩余数量：', '手续费 + 滑点：'], units: ['12.0/28 天', '42/100 个信号', '0.0 小时'], empty: '模拟模式无需 API 密钥' },
  { code: 'ko', html: 'ko', badge: 'KO', system: '시스템', settings: '설정', admin: '관리자 전용 구역', fibo: 'A · Fibo 숏 (Top-50)', guide: '왼쪽에서 거래 페어를 선택', armed: '2 대기', help: '1. 목적', close: '닫기', pump: 'B · 펌프덤프', paper: '계좌별 미결 포지션', exec: '신규 진입:', paperFields: ['진입:', '남은 수량:', '수수료 + 슬리피지:'], units: ['12.0/28 일', '42/100 개 시그널', '0.0 시간'], empty: '모의 거래에 API 키 불필요' },
  { code: 'vi', html: 'vi', badge: 'VI', system: 'Hệ thống', settings: 'Cài đặt', admin: 'Khu Vực Quản Trị Viên', fibo: 'A · Fibo Short (Top-50)', guide: 'Chọn một cặp giao dịch bên trái', armed: '2 chờ', help: '1. Mục Đích & Giá Trị Cốt Lõi', close: 'Đóng', pump: 'B · Pump-Dump', paper: 'Sổ Lệnh Chi Tiết Đang Vào Cho Từng Tài Khoản', exec: 'Mở lệnh mới:', paperFields: ['Vào:', 'Khối lượng còn:', 'Phí+Trượt:'], units: ['12.0/28 ngày', '42/100 tín hiệu', '0.0 giờ'], empty: 'Mô phỏng không cần khóa API' },
];

for (const mobile of [false, true]) {
  test(`Pulse switches all four locales and retains them across navigation and reload (${mobile ? 'mobile' : 'desktop'})`, async ({ page }, testInfo) => {
    test.setTimeout(70_000);
    await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 });
    await mockApi(page, { authenticated: false, scannerTriggers: 0 });
    const source = 'Paper OOS v1 đang chạy — Nhịp sập thiếu dứt khoát (fixture)';
    const account = {
      account_id: 'reference_m6_fixed__standard_vip6', policy_id: 'reference_m6_fixed',
      scenario_id: 'standard_vip6', equity: 10000, initial_equity: 10000, net_return_pct: 0,
      max_dd_pct: 0, open_positions_count: 1, closed_trades_count: 0, fees_pct: 0, slippage_pct: 0, funding_pct: 0,
    };
    const position = {
      account_id: account.account_id, policy_id: account.policy_id, scenario_id: account.scenario_id,
      id: 'fixture-open', symbol: 'ABCUSDT', tf: '4h', entry_utc: '2026-11-01T06:00:00Z',
      deadline_utc: '2026-11-02T06:00:00Z', entry_price: 10, execution_price: 10, mark_price: 9.9,
      price_move_pct: -1, gross_trade_return_pct: 1, remaining_pct: 50, fees_pct: 0.1, slippage_pct: 0.2,
      nav_pnl_pct: 0.5,
    };
    let emptyExecution = false;
    await page.route('**/api/execution/dashboard?*', route => {
      const trade = tradingFixture();
      return route.fulfill({ json: { ...trade, account: emptyExecution ? null : trade.account } });
    });
    await page.route('**/api/fibo-short/paper-oos', async route => {
      await route.fulfill({ json: { health: { code: 'OBSERVING', headline: source, orders_allowed: false, live_signoff: 'NOT_GRANTED' }, accounts: [account], open_positions: [position] } });
    });
    const capture = async (code: string, screen: string) => {
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(mobile ? 390 : 1440);
      if (process.env.PULSE_LOCALE_SCREENSHOTS) {
        await page.screenshot({ path: testInfo.outputPath(`${code}-${screen}.png`), animations: 'disabled' });
      }
    };

    const pillar = (id: string) => page.getByTestId(
      mobile ? `mobile-pillar-${id}` : id === 'system' ? 'workspace-system-menu' : `workspace-pillar-${id}`,
    );
    const selector = page.getByTestId('locale-selector').filter({ visible: true });
    const settings = page.getByTestId('workspace-tab-settings');
    await page.goto('/');
    await pillar('system').click();
    await settings.click();

    for (const c of pulseLocaleCases) {
      await selector.click();
      await page.getByTestId(`locale-option-${c.code}`).filter({ visible: true }).click();
      await expect(selector).toHaveAttribute('data-locale', c.html);
      await expect(selector).toContainText(c.badge);
      await expect(page.locator('html')).toHaveAttribute('lang', c.html);
      await expect(pillar('system')).toContainText(c.system);
      await expect(settings).toHaveText(c.settings);
      await expect(page.getByTestId('settings-admin-gate')).toContainText(c.admin);
      await capture(c.code, 'system');

      await pillar('signals').click();
      await page.getByTestId('workspace-tab-fibo_short').click();
      await expect(page.getByTestId('workspace-tab-fibo_short')).toContainText(c.fibo);
      await expect(page.getByTestId('workspace-tab-fibo_short')).toContainText(c.armed);
      await expect(page.getByText(c.guide, { exact: false })).toBeVisible();
      await capture(c.code, 'fibo');
      if (!mobile) {
        await page.getByTestId('workspace-help').filter({ visible: true }).click();
        await expect(page.getByText(c.help, { exact: true })).toBeVisible();
        const close = page.getByTestId('workspace-guide-close');
        await expect(close).toHaveAccessibleName(c.close);
        await close.click();
      }
      const pump = page.getByTestId('workspace-tab-radar');
      await pump.click();
      await expect(pump).toContainText(c.pump);
      await expect(page.getByText(/PIT Ledger|PIT 记录|PIT 원장|Sổ PIT/).first()).toBeVisible();
      await capture(c.code, 'pump');

      await pillar('shadow_live').click();
      await page.getByTestId('workspace-tab-paper_oos').click();
      await expect(page.getByText(source, { exact: true })).toBeVisible();
      await expect(page.getByText('NOT_GRANTED', { exact: true })).toBeVisible();
      await expect(page.getByText(c.paper, { exact: true })).toBeVisible();
      const open = page.getByTestId('paper-open');
      for (const field of c.paperFields) await expect(open).toContainText(field);
      if (mobile) {
        for (const id of ['paper-accounts', 'paper-open']) {
          const region = page.getByTestId(id);
          await region.focus();
          await expect(region).toBeFocused();
          await page.keyboard.press('ArrowRight');
          await expect.poll(() => region.evaluate(el => el.scrollLeft)).toBeGreaterThan(0);
          const edges = await region.evaluate(el => {
            el.scrollLeft = el.scrollWidth;
            const bounds = el.getBoundingClientRect();
            const row = el.querySelector('tbody tr')!;
            const code = row.querySelector('th[scope="row"]')!.getBoundingClientRect();
            const last = row.querySelector('td:last-child')!.getBoundingClientRect();
            return { code: code.left >= bounds.left - 1 && code.right <= bounds.right + 1,
              last: last.left >= code.right - 1 && last.right <= bounds.right + 1 };
          });
          expect(edges).toEqual({ code: true, last: true });
          await region.evaluate(el => { el.scrollLeft = 0; });
        }
        const accountFilter = page.getByTestId('paper-accounts').getByRole('button', { name: 'N1-VIP6' });
        await accountFilter.focus();
        await page.keyboard.press('Enter');
        await expect(accountFilter).toHaveAttribute('aria-pressed', 'true');
        await page.keyboard.press('Enter');
        await expect(accountFilter).toHaveAttribute('aria-pressed', 'false');
      }
      await capture(c.code, 'paper');

      await pillar('live').click();
      await page.getByTestId('workspace-tab-live_account').click();
      await expect(page.getByTestId('trading-dashboard')).toContainText(c.exec);
      for (const unit of c.units) await expect(page.getByTestId('trading-dashboard')).toContainText(unit);
      await capture(c.code, 'execution');
      emptyExecution = true;
      await page.reload();
      await pillar('live').click();
      await page.getByTestId('workspace-tab-live_account').click();
      await expect(page.getByTestId('trading-empty')).toContainText(c.empty);
      emptyExecution = false;
      await expect(selector).toHaveAttribute('data-locale', c.html);
      await expect(page.locator('html')).toHaveAttribute('lang', c.html);
      await expect(pillar('system')).toContainText(c.system);
      await pillar('system').click();
      await settings.click();
      await expect(page.getByTestId('settings-admin-gate')).toContainText(c.admin);
    }
  });
}
