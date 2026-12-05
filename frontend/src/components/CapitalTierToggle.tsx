import React from 'react';
import { Wallet } from 'lucide-react';
import { useCapital, type CapitalTier } from '../contexts/CapitalContext';
import { useTranslation } from '../i18n/LanguageContext';

export const CapitalTierToggle: React.FC<{ compact?: boolean }> = ({ compact = false }) => {
  const { capitalUsd, setCapitalUsd } = useCapital();
  const { language } = useTranslation();

  const pick = (vi: string, en: string, zh: string, ko: string) =>
    language === 'en' ? en : language === 'zh' ? zh : language === 'ko' ? ko : vi;

  const tiers: Array<{ value: CapitalTier; label: string }> = [
    { value: 10000, label: '$10k' },
    { value: 50000, label: '$50k' },
  ];

  return (
    <div
      data-testid="capital-tier-toggle"
      className="inline-flex h-8 items-center rounded-lg border border-slate-700/80 bg-slate-900/90 p-0.5 text-[11px] font-mono shadow-sm"
      title={pick(
        'Vốn chuẩn $10,000 (nền Shadow/Live/Backtest) hoặc chế độ tham chiếu $50,000 kèm cảnh báo thanh khoản L2',
        'Base $10,000 wallet (unified Shadow/Live/Backtest) or $50,000 reference scaling with L2 liquidity capacity check',
        '标准 $10,000 基准资金或 $50,000 参考规模（附 L2 流动性容量提示）',
        '표준 $10,000 기준 자본 또는 L2 유동성 용량 경고가 포함된 $50,000 참조 모드'
      )}
    >
      {!compact && (
        <span className="hidden xl:inline-flex items-center gap-1 px-1.5 text-[10px] text-slate-400">
          <Wallet className="h-3 w-3 text-slate-500" />
        </span>
      )}
      {tiers.map((tier) => {
        const active = capitalUsd === tier.value;
        return (
          <button
            key={tier.value}
            type="button"
            onClick={() => setCapitalUsd(tier.value)}
            className={`h-7 rounded-md px-2 font-semibold transition cursor-pointer ${
              active
                ? tier.value === 50000
                  ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                  : 'bg-slate-800 text-emerald-300 border border-emerald-500/35'
                : 'text-slate-400 border border-transparent hover:text-slate-200'
            }`}
          >
            {tier.label}
          </button>
        );
      })}
    </div>
  );
};
