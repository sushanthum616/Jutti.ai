/**
 * Labels, tones and formatters for the Reports page (Reports.dc.html renderVals). Saved
 * quantities stay exact decimal strings; a missing balance or threshold is never zero.
 */
import type { z } from 'zod';
import type { historySchema, lowStockSchema, wasteSchema } from '../reportApi';
import { inventoryQuantity } from '../../../utils/format';
import type { Restaurant } from '../../connection/api';
import type { Tone } from '../../orders/pageParts';

export type ReportRestaurant = Pick<
  Restaurant,
  'id' | 'name' | 'currency' | 'timezone'
>;
export type LowStock = z.infer<typeof lowStockSchema>;
export type StockRow = LowStock['ingredients'][number];
export type StockStatus = StockRow['status'];
export type History = z.infer<typeof historySchema>;
export type Movement = History['movements'][number];
export type Waste = z.infer<typeof wasteSchema>;
export type Reconciliation = History['reconciliation'];

export const STATUS_LABEL: Record<StockStatus, string> = {
  inactive: 'Inactive',
  unknown_stock: 'Stock not recorded',
  unconfigured: 'Threshold not configured',
  low_stock: 'Low stock',
  above_threshold: 'Above threshold',
};
export const STATUS_TONE: Record<StockStatus, Tone> = {
  inactive: 'info',
  unknown_stock: 'info',
  unconfigured: 'warn',
  low_stock: 'bad',
  above_threshold: 'good',
};
/** KPI filter tiles, in the design's order. */
export const KPI_ORDER: ReadonlyArray<StockStatus> = [
  'low_stock',
  'unconfigured',
  'unknown_stock',
  'inactive',
  'above_threshold',
];
export const KPI_HINT: Record<StockStatus, string> = {
  low_stock: 'At or below threshold',
  unconfigured: 'No threshold set',
  unknown_stock: 'No saved balance',
  inactive: 'Hidden from ordering',
  above_threshold: 'Above threshold',
};
export const REC_LABEL: Record<
  Reconciliation['status'],
  { label: string; tone: Tone }
> = {
  reconciled: { label: 'Reconciled', tone: 'good' },
  discrepancy: { label: 'Discrepancy', tone: 'bad' },
  uninitialized: { label: 'Ledger not started', tone: 'warn' },
  unknown_stock: { label: 'Stock not recorded', tone: 'info' },
};

/** "9.50 grams", or "Not recorded". */
export function savedQuantity(value: string | null, unit: string) {
  return value === null
    ? 'Not recorded'
    : `${inventoryQuantity(value)} ${unit}`;
}

/** "+10.00 grams" / "−0.50 grams" (design `signed`). */
export function signedQuantity(value: string, unit: string) {
  const negative = value.startsWith('-');
  const abs = negative ? value.slice(1) : value;
  const zero = /^0+\.0+$/.test(abs);
  return `${zero ? '' : negative ? '−' : '+'}${inventoryQuantity(abs)} ${unit}`;
}

/** "Jan 14, 4:30 PM" (bare) / "Jan 14, 4:30 PM PST" / full medium+long. */
export function when(
  value: string | null,
  timezone: string,
  style: 'bare' | 'short' | 'long',
) {
  if (value === null) return 'Not recorded';
  const opts: Intl.DateTimeFormatOptions =
    style === 'long'
      ? { timeZone: timezone, dateStyle: 'medium', timeStyle: 'long' }
      : {
          timeZone: timezone,
          month: 'short',
          day: 'numeric',
          hour: 'numeric',
          minute: '2-digit',
          ...(style === 'short' ? { timeZoneName: 'short' as const } : {}),
        };
  return new Intl.DateTimeFormat('en-US', opts).format(new Date(value));
}

export const KIND_META: Record<
  Movement['kind'],
  { label: string; tone: Tone; icon: string }
> = {
  opening: { label: 'Opening', tone: 'info', icon: 'M4 12h16M12 4v16' },
  receipt: {
    label: 'Receipt',
    tone: 'good',
    icon: 'M12 4v12M7 11l5 5 5-5M5 20h14',
  },
  adjustment: {
    label: 'Adjustment',
    tone: 'warn',
    icon: 'M4 8h10M18 8h2M4 16h4M12 16h8M14 6v4M8 14v4',
  },
  waste: {
    label: 'Waste',
    tone: 'bad',
    icon: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13',
  },
  order_consumption: {
    label: 'Order consumption',
    tone: 'ink',
    icon: 'M3 4h2l2.4 11h11l2-8H6.2',
  },
  reversal: {
    label: 'Reversal',
    tone: 'warn',
    icon: 'M9 14L4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3',
  },
};

const pad = (n: number) => String(n).padStart(2, '0');
const isoDay = (d: Date) =>
  `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

/** Design default for the waste dates: "Last week" (Monday to Sunday before this week). */
export function lastWeek(today = new Date()) {
  const t = new Date(today);
  t.setHours(0, 0, 0, 0);
  const monday = new Date(t);
  monday.setDate(t.getDate() - ((t.getDay() + 6) % 7));
  const start = new Date(monday);
  start.setDate(monday.getDate() - 7);
  const end = new Date(monday);
  end.setDate(monday.getDate() - 1);
  return { start: isoDay(start), end: isoDay(end), compare: 'none' as const };
}
