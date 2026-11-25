/**
 * The landing product "video" is a clock: vt = seconds into a 13 s loop.
 * Every moving value of the demo is derived from vt (Landing.dc.html `video()`),
 * so this is a pure function: same vt in, same frame out.
 * All numbers are illustrative sample content from the design, not live data.
 */
export const VIDEO_LENGTH = 13;
/** Reduced motion: freeze on the finished frame, paused. */
export const VIDEO_STILL = 9.5;
const CARDS_OUT = 12.4;
export const QUESTION = 'What should I reorder before Friday?';

const clamp = (x: number) => Math.max(0, Math.min(1, x));

export const CHAPTERS: ReadonlyArray<readonly [number, string]> = [
  [0, 'Ask'],
  [1.6, 'Check stock'],
  [3.6, 'Build order'],
  [6.2, 'Approve'],
];

export type StockRow = {
  day: string;
  used: string;
  left: string;
  barWidth: number;
  low: boolean;
  grown: boolean;
  added: boolean;
};
export type OrderRow = {
  name: string;
  unit: string;
  qty: number;
  days: { l: string; lit: boolean }[];
};
export type KeyItem = { name: string; qty: string; width: number };
export type Chapter = {
  n: string;
  label: string;
  start: number;
  active: boolean;
  progress: number;
};

export type VideoFrame = {
  cards: { a: boolean; b: boolean; c: boolean; d: boolean };
  typed: string;
  caretBlinking: boolean;
  status: string;
  statusVisible: boolean;
  relayHopping: boolean;
  stock: StockRow[];
  order: OrderRow[];
  keyItems: KeyItem[];
  sent: boolean;
  pressing: boolean;
  toast: boolean;
  cursorOn: boolean;
  cursorMoved: boolean;
  chapters: Chapter[];
};

function stockRows(vt: number): StockRow[] {
  const rows: ReadonlyArray<readonly [string, number, string]> = [
    ['Wednesday · today', 27, '12 lb used'],
    ['Thursday', 15, '12 lb used'],
    ['Friday · next delivery', 4, '11 lb used'],
  ];
  return rows.map(([day, lb, used], i) => {
    const grown = vt >= 2.0 + i * 0.25 && vt < CARDS_OUT;
    const low = i === 2;
    return {
      day,
      used,
      low,
      grown,
      left: grown ? `${lb} lb` : '',
      barWidth: grown ? Math.max(14, Math.round((lb / 30) * 100)) : 0,
      added: low && vt >= 8.4 && vt < CARDS_OUT,
    };
  });
}

function orderRows(vt: number): OrderRow[] {
  const rows: ReadonlyArray<readonly [string, string, number, number]> = [
    ['Chicken thigh', '1 lb', 4, 120],
    ['Romaine', '1 head', 3, 24],
    ['Fryer oil', '1 jug', 2, 3],
  ];
  return rows.map(([name, unit, covered, target], i) => ({
    name,
    unit,
    qty: Math.round(target * clamp((vt - 4.4 - i * 0.3) / 1.0)),
    days: ['W', 'T', 'F', 'S'].map((l, j) => ({
      l,
      lit: j < covered && vt >= 4.2 + i * 0.3 + j * 0.2 && vt < CARDS_OUT,
    })),
  }));
}

function chapterList(vt: number): Chapter[] {
  const active = CHAPTERS.reduce((acc, c, i) => (vt >= c[0] ? i : acc), 0);
  return CHAPTERS.map(([start, label], i) => {
    const end = i < CHAPTERS.length - 1 ? CHAPTERS[i + 1][0] : VIDEO_LENGTH;
    const progress =
      i < active ? 1 : i === active ? clamp((vt - start) / (end - start)) : 0;
    return {
      n: `0${i + 1}`,
      label,
      start,
      active: i === active,
      progress,
    };
  });
}

export function videoFrame(vt: number): VideoFrame {
  const on = (a: number) => vt >= a && vt < CARDS_OUT;
  const typed = QUESTION.slice(
    0,
    Math.max(0, Math.min(QUESTION.length, Math.floor((vt - 0.6) * 28))),
  );
  const keyItems: ReadonlyArray<readonly [string, string, number]> = [
    ['Chicken thigh', '120 lb', 90],
    ['Romaine', '24 heads', 55],
    ['Fryer oil', '3 jugs', 30],
  ];
  return {
    cards: { a: on(0.3), b: on(1.6), c: on(3.6), d: on(6.2) },
    typed,
    caretBlinking: typed.length < QUESTION.length && vt < 3,
    status:
      vt < 3.2
        ? 'Inventory agent is checking stock…'
        : 'Checked 14 items across 3 locations',
    statusVisible: vt >= 1.6,
    relayHopping: vt < 3.2,
    stock: stockRows(vt),
    order: orderRows(vt),
    keyItems: keyItems.map(([name, qty, w], i) => ({
      name,
      qty,
      width: on(6.6 + i * 0.15) ? w : 0,
    })),
    sent: vt >= 8.0,
    pressing: vt >= 7.85 && vt < 8.05,
    toast: on(8.4),
    cursorOn: vt >= 6.8 && vt < 9.2,
    cursorMoved: vt >= 7.0,
    chapters: chapterList(vt),
  };
}
