import { useMemo, useState } from 'react';
import {
  addDays,
  buildMonth,
  dayCount,
  isoToKey,
  keyToIso,
  monthOffset,
  pickDay,
  presetDefs,
  presetMatches,
  rangeText,
  startOfDay,
  toKey,
  type DraftRange,
  type Preset,
} from '../../jutti/app/dateRange';
import {
  summaryPeriodSchema,
  type SummaryPeriod,
} from '../dashboard/summaryApi';

export const MAX_DAYS = 366;

/** Today's calendar date in the restaurant's timezone, as a local Date (for the grid). */
export function todayIn(timeZone: string, now = new Date()): Date {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(now);
  const get = (t: string) => Number(parts.find((p) => p.type === t)?.value);
  return new Date(get('year'), get('month') - 1, get('day'));
}

const dayWord = (n: number) => `${n} ${n === 1 ? 'day' : 'days'}`;

/**
 * Usage dates (Consumption.dc.html): the shared "Sales dates" picker logic from
 * jutti/app/dateRange.ts, without the compare control and with the 366-day rule shown in
 * the picker. Calendar dates are the restaurant's; both ends are included. Nothing is
 * requested until "Load usage" (draft vs applied).
 */
export function useUsageRange({
  value,
  onApply,
  timeZone,
}: {
  value: SummaryPeriod | null;
  onApply: (period: SummaryPeriod) => void;
  timeZone: string;
}) {
  const today = useMemo(() => todayIn(timeZone), [timeZone]);
  const presets = useMemo<Preset[]>(() => {
    const t = startOfDay(today);
    return [
      ...presetDefs(today),
      { label: 'Last 12 months', s: toKey(addDays(t, -364)), e: toKey(t) },
    ];
  }, [today]);
  const applied = useMemo<DraftRange>(() => {
    const s = value ? isoToKey(value.start_date) : null;
    const e = value ? isoToKey(value.end_date) : null;
    if (s !== null && e !== null) return { s, e };
    const week = presets[2];
    return { s: week.s, e: week.e };
  }, [value, presets]);
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<DraftRange>(applied);
  const [offset, setOffset] = useState(0);
  const [applyError, setApplyError] = useState('');

  const end = draft.e ?? draft.s;
  const days = dayCount(draft.s, end);
  const error =
    days > MAX_DAYS
      ? `That range is ${days} days. Choose ${MAX_DAYS} days or fewer.`
      : applyError;
  const openPicker = () => {
    setDraft(applied);
    setOffset(monthOffset(applied.e ?? applied.s, today));
    setApplyError('');
    setOpen(true);
  };
  return {
    open,
    openPicker,
    close: () => setOpen(false),
    toggle: () => (open ? setOpen(false) : openPicker()),
    label: value ? rangeText(applied.s, applied.e!, today) : 'Choose dates',
    days: value ? dayWord(dayCount(applied.s, applied.e!)) : '',
    presets: presets.map((p) => ({
      label: p.label,
      pressed: presetMatches(draft, p),
      pick: () => {
        setDraft({ s: p.s, e: p.e });
        setOffset(monthOffset(p.e, today));
        setApplyError('');
      },
    })),
    month: buildMonth(offset, draft, today),
    pick: (key: number) => {
      setDraft((d) => pickDay(d, key));
      setApplyError('');
    },
    prevMonth: () =>
      setOffset((o) => (buildMonth(o, draft, today).canPrev ? o - 1 : o)),
    nextMonth: () =>
      setOffset((o) => (buildMonth(o, draft, today).canNext ? o + 1 : o)),
    draftText:
      draft.e === null
        ? 'Pick an end date (or load a single day)'
        : `${keyToIso(draft.s)} → ${keyToIso(end)} · ${dayWord(days)}`,
    error,
    applyOff: !!error,
    apply: () => {
      const result = summaryPeriodSchema.safeParse({
        start_date: keyToIso(draft.s),
        end_date: keyToIso(end),
      });
      if (!result.success) {
        setApplyError(
          result.error.issues[0]?.message ?? 'Check the reporting dates.',
        );
        return;
      }
      setOpen(false);
      onApply(result.data);
    },
  };
}

export type UsageRangeState = ReturnType<typeof useUsageRange>;
