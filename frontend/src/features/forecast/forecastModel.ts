/**
 * Presentation helpers for the Forecast page (Forecast.dc.html renderVals): verdicts, KPI
 * values and the line-chart geometry. Missing values break the lines and are shaded as
 * gaps; nothing is ever drawn as zero.
 */
import type { z } from 'zod';
import type { takeawaySchema } from './schema';

export type Takeaway = z.infer<typeof takeawaySchema>;
export type SeriesRow = Takeaway['series'][number];
export type ItemScores = Takeaway['test']['by_item'][number];
export type Verdict = {
  label: 'Model better' | 'Baseline better' | 'Not scored';
  tone: 'good' | 'info' | 'warn';
};

export const n2 = (v: number | null | undefined) =>
  v == null ? 'Unavailable' : v.toFixed(2);

const asDate = (s: string) => new Date(`${s}T12:00:00`);
export const shortDay = (s: string) =>
  asDate(s).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
export const niceDay = (s: string) =>
  asDate(s).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
export const weekDay = (s: string) =>
  asDate(s).toLocaleDateString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
  });

export function verdict(sc: ItemScores | undefined): Verdict {
  if (!sc?.model || !sc.baseline) return { label: 'Not scored', tone: 'warn' };
  return sc.model.mae_units < sc.baseline.mae_units
    ? { label: 'Model better', tone: 'good' }
    : { label: 'Baseline better', tone: 'info' };
}

/** "3 of 5 items beat baseline" for the Analyst next-step card. */
export function beatCount(d: Takeaway) {
  const scored = d.test.by_item.filter((x) => x.model && x.baseline);
  const better = scored.filter(
    (x) => x.model!.mae_units < x.baseline!.mae_units,
  ).length;
  return { better, scored: scored.length };
}

export const SERIES_KEYS = [
  'quantity_observed',
  'model_prediction',
  'baseline_prediction',
] as const;
export type SeriesKey = (typeof SERIES_KEYS)[number];
export const SERIES_COLOR: Record<SeriesKey, string> = {
  quantity_observed: '#111114',
  model_prediction: '#A8601C',
  baseline_prediction: '#76716A',
};

export interface ChartBox {
  W: number;
  X0: number;
  X1: number;
  Y0: number;
  Y1: number;
  /** How many date labels along the x axis. */
  labels: number;
  /** Grid label y offset. */
  labelDy: number;
}
/** Desktop viewBox 640x240, phone 340x216 (design `phoneChart`). */
export const DESK_BOX: ChartBox = {
  W: 640,
  X0: 44,
  X1: 622,
  Y0: 210,
  Y1: 18,
  labels: 5,
  labelDy: 3,
};
export const PHONE_BOX: ChartBox = {
  W: 340,
  X0: 30,
  X1: 332,
  Y0: 184,
  Y1: 12,
  labels: 3,
  labelDy: 3.5,
};

export function chartTop(rows: ReadonlyArray<SeriesRow>) {
  const vals = rows
    .flatMap((r) => SERIES_KEYS.map((k) => r[k]))
    .filter((v): v is number => v != null);
  return Math.max(10, Math.ceil(Math.max(...vals, 1) / 10) * 10);
}

export function chartGeometry(rows: ReadonlyArray<SeriesRow>, box: ChartBox) {
  const { X0, X1, Y0, Y1 } = box;
  const n = rows.length;
  const top = chartTop(rows);
  const step = n > 1 ? (X1 - X0) / (n - 1) : X1 - X0;
  const xs = (i: number) => (n > 1 ? X0 + i * step : (X0 + X1) / 2);
  const ys = (v: number) => Y0 - (v / top) * (Y0 - Y1);
  const path = (key: SeriesKey) => {
    let p = '';
    let pen = false;
    rows.forEach((r, i) => {
      const v = r[key];
      if (v == null) {
        pen = false;
        return;
      }
      p += `${pen ? ' L' : p ? ' M' : 'M'}${xs(i).toFixed(1)} ${ys(v).toFixed(1)}`;
      pen = true;
    });
    return p || 'M0 0';
  };
  const grid = [0, 1, 2, 3].map((k) => {
    const v = (top * k) / 3;
    const y = ys(v);
    return { y, ty: y + box.labelDy, label: String(Math.round(v)) };
  });
  const last = n - 1;
  const idx = Array.from(
    new Set(
      Array.from({ length: box.labels }, (_, k) =>
        Math.round((last * k) / Math.max(1, box.labels - 1)),
      ),
    ),
  );
  const xlabels = idx.map((i, k) => ({
    x: xs(i),
    label: shortDay(rows[i].date),
    anchor: (idx.length === 1
      ? 'middle'
      : k === 0
        ? 'start'
        : k === idx.length - 1
          ? 'end'
          : 'middle') as 'start' | 'middle' | 'end',
  }));
  const gaps = rows
    .map((r, i) => ({
      x: xs(i) - step / 2,
      w: r.quantity_observed == null || r.model_prediction == null ? step : 0,
    }))
    .filter((g) => g.w > 0);
  const cols = rows.map((_, i) => ({ x: xs(i) - step / 2, w: step }));
  return {
    top,
    xs,
    ys,
    paths: {
      obs: path('quantity_observed'),
      model: path('model_prediction'),
      base: path('baseline_prediction'),
    },
    grid,
    xlabels,
    gaps,
    cols,
  };
}
