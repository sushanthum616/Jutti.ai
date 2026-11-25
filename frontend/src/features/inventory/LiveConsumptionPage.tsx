import { useCallback, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  BriefingSlab,
  ICONS,
  Icon,
  SlabHighlight,
  useIsPhone,
} from '../../jutti/app';
import { useResource } from '../../hooks/useResource';
import { exportCsv } from '../../utils/format';
import type { Restaurant } from '../connection/api';
import type { SummaryPeriod } from '../dashboard/summaryApi';
import { getIngredientConsumption } from './consumptionApi';
import { InventoryHeader } from './InventoryHeader';
import { ErrorCard, IdleBox, LoadingCard, PageToast } from './InventoryStates';
import { RestaurantGate } from './RestaurantScope';
import { UsageDatePicker } from './UsageDatePicker';
import { useUsageRange } from './useUsageRange';
import { UsageResultPanel } from './UsageResultPanel';
import { periodDays, usageRows } from './usageRows';
import { useRestaurantScope, type RestaurantScope } from './useRestaurantScope';
import './inventory-common.css';
import './consumption.css';

const NOTES = [
  [
    'An estimate, not a ledger',
    'Usage = completed orders × today’s recipes. It is not a record of what left the shelf.',
  ],
  [
    'Saved stock is unchanged',
    'Loading usage never deducts or edits balances.',
  ],
  [
    'Units as recorded',
    'No unit conversion. A lb and an ea are never added together.',
  ],
] as const;

function AnalystNotes() {
  return (
    <aside className="jt-inv-aside mg" aria-label="Analyst notes">
      <div className="jt-inv-aside__head">
        <h2 className="jt-inv-aside__title">What stands out</h2>
        <span className="jt-inv-agent">
          <span
            className="jt-inv-agent__icon jt-inv-agent__icon--amber"
            aria-hidden="true"
          >
            <Icon d={ICONS.trend} size={11} strokeWidth={2.6} color="#FFFFFF" />
          </span>
          Analyst
        </span>
      </div>
      <ol className="jt-co-notes">
        {NOTES.map(([title, body], i) => (
          <li key={title}>
            <span className="jt-co-notes__n" aria-hidden="true">
              {i + 1}
            </span>
            <span className="jt-co-notes__text">
              <span className="jt-co-notes__title">{title}</span>
              <span className="jt-co-notes__body">{body}</span>
            </span>
          </li>
        ))}
      </ol>
      <div className="jt-co-links">
        <Link to="/inventory/live" className="jt-inv-btn jt-inv-btn--glass">
          Saved inventory
        </Link>
        <Link to="/dashboard/live" className="jt-inv-btn jt-inv-btn--glass">
          Completed sales
        </Link>
      </div>
    </aside>
  );
}

function UsageArea({
  scope,
  restaurant,
  refreshKey,
  onRefresh,
}: {
  scope: RestaurantScope;
  restaurant: Restaurant;
  refreshKey: number;
  onRefresh: () => void;
}) {
  const phone = useIsPhone();
  const [period, setPeriod] = useState<SummaryPeriod | null>(null);
  const [toast, setToast] = useState('');
  const range = useUsageRange({
    value: period,
    onApply: setPeriod,
    timeZone: restaurant.timezone,
  });
  const start = period?.start_date;
  const end = period?.end_date;
  const loader = useCallback(
    (signal: AbortSignal) =>
      start && end
        ? getIngredientConsumption(
            restaurant.id,
            { start_date: start, end_date: end },
            signal,
          )
        : Promise.resolve(null),
    // refreshKey re-reads usage when the header refresh is pressed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [restaurant.id, start, end, refreshKey],
  );
  const { data, loading, error, retry } = useResource(loader);
  const rows = useMemo(() => (data ? usageRows(data) : []), [data]);
  const name = restaurant.name.trim() || `Restaurant #${restaurant.id}`;
  const ready = !!period && !!data && !loading;

  const doExport = () => {
    if (!data) return;
    exportCsv(
      `jutti-usage-${data.start_date}_${data.end_date}.csv`,
      [
        'Ingredient',
        'Ingredient ID',
        'Estimated quantity',
        'Unit',
        'Start date',
        'End date',
        'Basis',
      ],
      rows.map((r) => [
        r.name,
        r.id,
        r.raw,
        r.unit,
        data.start_date,
        data.end_date,
        data.calculation_basis,
      ]),
    );
    setToast(`Exported ${rows.length} rows`);
    window.setTimeout(() => setToast(''), 2600);
  };

  const picker = (
    <UsageDatePicker state={range} timeZone={restaurant.timezone} />
  );
  let content;
  if (period && loading)
    content = (
      <LoadingCard
        message={`Analyst is adding up completed orders for ${range.label}…`}
      >
        <div
          className="jt-inv-skel-kpi"
          style={{ height: 120, borderRadius: 26 }}
          aria-hidden="true"
        />
      </LoadingCard>
    );
  else if (period && error)
    content = (
      <ErrorCard
        chip="Couldn't load usage"
        title="Usage didn’t come through"
        message="Check the restaurant and both dates: start on or before the end, and no more than 366 days. Nothing was changed."
        detail={error}
        retry={retry}
        extra={
          <button
            type="button"
            className="jt-inv-btn jt-inv-btn--glass"
            onClick={range.openPicker}
          >
            Change dates
          </button>
        }
      />
    );
  else {
    const days = data ? periodDays(data.start_date, data.end_date) : 0;
    content = (
      <div className="jt-inv-cols">
        <div className="jt-inv-cols__main">
          <BriefingSlab
            className="jt-inv-slab"
            ariaLabel="Usage summary"
            eyebrow={`Estimated usage · ${name} · current recipes`}
            title={
              !ready ? (
                <>
                  Estimated ingredient usage —{' '}
                  <SlabHighlight>current recipes</SlabHighlight>
                </>
              ) : rows.length === 0 ? (
                <>
                  No usage <SlabHighlight>in this period.</SlabHighlight>
                </>
              ) : (
                <>
                  {rows.length}{' '}
                  {rows.length === 1 ? 'ingredient' : 'ingredients'} used{' '}
                  <SlabHighlight>
                    over {days} {days === 1 ? 'day' : 'days'}.
                  </SlabHighlight>
                </>
              )
            }
            body={
              ready
                ? 'Estimated from completed orders × today’s recipes, so recipe edits can change earlier periods.'
                : `Choose calendar dates in ${restaurant.timezone} (both days included, up to 366 days) to estimate ingredient usage from completed orders. Recipe edits can change estimates for earlier periods.`
            }
            actions={
              <>
                <button
                  type="button"
                  className="jt-inv-slab-white"
                  onClick={range.openPicker}
                >
                  {period ? 'Change dates' : 'Choose dates'}
                </button>
                <Link to="/inventory/live" className="jt-frost-btn">
                  View saved inventory
                </Link>
              </>
            }
          />
          {ready ? (
            <UsageResultPanel
              data={data}
              rows={rows}
              onChangeDates={range.openPicker}
            />
          ) : (
            <section
              className="jt-panel jt-inv-panel mg"
              aria-label="Estimated usage"
            >
              <div className="jt-panel__head">
                <h2 className="jt-panel__title">Estimated usage</h2>
              </div>
              <IdleBox title="No dates chosen yet">
                Pick a date range that matches your records, then load usage.
                Nothing is requested until you do.
              </IdleBox>
            </section>
          )}
        </div>
        <AnalystNotes />
      </div>
    );
  }

  return (
    <>
      <InventoryHeader
        title="Usage"
        scope={scope}
        extraLeft={picker}
        phoneExtra={
          phone ? <div className="jt-co-phone-date">{picker}</div> : undefined
        }
        sync={`Completed orders · ${restaurant.timezone}`}
        syncState={error ? 'error' : loading && period ? 'loading' : 'ready'}
        refreshLabel="Refresh usage"
        onRefresh={onRefresh}
        onExport={doExport}
        exportDisabled={!ready || rows.length === 0}
      />
      {content}
      <PageToast message={toast} />
    </>
  );
}

const FOOTNOTE =
  'This estimate uses current recipes. It is not a historical consumption ledger and does not deduct or change saved stock. Quantities stay in their recorded units.';

/** /inventory/consumption: estimated ingredient usage from completed orders. */
export default function LiveConsumptionPage() {
  const scope = useRestaurantScope();
  const [refreshKey, setRefreshKey] = useState(0);
  const refresh = () => {
    scope.retry();
    setRefreshKey((k) => k + 1);
  };
  const selected = scope.selected;
  return (
    <>
      {selected ? (
        <UsageArea
          key={selected.id}
          scope={scope}
          restaurant={selected}
          refreshKey={refreshKey}
          onRefresh={refresh}
        />
      ) : (
        <>
          <InventoryHeader
            title="Usage"
            scope={scope}
            sync="Completed orders"
            syncState={
              scope.error ? 'error' : scope.loading ? 'loading' : 'ready'
            }
            refreshLabel="Refresh usage"
            onRefresh={refresh}
            onExport={() => undefined}
            exportDisabled
          />
          <RestaurantGate
            scope={scope}
            emptyCopy="Choose a configured backend with restaurant records to begin."
            chooseCopy="Choose a restaurant to estimate ingredient usage from its completed orders."
          />
        </>
      )}
      <p className="jt-inv-note">{FOOTNOTE}</p>
    </>
  );
}
