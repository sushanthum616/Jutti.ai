/**
 * Date-range logic for the DaylightGlass "Sales dates" picker, ported from the design's
 * Component (key/fromKey/presetDefs/rangeText/dayCount/pickDay/rangeCal). Pure functions:
 * every one takes `today` so tests (and the hook) control the clock.
 *
 * Dates travel as integer keys y*10000 + m*100 + d (m is 0-based, like Date#getMonth) so
 * ranges compare with < and >. The public API of the picker uses ISO "YYYY-MM-DD" strings.
 */

export type DayKey = number;
export type CompareMode = 'prev' | 'year' | 'none';

export interface DateRangeValue {
  /** ISO date, inclusive. */
  start: string;
  /** ISO date, inclusive. */
  end: string;
  compare: CompareMode;
}

/** A draft while picking: `e` is null after the first click. */
export interface DraftRange {
  s: DayKey;
  e: DayKey | null;
}

export interface Preset {
  label: string;
  s: DayKey;
  e: DayKey;
}

export const COMPARE_OPTIONS: ReadonlyArray<{
  id: CompareMode;
  label: string;
}> = [
  { id: 'prev', label: 'Previous period' },
  { id: 'year', label: 'Last year' },
  { id: 'none', label: 'None' },
];

export const COMPARE_TEXT: Record<CompareMode, string> = {
  prev: 'vs previous period',
  year: 'vs last year',
  none: '',
};

/** How far back the calendar can page, in months (design: minOff = -12). */
export const MIN_MONTH_OFFSET = -12;

export const WEEKDAY_HEADS = [
  'Mo',
  'Tu',
  'We',
  'Th',
  'Fr',
  'Sa',
  'Su',
] as const;

export function toKey(d: Date): DayKey {
  return d.getFullYear() * 10000 + d.getMonth() * 100 + d.getDate();
}

export function fromKey(k: DayKey): Date {
  return new Date(Math.floor(k / 10000), Math.floor(k / 100) % 100, k % 100);
}

export function startOfDay(d: Date): Date {
  const t = new Date(d);
  t.setHours(0, 0, 0, 0);
  return t;
}

export function addDays(d: Date, n: number): Date {
  const x = new Date(d);
  x.setDate(x.getDate() + n);
  return x;
}

const pad = (n: number) => String(n).padStart(2, '0');

export function keyToIso(k: DayKey): string {
  const d = fromKey(k);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** Parse "YYYY-MM-DD" (local date). Returns null for anything else. */
export function isoToKey(iso: string): DayKey | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) return null;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  if (d.getMonth() !== Number(m[2]) - 1) return null;
  return toKey(d);
}

/** Monday of the week containing `d` (weeks start on Monday). */
export function mondayOf(d: Date): Date {
  return addDays(d, -((d.getDay() + 6) % 7));
}

export function presetDefs(today: Date): Preset[] {
  const t = startOfDay(today);
  const mon = mondayOf(t);
  const y = t.getFullYear();
  const m = t.getMonth();
  const defs: Array<[string, Date, Date]> = [
    ['Today', t, t],
    ['Yesterday', addDays(t, -1), addDays(t, -1)],
    ['This week', mon, t],
    ['Last week', addDays(mon, -7), addDays(mon, -1)],
    ['Last 7 days', addDays(t, -6), t],
    ['This month', new Date(y, m, 1), t],
    ['Last month', new Date(y, m - 1, 1), new Date(y, m, 0)],
    ['Last 30 days', addDays(t, -29), t],
  ];
  return defs.map(([label, s, e]) => ({ label, s: toKey(s), e: toKey(e) }));
}

/** Months between today's month and the month of `k` (0 = this month, -1 = last). */
export function monthOffset(k: DayKey, today: Date): number {
  const t = startOfDay(today);
  return (
    (Math.floor(k / 10000) - t.getFullYear()) * 12 +
    ((Math.floor(k / 100) % 100) - t.getMonth())
  );
}

/** "Nov 24 – Nov 30", or with years when the range leaves the current year. */
export function rangeText(s: DayKey, e: DayKey, today: Date): string {
  const ty = startOfDay(today).getFullYear();
  const ys = Math.floor(s / 10000);
  const ye = Math.floor(e / 10000);
  const f = (k: DayKey, withYr: boolean) =>
    fromKey(k).toLocaleDateString(
      'en-US',
      withYr
        ? { month: 'short', day: 'numeric', year: 'numeric' }
        : { month: 'short', day: 'numeric' },
    );
  const withYear = ys !== ty || ye !== ty;
  return s === e
    ? f(s, withYear)
    : f(s, withYear && ys !== ye) + ' – ' + f(e, withYear);
}

export function dayCount(s: DayKey, e: DayKey): number {
  return Math.round((fromKey(e).getTime() - fromKey(s).getTime()) / 864e5) + 1;
}

/** First click starts a range; a later day ends it; an earlier day restarts it. */
export function pickDay(draft: DraftRange | null, k: DayKey): DraftRange {
  if (!draft || draft.e !== null || k < draft.s) return { s: k, e: null };
  return { s: draft.s, e: k };
}

/** "Nov 24 – Nov 30 · 7 days", or the prompt while the end is still open. */
export function draftText(draft: DraftRange, today: Date): string {
  if (draft.e === null) return 'Pick an end date';
  const n = dayCount(draft.s, draft.e);
  return `${rangeText(draft.s, draft.e, today)} · ${n} ${n === 1 ? 'day' : 'days'}`;
}

export function presetMatches(draft: DraftRange, p: Preset): boolean {
  return draft.s === p.s && (draft.e ?? draft.s) === p.e;
}

export type CellBand = 'start' | 'end' | 'mid' | null;

export interface CalendarDay {
  key: DayKey;
  label: string;
  future: boolean;
  today: boolean;
  /** Start or end of the range: the white circle. */
  edge: boolean;
  band: CellBand;
  pressed: boolean;
  aria: string;
}

export interface CalendarMonth {
  label: string;
  /** Empty cells before day 1 (Monday-first weeks). */
  lead: number;
  days: CalendarDay[];
  canPrev: boolean;
  canNext: boolean;
}

/** The month grid `offset` months from today's month, with the draft range painted on. */
export function buildMonth(
  offset: number,
  draft: DraftRange,
  today: Date,
): CalendarMonth {
  const t = startOfDay(today);
  const tk = toKey(t);
  const view = new Date(t.getFullYear(), t.getMonth() + offset, 1);
  const y = view.getFullYear();
  const m = view.getMonth();
  const lead = (view.getDay() + 6) % 7;
  const count = new Date(y, m + 1, 0).getDate();
  const { s, e } = draft;
  const banded = e !== null && e !== s;
  const days: CalendarDay[] = [];
  for (let d = 1; d <= count; d++) {
    const k = y * 10000 + m * 100 + d;
    const future = k > tk;
    const isS = k === s;
    const isE = k === e;
    const mid = banded && e !== null && k > s && k < e;
    const band: CellBand =
      isS && banded ? 'start' : isE && banded ? 'end' : mid ? 'mid' : null;
    days.push({
      key: k,
      label: String(d),
      future,
      today: k === tk,
      edge: isS || isE,
      band,
      pressed: isS || isE || mid,
      aria:
        fromKey(k).toLocaleDateString('en-US', {
          weekday: 'long',
          month: 'long',
          day: 'numeric',
        }) + (future ? ', no sales yet' : ''),
    });
  }
  return {
    label: view.toLocaleDateString('en-US', { month: 'long', year: 'numeric' }),
    lead,
    days,
    canPrev: offset > MIN_MONTH_OFFSET,
    canNext: offset < 0,
  };
}

/** The picker's starting value: "This week", compared with the previous period. */
export function defaultRange(today: Date): DateRangeValue {
  const week = presetDefs(today)[2];
  return { start: keyToIso(week.s), end: keyToIso(week.e), compare: 'prev' };
}
