import { useTranslation } from '../i18n/LanguageContext';
import { formatSystemDateTime, parseSystemDate } from '../utils/time';

export function SnapshotTime({ value }: { value?: string | null }) {
  const { t } = useTranslation();
  const date = parseSystemDate(value);
  return (
    <span className="text-[11px] font-mono text-slate-400">
      {t('snapshot_time')} · {date ? (
        <time dateTime={date.toISOString()}>
          {formatSystemDateTime(value)} UTC+7
        </time>
      ) : '—'}
    </span>
  );
}
