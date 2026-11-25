import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { SegmentedControl } from '../../jutti';
import {
  Icon,
  KpiGrid,
  KpiTile,
  Panel,
  StackedList,
  StackedRow,
} from '../../jutti/app';
import { AskForm } from './AskForm';
import { AskPanel } from './AskPanel';
import { SalesChart } from './SalesChart';
import {
  SEVERITY_TONE,
  type AlertItem,
  type KpiItem,
  type SalesPoint,
  type ShareRow,
  type ValueKind,
} from './model';
import './dashboard.css';

/*
 * The one JUTTI.AI dashboard view (DaylightGlass main + aside). /dashboard/demo and
 * /dashboard/live both render it; they differ only in the data they pass in.
 */

const BOX_PATH = 'M3 7l9-4 9 4-9 4zM3 7v10l9 4 9-4V7M12 11v10';
const PENCIL_PATH = 'M4 20h4L19 9l-4-4L4 16zM14 6l4 4';
const PLUS_PATH = 'M12 5v14M5 12h14';

/* ------------------------------------------------------------------ KPIs */

export function DashboardKpis({ items }: { items: ReadonlyArray<KpiItem> }) {
  return (
    <KpiGrid>
      {items.map((k, i) => (
        <article key={k.label} className="jt-dash-kpi" aria-label={k.label}>
          <KpiTile
            label={k.label}
            source={k.source}
            delay={0.35 + i * 0.06}
            tone={k.tone}
            spark={k.spark}
            delta={k.empty ? undefined : k.delta}
            value={
              k.empty ? <span className="jt-dash-kpi__dash">—</span> : k.value
            }
            note={
              k.empty ? (
                <span className="jt-dash-kpi__need">{k.empty}</span>
              ) : undefined
            }
          />
        </article>
      ))}
    </KpiGrid>
  );
}

/* ----------------------------------------------------------- Sales panel */

export interface SalesPanelProps {
  title: string;
  /** Weekly / Monthly tabs (the page's period state). */
  period?: {
    value: '7d' | '30d';
    onChange: (value: '7d' | '30d') => void;
  };
  /** Revenue / Orders switch (old chart metric control). */
  metric?: {
    value: 'revenue' | 'orders';
    onChange: (value: 'revenue' | 'orders') => void;
  };
  legend?: { current: string; previous?: string };
  points?: ReadonlyArray<SalesPoint>;
  kind?: ValueKind;
  chartLabel?: string;
  /** Shown instead of the chart when there is no daily series. */
  empty?: ReactNode;
  /** Question sent to /assistant when the ask field is left empty. */
  askQuestion: string;
}

const PERIOD_TABS = [
  { value: '7d', label: 'Weekly' },
  { value: '30d', label: 'Monthly' },
] as const;

const METRIC_OPTIONS = [
  { value: 'revenue', label: 'Revenue' },
  { value: 'orders', label: 'Orders' },
] as const;

export function SalesPanel({
  title,
  period,
  metric,
  legend,
  points,
  kind = 'money',
  chartLabel = title,
  empty,
  askQuestion,
}: SalesPanelProps) {
  const hasChart = points && points.length > 0;
  return (
    <section className="jt-dash-sales mg" aria-label={title} id="sales-chart">
      {period || metric ? (
        <div className="jt-dash-sales__bar">
          {period ? (
            <div
              role="tablist"
              aria-label="Chart period"
              className="jt-dash-tabs"
            >
              {PERIOD_TABS.map((t) => (
                <button
                  key={t.value}
                  type="button"
                  role="tab"
                  aria-selected={period.value === t.value}
                  className="jt-dash-tab"
                  onClick={() => period.onChange(t.value)}
                >
                  {t.label}
                </button>
              ))}
            </div>
          ) : (
            <span />
          )}
          {metric ? (
            <SegmentedControl
              label="Chart metric"
              size="sm"
              options={METRIC_OPTIONS}
              value={metric.value}
              onChange={metric.onChange}
            />
          ) : null}
        </div>
      ) : null}
      <div className="jt-dash-sales__head">
        <h2 className="jt-dash-sales__title">{title}</h2>
        {legend && hasChart ? (
          <div className="jt-dash-legend">
            <span className="jt-dash-legend__item">
              <span className="jt-dash-legend__bar" aria-hidden="true" />
              {legend.current}
            </span>
            {legend.previous ? (
              <span className="jt-dash-legend__item">
                <span className="jt-dash-legend__line" aria-hidden="true" />
                {legend.previous}
              </span>
            ) : null}
          </div>
        ) : null}
      </div>
      {hasChart ? (
        <SalesChart points={points} kind={kind} label={chartLabel} />
      ) : (
        <div className="jt-dash-sales__empty">{empty}</div>
      )}
      <div className="jt-dash-rule" aria-hidden="true" />
      <AskForm
        className="jt-dash-sales__ask"
        fieldClassName="jt-dash-sales__field"
        inputClassName="jt-dash-sales__input"
        label="Ask about this chart"
        placeholder="Ask about this chart…"
        fallbackQuestion={askQuestion}
        leading={<Icon d={PENCIL_PATH} size={18} strokeWidth={1.8} />}
      >
        <button type="submit" className="jt-dash-glass-btn">
          <Icon d={PLUS_PATH} size={16} strokeWidth={2.2} />
          Ask JUTTI.AI
        </button>
      </AskForm>
    </section>
  );
}

/* ---------------------------------------------------------- Stock alerts */

export function AlertsPanel({
  alerts,
  empty,
}: {
  alerts: ReadonlyArray<AlertItem>;
  empty?: ReactNode;
}) {
  return (
    <section className="jt-dash-alerts mg" aria-label="Stock alerts">
      <h2 className="jt-dash-alerts__title">Stock alerts</h2>
      {alerts.length === 0 ? empty : null}
      {alerts.map((a, i) => {
        const tone = SEVERITY_TONE[a.severity];
        return (
          <Link
            key={a.id}
            to={a.href}
            className={`jt-dash-alert jt-dash-alert--${tone}`}
            style={{ animationDelay: `${0.85 + i * 0.08}s` }}
          >
            <span className="jt-dash-alert__icon">
              <Icon d={BOX_PATH} size={15} strokeWidth={2} />
            </span>
            <span className="jt-dash-alert__text">
              <span className="jt-dash-alert__item">{a.item}</span>
              <span className="jt-dash-alert__msg">{a.msg}</span>
              <span className="jt-dash-alert__meta">
                <span className="jt-dash-alert__sev">{a.severity}</span>
                {a.when}
              </span>
            </span>
          </Link>
        );
      })}
      <Link to="/inventory/shortages" className="jt-dash-pill-link">
        View all alerts
      </Link>
    </section>
  );
}

/* ------------------------------------------------------------ Share table */

export interface SharePanelProps {
  title: string;
  note?: string;
  nameHeader: string;
  valueHeader: string;
  rows: ReadonlyArray<ShareRow>;
}

export function SharePanel({
  title,
  note,
  nameHeader,
  valueHeader,
  rows,
}: SharePanelProps) {
  return (
    <Panel
      title={title}
      ariaLabel={title}
      delay={0.8}
      className="jt-dash-share"
      actions={note ? <span>{note}</span> : undefined}
    >
      <div className="jt-only-desk jt-table-wrap">
        <table className="jt-table jt-dash-share__table">
          <thead>
            <tr>
              <th scope="col">{nameHeader}</th>
              <th scope="col" className="jt-dash-num">
                {valueHeader}
              </th>
              <th scope="col" className="jt-dash-num">
                Share
              </th>
              <th scope="col">Sales share</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.name}>
                <td className="jt-dash-share__name">{r.name}</td>
                <td className="jt-num">{r.value}</td>
                <td className="jt-num">{r.share}%</td>
                <td className="jt-dash-share__bar-cell">
                  <div className="jt-dash-share__track">
                    <div
                      className="jt-dash-share__fill"
                      style={{ width: `${r.share}%` }}
                    />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <StackedList label={title}>
        {rows.map((r) => (
          <StackedRow key={r.name}>
            <span className="jt-dash-stack__top">
              <span className="jt-dash-stack__name">{r.name}</span>
              <span className="jt-dash-stack__chip">Share {r.share}%</span>
            </span>
            <span className="jt-dash-stack__line">
              <span className="jt-dash-stack__value">{r.value}</span>
              <span className="jt-dash-stack__track">
                <span
                  className="jt-dash-stack__fill"
                  style={{ width: `${r.share}%` }}
                />
              </span>
              <span>{r.share}%</span>
            </span>
          </StackedRow>
        ))}
      </StackedList>
    </Panel>
  );
}

/* ---------------------------------------------------------------- Layout */

export interface DashboardViewProps {
  /** The glossy briefing slab (a <BriefingSlab>). */
  briefing: ReactNode;
  /** Loading / error state: replaces everything under the slab when set. */
  status?: ReactNode;
  kpis?: ReadonlyArray<KpiItem>;
  /** Extra line under the KPIs (status text, range details). */
  kpiNote?: ReactNode;
  sales?: SalesPanelProps;
  alerts?: { items: ReadonlyArray<AlertItem>; empty?: ReactNode };
  table?: SharePanelProps;
  footnote?: ReactNode;
  /** Show the design's sample exchange in the Ask panel (demo data only). */
  sampleChat: boolean;
}

export function DashboardView({
  briefing,
  status,
  kpis,
  kpiNote,
  sales,
  alerts,
  table,
  footnote,
  sampleChat,
}: DashboardViewProps) {
  return (
    <div className="jt-dash">
      <div className="jt-dash__main">
        {briefing}
        {status ?? (
          <>
            {kpis && kpis.length > 0 ? <DashboardKpis items={kpis} /> : null}
            {kpiNote}
            {sales || alerts ? (
              <div className="jt-dash__row">
                {sales ? <SalesPanel {...sales} /> : null}
                {alerts ? (
                  <AlertsPanel alerts={alerts.items} empty={alerts.empty} />
                ) : null}
              </div>
            ) : null}
            {table ? <SharePanel {...table} /> : null}
          </>
        )}
        {footnote ? <p className="jt-dash-footnote">{footnote}</p> : null}
      </div>
      <AskPanel sample={sampleChat} />
    </div>
  );
}
