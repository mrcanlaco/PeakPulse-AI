import React, { useState, useRef, useEffect } from 'react';
import type { SystemStatus, ModelChoice } from '../types';
import type { MobileTabType } from './v2/MobileBottomNav';
import { useTranslation, LANGUAGES, type LanguageOption } from '../i18n/LanguageContext';
import { CapitalTierToggle } from './CapitalTierToggle';
import {
  ChevronDown,
  ChevronLeft,
  Eye,
  Globe,
  HelpCircle,
  RefreshCw,
  Search,
  Sliders,
  Target,
  Check,
  Sparkles,
  Scale,
  GitPullRequest,
  Settings,
  Lock,
  KeyRound,
  ShieldCheck,
} from 'lucide-react';
import {
  getRiskLabel,
  getScanModeLabel,
  
  
} from '../i18n/translations';
import { PwaInstallButton } from './PwaInstallButton';

interface HeaderProps {
  status: SystemStatus | null;
  searchTerm: string;
  setSearchTerm: (val: string) => void;
  selectedRiskFilter: string;
  setSelectedRiskFilter: (val: string) => void;
  threshold: number;
  setThreshold: (val: number) => void;
  onRefresh: () => void;
  isRefreshing: boolean;
  onOpenGlossary: () => void;
  onOpenWatchlistModal: () => void;
  onOpenTracking: () => void;
  onOpenModelComparison?: () => void;
  onOpenUpdates?: () => void;
  onOpenSettings?: () => void;
  onOpenCoinSelector?: () => void;
  onOpenRadar?: () => void;
  onLogout?: () => void;
  isAdmin?: boolean;
  onOpenAdminLogin?: () => void;
  trackingCount: number;
  activeScanMode: string;
  autoTelegramEnabled: boolean;
  onGoHome?: () => void;
  availableModels?: ModelChoice[];
  selectedModelKey?: string;
  onSelectModel?: (key: string) => void;
  scannerModelId?: string;
  guiVersion?: 'v1' | 'v2';
  onSelectGuiVersion?: (version: 'v1' | 'v2') => void;
  mobileTab?: MobileTabType;
  isDecisionView?: boolean;
  onBackToRadar?: () => void;
  activeCoinSymbol?: string | null;
  activeCoinPrice?: number | null;
  activeCoinProbability?: number | null;
  activeCoinRisk?: string | null;
  signalCount?: number;
}

export const Header: React.FC<HeaderProps> = ({
  status,
  searchTerm: _searchTerm,
  setSearchTerm: _setSearchTerm,
  selectedRiskFilter,
  setSelectedRiskFilter,
  threshold,
  setThreshold,
  onRefresh,
  isRefreshing,
  onOpenGlossary,
  onOpenWatchlistModal,
  onOpenTracking,
  onOpenModelComparison,
  onOpenUpdates,
  onOpenSettings,
  onOpenCoinSelector,
  onOpenRadar: _onOpenRadar,
  onLogout,
  isAdmin = false,
  onOpenAdminLogin,
  trackingCount,
  activeScanMode,
  autoTelegramEnabled: _autoTelegramEnabled,
  onGoHome,
  guiVersion = 'v2',
  onSelectGuiVersion,
  mobileTab: _mobileTab = 'SIGNALS',
  onBackToRadar,
  activeCoinSymbol = null,
  activeCoinPrice = null,
  activeCoinProbability = null,
  activeCoinRisk: _activeCoinRisk = null,
  signalCount = 0,
  isDecisionView = false,
}) => {
  const { language, setLanguage, t } = useTranslation();
    const [langDropdownOpen, setLangDropdownOpen] = useState(false);
  const [moreToolsDropdownOpen, setMoreToolsDropdownOpen] = useState(false);
  const [updateAvailable, setUpdateAvailable] = useState(false);
  const [commitsBehind, setCommitsBehind] = useState(0);

  const searchInputRef = useRef<HTMLInputElement>(null);

  const isMobileAnalysis = guiVersion === 'v2' && isDecisionView && Boolean(activeCoinSymbol);

  const formatPrice = (p?: number | null) => {
    if (p == null || p <= 0) return '—';
    if (p < 0.001) return p.toFixed(6);
    if (p < 1) return p.toFixed(5);
    if (p < 10) return p.toFixed(4);
    return p.toFixed(2);
  };

  const probPct = activeCoinProbability != null ? (activeCoinProbability <= 1 ? activeCoinProbability * 100 : activeCoinProbability) : null;

  useEffect(() => {
    let isMounted = true;
    const checkUpdate = async () => {
      try {
        const res = await fetch('/api/system/update-status');
        if (res.ok) {
          const json = await res.json();
          if (isMounted) {
            setUpdateAvailable(Boolean(json.update_available));
            setCommitsBehind(Number(json.commits_behind || 0));
          }
        }
      } catch {
        // silent
      }
    };
    checkUpdate();
    const interval = setInterval(checkUpdate, 60000);
    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, []);

  // Keyboard shortcut '/' to focus search input
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes((e.target as HTMLElement).tagName)) return;
      if (e.key === '/' || (e.ctrlKey && e.key === 'k') || (e.metaKey && e.key === 'k')) {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

      const currentLangObj = LANGUAGES.find((l) => l.code === language) || LANGUAGES[0];

  const scanLabel = activeScanMode
    .split(' + ')
    .map((mode) => getScanModeLabel(mode, language))
    .join(' + ');

  const langShortLabel =
    language === 'zh' ? 'ZH-CN' : currentLangObj.code.toUpperCase();

  return (
    <header className="sticky top-0 z-50 border-b border-slate-800/80 bg-slate-950/95 px-3 py-1.5 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1750px] flex-col gap-2">
        {/* =========================================================
            1. MOBILE VIEW (under md)
        ========================================================= */}
        {isMobileAnalysis ? (
          /* Mobile Coin Analysis Bar */
          <div className="flex md:hidden items-center justify-between gap-2 min-w-0">
            {/* Back to Radar Button */}
            <button
              type="button"
              onClick={onBackToRadar || onGoHome}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-amber-500/15 border border-amber-500/40 text-amber-300 hover:bg-amber-500/25 active:scale-95 transition text-xs font-bold shrink-0 shadow-sm"
              title={t('mobile_nav_radar')}
            >
              <ChevronLeft className="w-4 h-4 text-amber-400 stroke-[2.5]" />
              <span>{t('mobile_nav_radar')}</span>
              {signalCount > 0 && (
                <span className="px-1 min-w-[15px] h-[15px] flex items-center justify-center text-[9px] font-mono font-bold rounded-full bg-red-500 text-white ml-0.5">
                  {signalCount}
                </span>
              )}
            </button>

            {/* Center: Coin Ticker & Live Price & AI Prob Badge */}
            <button
              type="button"
              onClick={onOpenCoinSelector}
              className="flex items-center gap-1.5 min-w-0 justify-center flex-1 py-1 px-2 rounded-lg bg-slate-900/90 border border-slate-800 hover:border-amber-500/40 active:scale-95 transition"
              title={t('coin_selector_title')}
            >
              <span className="font-black text-amber-400 font-mono text-sm tracking-tight truncate">
                {activeCoinSymbol}
              </span>
              <ChevronDown className="w-3 h-3 text-amber-400" />
              <span className="text-xs font-mono font-bold text-slate-100 shrink-0">
                ${formatPrice(activeCoinPrice)}
              </span>
              {probPct !== null && (
                <span className={`px-1.5 py-0.2 rounded text-[9px] font-bold font-mono border shrink-0 ${
                  probPct >= 70
                    ? 'bg-red-950 text-red-300 border-red-800'
                    : probPct >= 50
                    ? 'bg-amber-950 text-amber-300 border-amber-800'
                    : 'bg-slate-800 text-slate-300 border-slate-700'
                }`}>
                  {probPct.toFixed(0)}%
                </span>
              )}
            </button>

            {/* Right: Quick actions (Refresh, Language) */}
            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={onRefresh}
                disabled={isRefreshing}
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-700 bg-slate-800 text-slate-300 active:scale-95 transition disabled:opacity-50"
                title={t('refresh')}
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin text-amber-400' : ''}`} />
              </button>

              {/* Language Selector */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setLangDropdownOpen((o) => !o)}
                  className="inline-flex h-8 items-center justify-center gap-1 rounded-lg border border-amber-500/30 bg-slate-800 px-2 text-xs font-bold text-amber-300 active:scale-95"
                  title={t('language_toggle')}
                  aria-label={t('language_toggle')}
                  data-testid="locale-selector"
                  data-locale={language === 'zh' ? 'zh-CN' : language}
                >
                  <span aria-hidden="true" className="text-sm leading-none">{currentLangObj.flag}</span>
                  <span className="font-mono">{langShortLabel}</span>
                </button>
                {langDropdownOpen && (
                  <>
                    <button
                      type="button"
                      aria-label={t('close')}
                      className="fixed inset-0 z-40 h-full w-full cursor-default"
                      onClick={() => setLangDropdownOpen(false)}
                    />
                    <div className="absolute right-0 top-full z-50 mt-1 w-40 rounded-xl border border-slate-700 bg-slate-900 p-1.5 shadow-2xl backdrop-blur-md">
                      {LANGUAGES.map((item: LanguageOption) => (
                        <button
                          type="button"
                          key={item.code}
                          data-testid={`locale-option-${item.code}`}
                          translate="no"
                          onClick={() => {
                            setLanguage(item.code);
                            setLangDropdownOpen(false);
                          }}
                          className={`flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                            language === item.code
                              ? 'bg-amber-500/20 text-amber-300 font-bold border border-amber-500/40'
                              : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                          }`}
                        >
                          <div className="flex items-center gap-2">
                            <span className="text-base leading-none">{item.flag}</span>
                            <span>{item.nativeLabel}</span>
                          </div>
                          {language === item.code && <Check className="w-3.5 h-3.5 text-amber-400" />}
                        </button>
                      ))}
                    </div>
                  </>
                )}
              </div>
            </div>
          </div>
        ) : (
          /* Mobile Radar View Header (When browsing radar signals) */
          <div className="flex md:hidden items-center justify-between gap-2 min-w-0">
            <div
              role="button"
              tabIndex={0}
              onClick={onGoHome}
              className="flex items-center gap-2 cursor-pointer shrink-0"
            >
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-amber-500 to-amber-700 text-sm font-bold text-slate-950 shadow-md shadow-amber-500/20">
                🪙
              </div>
              <div>
                <div className="text-[9px] font-semibold uppercase tracking-wider text-amber-400/80 leading-none">
                  {t('app_subtitle')}
                </div>
                <h1 className="text-sm font-black tracking-wide text-amber-300 leading-tight">
                  RADAR
                </h1>
              </div>
            </div>

            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={onOpenWatchlistModal}
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-800 bg-slate-900 text-slate-300 active:scale-95"
                title={t('select_coins_to_scan')}
              >
                <Target className="h-3.5 w-3.5 text-amber-400" />
              </button>
              {/* Language Selector */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setLangDropdownOpen((o) => !o)}
                  className="inline-flex h-8 items-center justify-center gap-1 rounded-lg border border-slate-800 bg-slate-900 px-2 text-[11px] font-mono font-semibold text-slate-300 active:scale-95"
                  title={t('language_toggle')}
                  aria-label={t('language_toggle')}
                  data-testid="locale-selector"
                  data-locale={language === 'zh' ? 'zh-CN' : language}
                >
                  <span>{langShortLabel}</span>
                </button>
                {langDropdownOpen && (
                  <>
                    <button
                      type="button"
                      aria-label={t('close')}
                      className="fixed inset-0 z-40 h-full w-full cursor-default"
                      onClick={() => setLangDropdownOpen(false)}
                    />
                    <div className="absolute right-0 top-full z-50 mt-1 w-40 rounded-xl border border-slate-700 bg-slate-900 p-1.5 shadow-2xl backdrop-blur-md">
                      {LANGUAGES.map((item: LanguageOption) => (
                        <button
                          type="button"
                          key={item.code}
                          data-testid={`locale-option-${item.code}`}
                          translate="no"
                          onClick={() => {
                            setLanguage(item.code);
                            setLangDropdownOpen(false);
                          }}
                          className={`flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                            language === item.code
                              ? 'bg-amber-500/20 text-amber-300 font-bold border border-amber-500/40'
                              : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                          }`}
                        >
                          <div className="flex items-center gap-2">
                            <span className="text-base leading-none">{item.flag}</span>
                            <span>{item.nativeLabel}</span>
                          </div>
                          {language === item.code && <Check className="w-3.5 h-3.5 text-amber-400" />}
                        </button>
                      ))}
                    </div>
                  </>
                )}
              </div>
              <button
                type="button"
                onClick={onRefresh}
                disabled={isRefreshing}
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-700 bg-slate-800 text-slate-300 active:scale-95"
                title={t('refresh')}
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin text-amber-400' : ''}`} />
              </button>
            </div>
          </div>
        )}

        {/* =========================================================
            2. DESKTOP UNIFIED 1-ROW PRO HEADER (md and up)
        ========================================================= */}
        <div className="hidden md:flex items-center justify-between gap-2 xl:gap-3 min-w-0">
          {/* Left Zone: Brand + Coin Selector + AI Model + Scan Preset */}
          <div className="flex items-center gap-2 min-w-0 shrink">
            {/* Brand Logo & Name */}
            <div
              role="button"
              tabIndex={0}
              onClick={onGoHome}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onGoHome?.();
                }
              }}
              className="group flex items-center gap-2 cursor-pointer select-none shrink-0"
              title={t('go_home')}
            >
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-amber-500 to-amber-700 text-sm font-bold text-slate-950 shadow-md shadow-amber-500/20 group-hover:scale-105 transition">
                🪙
              </div>
              <div className="hidden xl:block">
                <div className="text-[8px] font-semibold uppercase tracking-[0.16em] text-amber-400/80 leading-none">
                  {t('app_subtitle')}
                </div>
                <h1 className="text-sm font-black tracking-wide text-amber-300 group-hover:text-amber-200 leading-tight">
                  RADAR
                </h1>
              </div>
            </div>

            {/* Binance-style Coin Selector Trigger Button */}
            {activeCoinSymbol && (
              <button
                type="button"
                onClick={onOpenCoinSelector}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/90 hover:bg-slate-800 hover:border-amber-500/40 px-2.5 py-1 text-xs font-bold text-slate-100 active:scale-95 transition group cursor-pointer shrink-0"
                title={t('coin_selector_title')}
              >
                <div className="flex items-center gap-1">
                  <span className="font-bold text-amber-300 font-mono text-xs tracking-tight group-hover:text-amber-200">
                    {activeCoinSymbol}
                  </span>
                  <ChevronDown className="w-3 h-3 text-slate-400 group-hover:text-amber-300 transition" />
                </div>
                <div className="h-3 w-px bg-slate-800 mx-0.5" />
                <span className="font-mono text-xs font-semibold text-slate-200">
                  ${formatPrice(activeCoinPrice)}
                </span>
                {probPct !== null && (
                  <span className={`px-1.5 py-0.2 rounded text-[9px] font-bold font-mono border ${
                    probPct >= 70
                      ? 'bg-red-950/70 text-red-300 border-red-800/70'
                      : probPct >= 50
                      ? 'bg-amber-950/70 text-amber-300 border-amber-800/70'
                      : 'bg-slate-800/80 text-slate-400 border-slate-700'
                  }`}>
                    {probPct.toFixed(0)}%
                  </span>
                )}
              </button>
            )}

            {/* Quick Search Trigger Button (Opens CoinSelectorModal) */}
            <button
              type="button"
              onClick={onOpenCoinSelector}
              className="hidden lg:inline-flex items-center gap-2 px-2.5 py-1 rounded-lg bg-slate-900/60 hover:bg-slate-800 border border-slate-800/90 hover:border-slate-700 text-slate-400 hover:text-slate-200 text-xs font-mono transition cursor-pointer shrink-0"
              title={t('search_placeholder')}
            >
              <Search className="w-3.5 h-3.5 text-slate-400" />
              <span className="truncate max-w-[130px]">{t('search_placeholder')}</span>
              <kbd className="px-1 py-0.2 text-[9px] bg-slate-800/90 border border-slate-700 rounded text-slate-400 font-sans font-semibold">
                /
              </kbd>
            </button>
          </div>

          {/* Right Zone: Quiet Status + Tracking + Tools + Language + Admin */}
          <div className="flex items-center gap-1.5 shrink-0">
            {/* Live 24/7 Status Badge */}
            {(status?.scanner_status === 'ONLINE' || status?.scanner_status === 'ACTIVE') && (
              <span
                className="hidden xl:inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/70 px-2.5 h-8 text-[11px] font-medium text-slate-300"
                title={t('online_247')}
              >
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                <span>Live 24/7</span>
              </span>
            )}

            {/* Global Capital Tier Selector ($10k Base / $50k Reference) */}
            <CapitalTierToggle />

            {/* Tracking Watchlist Quick Button */}
            <button
              type="button"
              onClick={onOpenTracking}
              data-testid="open-tracking"
              className="relative inline-flex h-8 items-center justify-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800 hover:border-slate-700 hover:text-white active:scale-95 shrink-0 cursor-pointer"
              title="Xem danh sách vị thế đang mở và quản lý PnL / SL / TP"
            >
              <Eye className="h-3.5 w-3.5 text-slate-400" />
              <span>{t('ws_tab_tracking')}</span>
              {trackingCount > 0 && (
                <span className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-amber-500/20 border border-amber-500/40 px-1 text-[10px] font-mono font-bold text-amber-300">
                  {trackingCount}
                </span>
              )}
            </button>
            {/* Refresh Button */}
            <button
              type="button"
              onClick={onRefresh}
              disabled={isRefreshing}
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-800 bg-slate-900/80 text-slate-300 transition hover:bg-slate-800 hover:text-white active:scale-95 disabled:opacity-50 shrink-0 cursor-pointer"
              title={t('refresh')}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin text-amber-400' : ''}`} />
            </button>

            {/* More Tools & System Settings Dropdown */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setMoreToolsDropdownOpen((v) => !v)}
                className={`inline-flex h-8 items-center justify-center gap-1 rounded-lg border px-2 text-xs font-bold shadow-sm transition active:scale-95 ${
                  updateAvailable
                    ? 'border-emerald-500/60 bg-emerald-950/60 text-emerald-300 hover:bg-emerald-900/60'
                    : 'border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700'
                }`}
                title={
                  language === 'en'
                    ? 'Tools & System'
                    : language === 'zh'
                      ? '工具与系统'
                      : language === 'ko'
                        ? '도구 및 시스템'
                        : 'Công cụ & Hệ thống'
                }
              >
                <Settings className={`w-3.5 h-3.5 ${updateAvailable ? 'text-emerald-400' : 'text-slate-400'}`} />
                {updateAvailable && (
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-ping" />
                )}
                <ChevronDown className="w-2.5 h-2.5 text-slate-400" />
              </button>

              {moreToolsDropdownOpen && (
                <>
                  <button
                    type="button"
                    aria-label="Close tools dropdown"
                    className="fixed inset-0 z-40 h-full w-full cursor-default"
                    onClick={() => setMoreToolsDropdownOpen(false)}
                  />
                  <div className="absolute right-0 top-full z-50 mt-1.5 w-60 rounded-xl border border-slate-700 bg-slate-900/95 p-1.5 shadow-2xl backdrop-blur-md divide-y divide-slate-800">
                    <div className="py-1 space-y-0.5">
                      {/* Version & Updates */}
                      {onOpenUpdates && (
                        <button
                          type="button"
                          onClick={() => {
                            onOpenUpdates();
                            setMoreToolsDropdownOpen(false);
                          }}
                          className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800 hover:text-white transition"
                        >
                          <div className="flex items-center gap-2">
                            <GitPullRequest className={`w-3.5 h-3.5 ${updateAvailable ? 'text-emerald-400' : 'text-amber-400'}`} />
                            <span>
                              {updateAvailable
                                ? language === 'en'
                                  ? `Updates (${commitsBehind})`
                                  : language === 'zh'
                                    ? `版本更新 (${commitsBehind})`
                                    : language === 'ko'
                                      ? `업데이트 (${commitsBehind})`
                                      : `Cập nhật (${commitsBehind})`
                                : t('ws_tab_updates')}
                            </span>
                          </div>
                          {updateAvailable && (
                            <span className="text-[9px] bg-emerald-950 text-emerald-300 border border-emerald-700 px-1.5 py-0.2 rounded font-bold">
                              {language === 'en' ? 'New' : language === 'zh' ? '新' : language === 'ko' ? '신규' : 'Mới'}
                            </span>
                          )}
                        </button>
                      )}

                      {/* A/B Engine Comparison */}
                      {onOpenModelComparison && (
                        <button
                          type="button"
                          onClick={() => {
                            onOpenModelComparison();
                            setMoreToolsDropdownOpen(false);
                          }}
                          className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800 hover:text-white transition"
                        >
                          <Scale className="w-3.5 h-3.5 text-violet-400" />
                          <span>
                            {language === 'en'
                              ? 'A/B Engine Benchmark'
                              : language === 'zh'
                                ? 'A/B 引擎基准对比'
                                : language === 'ko'
                                  ? 'A/B 엔진 벤치마크'
                                  : 'So sánh A/B Engine'}
                          </span>
                        </button>
                      )}

                      {/* Watchlist / Scan Preset (Moved from crowded top bar) */}
                      <button
                        type="button"
                        onClick={() => {
                          onOpenWatchlistModal();
                          setMoreToolsDropdownOpen(false);
                        }}
                        className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800 hover:text-white transition"
                        title={t('select_coins_to_scan')}
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <Target className="w-3.5 h-3.5 text-amber-400 shrink-0" />
                          <span className="truncate">{t('select_coins_to_scan')}</span>
                        </div>
                        <span className="text-[9px] font-mono text-slate-400 truncate max-w-[78px]">
                          {scanLabel}
                        </span>
                      </button>

                      {/* Glossary */}
                      <button
                        type="button"
                        onClick={() => {
                          onOpenGlossary();
                          setMoreToolsDropdownOpen(false);
                        }}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800 hover:text-white transition"
                      >
                        <HelpCircle className="w-3.5 h-3.5 text-amber-400" />
                        <span>{t('glossary')}</span>
                      </button>

                      {/* Settings & LLM Config */}
                      {onOpenSettings && (
                        <button
                          type="button"
                          onClick={() => {
                            onOpenSettings();
                            setMoreToolsDropdownOpen(false);
                          }}
                          className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800 hover:text-white transition"
                        >
                          <Settings className="w-3.5 h-3.5 text-amber-400" />
                          <span>
                            {language === 'en'
                              ? 'Settings & LLM API'
                              : language === 'zh'
                                ? '系统设置与 LLM API'
                                : language === 'ko'
                                  ? '시스템 설정 및 LLM API'
                                  : 'Cài đặt & LLM API'}
                          </span>
                        </button>
                      )}
                    </div>

                    {/* Quick Filters (Threshold & Risk) */}
                    <div className="py-2 px-2.5 space-y-2 bg-slate-950/40 rounded-lg my-1">
                      <div className="text-[10px] font-bold uppercase text-slate-400">
                        {t('settings')}
                      </div>
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <span className="text-slate-300 font-medium flex items-center gap-1">
                          <Sliders className="w-3 h-3 text-amber-400 shrink-0" />
                          <span>
                            {language === 'en'
                              ? 'Alert threshold:'
                              : language === 'zh'
                                ? '预警阈值:'
                                : language === 'ko'
                                  ? '알림 임계값:'
                                  : 'Ngưỡng cảnh báo:'}
                          </span>
                        </span>
                        <div className="flex items-center gap-1.5 font-mono text-amber-400 font-bold text-[11px]">
                          <span>{(threshold * 100).toFixed(0)}%</span>
                          <input
                            type="range"
                            min="0.10"
                            max="0.85"
                            step="0.05"
                            value={threshold}
                            onChange={(e) => setThreshold(parseFloat(e.target.value))}
                            className="w-16 cursor-pointer accent-amber-500"
                            aria-label="Alert threshold"
                          />
                        </div>
                      </div>
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <span className="text-slate-300 font-medium">{t('ranking_col_risk_tier')}:</span>
                        <select
                          value={selectedRiskFilter}
                          onChange={(e) => setSelectedRiskFilter(e.target.value)}
                          className="bg-slate-800 border border-slate-700 rounded px-1.5 py-0.5 text-[11px] font-mono text-slate-200 focus:outline-none focus:border-amber-500 cursor-pointer"
                          aria-label="Filter conviction level"
                        >
                          <option value="ALL">{t('risk_all')}</option>
                          <option value="CRITICAL">🟣 {getRiskLabel('CRITICAL', language)}</option>
                          <option value="HIGH">🟠 {getRiskLabel('HIGH', language)}</option>
                          <option value="MEDIUM">🟡 {getRiskLabel('MEDIUM', language)}</option>
                          <option value="SAFE">⚪ {getRiskLabel('SAFE', language)}</option>
                        </select>
                      </div>
                    </div>

                    <div className="py-1 space-y-0.5">
                      {/* GUI Version Switcher */}
                      {onSelectGuiVersion && (
                        <button
                          type="button"
                          onClick={() => {
                            onSelectGuiVersion(guiVersion === 'v1' ? 'v2' : 'v1');
                            setMoreToolsDropdownOpen(false);
                          }}
                          className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800 hover:text-white transition"
                        >
                          <div className="flex items-center gap-2">
                            <Sparkles className="w-3.5 h-3.5 text-amber-400" />
                            <span>
                              {language === 'en'
                                ? 'Layout:'
                                : language === 'zh'
                                  ? '界面布局:'
                                  : language === 'ko'
                                    ? '인터페이스:'
                                    : 'Giao diện:'}{' '}
                              <strong>{guiVersion === 'v2' ? 'V2 Pro' : 'V1 Classic'}</strong>
                            </span>
                          </div>
                        </button>
                      )}

                      {/* Lock / Logout */}
                      {isAdmin && onLogout ? (
                        <button
                          type="button"
                          onClick={() => {
                            onLogout();
                            setMoreToolsDropdownOpen(false);
                          }}
                          className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-red-400 hover:bg-red-950/40 hover:text-red-300 transition"
                        >
                          <Lock className="w-3.5 h-3.5 text-red-400" />
                          <span>{t('auth_logout')}</span>
                        </button>
                      ) : onOpenAdminLogin ? (
                        <button
                          type="button"
                          onClick={() => {
                            onOpenAdminLogin();
                            setMoreToolsDropdownOpen(false);
                          }}
                          className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-amber-300 hover:bg-amber-950/40 hover:text-amber-200 transition font-semibold"
                        >
                          <KeyRound className="w-3.5 h-3.5 text-amber-400" />
                          <span>
                            {language === 'en'
                              ? 'Admin Login'
                              : language === 'zh'
                                ? '管理员登录'
                                : language === 'ko'
                                  ? '관리자 로그인'
                                  : 'Đăng nhập Quản trị (Admin)'}
                          </span>
                        </button>
                      ) : null}

                      {/* PWA Install */}
                      <div className="px-1 py-1">
                        <PwaInstallButton />
                      </div>
                    </div>
                  </div>
                </>
              )}
            </div>

            {/* 4-Language Dropdown */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setLangDropdownOpen((o) => !o)}
                className="inline-flex h-8 items-center justify-center gap-1 rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 text-xs font-semibold text-slate-300 transition hover:border-slate-700 hover:bg-slate-800 hover:text-white active:scale-95 cursor-pointer"
                title={t('language_toggle')}
                aria-label={t('language_toggle')}
                data-testid="locale-selector"
                data-locale={language === 'zh' ? 'zh-CN' : language}
              >
                <Globe className="h-3.5 w-3.5 text-slate-400" />
                <span className="font-mono text-[11px] font-semibold">{langShortLabel}</span>
                <ChevronDown className="h-2.5 w-2.5 text-slate-500" />
              </button>

              {langDropdownOpen && (
                <>
                  <button
                    type="button"
                    aria-label={t('close')}
                    className="fixed inset-0 z-40 h-full w-full cursor-default"
                    onClick={() => setLangDropdownOpen(false)}
                  />
                  <div className="absolute right-0 top-full z-50 mt-1 w-44 rounded-xl border border-slate-700 bg-slate-900 p-1.5 shadow-2xl backdrop-blur-md">
                    <div className="mb-1 border-b border-slate-800 px-2.5 py-1 text-[10px] font-bold uppercase text-slate-400 flex items-center gap-1.5">
                      <Globe className="w-3 h-3 text-amber-400" />
                      {t('language_toggle')}
                    </div>
                    {LANGUAGES.map((item: LanguageOption) => (
                      <button
                        type="button"
                        key={item.code}
                          data-testid={`locale-option-${item.code}`}
                          translate="no"
                        onClick={() => {
                          setLanguage(item.code);
                          setLangDropdownOpen(false);
                        }}
                        className={`flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                          language === item.code
                            ? 'bg-amber-500/20 text-amber-300 font-bold border border-amber-500/40'
                            : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                        }`}
                      >
                        <div className="flex items-center gap-2">
                          <span className="text-base leading-none">{item.flag}</span>
                          <span>{item.nativeLabel}</span>
                        </div>
                        {language === item.code && <Check className="w-3.5 h-3.5 text-amber-400" />}
                      </button>
                    ))}
                  </div>
                </>
              )}
            </div>

            {/* Top Bar Admin Login / Logout Controls */}
            {isAdmin && onLogout ? (
              <div className="inline-flex items-center gap-1">
                <span
                  data-testid="admin-role-badge"
                  className="hidden sm:inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-950/60 px-2 h-8 text-[10px] font-bold uppercase tracking-wider text-emerald-300"
                >
                  <ShieldCheck className="h-3 w-3 text-emerald-400" />
                  Admin
                </span>
                <button
                  type="button"
                  data-testid="admin-logout-button"
                  onClick={onLogout}
                  className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-700/80 bg-slate-800 text-slate-400 shadow-sm transition hover:border-red-500/50 hover:bg-red-950/30 hover:text-red-400 active:scale-95 cursor-pointer"
                  title={t('auth_logout')}
                  aria-label={t('auth_logout')}
                >
                  <Lock className="h-3.5 w-3.5" />
                </button>
              </div>
            ) : onOpenAdminLogin ? (
              <button
                type="button"
                data-testid="admin-login-trigger"
                onClick={onOpenAdminLogin}
                className="inline-flex h-8 items-center justify-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/10 px-2.5 text-xs font-bold text-amber-300 shadow-sm transition hover:border-amber-400 hover:bg-amber-500/20 active:scale-95 cursor-pointer"
                title={t('pulse_admin_login')}
              >
                <KeyRound className="h-3.5 w-3.5 text-amber-400" />
                <span className="hidden sm:inline">Admin</span>
              </button>
            ) : null}
          </div>
        </div>
      </div>
    </header>
  );
};

export default Header;

