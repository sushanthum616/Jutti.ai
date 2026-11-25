/**
 * View model for the JUTTI.AI dashboard. Both routes render the same <DashboardView>:
 *   /dashboard/demo  -> demoModel(getDashboard fixture)
 *   /dashboard/live  -> the live page builds KPIs from getSalesSummary only.
 * Pure functions, no React, so the mapping can be unit tested.
 */
import type { ChipTone } from '../../jutti';
import type { DateRangeValue } from '../../jutti/app';
import {
  addDays,
  dayCount,
  isoToKey,
  keyToIso,
  toKey,
} from '../../jutti/app/dateRange';
import type { Dashboard, Period } from '../../types/contracts';
import { currency } from '../../utils/format';

export interface KpiItem {
  label: string;
  value: string;
  source?: string;
  delta?: string;
  tone?: ChipTone;
  /** Sparkline path on the design's 72x22 viewBox. */
  spark?: string;
  /** Empty-state chip ("Needs POS" in the design): value renders as a grey dash. */
  empty?: string;
}

export interface SalesPoint {
  /** ISO date. */
  date: string;
  value: number;
  previous?: number;
}

export type AlertSeverity = 'Critical' | 'Important' | 'Info';

export interface AlertItem {
  id: number;
  item: string;
  msg: string;
  severity: AlertSeverity;
  when: string;
  href: string;
}

export interface ShareRow {
  name: string;
  /** Formatted money. */
  value: string;
  /** 0-100. */
  share: number;
}

export const SEVERITY_TONE: Record<AlertSeverity, ChipTone> = {
  Critical: 'bad',
  Important: 'warn',
  Info: 'info',
};

const SPARK_W = { from: 2, to: 70 };
const SPARK_H = { top: 4, bottom: 18 };

/** Sparkline path ("M2 18 L13 16 …") for a series on the KPI tile's 72x22 viewBox. */
export function sparkPath(values: ReadonlyArray<number>): string | undefined {
  if (values.length < 2) return undefined;
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  const step = (SPARK_W.to - SPARK_W.from) / (values.length - 1);
  return values
    .map((v, i) => {
      const x = SPARK_W.from + i * step;
      const y =
        SPARK_H.bottom - ((v - lo) / span) * (SPARK_H.bottom - SPARK_H.top);
      return `${i === 0 ? 'M' : 'L'}${round1(x)} ${round1(y)}`;
    })
    .join(' ');
}

const round1 = (n: number) => Math.round(n * 10) / 10;

type Metric = Dashboard['metrics'][number];
type Trend = Dashboard['trend'][number];

/** Which trend column draws each fixture metric's sparkline. */
const SPARK_SOURCE: Record<string, keyof Omit<Trend, 'date'> | undefined> = {
  'Total revenue': 'revenue',
  'Total orders': 'orders',
  'Operating profit': 'profit',
};

const signed = (m: Metric) => `${m.direction === 'up' ? '+' : '−'}${m.change}`;

export function demoKpis(data: Dashboard): KpiItem[] {
  return data.metrics.map((m) => {
    const column = SPARK_SOURCE[m.label];
    return {
      label: m.label,
      value: m.value,
      source: 'Sample',
      delta: signed(m),
      tone: m.positive ? 'good' : 'bad',
      spark: column ? sparkPath(data.trend.map((t) => t[column])) : undefined,
    };
  });
}

export function demoAlerts(data: Dashboard): AlertItem[] {
  return data.alerts.map((a) => ({
    id: a.id,
    item: a.title,
    msg: a.detail,
    severity: a.severity === 'warning' ? 'Important' : 'Info',
    when: 'Sample insight',
    href: a.href,
  }));
}

export function demoChannels(data: Dashboard): ShareRow[] {
  return data.channels.map((c) => ({
    name: c.name,
    value: currency(c.revenue),
    share: c.value,
  }));
}

export type SalesMetric = 'revenue' | 'orders';

export function demoSeries(data: Dashboard, metric: SalesMetric): SalesPoint[] {
  return data.trend.map((t) =>
    metric === 'revenue'
      ? { date: t.date, value: t.revenue, previous: t.previous }
      : { date: t.date, value: t.orders },
  );
}

/** "Total revenue up 8.1%" from a fixture metric. */
export const metricSentence = (m: Metric) =>
  `${m.label} ${m.direction} ${m.change}`;

export const assistantHref = (question: string) =>
  `/assistant?question=${encodeURIComponent(question)}`;

/* ------------------------------------------------ Demo period <-> picker */

/** Days covered by each fixture period. */
const PERIOD_DAYS: Record<Period, number> = { '7d': 7, '30d': 30 };

/** The picker shows the period as "Last 7 days" / "Last 30 days" ending today. */
export function periodRange(period: Period, today: Date): DateRangeValue {
  const start = toKey(addDays(today, 1 - PERIOD_DAYS[period]));
  return {
    start: keyToIso(start),
    end: keyToIso(toKey(today)),
    compare: 'prev',
  };
}

/** Sample data only has 7- and 30-day snapshots: up to a week shows 7d, longer 30d. */
export function rangePeriod(value: DateRangeValue): Period {
  const s = isoToKey(value.start);
  const e = isoToKey(value.end);
  if (s === null || e === null) return '7d';
  return dayCount(s, e) <= PERIOD_DAYS['7d'] ? '7d' : '30d';
}

/* ------------------------------------------------------------ Chart axis */

export type ValueKind = 'money' | 'count';
const GRID_LINES = 4;
const NICE_STEPS = [1, 2, 2.5, 5, 10];

function niceStep(raw: number): number {
  const magnitude = 10 ** Math.floor(Math.log10(raw || 1));
  const unit = NICE_STEPS.find((s) => s * magnitude >= raw) ?? 10;
  return unit * magnitude;
}

/** Axis bounds: baseline below the smallest value (like the design's $8k), 3 steps up. */
export function axisRange(values: ReadonlyArray<number>) {
  const max = Math.max(...values, 1);
  const min = Math.min(...values, max);
  const floor = Math.max(0, min * 0.7);
  let step = niceStep((max * 1.05 - floor) / (GRID_LINES - 1));
  let lo = Math.floor(floor / step) * step;
  while (lo + step * (GRID_LINES - 1) < max * 1.02) {
    step = niceStep(step * 1.2);
    lo = Math.floor(floor / step) * step;
  }
  return { lo, step, hi: lo + step * (GRID_LINES - 1) };
}

export function axisLabel(v: number, kind: ValueKind): string {
  if (kind === 'count') return Math.round(v).toLocaleString('en-US');
  if (v >= 1000) return `$${Number((v / 1000).toFixed(1))}k`;
  return `$${Math.round(v)}`;
}
