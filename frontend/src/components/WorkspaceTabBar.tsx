import React, { useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  Target,
  BarChart3,
  Layers,
  FlaskConical,
  ShieldCheck,
  Lock,
  Cpu,
  Radio,
  Clock,
  GitPullRequest,
  GitMerge,
  Zap,
  Settings,
  HelpCircle,
  Brain,
  Wallet,
  BookOpen,
  Gauge,
  Flame,
} from 'lucide-react';
import { useTranslation } from '../i18n/LanguageContext';
import type { SignalItem } from '../types';
import type { MobileTabType } from './v2/MobileBottomNav';

export type WorkspaceTab =
  // 1. Tín hiệu (SIGNALS) — Tín hiệu thực tế & chi tiết phương pháp giao dịch
  | 'FIBO_SHORT'
  | 'DECISION'
  | 'MODELS'
  | 'RADAR'
  | 'RANKING'
  | 'MARKET'
  // 2. Shadow Live (SHADOW_LIVE) — Các version & các bản cải tiến giả lập thời gian thực
  | 'BLENDED_PORTFOLIO'
  | 'PAPER_OOS'
  | 'SHADOW_COMPARE'
  | 'PUMP_SHADOW'
  | 'FORWARD'
  | 'BACKTEST'
  | 'MULTISCAN'
  // 3. Live (LIVE) — Bản chạy Live nối với tài khoản thực Binance Futures
  | 'LIVE_ACCOUNT'
  | 'WATCHLIST'
  // 4. Hệ thống (SYSTEM) — Vận hành, hạ tầng, nhật ký & cài đặt
  | 'SETTINGS'
  | 'TELEMETRY'
  | 'HISTORY'
  | 'UPDATES'
  | 'AUDIT';

export type TabCategory = 'SIGNALS' | 'SHADOW_LIVE' | 'LIVE' | 'SYSTEM';

interface TabItemConfig {
  id: WorkspaceTab;
  labelKey: string;
  descKey?: string;
  icon: React.ElementType;
  badge?: number | string | null;
  pulse?: boolean;
  legacy?: boolean;
  category: TabCategory;
}

interface PillarConfig {
  id: TabCategory;
  testId: string;
  labelVi: string;
  labelEn: string;
  labelZh: string;
  labelKo: string;
  subVi: string;
  subEn: string;
  subZh: string;
  subKo: string;
  icon: React.ElementType;
  defaultTab: WorkspaceTab;
  badge?: number | string | null;
  badgeCls?: string;
  pulseDot?: boolean;
  activeCls: string;
}

interface WorkspaceTabBarProps {
  activeTab: WorkspaceTab;
  setActiveTab: (tab: WorkspaceTab) => void;
  selectedSignal: SignalItem | null;
  activeCoinSymbol?: string | null;
  onSelectCandidate: (symbol: string) => void;
  trackingCount: number;
  candidateCount: number;
  signalCount?: number;
  fiboActionableCount?: number;
  fiboArmedCount?: number;
  fiboShadowCount?: number;
  isTelemetryActive?: boolean;
  guiVersion?: 'v1' | 'v2';
  mobileTab?: MobileTabType;
  onOpenTabHelp?: (tab?: WorkspaceTab) => void;
  isDevMode?: boolean;
}

export function getCategoryForTab(tab: WorkspaceTab): TabCategory {
  switch (tab) {
    case 'FIBO_SHORT':
    case 'DECISION':
    case 'MODELS':
    case 'RADAR':
    case 'RANKING':
    case 'MARKET':
      return 'SIGNALS';
    case 'BLENDED_PORTFOLIO':
    case 'PAPER_OOS':
    case 'SHADOW_COMPARE':
    case 'PUMP_SHADOW':
    case 'FORWARD':
    case 'BACKTEST':
    case 'MULTISCAN':
      return 'SHADOW_LIVE';
    case 'LIVE_ACCOUNT':
    case 'WATCHLIST':
      return 'LIVE';
    case 'SETTINGS':
    case 'TELEMETRY':
    case 'HISTORY':
    case 'UPDATES':
    case 'AUDIT':
      return 'SYSTEM';
  }
}

export const WorkspaceTabBar: React.FC<WorkspaceTabBarProps> = ({
  activeTab,
  setActiveTab,
  activeCoinSymbol = null,
  trackingCount,
  candidateCount,
  fiboActionableCount = 0,
  fiboArmedCount = 0,
  fiboShadowCount = 0,
  isTelemetryActive = true,
  isDevMode = false,
  guiVersion,
  onOpenTabHelp,
}) => {
  const { language, t } = useTranslation();
  const currentTab = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    const button = currentTab.current;
    const strip = button?.parentElement;
    if (!button || !strip) return;
    const bounds = strip.getBoundingClientRect();
    const item = button.getBoundingClientRect();
    if (item.left < bounds.left) strip.scrollLeft += item.left - bounds.left;
    else if (item.right > bounds.right) strip.scrollLeft += item.right - bounds.right;
  }, [activeTab, language]);

  const [showLegacyTabs, setShowLegacyTabs] = useState(false);

  const signalTabs: TabItemConfig[] = useMemo(
    () => [
      {
        id: 'FIBO_SHORT',
        labelKey: 'ws_tab_fibo_short',
        descKey: 'ws_tab_fibo_short_desc',
        icon: Zap,
        badge:
          fiboActionableCount > 0
            ? fiboActionableCount
            : fiboArmedCount > 0
              ? language === 'en'
                ? `${fiboArmedCount} armed`
                : language === 'zh'
                  ? `${fiboArmedCount} 待命`
                  : language === 'ko'
                    ? `${fiboArmedCount} 대기`
                    : `${fiboArmedCount} chờ`
              : null,
        pulse: fiboActionableCount > 0,
        category: 'SIGNALS',
      },
      {
        id: 'RADAR',
        labelKey: 'ws_tab_radar',
        descKey: 'ws_tab_radar_desc',
        icon: Radio,
        category: 'SIGNALS',
      },
      {
        id: 'DECISION',
        labelKey: 'ws_tab_decision',
        icon: Activity,
        badge: activeCoinSymbol ? activeCoinSymbol.replace(/USDT$/i, '') : null,
        category: 'SIGNALS',
      },
      {
        id: 'MODELS',
        labelKey: 'ws_tab_models',
        descKey: 'ws_tab_models_desc',
        icon: BookOpen,
        category: 'SIGNALS',
      },
      {
        id: 'RANKING',
        labelKey: 'ws_tab_candidates',
        icon: BarChart3,
        badge: candidateCount > 0 ? candidateCount : null,
        legacy: true,
        category: 'SIGNALS',
      },
      {
        id: 'MARKET',
        labelKey: 'ws_tab_market_context',
        icon: Layers,
        legacy: true,
        category: 'SIGNALS',
      },
    ],
    [fiboActionableCount, fiboArmedCount, activeCoinSymbol, candidateCount, language]
  );

  const shadowLiveTabs: TabItemConfig[] = useMemo(() => {
    const base: TabItemConfig[] = [
      {
        id: 'BLENDED_PORTFOLIO',
        labelKey: 'ws_tab_blended_portfolio',
        descKey: 'ws_tab_blended_portfolio_desc',
        icon: GitMerge,
        badge: 'A+B+C',
        category: 'SHADOW_LIVE',
      },
      {
        id: 'PAPER_OOS',
        labelKey: 'ws_tab_paper_oos',
        descKey: 'ws_tab_paper_oos_desc',
        icon: Cpu,
        category: 'SHADOW_LIVE',
      },
      {
        id: 'SHADOW_COMPARE',
        labelKey: 'ws_tab_shadow_compare',
        descKey: 'ws_tab_shadow_compare_desc',
        icon: Gauge,
        badge: fiboShadowCount > 0 ? fiboShadowCount : null,
        category: 'SHADOW_LIVE',
      },
      {
        id: 'PUMP_SHADOW',
        labelKey: 'ws_tab_pump_shadow',
        descKey: 'ws_tab_pump_shadow_desc',
        icon: Flame,
        badge: '2 TK',
        category: 'SHADOW_LIVE',
      },
      {
        id: 'FORWARD',
        labelKey: 'ws_tab_forward',
        descKey: 'ws_tab_forward_desc',
        icon: Lock,
        legacy: true,
        category: 'SHADOW_LIVE',
      },
    ];
    if (isDevMode) {
      base.push(
        {
          id: 'BACKTEST',
          labelKey: 'ws_tab_experiments',
          descKey: 'ws_tab_experiments_desc',
          icon: ShieldCheck,
          legacy: true,
          category: 'SHADOW_LIVE',
        },
        {
          id: 'MULTISCAN',
          labelKey: 'ws_tab_multiscan',
          descKey: 'ws_tab_multiscan_desc',
          icon: FlaskConical,
          legacy: true,
          category: 'SHADOW_LIVE',
        }
      );
    }
    return base;
  }, [fiboShadowCount, isDevMode]);

  const liveTabs: TabItemConfig[] = useMemo(
    () => [
      {
        id: 'LIVE_ACCOUNT',
        labelKey: 'ws_tab_live_account',
        descKey: 'ws_tab_live_account_desc',
        icon: Wallet,
        category: 'LIVE',
      },
      {
        id: 'WATCHLIST',
        labelKey: 'ws_tab_tracking',
        icon: Target,
        badge: trackingCount > 0 ? trackingCount : null,
        category: 'LIVE',
      },
    ],
    [trackingCount]
  );

  const systemTabs: TabItemConfig[] = useMemo(() => {
    const base: TabItemConfig[] = [
      {
        id: 'SETTINGS',
        labelKey: 'ws_tab_settings',
        descKey: 'ws_tab_settings_desc',
        icon: Settings,
        category: 'SYSTEM',
      },
      {
        id: 'TELEMETRY',
        labelKey: 'ws_tab_telemetry',
        descKey: 'ws_tab_telemetry_desc',
        icon: Radio,
        pulse: isTelemetryActive,
        category: 'SYSTEM',
      },
      {
        id: 'HISTORY',
        labelKey: 'ws_tab_history',
        descKey: 'ws_tab_history_desc',
        icon: Clock,
        category: 'SYSTEM',
      },
      {
        id: 'UPDATES',
        labelKey: 'ws_tab_updates',
        descKey: 'ws_tab_updates_desc',
        icon: GitPullRequest,
        category: 'SYSTEM',
      },
    ];
    if (isDevMode) {
      base.push({
        id: 'AUDIT',
        labelKey: 'ws_tab_audit',
        descKey: 'ws_tab_audit_desc',
        icon: Brain,
        category: 'SYSTEM',
      });
    }
    return base;
  }, [isTelemetryActive, isDevMode]);

  const activeCategory: TabCategory = getCategoryForTab(activeTab);

  const pillars: PillarConfig[] = useMemo(
    () => [
      {
        id: 'SIGNALS',
        testId: 'workspace-pillar-signals',
        labelVi: 'Tín hiệu',
        labelEn: 'Signals',
        labelZh: '交易信号',
        labelKo: '신호 & 방법론',
        subVi: 'Fibo Top-50 · Pump $10M–$500M',
        subEn: 'Fibo Top-50 · Pump $10M–$500M',
        subZh: 'Fibo Top-50 · 小市值拉砸',
        subKo: 'Fibo Top-50 · 펌프덤프',
        icon: Zap,
        defaultTab: 'FIBO_SHORT',
        badge:
          fiboActionableCount > 0
            ? `${fiboActionableCount} N3+`
            : fiboArmedCount > 0
              ? language === 'en'
                ? `${fiboArmedCount} Armed`
                : language === 'zh'
                  ? `${fiboArmedCount} 待命`
                  : language === 'ko'
                    ? `${fiboArmedCount} 대기`
                    : `${fiboArmedCount} Chờ`
              : null,
        badgeCls:
          fiboActionableCount > 0
            ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 font-bold'
            : 'bg-slate-800 text-slate-300 border border-slate-700/80',
        activeCls:
          'bg-slate-800/95 text-amber-300 border-amber-500/45 shadow-sm',
      },
      {
        id: 'SHADOW_LIVE',
        testId: 'workspace-pillar-shadow_live',
        labelVi: 'Shadow Live',
        labelEn: 'Shadow Live',
        labelZh: '影子实盘',
        labelKo: '섀도우 라이브',
        subVi: '6 Nhánh N1–N6 · 12+2 TK OOS',
        subEn: '6 Branches N1–N6 · 12+2 OOS',
        subZh: '6大分支 N1–N6 · 12+2账户',
        subKo: '6개 브랜치 N1–N6 · 12+2계좌',
        icon: FlaskConical,
        defaultTab: 'PAPER_OOS',
        activeCls:
          'bg-slate-800/95 text-amber-300 border-amber-500/45 shadow-sm',
      },
      {
        id: 'LIVE',
        testId: 'workspace-pillar-live',
        labelVi: 'Thực thi',
        labelEn: 'Execution',
        labelZh: '执行',
        labelKo: '실행',
        subVi: 'Tài khoản và vị thế',
        subEn: 'Account and positions',
        subZh: '账户和持仓',
        subKo: '계좌 및 포지션',
        icon: Wallet,
        defaultTab: 'LIVE_ACCOUNT',
        badge: trackingCount > 0 ? trackingCount : null,
        badgeCls: 'bg-slate-800 text-slate-300 border border-slate-700/80',
        activeCls:
          'bg-slate-800/95 text-amber-300 border-amber-500/45 shadow-sm',
      },
      {
        id: 'SYSTEM',
        testId: 'workspace-system-menu',
        labelVi: 'Hệ thống',
        labelEn: 'System',
        labelZh: '系统管理',
        labelKo: '시스템',
        subVi: 'Cài đặt · Hạ tầng · Cập nhật',
        subEn: 'Settings · Telemetry · Roadmap',
        subZh: '系统设置 · 监控 · 路线图',
        subKo: '설정 · 텔레메트리 · 로드맵',
        icon: Cpu,
        defaultTab: 'SETTINGS',
        pulseDot: isTelemetryActive,
        activeCls:
          'bg-slate-800/95 text-amber-300 border-amber-500/45 shadow-sm',
      },
    ],
    [fiboActionableCount, fiboArmedCount, trackingCount, isTelemetryActive, language]
  );

  const visibleSubTabs: TabItemConfig[] = useMemo(() => {
    switch (activeCategory) {
      case 'SIGNALS':
        return signalTabs;
      case 'SHADOW_LIVE':
        return shadowLiveTabs;
      case 'LIVE':
        return liveTabs;
      case 'SYSTEM':
        return systemTabs;
    }
  }, [activeCategory, signalTabs, shadowLiveTabs, liveTabs, systemTabs]);


  const handleSelectPillar = (pillar: PillarConfig) => {
    setActiveTab(pillar.defaultTab);
  };

  return (
    <div className="border-b border-slate-800/80 pb-2 mb-3 min-w-0 space-y-1.5">
      {/* ─────────────────────────────────────────────────────────────
          ROW 1: 4 COMPACT TOP-LEVEL PILLARS (Quiet Terminal Segmented Bar)
      ───────────────────────────────────────────────────────────── */}
      <div className={`${guiVersion === 'v2' ? 'hidden sm:flex' : 'flex'} items-center justify-between gap-2 min-w-0`}>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-1 flex-1 min-w-0 bg-slate-950/80 p-1 rounded-xl border border-slate-800/80">
          {pillars.map((pillar) => {
            const Icon = pillar.icon;
            const isActive = activeCategory === pillar.id;
            const label =
              language === 'en'
                ? pillar.labelEn
                : language === 'zh'
                  ? pillar.labelZh
                  : language === 'ko'
                    ? pillar.labelKo
                    : pillar.labelVi;
            const sub =
              language === 'en'
                ? pillar.subEn
                : language === 'zh'
                  ? pillar.subZh
                  : language === 'ko'
                    ? pillar.subKo
                    : pillar.subVi;
            return (
              <button
                key={pillar.id}
                data-testid={pillar.testId}
                type="button"
                title={sub}
                aria-pressed={isActive}
                onClick={() => handleSelectPillar(pillar)}
                className={`px-3 py-1.5 rounded-lg text-left transition-colors duration-150 border flex items-center justify-between gap-2 min-w-0 cursor-pointer ${
                  isActive
                    ? `${pillar.activeCls} font-bold`
                    : 'bg-transparent hover:bg-slate-900/80 text-slate-400 hover:text-slate-200 border-transparent'
                }`}
              >
                <div className="flex items-center gap-2 min-w-0">
                  <Icon className={`w-3.5 h-3.5 shrink-0 ${isActive ? 'text-amber-400' : 'text-slate-500'}`} />
                  <span className="text-xs sm:text-[13px] truncate">{label}</span>
                  {pillar.pulseDot && (
                    <span
                      className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                        isActive ? 'bg-emerald-400' : 'bg-emerald-500/70'
                      }`}
                    />
                  )}
                </div>

                {pillar.badge !== undefined && pillar.badge !== null && (
                  <span
                    className={`hidden sm:inline-flex text-[10px] px-1.5 py-0.2 rounded-full font-mono shrink-0 ${
                      isActive
                        ? 'bg-amber-500/15 text-amber-300 border border-amber-500/35 font-semibold'
                        : pillar.badgeCls || 'bg-slate-800 text-slate-400'
                    }`}
                  >
                    {pillar.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* Right Control: Compact Tab Help */}
        {onOpenTabHelp && (
          <button
            type="button"
            onClick={() => onOpenTabHelp(activeTab)}
            data-testid="workspace-help"
            className="hidden md:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-400 bg-slate-900/70 border border-slate-800 hover:border-slate-700 hover:text-slate-200 transition shrink-0 cursor-pointer"
            title={
              language === 'en'
                ? 'Guide for this view'
                : language === 'zh'
                  ? '查看当前页面说明'
                  : language === 'ko'
                    ? '현재 화면 가이드'
                    : 'Xem hướng dẫn cho mục này'
            }
          >
            <HelpCircle className="w-3.5 h-3.5 text-slate-400" />
            <span className="hidden xl:inline">
              {language === 'en'
                ? 'Guide'
                : language === 'zh'
                  ? '指南'
                  : language === 'ko'
                    ? '가이드'
                    : 'Hướng dẫn'}
            </span>
          </button>
        )}
      </div>

      {/* ─────────────────────────────────────────────────────────────
          ROW 2: SUB-TABS FOR THE ACTIVE PILLAR
      ───────────────────────────────────────────────────────────── */}
      <div className="flex items-center justify-between gap-2 min-w-0">
        <div className="flex items-center gap-1 overflow-x-auto pb-0.5 min-w-0 flex-1 [&::-webkit-scrollbar]:hidden">
          {visibleSubTabs
            .filter((tab) => !tab.legacy || showLegacyTabs || activeTab === tab.id)
            .map((tab) => {
            const Icon = tab.icon;
            const isSelected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                ref={isSelected ? currentTab : undefined}
                aria-current={isSelected ? 'page' : undefined}
                data-testid={'workspace-tab-' + tab.id.toLowerCase()}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                title={tab.descKey ? t(tab.descKey) : undefined}
                className={`px-2.5 py-1 rounded-lg text-xs flex items-center gap-1.5 shrink-0 whitespace-nowrap transition-colors duration-150 border cursor-pointer ${
                  isSelected
                    ? 'bg-slate-800/90 text-amber-300 border-slate-700 font-semibold'
                    : 'bg-transparent text-slate-400 hover:text-slate-200 hover:bg-slate-900/60 border-transparent font-medium'
                }`}
              >
                <Icon
                  className={`w-3.5 h-3.5 shrink-0 ${
                    isSelected
                      ? 'text-amber-400'
                      : tab.pulse
                        ? 'text-emerald-400/80'
                        : 'text-slate-500'
                  }`}
                />
                <span>{t(tab.labelKey)}</span>
                {tab.badge !== undefined &&
                tab.badge !== null &&
                (typeof tab.badge === 'number' ? tab.badge > 0 : Boolean(tab.badge)) ? (
                  <span
                    className={`text-[10px] px-1.5 py-0.2 rounded-full font-mono ${
                      isSelected
                        ? 'bg-amber-500/15 text-amber-200 border border-amber-500/30 font-semibold'
                        : 'bg-slate-800/90 text-slate-400'
                    }`}
                  >
                    {tab.badge}
                  </span>
                ) : null}
              </button>
            );
          })}
          {visibleSubTabs.some((tab) => tab.legacy) && (
            <button
              type="button"
              aria-expanded={showLegacyTabs}
              onClick={() => setShowLegacyTabs((prev) => !prev)}
              className="px-2.5 py-1.5 rounded-lg text-[11px] font-medium text-slate-500 hover:text-slate-300 bg-slate-950/50 border border-dashed border-slate-800 shrink-0 whitespace-nowrap transition cursor-pointer"
            >
              {showLegacyTabs
                ? language === 'en'
                  ? 'Less ▴'
                  : language === 'zh'
                    ? '收起 ▴'
                    : language === 'ko'
                      ? '접기 ▴'
                      : 'Thu gọn ▴'
                : language === 'en'
                  ? 'More ▾'
                  : language === 'zh'
                    ? '更多 ▾'
                    : language === 'ko'
                      ? '더보기 ▾'
                      : 'Mở rộng ▾'}
            </button>
          )}
        </div>

        {/* Mobile Help Button */}
        {onOpenTabHelp && (
          <button
            type="button"
            onClick={() => onOpenTabHelp(activeTab)}
            data-testid="workspace-help"
            className="md:hidden inline-flex items-center gap-1 px-2 py-1.5 rounded-lg text-[11px] font-semibold text-violet-300 bg-slate-950 border border-slate-800 shrink-0"
            aria-label={t('guide')}
          >
            <HelpCircle className="w-3.5 h-3.5 text-violet-400" />
          </button>
        )}
      </div>
    </div>
  );
};
