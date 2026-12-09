/**
 * One view, two sources. The demo page (fixtures: channel, dish names, totals) and the live
 * page (saved backend orders: status + timestamps + recorder only) both map their records to
 * `OrderRow`. Fields a source cannot provide stay `null`, and the view hides what is missing
 * instead of inventing it.
 */
import type { Order } from '../../types/contracts';
import type { OrderReconciliationSummary } from '../../types/phaseAContracts';
import type { SavedOrder } from './liveApi';
import type { Tone } from './pageParts';

export type OrderStatus = 'open' | 'completed' | 'cancelled';
export type Channel = 'Dine-in' | 'Takeaway' | 'Delivery';
export const CHANNELS: ReadonlyArray<Channel> = [
  'Dine-in',
  'Takeaway',
  'Delivery',
];

export interface OrderLine {
  name: string;
  quantity: number;
}

export interface OrderRow {
  /** Stable key + what the detail sheet is opened with. */
  key: string;
  /** Visible order code ("RP-1048", "#7"). */
  code: string;
  status: OrderStatus;
  placedAt: string;
  completedAt: string | null;
  /** null = not recorded; undefined = source has no recorder field. */
  recordedBy: number | null | undefined;
  channel: Channel | null;
  lines: OrderLine[] | null;
  total: number | null;
  /** Optional Phase A financial reconciliation + inventory effect status. */
  reconciliation?: OrderReconciliationSummary | null;
}

export const STATUS_META: Record<OrderStatus, { label: string; tone: Tone }> = {
  open: { label: 'Open', tone: 'ink' },
  completed: { label: 'Completed', tone: 'good' },
  cancelled: { label: 'Cancelled', tone: 'bad' },
};

const DEMO_STATUS: Record<Order['status'], OrderStatus> = {
  Preparing: 'open',
  Completed: 'completed',
  Cancelled: 'cancelled',
};

export function fromDemoOrder(o: Order): OrderRow {
  return {
    key: o.id,
    code: o.id,
    status: DEMO_STATUS[o.status],
    placedAt: o.placed_at,
    completedAt: null,
    recordedBy: undefined,
    channel: o.channel,
    lines: o.items,
    total: Number(o.total),
  };
}

export function fromSavedOrder(o: SavedOrder): OrderRow {
  return {
    key: String(o.id),
    code: `#${o.id}`,
    status: o.status,
    placedAt: o.created_at,
    completedAt: o.completed_at,
    recordedBy: o.recorded_by_user_id,
    channel: null,
    lines: null,
    total: null,
  };
}

export type ChannelFilter = 'all' | Channel;
export type StatusFilter = 'all' | OrderStatus;

export interface OrderFilters {
  query: string;
  channel: ChannelFilter;
  status: StatusFilter;
}

export const EMPTY_FILTERS: OrderFilters = {
  query: '',
  channel: 'all',
  status: 'all',
};

export function filterOrders(
  rows: ReadonlyArray<OrderRow>,
  f: OrderFilters,
): OrderRow[] {
  const needle = f.query.trim().toLowerCase();
  return rows.filter(
    (o) =>
      (f.channel === 'all' || o.channel === f.channel) &&
      (f.status === 'all' || o.status === f.status) &&
      (!needle ||
        o.code.toLowerCase().includes(needle) ||
        (o.lines ?? []).some((l) => l.name.toLowerCase().includes(needle))),
  );
}

export const PER_PAGE = 8;

export function paginate<T>(rows: ReadonlyArray<T>, page: number) {
  const pageCount = Math.max(1, Math.ceil(rows.length / PER_PAGE));
  const current = Math.min(page, pageCount - 1);
  const start = current * PER_PAGE;
  return {
    page: current,
    pageCount,
    visible: rows.slice(start, start + PER_PAGE),
    rangeText: rows.length
      ? `${start + 1}–${Math.min(start + PER_PAGE, rows.length)} of ${rows.length} orders`
      : '0 orders',
  };
}

export const money = (v: number) => `$${v.toFixed(2)}`;

export const itemCount = (lines: ReadonlyArray<OrderLine>) => {
  const n = lines.reduce((s, l) => s + l.quantity, 0);
  return `${n} ${n === 1 ? 'item' : 'items'}`;
};

export const itemsText = (lines: ReadonlyArray<OrderLine>) =>
  lines.map((l) => `${l.quantity} × ${l.name}`).join(', ');

/** Timestamps in the restaurant's timezone ("Today, 6:12 PM", "Jan 14, 4:30 PM"). */
export function timeFormatters(timezone: string, now = new Date()) {
  const fmt = (opts: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat('en-US', { timeZone: timezone, ...opts });
  const key = fmt({ year: 'numeric', month: '2-digit', day: '2-digit' });
  const year = fmt({ year: 'numeric' });
  const short = fmt({ month: 'short', day: 'numeric' });
  const long = fmt({ month: 'short', day: 'numeric', year: 'numeric' });
  const clockFmt = fmt({ hour: 'numeric', minute: '2-digit' });
  const full = fmt({ dateStyle: 'medium', timeStyle: 'long' });
  const today = key.format(now);
  const yesterday = key.format(new Date(now.getTime() - 864e5));
  const day = (iso: string) => {
    const d = new Date(iso);
    const k = key.format(d);
    if (k === today) return 'Today';
    if (k === yesterday) return 'Yesterday';
    return year.format(d) === year.format(now)
      ? short.format(d)
      : long.format(d);
  };
  const clock = (iso: string) => clockFmt.format(new Date(iso));
  return {
    day,
    clock,
    placed: (iso: string) => `${day(iso)}, ${clock(iso)}`,
    full: (iso: string) => full.format(new Date(iso)),
  };
}

/** "Sep 17 – Sep 22" span of the rows (KPI hint), or the single day. */
export function spanText(rows: ReadonlyArray<OrderRow>, timezone: string) {
  if (!rows.length) return 'No orders';
  const times = rows.map((r) => new Date(r.placedAt).getTime());
  const f = new Intl.DateTimeFormat('en-US', {
    timeZone: timezone,
    month: 'short',
    day: 'numeric',
  });
  const a = f.format(Math.min(...times));
  const b = f.format(Math.max(...times));
  return a === b ? a : `${a} – ${b}`;
}

export interface OrderKpi {
  label: string;
  value: string;
  hint: string;
}

export function orderKpis(
  rows: ReadonlyArray<OrderRow>,
  span: string,
): OrderKpi[] {
  const count = (s: OrderStatus) => rows.filter((o) => o.status === s).length;
  const done = rows.filter((o) => o.status === 'completed');
  const hasTotals = rows.length > 0 && rows.every((o) => o.total !== null);
  const sum = done.reduce((s, o) => s + (o.total ?? 0), 0);
  const kpis: OrderKpi[] = [
    { label: 'Orders', value: String(rows.length), hint: span },
    {
      label: 'Completed',
      value: String(done.length),
      hint: hasTotals ? `${money(sum)} in sales` : 'Totals not in this view',
    },
    { label: 'Open', value: String(count('open')), hint: 'In the kitchen now' },
    {
      label: 'Cancelled',
      value: String(count('cancelled')),
      hint: 'Not charged',
    },
  ];
  if (hasTotals)
    kpis.push({
      label: 'Avg order',
      value: money(done.length ? sum / done.length : 0),
      hint: 'Completed only',
    });
  return kpis;
}

export interface ChannelMix {
  label: Channel;
  count: string;
  revenue: string;
  share: string;
}

export function channelMix(rows: ReadonlyArray<OrderRow>): ChannelMix[] {
  const done = rows.filter((o) => o.status === 'completed');
  const sum = done.reduce((s, o) => s + (o.total ?? 0), 0);
  return CHANNELS.map((c) => {
    const list = done.filter((o) => o.channel === c);
    const rev = list.reduce((s, o) => s + (o.total ?? 0), 0);
    return {
      label: c,
      count: `${list.length} ${list.length === 1 ? 'order' : 'orders'}`,
      revenue: `$${Math.round(rev).toLocaleString('en-US')}`,
      share: `${(sum ? (rev / sum) * 100 : 0).toFixed(1)}%`,
    };
  });
}

/** Delivery cancellations vs the other channels (the Analyst insight), from the rows. */
export function deliveryInsight(rows: ReadonlyArray<OrderRow>) {
  const deliv = rows.filter((o) => o.channel === 'Delivery');
  const cancelled = deliv.filter((o) => o.status === 'cancelled').length;
  const others = rows.filter((o) => o.channel && o.channel !== 'Delivery');
  const otherCancelled = others.filter((o) => o.status === 'cancelled').length;
  const deliveryRate = deliv.length ? cancelled / deliv.length : 0;
  const otherRate = others.length ? otherCancelled / others.length : 0;
  if (!cancelled || deliveryRate <= otherRate) return null;
  return {
    stat: `${cancelled} of ${deliv.length} cancelled`,
    title: 'Delivery cancels more than other channels',
    body: `${cancelled} of ${deliv.length} delivery orders were cancelled in this period, against ${otherCancelled} of ${others.length} for dine-in and takeaway. Check the delivery app’s prep-time setting before Friday dinner.`,
  };
}
