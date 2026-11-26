import { useCallback, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { SyncChip } from '../../jutti';
import {
  BriefingSlab,
  DateRangePicker,
  Pill,
  PillRow,
  SlabButton,
  SlabHighlight,
  defaultRange,
  rangeText,
  type DateRangeValue,
} from '../../jutti/app';
import { isoToKey } from '../../jutti/app/dateRange';
import { useRestaurant } from '../../app/restaurantContext';
import { useResource } from '../../hooks/useResource';
import { getRestaurants, type Restaurant } from '../connection/api';
import {
  getSalesSummary,
  summaryPeriodSchema,
  type SummaryPeriod,
} from './summaryApi';
import { DashboardHeader } from './DashboardHeader';
import { DashboardView } from './DashboardView';
import { EmptyCard, ErrorCard, LoadingCard } from './StateCard';
import {
  assistantHref,
  type KpiItem,
  type SalesPoint,
  type ShareRow,
} from './model';
import {
  demoSalesDetailEnabled,
  getDailySales,
  getItemSales,
  type DailySales,
  type ItemSales,
} from './salesDetailApi';

/*
 * /dashboard/live: the JUTTI.AI dashboard fed only by what the backend returns:
 * getRestaurants (scope) + getSalesSummary (completed orders, recorded revenue) for the
 * picker's dates. Nothing loads until a restaurant is chosen; no sample numbers appear.
 */

type Summary = Awaited<ReturnType<typeof getSalesSummary>>;

/** Tiles the design shows that this backend does not report yet (empty-state style). */
const NOT_REPORTED: KpiItem[] = [
  { label: 'Food cost', value: '', empty: 'Not in this summary' },
  { label: 'Labor', value: '', empty: 'Not in this summary' },
];

const PENDING_KPIS: KpiItem[] = [
  { label: 'Recorded sales revenue', value: '', empty: 'Choose a restaurant' },
  { label: 'Completed orders', value: '', empty: 'Choose a restaurant' },
  ...NOT_REPORTED,
];

function summaryKpis(data: Summary): KpiItem[] {
  return [
    {
      label: 'Recorded sales revenue',
      value: `${data.currency} ${data.sales_revenue}`,
      source: 'Orders',
    },
    {
      label: 'Completed orders',
      value: String(data.completed_order_count),
      source: 'Orders',
    },
    ...NOT_REPORTED,
  ];
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

/** "2026-01-15 through 2026-01-15, inclusive · America/Los_Angeles · USD" */
const rangeLine = (d: Summary) =>
  `${d.start_date} through ${d.end_date}, inclusive · ${d.timezone} · ${d.currency}`;

function rangeLabel(period: SummaryPeriod): string {
  const s = isoToKey(period.start_date);
  const e = isoToKey(period.end_date);
  return s === null || e === null
    ? `${period.start_date} – ${period.end_date}`
    : rangeText(s, e, new Date());
}

function StartBriefing({ stale }: { stale: boolean }) {
  return (
    <BriefingSlab
      ariaLabel="Getting started"
      eyebrow="Your report starts here"
      title={
        <>
          One restaurant.{' '}
          <SlabHighlight>A shared view of the facts.</SlabHighlight>
        </>
      }
      body={
        stale
          ? 'The previous restaurant is no longer in the returned list. Choose another restaurant.'
          : 'Select a restaurant to see its recorded sales. Nothing is loaded from a default or sample restaurant.'
      }
      actions={<Link to="/dashboard/demo">See the demo</Link>}
    />
  );
}

function SummaryBriefing({
  restaurant,
  period,
  data,
}: {
  restaurant: Restaurant;
  period: SummaryPeriod;
  data: Summary | null;
}) {
  const navigate = useNavigate();
  const label = rangeLabel(period);
  const none =
    data !== null &&
    data.completed_order_count === 0 &&
    data.sales_revenue === '0.00';
  const title =
    data === null ? (
      <>
        Reading sales for <SlabHighlight>{label}.</SlabHighlight>
      </>
    ) : none ? (
      <>
        No completed sales <SlabHighlight>in this period.</SlabHighlight>
      </>
    ) : (
      <>
        {plural(data.completed_order_count, 'completed order')}{' '}
        <SlabHighlight>in this period.</SlabHighlight>
      </>
    );
  return (
    <BriefingSlab
      ariaLabel="Sales briefing"
      eyebrow={`${restaurant.name} · ${label}`}
      title={title}
      body={
        data
          ? 'Recorded revenue is the subtotal of the prices saved on each completed order. Profit, costs, refunds, taxes and payments are not part of this summary.'
          : undefined
      }
      actions={
        <>
          <Link
            to={assistantHref(
              `How did ${restaurant.name} sell from ${period.start_date} to ${period.end_date}?`,
            )}
          >
            Ask JUTTI.AI why
          </Link>
          <SlabButton onClick={() => navigate('/orders/live')}>
            Explore live orders
          </SlabButton>
        </>
      }
    />
  );
}

const TOOLS = [
  {
    to: '/inventory/live',
    title: 'Saved inventory',
    text: 'Recorded balances, units and stock timestamps.',
  },
  {
    to: '/inventory/consumption',
    title: 'Estimated usage',
    text: 'Completed orders traced to ingredient needs.',
  },
  {
    to: '/inventory/shortages',
    title: 'Shortage preview',
    text: 'Compare a manual order plan with saved stock.',
  },
] as const;

/** Stock alerts are not part of the sales summary: point to the stock tools instead. */
const ALERTS_EMPTY = (
  <>
    <p className="jt-dash-alerts__empty">
      Stock alerts aren’t part of this summary yet. Check stock in the inventory
      tools.
    </p>
    <ul className="jt-dash-tools">
      {TOOLS.map((t) => (
        <li key={t.to}>
          <Link to={t.to} className="jt-dash-tool">
            <span className="jt-dash-tool__title">{t.title}</span>
            <span className="jt-dash-tool__text">{t.text}</span>
          </Link>
        </li>
      ))}
    </ul>
  </>
);

const FOOTNOTE = (
  <>
    This summary does not include profit, costs, refunds, taxes, trends or
    payment reconciliation.{' '}
    <Link to="/dashboard/demo">Open the demo overview</Link> for illustrative
    analytics, or <Link to="/inventory/live">view saved inventory</Link>.
  </>
);

/** With the demo sales setting on, daily sales and top dishes are shown, so no "trends" claim. */
const DEMO_FOOTNOTE = (
  <>
    Daily sales and top dishes are replayed demo data from the development app.
    Profit, costs, refunds, taxes and payment reconciliation are not included.{' '}
    <Link to="/inventory/live">View saved inventory</Link>.
  </>
);

/** Dishes shown in the "Top dishes" table (demo setting only). */
const TOP_DISHES = 8;

type SalesMetric = 'revenue' | 'orders';

function dailyPoints(data: DailySales, metric: SalesMetric): SalesPoint[] {
  return data.days.map((d) => ({
    date: d.date,
    value:
      metric === 'revenue' ? Number(d.sales_revenue) : d.completed_order_count,
  }));
}

function topDishRows(data: ItemSales): ShareRow[] {
  const total = Number(data.sales_revenue);
  return data.items.map((i) => ({
    name: i.name,
    value: `${i.units_sold} sold · ${data.currency} ${i.sales_revenue}`,
    share:
      total > 0 ? Math.round((Number(i.sales_revenue) / total) * 1000) / 10 : 0,
  }));
}

function LiveSummary({
  restaurant,
  period,
}: {
  restaurant: Restaurant;
  period: SummaryPeriod;
}) {
  const { start_date, end_date } = period;
  const loader = useCallback(
    (signal: AbortSignal) =>
      getSalesSummary(restaurant.id, { start_date, end_date }, signal),
    [restaurant.id, start_date, end_date],
  );
  const { data, loading, error, retry } = useResource(loader);
  // Development-data demo only (VITE_DEMO_SALES_DETAIL=true); otherwise these resolve to null.
  const demo = demoSalesDetailEnabled();
  const dailyLoader = useCallback(
    (signal: AbortSignal) =>
      getDailySales(restaurant.id, { start_date, end_date }, signal),
    [restaurant.id, start_date, end_date],
  );
  const daily = useResource(dailyLoader);
  const itemsLoader = useCallback(
    (signal: AbortSignal) =>
      getItemSales(restaurant.id, { start_date, end_date }, TOP_DISHES, signal),
    [restaurant.id, start_date, end_date],
  );
  const items = useResource(itemsLoader);
  const [metric, setMetric] = useState<SalesMetric>('revenue');
  const askSales = `How did sales go from ${start_date} to ${end_date}?`;
  const none =
    data !== null &&
    data.completed_order_count === 0 &&
    data.sales_revenue === '0.00';

  const status = loading ? (
    <LoadingCard />
  ) : error ? (
    <ErrorCard message={error} onRetry={retry} />
  ) : undefined;

  return (
    <DashboardView
      briefing={
        <SummaryBriefing restaurant={restaurant} period={period} data={data} />
      }
      status={status}
      kpis={data ? summaryKpis(data) : undefined}
      kpiNote={
        data ? (
          <div className="jt-dash-kpi-note">
            <span>{rangeLine(data)}</span>
            {none ? (
              <span className="jt-dash-kpi-note__status" role="status">
                No completed sales recorded for this period.
              </span>
            ) : null}
          </div>
        ) : undefined
      }
      sales={
        demo && daily.data && daily.data.days.length > 0
          ? {
              title: metric === 'revenue' ? 'Net sales' : 'Orders',
              metric: { value: metric, onChange: setMetric },
              legend: { current: 'Recorded · demo data' },
              points: dailyPoints(daily.data, metric),
              kind: metric === 'revenue' ? 'money' : 'count',
              chartLabel: `Daily recorded ${metric === 'revenue' ? 'sales revenue' : 'completed orders'} from ${start_date} to ${end_date}, replayed demo data.`,
              askQuestion: askSales,
            }
          : {
              title: 'Net sales',
              askQuestion: askSales,
              empty:
                demo && daily.loading ? (
                  <p className="jt-dash-sales__empty-title" role="status">
                    Loading daily sales…
                  </p>
                ) : demo && daily.error ? (
                  <>
                    <p className="jt-dash-sales__empty-title">
                      Daily sales couldn’t be loaded.
                    </p>
                    <p className="jt-dash-sales__empty-body">
                      Totals for {rangeLabel(period)} are above. {daily.error}
                    </p>
                    <div className="jt-dash-sales__empty-actions">
                      <button
                        type="button"
                        className="jt-dash-glass-btn"
                        onClick={daily.retry}
                      >
                        Try again
                      </button>
                    </div>
                  </>
                ) : (
                  <>
                    <p className="jt-dash-sales__empty-title">
                      Daily sales aren’t available yet.
                    </p>
                    <p className="jt-dash-sales__empty-body">
                      This backend reports totals for the dates you choose.
                      Totals for {rangeLabel(period)} are above.
                    </p>
                    <div className="jt-dash-sales__empty-actions">
                      <button
                        type="button"
                        className="jt-dash-glass-btn"
                        onClick={retry}
                        disabled={loading}
                      >
                        Refresh summary
                      </button>
                      <Link to="/orders/live" className="jt-dash-pill-link">
                        Explore live orders
                      </Link>
                    </div>
                  </>
                ),
            }
      }
      table={
        demo && items.data && items.data.items.length > 0
          ? {
              title: 'Top dishes',
              note: `${rangeLabel(period)} · demo data · share of recorded revenue`,
              nameHeader: 'Dish',
              valueHeader: 'Sold · revenue',
              rows: topDishRows(items.data),
            }
          : undefined
      }
      alerts={{ items: [], empty: ALERTS_EMPTY }}
      footnote={demo ? DEMO_FOOTNOTE : FOOTNOTE}
      sampleChat={false}
    />
  );
}

function RestaurantChooser({
  restaurants,
  selectedId,
  onSelect,
  phone,
}: {
  restaurants: ReadonlyArray<Restaurant>;
  selectedId: number | null;
  onSelect: (r: Restaurant) => void;
  phone: boolean;
}) {
  if (phone) {
    return (
      <PillRow label="Restaurant">
        {restaurants.map((r) => (
          <Pill
            key={r.id}
            pressed={r.id === selectedId}
            onClick={() => onSelect(r)}
          >
            {r.name}
          </Pill>
        ))}
      </PillRow>
    );
  }
  return (
    <div role="group" aria-label="Restaurant" className="jt-dash-scope">
      {restaurants.map((r) => (
        <button
          key={r.id}
          type="button"
          aria-pressed={r.id === selectedId}
          className="jt-dash-scope__btn"
          onClick={() => onSelect(r)}
        >
          {r.name}
        </button>
      ))}
    </div>
  );
}

export default function LiveDashboardPage() {
  const { restaurant, selectRestaurant } = useRestaurant();
  const restaurants = useResource(getRestaurants);
  const list = restaurants.data;
  const selected = list?.find((r) => r.id === restaurant?.id) ?? null;
  const today = useMemo(() => new Date(), []);
  const [range, setRange] = useState<DateRangeValue>(() => defaultRange(today));
  const [rangeError, setRangeError] = useState<string | null>(null);
  const [period, setPeriod] = useState<SummaryPeriod | null>(() => {
    const first = defaultRange(today);
    return { start_date: first.start, end_date: first.end };
  });

  function changeRange(next: DateRangeValue) {
    setRange(next);
    const result = summaryPeriodSchema.safeParse({
      start_date: next.start,
      end_date: next.end,
    });
    if (!result.success) {
      setPeriod(null);
      setRangeError(
        result.error.issues[0]?.message ?? 'Check the reporting dates.',
      );
      return;
    }
    setRangeError(null);
    setPeriod(result.data);
  }

  const chooser = (phone: boolean) =>
    list && list.length > 0 ? (
      <RestaurantChooser
        restaurants={list}
        selectedId={selected?.id ?? null}
        onSelect={selectRestaurant}
        phone={phone}
      />
    ) : null;

  const listStatus = restaurants.loading ? (
    <LoadingCard />
  ) : restaurants.error ? (
    <ErrorCard message={restaurants.error} onRetry={restaurants.retry} />
  ) : list && list.length === 0 ? (
    <EmptyCard title="No restaurants yet">
      Choose a configured backend with restaurant records to begin.
    </EmptyCard>
  ) : undefined;

  return (
    <>
      <DashboardHeader
        scope={chooser(false)}
        phoneScope={chooser(true)}
        picker={
          <DateRangePicker value={range} onChange={changeRange} today={today} />
        }
        sync={
          selected ? (
            <SyncChip>
              {selected.currency} · dates in {selected.timezone}
            </SyncChip>
          ) : null
        }
      />
      {selected && period ? (
        <LiveSummary restaurant={selected} period={period} />
      ) : (
        <DashboardView
          briefing={
            selected ? (
              <BriefingSlab
                ariaLabel="Sales briefing"
                eyebrow={selected.name}
                title={
                  <>
                    Choose your <SlabHighlight>reporting dates.</SlabHighlight>
                  </>
                }
                body="Pick a range of up to 366 days in the date picker, then show sales."
              />
            ) : (
              <StartBriefing stale={Boolean(list && restaurant && !selected)} />
            )
          }
          status={
            listStatus ??
            (selected && rangeError ? (
              <div className="jt-dash-state jt-dash-state--msg mg" role="alert">
                <span className="jt-dash-state__text">
                  <h2 className="jt-dash-state__title">
                    Choose a shorter range
                  </h2>
                  <p className="jt-dash-state__body">{rangeError}</p>
                </span>
              </div>
            ) : undefined)
          }
          kpis={PENDING_KPIS}
          alerts={{ items: [], empty: ALERTS_EMPTY }}
          footnote={FOOTNOTE}
          sampleChat={false}
        />
      )}
    </>
  );
}
