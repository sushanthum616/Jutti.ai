import type { CSSProperties } from 'react';
import { axisLabel, axisRange, type SalesPoint, type ValueKind } from './model';

/*
 * DaylightGlass "Net sales" chart: one 640x230 SVG with four gridlines (y 200 → 32),
 * rounded black bars for this period and a dashed line for the previous period.
 * The design hard-codes 7 bars; here the same geometry is computed for any series.
 */
const VIEW_W = 640;
const VIEW_H = 230;
const GRID_LEFT = 30;
const GRID_RIGHT = 620;
const BASE_Y = 200;
const TOP_Y = 32;
const FIRST_X = 40;
const LAST_X = 580;
const BAR_W = 36;
const BAR_RADIUS = 10;
const GRID_LINES = 4;
const PILL_H = 26;
const PILL_GAP = 35.6; // design: pill top sits 35.6 above the bar it labels
const MAX_DAY_LABELS = 10;
const WEEKDAY_LETTERS = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];

function pointLabel(v: number, kind: ValueKind): string {
  return kind === 'count'
    ? Math.round(v).toLocaleString('en-US')
    : `$${Math.round(v).toLocaleString('en-US')}`;
}

const parseDay = (iso: string) => new Date(`${iso}T12:00:00Z`);

function dayLabel(iso: string, count: number): string {
  const d = parseDay(iso);
  if (count <= 7) return WEEKDAY_LETTERS[d.getUTCDay()];
  return d.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  });
}

interface SalesChartProps {
  points: ReadonlyArray<SalesPoint>;
  kind: ValueKind;
  /** Accessible description of what the bars show. */
  label: string;
}

export function SalesChart({ points, kind, label }: SalesChartProps) {
  if (points.length === 0) return null;
  const all = points.flatMap((p) =>
    p.previous === undefined ? [p.value] : [p.value, p.previous],
  );
  const { lo, hi, step } = axisRange(all);
  const y = (v: number) =>
    BASE_Y - ((Math.max(v, lo) - lo) / (hi - lo)) * (BASE_Y - TOP_Y);
  const n = points.length;
  const gap = n > 1 ? (LAST_X - FIRST_X) / (n - 1) : 0;
  const x = (i: number) => (n > 1 ? FIRST_X + i * gap : VIEW_W / 2);
  const barW = n > 1 ? Math.min(BAR_W, gap * 0.6) : BAR_W;
  const radius = Math.min(BAR_RADIUS, barW / 2);
  const labelEvery = Math.ceil(n / MAX_DAY_LABELS);
  const peak = points.reduce(
    (best, p, i) => (p.value > points[best].value ? i : best),
    0,
  );
  const peakText = `Peak ${pointLabel(points[peak].value, kind)}`;
  const pillW = 24 + peakText.length * 6.6;
  const pillX = Math.min(
    Math.max(x(peak) - pillW / 2, GRID_LEFT),
    GRID_RIGHT - pillW,
  );
  const pillY = Math.max(2, y(points[peak].value) - PILL_GAP);
  const hasPrevious = points.every((p) => p.previous !== undefined);
  const previousPath = hasPrevious
    ? points
        .map((p, i) => `${i === 0 ? 'M' : 'L'}${x(i)} ${y(p.previous ?? 0)}`)
        .join(' ')
    : null;

  return (
    <svg
      className="jt-dash-chart"
      viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
      role="img"
      aria-label={label}
    >
      <g stroke="rgba(17,17,20,.08)" strokeWidth="1">
        {Array.from({ length: GRID_LINES }, (_, i) => {
          const gy = BASE_Y - (i * (BASE_Y - TOP_Y)) / (GRID_LINES - 1);
          return (
            <line key={i} x1={GRID_LEFT} y1={gy} x2={GRID_RIGHT} y2={gy} />
          );
        })}
      </g>
      <g className="jt-dash-chart__axis">
        {Array.from({ length: GRID_LINES }, (_, i) => {
          const gy = BASE_Y - (i * (BASE_Y - TOP_Y)) / (GRID_LINES - 1);
          return (
            <text key={i} x="0" y={gy + 3}>
              {axisLabel(lo + i * step, kind)}
            </text>
          );
        })}
      </g>
      <g className="jt-dash-chart__days">
        {points.map((p, i) =>
          i % labelEvery === 0 ? (
            <text key={p.date} x={x(i)} y="222" textAnchor="middle">
              {dayLabel(p.date, n)}
            </text>
          ) : null,
        )}
      </g>
      {points.map((p, i) => {
        const top = y(p.value);
        return (
          <rect
            key={p.date}
            className="jt-dash-chart__bar"
            x={x(i) - barW / 2}
            y={top}
            width={barW}
            height={BASE_Y - top}
            rx={radius}
            style={
              {
                transformOrigin: `${x(i)}px ${BASE_Y}px`,
                animationDelay: `${0.75 + Math.min(i, 12) * 0.08}s`,
              } as CSSProperties
            }
          />
        );
      })}
      {previousPath ? (
        <path className="jt-dash-chart__prev" d={previousPath} />
      ) : null}
      <g className="jt-dash-chart__pill">
        <rect
          x={pillX}
          y={pillY}
          width={pillW}
          height={PILL_H}
          rx={PILL_H / 2}
        />
        <text x={pillX + pillW / 2} y={pillY + 17} textAnchor="middle">
          {peakText}
        </text>
      </g>
    </svg>
  );
}
