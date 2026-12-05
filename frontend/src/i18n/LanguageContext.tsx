import React, { createContext, useContext, useState, useLayoutEffect, useRef, type ReactNode } from 'react';
import { translations, type Language, type TranslationKey } from './translations';

export type { Language, TranslationKey } from './translations';

export interface LanguageOption {
  code: Language;
  label: string;
  nativeLabel: string;
  flag: string;
}

export const LANGUAGES: LanguageOption[] = [
  { code: 'vi', label: 'Tiếng Việt', nativeLabel: 'Tiếng Việt', flag: '🇻🇳' },
  { code: 'en', label: 'English', nativeLabel: 'English', flag: '🇬🇧' },
  { code: 'zh', label: 'Chinese', nativeLabel: '简体中文', flag: '🇨🇳' },
  { code: 'ko', label: 'Korean', nativeLabel: '한국어', flag: '🇰🇷' },
];

interface LanguageContextType {
  language: Language;
  setLanguage: (lang: Language) => void;
  toggleLanguage: () => void;
  t: (key: TranslationKey | (string & {}), fallback?: string) => string;
}

const LanguageContext = createContext<LanguageContextType | undefined>(undefined);

const STORAGE_KEY = 'dao_vang_app_language';

function readLanguage(): Language {
  const saved = localStorage.getItem(STORAGE_KEY);
  if (saved === 'zh-CN') return 'zh';
  return saved === 'en' || saved === 'zh' || saved === 'ko' ? saved : 'vi';
}

export const LanguageProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [language, setLanguageState] = useState(readLanguage);
  const localizer = useRef<typeof import('./domLocalizer') | null>(null);

  const setLanguage = (lang: Language) => {
    setLanguageState(lang);
    localStorage.setItem(STORAGE_KEY, lang);
  };

  const toggleLanguage = () => {
    const order: Language[] = ['vi', 'en', 'zh', 'ko'];
    const currentIndex = order.indexOf(language);
    const nextIndex = (currentIndex + 1) % order.length;
    setLanguage(order[nextIndex]);
  };

  useLayoutEffect(() => {
    document.documentElement.lang = language === 'zh' ? 'zh-CN' : language;
    if (language === 'vi') {
      localizer.current?.applyDomLocalization(document.body, language);
      return;
    }
    if (localizer.current) return localizer.current.observeDomLocalization(language);

    let stop: (() => void) | undefined;
    let cancelled = false;
    void import('./domLocalizer').then(module => {
      if (cancelled) return;
      localizer.current = module;
      stop = module.observeDomLocalization(language);
    });
    return () => {
      cancelled = true;
      stop?.();
    };
  }, [language]);

  const t = (key: TranslationKey | (string & {}), fallback?: string): string => {
    const langDict = (translations[language] || translations.vi) as Record<string, string>;
    if (Object.hasOwn(langDict, key)) {
      return langDict[key];
    }
    const viDict = translations.vi as Record<string, string>;
    if (Object.hasOwn(viDict, key)) {
      return viDict[key];
    }
    const enDict = translations.en as Record<string, string>;
    if (Object.hasOwn(enDict, key)) {
      return enDict[key];
    }
    return fallback ?? key;
  };

  return (
    <LanguageContext.Provider value={{ language, setLanguage, toggleLanguage, t }}>
      {children}
    </LanguageContext.Provider>
  );
};

export const useTranslation = () => {
  const context = useContext(LanguageContext);
  if (!context) {
    throw new Error('useTranslation must be used within a LanguageProvider');
  }
  return context;
};
