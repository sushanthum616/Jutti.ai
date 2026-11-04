import { getSession, subscribeSession } from '../auth/session';
import './reports.css';
import { useCallback, useState, useSyncExternalStore } from 'react';
import { Link } from 'react-router-dom';
import { Badge, PageHeading, Panel, ResourceState } from '../../components/UI';
import RestaurantScope from '../../components/RestaurantScope';
import { useResource } from '../../hooks/useResource';
import { type Restaurant as RestaurantRecord } from '../connection/api';
type Restaurant = Pick<
  RestaurantRecord,
  'id' | 'name' | 'currency' | 'timezone'
>;
import { getLowStock, getHistory, getWaste } from './reportApi';
import {
  summaryPeriodSchema,
  type SummaryPeriod,
} from '../dashboard/summaryApi';
import { inventoryQuantity } from '../../utils/format';

const labels = {
  inactive: 'Inactive',
  unknown_stock: 'Stock not recorded',
  unconfigured: 'Threshold not configured',
  low_stock: 'Low stock',
  above_threshold: 'Above threshold',
};
function savedQuantity(value: string | null, unit: string) {
  return value === null
    ? 'Not recorded'
    : `${inventoryQuantity(value)} ${unit}`;
}
function localTime(value: string | null, restaurant: Restaurant) {
  return value === null ? (
    'Not recorded'
  ) : (
    <time dateTime={value}>
      {new Intl.DateTimeFormat('en-US', {
        timeZone: restaurant.timezone,
        dateStyle: 'medium',
        timeStyle: 'long',
      }).format(new Date(value))}
    </time>
  );
}
function WasteResult({
  restaurant,
  ingredientId,
  period,
}: {
  restaurant: Restaurant;
  ingredientId: number;
  period: SummaryPeriod;
}) {
  const loader = useCallback(
    (signal: AbortSignal) =>
      getWaste(restaurant.id, ingredientId, period, signal),
    [restaurant.id, ingredientId, period],
  );
  const { data, loading, error, retry } = useResource(loader);
  return (
    <>
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <div aria-live="polite">
          <p>
            <strong>Gross recorded waste: </strong>
            {data.gross_recorded_waste_quantity === null
              ? 'Unavailable — ledger not initialized'
              : savedQuantity(data.gross_recorded_waste_quantity, data.unit)}
          </p>
          <p>
            {data.start_date} through {data.end_date} · {data.timezone}
          </p>
          <p>
            Qualifying waste operations: {data.qualifying_waste_operation_count}
            . Currently reversed: {data.reversed_qualifying_waste_count}.
          </p>
          <p>
            Ledger opening recorded:{' '}
            {localTime(data.opening_recorded_at, {
              ...restaurant,
              timezone: data.timezone,
            })}
          </p>
          <p>
            Reconciliation: {data.reconciliation.status.replaceAll('_', ' ')}
          </p>
          <button className="button small" onClick={retry}>
            Refresh waste report
          </button>
        </div>
      )}
    </>
  );
}
function WasteReport({
  restaurant,
  ingredientId,
}: {
  restaurant: Restaurant;
  ingredientId: number;
}) {
  const [start, setStart] = useState(''),
    [end, setEnd] = useState('');
  const [period, setPeriod] = useState<SummaryPeriod | null>(null);
  const [error, setError] = useState<string | null>(null);
  return (
    <Panel
      title="Recorded waste"
      subtitle="Gross recorded waste before corrections"
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const parsed = summaryPeriodSchema.safeParse({
            start_date: start,
            end_date: end,
          });
          if (!parsed.success) {
            setError(parsed.error.issues[0].message);
            setPeriod(null);
          } else {
            setError(null);
            setPeriod(parsed.data);
          }
        }}
      >
        <div className="table-toolbar filter-controls">
          <label>
            Start date
            <input
              aria-label="Waste start date"
              type="date"
              required
              value={start}
              onChange={(event) => {
                setStart(event.target.value);
                setPeriod(null);
                setError(null);
              }}
            />
          </label>
          <label>
            End date
            <input
              aria-label="Waste end date"
              type="date"
              required
              value={end}
              onChange={(event) => {
                setEnd(event.target.value);
                setPeriod(null);
                setError(null);
              }}
            />
          </label>
          <button className="button primary" type="submit">
            Load waste report
          </button>
        </div>
      </form>
      {error && <p role="alert">{error}</p>}
      {period && (
        <WasteResult
          restaurant={restaurant}
          ingredientId={ingredientId}
          period={period}
        />
      )}
      <p className="connection-note">
        Choose inclusive restaurant-local dates, up to 366 days. This report
        counts recorded waste before corrections, not physical loss or net stock
        deduction. Reversal counts describe the current snapshot. Missing ledger
        coverage is not zero waste.
      </p>
    </Panel>
  );
}
function History({
  restaurant,
  ingredientId,
}: {
  restaurant: Restaurant;
  ingredientId: number;
}) {
  const [cursors, setCursors] = useState<(number | null)[]>([null]);
  const before = cursors.at(-1) ?? null;
  const loader = useCallback(
    (signal: AbortSignal) =>
      getHistory(restaurant.id, ingredientId, before, signal),
    [restaurant.id, ingredientId, before],
  );
  const { data, loading, error, retry } = useResource(loader);
  return (
    <>
      <Panel
        title={`Ingredient #${ingredientId} movement history`}
        subtitle={`Recorded timestamps · ${restaurant.timezone}`}
        action={
          <button
            className="button small"
            disabled={loading}
            onClick={() => {
              setCursors([null]);
              retry();
            }}
          >
            Refresh history
          </button>
        }
      >
        <ResourceState {...{ loading, error, retry }} />
        {data && (
          <>
            <p>
              <strong>{data.name.trim() || 'Name not recorded'}</strong> ·{' '}
              {data.is_active ? 'Active' : 'Inactive'}
            </p>
            <p>
              Reconciliation:{' '}
              <strong>{data.reconciliation.status.replaceAll('_', ' ')}</strong>
            </p>
            <p>
              Saved balance:{' '}
              {savedQuantity(data.reconciliation.quantity_on_hand, data.unit)} ·
              Ledger balance:{' '}
              {savedQuantity(data.reconciliation.ledger_quantity, data.unit)} ·
              Difference:{' '}
              {savedQuantity(data.reconciliation.difference, data.unit)}
            </p>
            <p>
              Stock updated:{' '}
              {localTime(data.reconciliation.stock_updated_at, restaurant)} ·
              Total movements: {data.reconciliation.movement_count}
            </p>
            {data.movements.length === 0 ? (
              <p>No movement entries on this page.</p>
            ) : (
              <div
                className="table-scroll"
                tabIndex={0}
                role="region"
                aria-label="Inventory movements"
              >
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Movement</th>
                      <th scope="col">Kind</th>
                      <th scope="col">Quantity change</th>
                      <th scope="col">Recorded</th>
                      <th scope="col">Reason</th>
                      <th scope="col">References</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.movements.map((row) => (
                      <tr key={row.movement_id}>
                        <th scope="row">#{row.movement_id}</th>
                        <td>{row.kind.replaceAll('_', ' ')}</td>
                        <td>{savedQuantity(row.quantity_delta, row.unit)}</td>
                        <td>
                          {localTime(row.operation_recorded_at, restaurant)}
                        </td>
                        <td>{row.reason}</td>
                        <td>
                          Operation #{row.operation_id}
                          {row.order_id !== null && ` · Order #${row.order_id}`}
                          {row.reverses_operation_id !== null &&
                            ` · Reverses #${row.reverses_operation_id}`}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
        <div className="table-toolbar">
          <button
            className="button small"
            disabled={loading || cursors.length === 1}
            onClick={() => setCursors((current) => current.slice(0, -1))}
          >
            Newer movements
          </button>
          <span>Page {cursors.length}</span>
          <button
            className="button small"
            disabled={loading || !data?.next_before_movement_id}
            onClick={() => {
              if (data?.next_before_movement_id)
                setCursors((current) => [
                  ...current,
                  data.next_before_movement_id,
                ]);
            }}
          >
            Older movements
          </button>
        </div>
        <p className="connection-note">
          Each page is a fresh snapshot, not a frozen export. Recorded
          timestamps do not establish when physical stock changed. This view
          does not repair discrepancies.
        </p>
      </Panel>
      <WasteReport restaurant={restaurant} ingredientId={ingredientId} />
    </>
  );
}
function Assessment({ restaurant }: { restaurant: Restaurant }) {
  const loader = useCallback(
    (signal: AbortSignal) => getLowStock(restaurant.id, signal),
    [restaurant.id],
  );
  const { data, loading, error, retry } = useResource(loader);
  const [ingredientId, setIngredientId] = useState<number | null>(null);
  const selected = data?.ingredients.find(
    (row) => row.ingredient_id === ingredientId,
  );
  return (
    <>
      <Panel
        title="Saved stock assessment"
        subtitle={`${restaurant.name} · ${restaurant.timezone}`}
        action={
          <button
            className="button small"
            disabled={loading}
            onClick={() => {
              setIngredientId(null);
              retry();
            }}
          >
            Refresh assessment
          </button>
        }
      >
        <ResourceState
          {...{ loading, error, retry }}
          empty={data?.ingredients.length === 0}
          emptyTitle="No ingredients recorded"
          emptyDescription="This restaurant has no ingredients to assess."
        />
        {data && data.ingredients.length > 0 && (
          <div
            className="table-scroll"
            tabIndex={0}
            role="region"
            aria-label="Stock assessment"
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">Ingredient</th>
                  <th scope="col">Status</th>
                  <th scope="col">Saved stock</th>
                  <th scope="col">Threshold</th>
                  <th scope="col">Stock updated</th>
                  <th scope="col">Details</th>
                </tr>
              </thead>
              <tbody>
                {data.ingredients.map((row) => (
                  <tr key={row.ingredient_id}>
                    <th scope="row">
                      {row.name.trim() || 'Name not recorded'}{' '}
                      <small>#{row.ingredient_id}</small>
                    </th>
                    <td>
                      <Badge
                        tone={
                          row.status === 'low_stock' ? 'warning' : 'neutral'
                        }
                      >
                        {labels[row.status]}
                      </Badge>
                    </td>
                    <td>{savedQuantity(row.quantity_on_hand, row.unit)}</td>
                    <td>
                      {row.threshold_quantity === null
                        ? 'Not configured'
                        : savedQuantity(
                            row.threshold_quantity,
                            row.threshold_unit!,
                          )}
                    </td>
                    <td>{localTime(row.stock_updated_at, restaurant)}</td>
                    <td>
                      <button
                        className="button small"
                        aria-pressed={
                          selected?.ingredient_id === row.ingredient_id
                        }
                        onClick={() => setIngredientId(row.ingredient_id)}
                      >
                        Inspect ingredient #{row.ingredient_id}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="connection-note">
          Statuses compare saved stock with configured thresholds. They do not
          certify freshness, ledger reconciliation, or coverage of future
          demand. A missing balance or threshold is never treated as zero.
        </p>
      </Panel>
      {selected && (
        <History
          key={selected.ingredient_id}
          restaurant={restaurant}
          ingredientId={selected.ingredient_id}
        />
      )}
    </>
  );
}
export default function LiveReportsPage() {
  const { account } = useSyncExternalStore(subscribeSession, getSession);
  const protectedMode = import.meta.env.VITE_AUTHENTICATED_LOW_STOCK === 'true';
  return (
    <div className="inventory-reports">
      <PageHeading
        eyebrow="INVENTORY RECORDS"
        title="Stock, movements & waste."
        description="Review saved stock thresholds and inspect ingredient records."
        action={<Badge tone="neutral">Read-only</Badge>}
      />
      {protectedMode ? (
        account ? (
          account.user.role === 'staff' ? (
            <p role="alert">This report requires owner or manager access.</p>
          ) : (
            <>
              <p>{account.restaurant.name} · Verified account membership</p>
              <Assessment
                key={account.restaurant.id}
                restaurant={account.restaurant}
              />
            </>
          )
        ) : (
          <p>
            Please <Link to="/login">sign in</Link> to view your restaurant
            report.
          </p>
        )
      ) : (
        <RestaurantScope>
          {(restaurant) => (
            <Assessment key={restaurant.id} restaurant={restaurant} />
          )}
        </RestaurantScope>
      )}
      <p className="connection-note">
        <Link className="text-link" to="/inventory/live">
          View saved inventory
        </Link>
      </p>
    </div>
  );
}
