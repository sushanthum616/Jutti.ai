import { useState } from 'react';
import type { Finance } from '../../types/contracts';
import { SegGroup } from './PageKit';

type Row = Finance['trend'][number];
type Metric = 'profit' | 'revenue';
type View = 'chart' | 'table';

const money = (v: number) => '$' + Math.round(v).toLocaleString('en-US');
const int = (v: number) => Math.round(v).toLocaleString('en-US');
/** API dates are calendar days ("2026-09-16"): format them in UTC so they never shift. */
const day = (iso: string, opts: Intl.DateTimeFormatOptions) =>
  new Date(`${iso.slice(0, 10)}T12:00:00Z`).toLocaleDateString('en-US', {
    ...opts,
    timeZone: 'UTC',
  });
const SHORT: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric' };
const LONG: Intl.DateTimeFormatOptions = {
  weekday: 'short',
  month: 'short',
  day: 'numeric',
};
const WEEKDAY_LETTER = 'SMTWTFS';

function niceTop(max: number) {
  const step = max > 12000 ? 5000 : max > 6000 ? 2000 : max > 2500 ? 1000 : 500;
  return Math.max(step, Math.ceil(max / step) * step);
}
const axisLabel = (v: number) =>
  '$' +
  (v >= 1000 ? (v / 1000).toFixed(v % 1000 ? 1 : 0) + 'k' : Math.round(v));

/** Bar chart of daily operating profit or revenue (with previous period line). */
function TrendChart({
  trend,
  metric,
}: {
  trend: ReadonlyArray<Row>;
  metric: Metric;
}) {
  const isRev = metric === 'revenue';
  const val = (r: Row) => Math.max(0, isRev ? r.revenue : r.profit);
  const max =
    Math.max(
      ...trend.map((r) => (isRev ? Math.max(r.revenue, r.previous) : val(r))),
    ) * 1.12;
  const top = niceTop(max);
  const Y = (v: number) => 200 - (v / top) * 180;
  const days = trend.length;
  const slot = 580 / days;
  const w = Math.min(36, slot * 0.62);
  const cx = (i: number) => 44 + slot * (i + 0.5);
  const best = trend.reduce((a, r) => (r.profit > a.profit ? r : a), trend[0]);
  const aria = `Bar chart of daily ${isRev ? 'revenue' : 'operating profit'}, ${days} days. Best day ${day(best.date, { weekday: 'long', month: 'short', day: 'numeric' })} with ${money(best.profit)} profit.`;
  const prevPath = trend
    .map(
      (r, i) =>
        `${i ? 'L' : 'M'}${cx(i).toFixed(1)} ${Y(r.previous).toFixed(1)}`,
    )
    .join(' ');
  return (
    <svg
      className="jt-fn-chart"
      viewBox="0 0 640 236"
      role="img"
      aria-label={aria}
    >
      <g stroke="rgba(17,17,20,.08)" strokeWidth="1">
        {[0, 1, 2, 3, 4].map((k) => (
          <line
            key={k}
            x1="44"
            y1={Y((top * k) / 4)}
            x2="624"
            y2={Y((top * k) / 4)}
          />
        ))}
      </g>
      <g fontFamily="JetBrains Mono, monospace" fontSize="10" fill="#55565C">
        {[0, 1, 2, 3, 4].map((k) => (
          <text key={k} x="0" y={Y((top * k) / 4) + 3}>
            {axisLabel((top * k) / 4)}
          </text>
        ))}
      </g>
      {trend.map((r, i) => {
        const date = new Date(`${r.date.slice(0, 10)}T12:00:00Z`);
        const label =
          days <= 7
            ? WEEKDAY_LETTER[date.getUTCDay()]
            : i % 5 === 4
              ? String(date.getUTCDate())
              : '';
        const x = cx(i);
        return (
          <g key={r.date}>
            <title>{`${day(r.date, LONG)}: revenue ${money(r.revenue)}, profit ${money(r.profit)}`}</title>
            <rect
              className="jt-fn-bar"
              x={x - w / 2}
              y={Y(val(r))}
              width={w}
              height={200 - Y(val(r))}
              rx={Math.min(10, w / 2.5)}
              fill="#111114"
              style={{
                transformOrigin: `${x}px 200px`,
                animationDelay: `${(0.75 + i * (days <= 7 ? 0.08 : 0.02)).toFixed(2)}s`,
              }}
            />
            <text
              x={x}
              y="222"
              textAnchor="middle"
              fontFamily="Inter, sans-serif"
              fontSize="11"
              fontWeight="700"
              fill="#55565C"
            >
              {label}
            </text>
          </g>
        );
      })}
      {isRev ? (
        <path
          className="jt-fn-prev"
          d={prevPath}
          fill="none"
          stroke="#76716A"
          strokeWidth="2"
          strokeDasharray="5 5"
        />
      ) : null}
    </svg>
  );
}

function TrendTable({ trend }: { trend: ReadonlyArray<Row> }) {
  return (
    <>
      <div
        className="jt-only-desk jt-fn-trend-scroll"
        role="region"
        aria-label="Trend data"
        tabIndex={0}
      >
        <div
          role="table"
          aria-label="Daily trend"
          className="jt-fn-trend-table"
        >
          <div role="row" className="jt-fn-trend-grid jt-fn-thead">
            <span role="columnheader">Date</span>
            <span role="columnheader" className="jt-fn-r">
              Revenue
            </span>
            <span role="columnheader" className="jt-fn-r">
              Previous
            </span>
            <span role="columnheader" className="jt-fn-r">
              Profit
            </span>
            <span role="columnheader" className="jt-fn-r">
              Orders
            </span>
          </div>
          {trend.map((r) => (
            <div
              key={r.date}
              role="row"
              className="jt-fn-trend-grid jt-fn-trend-row"
            >
              <span role="cell" className="jt-fn-strong">
                {day(r.date, LONG)}
              </span>
              <span role="cell" className="jt-fn-r jt-fn-mono">
                {money(r.revenue)}
              </span>
              <span role="cell" className="jt-fn-r jt-fn-mono jt-fn-muted">
                {money(r.previous)}
              </span>
              <span role="cell" className="jt-fn-r jt-fn-mono jt-fn-strong">
                {money(r.profit)}
              </span>
              <span role="cell" className="jt-fn-r jt-fn-mono">
                {int(r.orders)}
              </span>
            </div>
          ))}
        </div>
      </div>
      <div
        className="jt-only-phone jt-fn-list"
        role="list"
        aria-label="Daily trend"
      >
        {trend.map((r) => (
          <div key={r.date} role="listitem" className="jt-fn-trend-item">
            <span className="jt-fn-trend-item__top">
              <span className="jt-fn-trend-item__date">
                {day(r.date, LONG)}
              </span>
              <span className="jt-fn-trend-item__profit">
                {money(r.profit)}{' '}
                <span className="jt-fn-trend-item__unit">profit</span>
              </span>
            </span>
            <span className="jt-fn-trend-item__line">
              Rev {money(r.revenue)} · prev {money(r.previous)} ·{' '}
              {int(r.orders)} orders
            </span>
          </div>
        ))}
      </div>
    </>
  );
}

/** "Operating profit trend" panel: Chart/Table tabs, Profit/Revenue metric. */
export function FinanceTrend({ trend }: { trend: ReadonlyArray<Row> }) {
  const [view, setView] = useState<View>('chart');
  const [metric, setMetric] = useState<Metric>('profit');
  const isRev = metric === 'revenue';
  const first = trend[0];
  const last = trend[trend.length - 1];
  return (
    <section
      className="jt-panel mg jt-fn-trend"
      aria-label="Operating profit trend"
    >
      <div className="jt-fn-trend__controls">
        <SegGroup
          label="Trend view"
          role="tablist"
          look="tab"
          round
          options={[
            { value: 'chart', label: 'Chart' },
            { value: 'table', label: 'Table' },
          ]}
          value={view}
          onChange={setView}
        />
        <SegGroup
          label="Chart metric"
          look="tab"
          round
          options={[
            { value: 'profit', label: 'Profit' },
            { value: 'revenue', label: 'Revenue' },
          ]}
          value={metric}
          onChange={setMetric}
        />
      </div>
      <div className="jt-fn-trend__head">
        <div className="jt-fn-trend__title">
          <h2>{isRev ? 'Revenue' : 'Operating profit'}</h2>
          <span>
            {first && last
              ? `${day(first.date, SHORT)} – ${day(last.date, SHORT)}`
              : ''}
          </span>
        </div>
        <div className="jt-fn-legend">
          <span>
            <span className="jt-fn-legend__bar" />
            {isRev ? 'Revenue' : 'Operating profit'}
          </span>
          {isRev ? (
            <span>
              <span className="jt-fn-legend__line" />
              Previous period
            </span>
          ) : null}
        </div>
      </div>
      {trend.length === 0 ? (
        <p className="jt-fn-muted">No daily numbers for this period.</p>
      ) : view === 'chart' ? (
        <TrendChart trend={trend} metric={metric} />
      ) : (
        <TrendTable trend={trend} />
      )}
    </section>
  );
}
