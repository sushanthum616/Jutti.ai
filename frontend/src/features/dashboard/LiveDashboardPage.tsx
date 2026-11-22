import { useCallback, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import {
  RefreshCw,
  Package,
  ClipboardList,
  Scale,
  CalendarDays,
  ReceiptText,
  UtensilsCrossed,
  ArrowRight,
} from 'lucide-react';
import './dashboard.css';
import { WorkspaceBanner } from '../../components/WorkspaceBanner';
import {
  resolveWorkspaceLinks,
  integrationDestinations,
} from '../../app/destinations';
import { isDemo, isAgentDemo } from '../../services/apiClient';
import { Panel, ResourceState } from '../../components/UI';
import { useRestaurant } from '../../app/restaurantContext';
import { useResource } from '../../hooks/useResource';
import { getRestaurants, type Restaurant } from '../connection/api';
import {
  getSalesSummary,
  summaryPeriodSchema,
  type SummaryPeriod,
} from './summaryApi';

const previews = integrationDestinations();

function SummaryResult({ id, period }: { id: number; period: SummaryPeriod }) {
  const { start_date, end_date } = period;
  const loader = useCallback(
    (signal: AbortSignal) =>
      getSalesSummary(id, { start_date, end_date }, signal),
    [id, start_date, end_date],
  );
  const { data, loading, error, retry } = useResource(loader);
  return (
    <Panel
      className="dashboard-results"
      title="Completed sales"
      action={
        <button className="button small" onClick={retry} disabled={loading}>
          <RefreshCw size={14} />
          Refresh summary
        </button>
      }
    >
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <>
          <p className="connection-note">
            {data.start_date} through {data.end_date}, inclusive ·{' '}
            {data.timezone} · {data.currency}
          </p>
          {data.completed_order_count === 0 &&
            data.sales_revenue === '0.00' && (
              <p className="info-box" role="status">
                No completed sales recorded for this period.
              </p>
            )}
          <div className="live-summary-metrics">
            <article className="metric" aria-label="Recorded sales revenue">
              <span className="dashboard-metric-kicker">SALES SNAPSHOT</span>
              <h3 className="metric-label">Recorded sales revenue</h3>
              <p className="live-summary-value">
                {data.currency} {data.sales_revenue}
              </p>
              <p>Subtotal using the prices saved on each completed order.</p>
            </article>
            <article className="metric" aria-label="Completed orders">
              <span className="dashboard-metric-icon">
                <ReceiptText size={24} aria-hidden="true" />
              </span>
              <h3 className="metric-label">Completed orders</h3>
              <p className="live-summary-value">
                {String(data.completed_order_count)}
              </p>
              <p>Orders completed during this period.</p>
            </article>
          </div>
          <Link
            className="dashboard-orders-link"
            to={previews.ordersPreview.to}
            title={previews.ordersPreview.description}
          >
            {previews.ordersPreview.label}{' '}
            <ArrowRight size={18} aria-hidden="true" />
          </Link>
        </>
      )}
    </Panel>
  );
}

function ReportingForm({ restaurant }: { restaurant: Restaurant }) {
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [inputError, setInputError] = useState<string | null>(null);
  const [period, setPeriod] = useState<SummaryPeriod | null>(null);
  function submit(event: FormEvent) {
    event.preventDefault();
    const result = summaryPeriodSchema.safeParse({
      start_date: start,
      end_date: end,
    });
    if (!result.success) {
      setPeriod(null);
      setInputError(
        result.error.issues[0]?.message ?? 'Check the reporting dates.',
      );
      return;
    }
    setInputError(null);
    setPeriod(result.data);
  }
  return (
    <>
      <Panel
        className="dashboard-dates"
        title="02 · Reporting dates"
        subtitle={`Calendar dates in ${restaurant.timezone}. Both endpoints are included.`}
      >
        <form className="live-summary-form" onSubmit={submit}>
          <label>
            Start date
            <input
              type="date"
              aria-label="Start date"
              required
              min="0001-01-01"
              max="9999-12-31"
              value={start}
              onChange={(e) => {
                setStart(e.target.value);
                setPeriod(null);
                setInputError(null);
              }}
            />
          </label>
          <label>
            End date
            <input
              type="date"
              aria-label="End date"
              required
              min="0001-01-01"
              max="9999-12-31"
              value={end}
              onChange={(e) => {
                setEnd(e.target.value);
                setPeriod(null);
                setInputError(null);
              }}
            />
          </label>
          <button type="submit" className="button primary">
            Load summary
          </button>
        </form>
        {inputError && (
          <p className="info-box" role="alert">
            {inputError}
          </p>
        )}
        <p className="connection-note">
          Choose dates that match your records, up to 366 days. Editing the
          dates clears the previous result until you load the new period.
        </p>
      </Panel>
      {period ? (
        <SummaryResult id={restaurant.id} period={period} />
      ) : (
        <section className="dashboard-ready" aria-label="Report guidance">
          <div className="dashboard-report-art" aria-hidden="true">
            <CalendarDays size={42} />
            <span />
            <span />
            <span />
          </div>
          <div>
            <h2>Your records, in focus.</h2>
            <p>
              Choose a start and end date, then load your summary. Recorded
              sales and completed orders will appear here.
            </p>
          </div>
        </section>
      )}
    </>
  );
}

export default function LiveDashboardPage() {
  const links = resolveWorkspaceLinks({ isDemo, isAgentDemo }, 'integration');
  const workspace = resolveWorkspaceLinks({ isDemo, isAgentDemo }, 'workspace');
  const { restaurant, selectRestaurant } = useRestaurant();
  const { data, loading, error, retry } = useResource(getRestaurants);
  const selected = data?.find((r) => r.id === restaurant?.id) ?? null;
  return (
    <div className="operations-dashboard">
      <WorkspaceBanner
        links={links}
        title="Service overview"
        eyebrow="OPERATIONS / SALES"
        description="Completed orders and recorded revenue, for the period you choose."
      />
      <div className="dashboard-report-grid">
        <div className="dashboard-report-label">
          <span className="eyebrow">REPORT FILTERS</span>
          <span>Restaurant-local dates · read-only</span>
        </div>
        <Panel
          className="dashboard-restaurant"
          title="01 · Restaurant"
          action={
            <button className="button small" onClick={retry} disabled={loading}>
              <RefreshCw size={14} />
              Refresh restaurants
            </button>
          }
        >
          <ResourceState
            {...{ loading, error, retry }}
            empty={data?.length === 0}
            emptyTitle="No restaurants yet"
            emptyDescription="Choose a configured backend with restaurant records to begin."
          />
          {data && data.length > 0 && (
            <div className="table-toolbar filter-controls">
              <label className="live-restaurant-picker">
                Restaurant
                <select
                  aria-label="Restaurant"
                  value={selected?.id ?? ''}
                  onChange={(e) =>
                    selectRestaurant(
                      data.find((r) => String(r.id) === e.target.value) ?? null,
                    )
                  }
                >
                  <option value="">Choose a restaurant</option>
                  {data.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name} (#{r.id})
                    </option>
                  ))}
                </select>
              </label>
              <span className="muted">
                {selected && `${selected.currency} · ${selected.timezone}`}
              </span>
            </div>
          )}
          {data && restaurant && !selected && (
            <p className="info-box">
              The previous restaurant is no longer in the returned list. Choose
              another restaurant.
            </p>
          )}
        </Panel>
        {selected ? (
          <ReportingForm key={selected.id} restaurant={selected} />
        ) : (
          <section className="dashboard-welcome" aria-label="Getting started">
            <div className="dashboard-report-art" aria-hidden="true">
              <UtensilsCrossed size={42} />
              <span />
              <span />
              <span />
            </div>
            <span className="eyebrow">YOUR REPORT STARTS HERE</span>
            <h2>
              One restaurant.
              <br />A shared view of the facts.
            </h2>
            <p>
              Select a restaurant to choose your reporting dates. Nothing is
              loaded from a default or sample restaurant.
            </p>
            <span className="dashboard-step">
              01 Select restaurant <span aria-hidden="true">→</span> 02 Choose
              dates
            </span>
          </section>
        )}
      </div>
      <section
        className="dashboard-tools"
        aria-labelledby="dashboard-tools-heading"
      >
        <div className="dashboard-section-heading">
          <div>
            <span className="eyebrow">WORKSPACE</span>
            <h2 id="dashboard-tools-heading">Continue with inventory.</h2>
          </div>
          <p>Read-only tools for your next decision.</p>
        </div>
        <div className="dashboard-tool-grid">
          {[
            {
              to: previews.inventoryPreview.to,
              title: previews.inventoryPreview.label,
              description: previews.inventoryPreview.description,
              text: 'See recorded balances, units and stock timestamps.',
              Icon: Package,
            },
            {
              to: previews.usagePreview.to,
              title: previews.usagePreview.label,
              description: previews.usagePreview.description,
              text: 'Trace completed orders to ingredient needs using current recipes.',
              Icon: ClipboardList,
            },
            {
              to: previews.shortagePreview.to,
              title: previews.shortagePreview.label,
              description: previews.shortagePreview.description,
              text: 'Compare a manual order plan with saved stock.',
              Icon: Scale,
            },
          ].map(({ to, title, description, text, Icon }, index) => (
            <Link
              className="dashboard-tool"
              to={to}
              title={description}
              key={to}
            >
              <div className="dashboard-tool-top">
                <span className="dashboard-tool-number">0{index + 1}</span>
                <Icon size={32} aria-hidden="true" />
              </div>
              <h3>{title}</h3>
              <p>{text}</p>
              <span className="dashboard-tool-action">
                Explore tool <ArrowRight size={18} aria-hidden="true" />
              </span>
            </Link>
          ))}
        </div>
      </section>
      <p className="connection-note">
        This summary does not include profit, costs, refunds, taxes, trends or
        payment reconciliation.{' '}
        <Link
          className="text-link"
          to={workspace.overview.to}
          title={workspace.overview.description}
        >
          {workspace.overview.label}
        </Link>{' '}
        {isDemo
          ? 'for illustrative analytics, or '
          : 'for compatible-backend analytics, or '}
        <Link
          className="text-link"
          to={previews.inventoryPreview.to}
          title={previews.inventoryPreview.description}
        >
          {previews.inventoryPreview.label}
        </Link>
        .
      </p>
    </div>
  );
}
