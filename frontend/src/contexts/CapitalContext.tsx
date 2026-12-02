import React, { createContext, useContext, useMemo, useState } from 'react';

export type CapitalTier = 10000 | 50000;

export const BASE_CAPITAL_USD = 10000;

const STORAGE_KEY = 'peakpulse_capital_tier_usd';

interface CapitalContextValue {
  capitalUsd: CapitalTier;
  setCapitalUsd: (tier: CapitalTier) => void;
  scaleFactor: number;
  isScaledReference: boolean;
  /** Convert an equity value stored on the $10,000 base (or legacy 100-NAV) to the selected tier. */
  scaleEquityFromBase: (equity: number, initialBase?: number) => number;
  /** Convert a USD PnL stored on the $10,000 base to the selected tier. */
  scaleUsdFromBase: (usdOn10k: number) => number;
  /** Compute projected equity in USD from a net return % on the selected tier. */
  equityFromReturnPct: (returnPct: number) => number;
  /** Compute projected PnL in USD from a net return % on the selected tier. */
  pnlFromReturnPct: (returnPct: number) => number;
  formatUsd: (amount: number, opts?: { signed?: boolean; decimals?: number }) => string;
  tierLabel: string;
}

const CapitalContext = createContext<CapitalContextValue | null>(null);

function loadInitialTier(): CapitalTier {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw === '50000') return 50000;
  } catch {
    // ignore storage errors
  }
  return 10000;
}

export function formatUsdValue(
  amount: number,
  opts?: { signed?: boolean; decimals?: number }
): string {
  const decimals = opts?.decimals ?? 2;
  const signed = opts?.signed ?? false;
  const safe = Number.isFinite(amount) ? amount : 0;
  const absFormatted = Math.abs(safe).toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  if (safe < 0) return `-$${absFormatted}`;
  if (signed && safe > 0) return `+$${absFormatted}`;
  return `$${absFormatted}`;
}

export const CapitalProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [capitalUsd, setCapitalUsdState] = useState<CapitalTier>(loadInitialTier);

  const setCapitalUsd = (tier: CapitalTier) => {
    setCapitalUsdState(tier);
    try {
      window.localStorage.setItem(STORAGE_KEY, String(tier));
    } catch {
      // ignore storage errors
    }
  };

  const value = useMemo<CapitalContextValue>(() => {
    const scaleFactor = capitalUsd / BASE_CAPITAL_USD;
    return {
      capitalUsd,
      setCapitalUsd,
      scaleFactor,
      isScaledReference: capitalUsd !== BASE_CAPITAL_USD,
      scaleEquityFromBase: (equity: number, initialBase?: number) => {
        const safe = Number.isFinite(equity) ? equity : BASE_CAPITAL_USD;
        const base =
          initialBase && initialBase > 0
            ? initialBase
            : safe < 500
              ? 100
              : BASE_CAPITAL_USD;
        return (safe / base) * capitalUsd;
      },
      scaleUsdFromBase: (usdOn10k: number) => {
        const safe = Number.isFinite(usdOn10k) ? usdOn10k : 0;
        return safe * scaleFactor;
      },
      equityFromReturnPct: (returnPct: number) => {
        const safe = Number.isFinite(returnPct) ? returnPct : 0;
        return capitalUsd * (1 + safe / 100);
      },
      pnlFromReturnPct: (returnPct: number) => {
        const safe = Number.isFinite(returnPct) ? returnPct : 0;
        return capitalUsd * (safe / 100);
      },
      formatUsd: formatUsdValue,
      tierLabel: capitalUsd === 50000 ? '$50k' : '$10k',
    };
  }, [capitalUsd]);

  return <CapitalContext.Provider value={value}>{children}</CapitalContext.Provider>;
};

export function useCapital(): CapitalContextValue {
  const ctx = useContext(CapitalContext);
  if (!ctx) {
    return {
      capitalUsd: 10000,
      setCapitalUsd: () => {},
      scaleFactor: 1,
      isScaledReference: false,
      scaleEquityFromBase: (eq: number, base?: number) =>
        ((Number.isFinite(eq) ? eq : 10000) / (base && base > 0 ? base : eq < 500 ? 100 : 10000)) *
        10000,
      scaleUsdFromBase: (v: number) => (Number.isFinite(v) ? v : 0),
      equityFromReturnPct: (pct: number) => 10000 * (1 + (Number.isFinite(pct) ? pct : 0) / 100),
      pnlFromReturnPct: (pct: number) => 10000 * ((Number.isFinite(pct) ? pct : 0) / 100),
      formatUsd: formatUsdValue,
      tierLabel: '$10k',
    };
  }
  return ctx;
}
