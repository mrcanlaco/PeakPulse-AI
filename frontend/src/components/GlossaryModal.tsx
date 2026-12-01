import React, { useMemo, useState } from 'react';
import { X, HelpCircle, Search, BookOpen, Lightbulb } from 'lucide-react';
import { useTranslation } from '../i18n/LanguageContext';
import {
  GLOSSARY_CATEGORIES,
  GLOSSARY_ENTRIES,
  type GlossaryCategory,
  type GlossaryLang,
} from '../data/glossaryData';

interface GlossaryModalProps {
  isOpen: boolean;
  onClose: () => void;
}

const pickLang = (language: string): GlossaryLang => {
  if (language === 'en' || language === 'zh' || language === 'ko') return language;
  return 'vi';
};

export const GlossaryBrowser: React.FC<{ compact?: boolean }> = ({ compact = false }) => {
  const { language } = useTranslation();
  const lang = pickLang(language);
  const [searchTerm, setSearchTerm] = useState('');
  const [category, setCategory] = useState<'all' | GlossaryCategory>('all');

  const filtered = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return GLOSSARY_ENTRIES.filter((item) => {
      if (category !== 'all' && item.category !== category) return false;
      if (!q) return true;
      return (
        item.term[lang].toLowerCase().includes(q) ||
        item.term.en.toLowerCase().includes(q) ||
        item.desc[lang].toLowerCase().includes(q) ||
        item.version.toLowerCase().includes(q) ||
        item.aliases.some((alias) => alias.toLowerCase().includes(q))
      );
    });
  }, [searchTerm, category, lang]);

  const searchPlaceholder =
    lang === 'zh'
      ? '搜索术语或缩写 (PIT, G2, FR, KER, BE, MaxDD, L1/L2, SHA-256)...'
      : lang === 'ko'
      ? '용어 또는 약어 검색 (PIT, G2, FR, KER, BE, MaxDD, L1/L2, SHA-256)...'
      : lang === 'en'
      ? 'Search terms or shortcuts (PIT, G2, FR, KER, BE, MaxDD, L1/L2, SHA-256)...'
      : 'Tìm theo thuật ngữ hoặc viết tắt (PIT, G2, FR, KER, BE, MaxDD, L1/L2, SHA-256)...';

  const emptyText =
    lang === 'zh'
      ? '未找到匹配的术语。'
      : lang === 'ko'
      ? '일치하는 용어를 찾을 수 없습니다.'
      : lang === 'en'
      ? 'No matching terms found.'
      : 'Không tìm thấy thuật ngữ phù hợp.';

  const tipText =
    lang === 'zh'
      ? '词典统一维护于单一数据源，随每次版本升级同步扩充。'
      : lang === 'ko'
      ? '용어 사전은 단일 데이터 소스에서 관리되며 버전 업그레이드마다 함께 갱신됩니다.'
      : lang === 'en'
      ? 'Maintained from a single structured glossary source and updated with every strategy release.'
      : 'Từ điển được quản lý tập trung tại một nguồn duy nhất và cập nhật đồng bộ theo từng phiên bản mới.';

  return (
    <div className="flex flex-col flex-1 min-h-0">
      {/* Search & Category Pills */}
      <div className={`${compact ? 'p-3' : 'p-3.5'} border-b border-slate-800 bg-slate-900/90 space-y-2.5 shrink-0`}>
        <div className="relative">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            placeholder={searchPlaceholder}
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-lg pl-9 pr-3 py-2 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-amber-500/60"
          />
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {GLOSSARY_CATEGORIES.map((cat) => {
            const count =
              cat.id === 'all'
                ? GLOSSARY_ENTRIES.length
                : GLOSSARY_ENTRIES.filter((e) => e.category === cat.id).length;
            const active = category === cat.id;
            return (
              <button
                key={cat.id}
                type="button"
                onClick={() => setCategory(cat.id)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border transition cursor-pointer ${
                  active
                    ? 'bg-amber-500/20 text-amber-300 border-amber-500/50'
                    : 'bg-slate-950 text-slate-400 border-slate-800 hover:text-slate-200 hover:border-slate-700'
                }`}
              >
                {cat.label[lang]} <span className="opacity-70 font-mono">({count})</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Entries Grid */}
      <div className="p-4 overflow-y-auto space-y-2.5 flex-1">
        {filtered.length === 0 ? (
          <div className="text-center py-8 text-slate-500 text-xs">{emptyText}</div>
        ) : (
          <div className={compact ? 'grid grid-cols-1 md:grid-cols-2 gap-2.5' : 'space-y-2.5'}>
            {filtered.map((item) => (
              <div
                key={item.id}
                className="p-3 bg-slate-950/60 border border-slate-800/80 rounded-xl hover:border-slate-700 transition"
              >
                <div className="flex items-start justify-between gap-2 mb-1">
                  <div className="flex items-center gap-1.5 text-amber-300 font-semibold text-xs leading-snug">
                    <BookOpen className="w-3.5 h-3.5 shrink-0 text-amber-400/80" />
                    <span>{item.term[lang]}</span>
                  </div>
                  <span className="px-1.5 py-0.5 rounded bg-slate-900 border border-slate-800 text-[10px] font-mono text-slate-400 shrink-0">
                    {item.version}
                  </span>
                </div>
                <p className="text-xs text-slate-300 leading-relaxed">{item.desc[lang]}</p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Footer note */}
      <div className="px-4 py-2.5 border-t border-slate-800 bg-slate-950/80 text-[11px] text-slate-400 flex items-center gap-2 shrink-0">
        <Lightbulb className="w-3.5 h-3.5 text-amber-400 shrink-0" />
        <span>{tipText}</span>
      </div>
    </div>
  );
};

export const GlossaryModal: React.FC<GlossaryModalProps> = ({ isOpen, onClose }) => {
  const { language } = useTranslation();
  const lang = pickLang(language);

  if (!isOpen) return null;

  const title =
    lang === 'zh'
      ? '帮助与指标术语词典'
      : lang === 'ko'
      ? '도움말 및 지표 용어 사전'
      : lang === 'en'
      ? 'Help & Indicator Glossary'
      : 'Trợ giúp & Từ điển Thuật ngữ';

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-3xl w-full max-h-[85vh] flex flex-col shadow-2xl overflow-hidden">
        <div className="p-4 border-b border-slate-800 flex items-center justify-between bg-slate-950">
          <div className="flex items-center gap-2">
            <HelpCircle className="w-5 h-5 text-amber-400" />
            <h2 className="text-base font-bold text-slate-100">{title}</h2>
            <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 border border-emerald-500/30 text-[10px] font-mono font-semibold text-emerald-300">
              v4.0.27 · {GLOSSARY_ENTRIES.length}
            </span>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
            aria-label="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <GlossaryBrowser />
      </div>
    </div>
  );
};
