import { useCallback } from 'react';
import { Link } from 'react-router-dom';
import { SyncChip } from '../../jutti';
import {
  BriefingSlab,
  Icon,
  ICONS,
  KpiGrid,
  NotificationBell,
  PageHeader,
  Panel,
  PhoneHeader,
  PhoneHeaderButton,
  Pill,
  PillRow,
  SlabHighlight,
} from '../../jutti/app';
import { usePeriod } from '../../app/period';
import { isDemo } from '../../services/apiClient';
import { useResource } from '../../hooks/useResource';
import { exportCsv, shortDate } from '../../utils/format';
import type { Finance, Period } from '../../types/contracts';
import { getFinance } from './api';
import { FinanceTrend } from './FinanceTrend';
import {
  PageEmpty,
  PageError,
  PageLoading,
  PageToast,
  SegGroup,
} from './PageKit';
import { useFlash } from './useFlash';
import './page-kit.css';
import './finance.css';

const DOWNLOAD = 'M12 4v11M7 10l5 5 5-5M5 20h14';
const ARROW = 'M7 17L17 7M9 7h8v8';
const CSV_NAME = 'jutti-profit-and-loss.csv';
/** Expense mix uses the design's ink ramp, not the API's legacy colours. */
const EXPENSE_INK = ['#111114', '#55565C', '#8E8E96', '#C3C3C9'];
const PERIODS: ReadonlyArray<{ value: Period; label: string }> = [
  { value: '7d', label: 'Last 7 days' },
  { value: '30d', label: 'Last 30 days' },
];

const money = (v: number) => '$' + Math.round(v).toLocaleString('en-US');

function statementLines(d: Finance) {
  return [
    ['Revenue', Number(d.revenue)],
    ['Food cost', Number(d.food_cost)],
    ['Gross profit', Number(d.gross_profit)],
    ['Operating expenses', Number(d.operating_expenses)],
    ['Operating profit', Number(d.operating_profit)],
  ] as const;
}

function exportStatement(d: Finance) {
  exportCsv(
    CSV_NAME,
    ['Category', 'Amount USD'],
    statementLines(d).map(([label, value]) => [label, value]),
  );
}

const metric = (d: Finance, label: string) =>
  d.metrics.find((m) => m.label === label);
const signed = (m: Finance['metrics'][number]) =>
  `${m.direction === 'up' ? '+' : '−'}${m.change}`;

function FinanceSlab({ d, periodText }: { d: Finance; periodText: string }) {
  const op = metric(d, 'Operating profit');
  const margin = metric(d, 'Operating margin');
  const top = [...d.expenses].sort(
    (a, b) => Number(b.amount) - Number(a.amount),
  )[0];
  return (
    <BriefingSlab
      ariaLabel="Profit briefing"
      className="jt-fn-slab"
      eyebrow={`Profit & loss · ${periodText}`}
      title={
        <>
          You kept {money(Number(d.operating_profit))}
          {op ? `, ${op.direction === 'up' ? 'up' : 'down'} ${op.change}` : ''}.
          {margin ? (
            <>
              {' '}
              Operating margin is <SlabHighlight>{margin.value}.</SlabHighlight>
            </>
          ) : null}
        </>
      }
      body="Revenue, food cost and operating expenses come from your finance summary. Operating profit is what stays after all three."
      actions={
        top ? (
          <div className="jt-pk-slab-module">
            <div className="jt-pk-slab-module__top">
              <span className="jt-pk-slab-module__eyebrow">
                Biggest expense
              </span>
              <span className="jt-pk-pill jt-pk-pill--info">{top.share}%</span>
            </div>
            <span className="jt-pk-slab-module__title">
              {top.category} is {top.share}% of operating expenses
            </span>
            <span className="jt-pk-slab-module__body">
              {money(Number(top.amount))} · {top.description}
            </span>
            <div className="jt-pk-row">
              <span className="jt-pk-chip jt-pk-chip--dark">
                {isDemo ? 'Sample data' : 'Expenses · API'}
              </span>
            </div>
          </div>
        ) : undefined
      }
    />
  );
}

function FinanceKpis({ d, period }: { d: Finance; period: Period }) {
  return (
    <KpiGrid>
      {d.metrics.map((m, i) => (
        <div
          key={m.label}
          className={`jt-kpi mg jt-kpi--${m.positive ? 'good' : 'bad'}`}
          style={{ animationDelay: `${0.35 + i * 0.06}s` }}
        >
          <div className="jt-kpi__top">
            <span className="jt-kpi__label">{m.label}</span>
          </div>
          <div className="jt-kpi__value">{m.value}</div>
          <div className="jt-kpi__bottom">
            <span className="jt-kpi__delta" title={m.description}>
              {signed(m)}
            </span>
            <span className="jt-fn-vs">
              vs prior {period === '30d' ? '30' : '7'} days
            </span>
          </div>
        </div>
      ))}
    </KpiGrid>
  );
}

function Statement({ d, periodText }: { d: Finance; periodText: string }) {
  const revenue = Number(d.revenue) || 1;
  return (
    <section
      className="jt-panel mg jt-pk-dense jt-fn-statement"
      aria-label="Profit statement"
    >
      <div className="jt-fn-head">
        <h2 className="jt-fn-h2">The path to profit</h2>
        <span className="jt-fn-sub">USD · {periodText}</span>
      </div>
      <div className="jt-fn-lines">
        {statementLines(d).map(([label, v], i) => {
          const kind = i === 4 ? 'total' : i % 2 ? 'cost' : 'sub';
          const share = (v / revenue) * 100;
          return (
            <div key={label} className={`jt-fn-line jt-fn-line--${kind}`}>
              <div className="jt-fn-line__row">
                <span className="jt-fn-line__label">{label}</span>
                <span className="jt-fn-line__nums">
                  <span className="jt-fn-line__pct">{share.toFixed(1)}%</span>
                  <span className="jt-fn-line__value">
                    {kind === 'cost' ? '− ' : ''}
                    {money(v)}
                  </span>
                </span>
              </div>
              <div className="jt-fn-line__track">
                <div
                  className="jt-fn-line__bar"
                  style={{
                    width: `${Math.max(0, Math.min(100, share)).toFixed(1)}%`,
                    animationDelay: `${(0.9 + i * 0.08).toFixed(2)}s`,
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function Expenses({ d }: { d: Finance }) {
  const total = d.expenses.reduce((a, e) => a + Number(e.amount), 0);
  const rows = d.expenses.map((e, i) => ({
    ...e,
    ink: EXPENSE_INK[i % EXPENSE_INK.length],
    amountText: money(Number(e.amount)),
    dateText: shortDate(e.date),
  }));
  return (
    <Panel
      title="Where operating expenses go"
      ariaLabel="Operating expenses"
      actions={<span>{money(total)} total</span>}
      className="jt-pk-dense jt-fn-expenses"
      delay={0.8}
    >
      <div aria-hidden="true" className="jt-fn-mix">
        {rows.map((e, i) => (
          <span
            key={e.id}
            style={{
              width: `${e.share}%`,
              background: e.ink,
              animationDelay: `${(1 + i * 0.08).toFixed(2)}s`,
            }}
          />
        ))}
      </div>
      <div
        className="jt-only-desk jt-fn-scroll"
        role="region"
        aria-label="Profit and loss details"
        tabIndex={0}
      >
        <div
          role="table"
          aria-label="Operating expenses"
          className="jt-fn-exp-table"
        >
          <div role="row" className="jt-fn-exp-grid jt-fn-thead">
            <span role="columnheader">Category</span>
            <span role="columnheader">Period end</span>
            <span role="columnheader" className="jt-fn-r">
              Amount
            </span>
            <span role="columnheader">Share</span>
          </div>
          {rows.map((e) => (
            <div key={e.id} role="row" className="jt-fn-exp-grid jt-fn-exp-row">
              <span role="cell" className="jt-fn-exp-cat">
                <span className="jt-fn-swatch" style={{ background: e.ink }} />
                <span className="jt-fn-exp-cat__text">
                  <span className="jt-fn-strong">{e.category}</span>
                  <span className="jt-fn-small">{e.description}</span>
                </span>
              </span>
              <span role="cell" className="jt-fn-ink2">
                {e.dateText}
              </span>
              <span role="cell" className="jt-fn-r jt-fn-mono jt-fn-semibold">
                {e.amountText}
              </span>
              <span role="cell" className="jt-fn-share">
                <span className="jt-fn-share__track">
                  <span style={{ width: `${e.share}%` }} />
                </span>
                <span className="jt-fn-share__text">{e.share}%</span>
              </span>
            </div>
          ))}
        </div>
      </div>
      <div
        className="jt-only-phone jt-fn-list"
        role="list"
        aria-label="Operating expenses"
      >
        {rows.map((e) => (
          <div key={e.id} role="listitem" className="jt-fn-exp-item">
            <span
              className="jt-fn-swatch jt-fn-swatch--top"
              style={{ background: e.ink }}
            />
            <span className="jt-fn-exp-item__text">
              <span className="jt-fn-exp-item__top">
                <span className="jt-fn-exp-item__cat">{e.category}</span>
                <span className="jt-fn-exp-item__share">{e.share}%</span>
              </span>
              <span className="jt-fn-exp-item__amount">
                {e.amountText} <span>· to {e.dateText}</span>
              </span>
              <span className="jt-fn-small">{e.description}</span>
            </span>
          </div>
        ))}
      </div>
      <div className="jt-fn-foot">
        <div className="jt-pk-row">
          <span className="jt-pk-chip">
            {isDemo ? 'Sample data' : 'Finance summary · API'}
          </span>
        </div>
        <Link to="/menu" className="jt-pk-btn jt-pk-btn--small-glass">
          Explore menu profitability
          <Icon d={ARROW} size={14} strokeWidth={2} />
        </Link>
      </div>
    </Panel>
  );
}

function KnowYourNumbers() {
  return (
    <section
      className="jt-pk-card mg jt-fn-know"
      aria-label="Know your numbers"
    >
      <Icon
        d="M12 11v6M12 7.5v.5M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z"
        size={18}
        strokeWidth={1.9}
      />
      <p>
        <strong>Know your numbers.</strong> Gross profit = revenue − food cost.
        Operating profit = gross profit − operating expenses. Menu contribution
        margin leaves out labor and overhead. All calculations belong to the
        backend.
      </p>
    </section>
  );
}

export default function FinancePage() {
  const [period, setPeriod] = usePeriod();
  const loader = useCallback(
    (signal: AbortSignal) => getFinance(period, signal),
    [period],
  );
  const { data, loading, error, retry } = useResource(loader);
  const [toast, flash] = useFlash();
  const periodText = period === '30d' ? 'last 30 days' : 'last 7 days';
  const empty = !!data && data.trend.length === 0 && Number(data.revenue) === 0;
  const doExport = () => {
    if (!data) return;
    exportStatement(data);
    flash(`Downloaded ${CSV_NAME}`);
  };
  const syncText = isDemo
    ? 'Demo data · sample finances'
    : 'Finance summary from your API';

  return (
    <>
      <PageHeader
        left={
          <>
            <SegGroup
              label="Period"
              round
              options={PERIODS}
              value={period}
              onChange={setPeriod}
            />
            <SyncChip>{syncText}</SyncChip>
          </>
        }
        right={
          <>
            <NotificationBell />
            <button
              type="button"
              className="jt-pk-btn jt-pk-btn--gloss jt-pk-btn--header"
              disabled={!data}
              onClick={doExport}
            >
              <Icon d={DOWNLOAD} size={15} strokeWidth={2} />
              Export statement
            </button>
          </>
        }
      />
      <PhoneHeader
        title="Profit & loss"
        actions={
          <>
            <PhoneHeaderButton
              label="Export statement"
              disabled={!data}
              onClick={doExport}
            >
              <Icon d={DOWNLOAD} size={18} strokeWidth={1.9} />
            </PhoneHeaderButton>
            <NotificationBell variant="phone" />
          </>
        }
      />
      <PillRow label="Period" className="jt-only-phone">
        {PERIODS.map((p) => (
          <Pill
            key={p.value}
            pressed={p.value === period}
            onClick={() => setPeriod(p.value)}
          >
            {p.label}
          </Pill>
        ))}
        <span className="jt-fn-phone-sync">
          <span className="jt-fn-phone-sync__dot" aria-hidden="true" />
          {syncText}
        </span>
      </PillRow>
      {loading ? (
        <PageLoading
          title="Profit & loss"
          text="Reading your profit and loss…"
        />
      ) : null}
      {error ? (
        <PageError
          title="We couldn’t load your profit & loss"
          body="The finance summary couldn’t be read. Your books are unchanged. Try again, or check your connections."
          detail={error}
          onRetry={retry}
        />
      ) : null}
      {empty ? (
        <PageEmpty
          title="No numbers for this period yet"
          body="Connect QuickBooks and your POS. JUTTI.AI needs both to show what you earn and what you keep."
          ctaLabel="Connect QuickBooks"
          icon={ICONS.pnl}
        />
      ) : null}
      {data && !empty ? (
        <>
          <FinanceSlab d={data} periodText={periodText} />
          <FinanceKpis d={data} period={period} />
          <div className="jt-fn-pair">
            <FinanceTrend trend={data.trend} />
            <Statement d={data} periodText={periodText} />
          </div>
          <Expenses d={data} />
          <KnowYourNumbers />
        </>
      ) : null}
      <PageToast message={toast} />
    </>
  );
}
