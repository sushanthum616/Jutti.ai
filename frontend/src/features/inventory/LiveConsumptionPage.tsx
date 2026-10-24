import { useCallback, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { RefreshCw } from 'lucide-react';
import { Badge, PageHeading, Panel, ResourceState } from '../../components/UI';
import { useRestaurant } from '../../app/restaurantContext';
import { useResource } from '../../hooks/useResource';
import { getRestaurants, type Restaurant } from '../connection/api';
import {
  summaryPeriodSchema,
  type SummaryPeriod,
} from '../dashboard/summaryApi';
import { getIngredientConsumption } from './consumptionApi';
import { inventoryQuantity } from '../../utils/format';

function UsageResult({ id, period }: { id: number; period: SummaryPeriod }) {
  const { start_date, end_date } = period;
  const loader = useCallback(
    (signal: AbortSignal) =>
      getIngredientConsumption(id, { start_date, end_date }, signal),
    [id, start_date, end_date],
  );
  const { data, loading, error, retry } = useResource(loader);
  return (
    <Panel
      title="Estimated usage"
      action={
        <button className="button small" onClick={retry} disabled={loading}>
          <RefreshCw size={14} />
          Refresh usage
        </button>
      }
    >
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <>
          <p className="connection-note">
            {data.start_date} through {data.end_date}, inclusive ·{' '}
            {data.timezone} · Current recipes
          </p>
          {data.ingredients.length === 0 ? (
            <p className="info-box" role="status">
              No completed-order usage for this period.
            </p>
          ) : (
            <div
              className="table-scroll"
              tabIndex={0}
              role="region"
              aria-label="Estimated ingredient usage table"
            >
              <table>
                <thead>
                  <tr>
                    <th scope="col">Ingredient</th>
                    <th scope="col">Estimated quantity</th>
                    <th scope="col">Unit</th>
                  </tr>
                </thead>
                <tbody>
                  {data.ingredients.map((ingredient) => (
                    <tr key={ingredient.ingredient_id}>
                      <th scope="row">
                        <span className="live-ingredient-name">
                          {ingredient.name.trim()
                            ? ingredient.name
                            : 'Name not recorded'}
                        </span>
                        <small className="muted">
                          Ingredient #{ingredient.ingredient_id}
                        </small>
                      </th>
                      <td className="text-strong">
                        {inventoryQuantity(ingredient.estimated_quantity)}
                      </td>
                      <td style={{ whiteSpace: 'pre' }}>{ingredient.unit}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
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
        title="Reporting dates"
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
            Load usage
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
      {period && <UsageResult id={restaurant.id} period={period} />}
    </>
  );
}

export default function LiveConsumptionPage() {
  const { restaurant, selectRestaurant } = useRestaurant();
  const { data, loading, error, retry } = useResource(getRestaurants);
  const selected = data?.find((r) => r.id === restaurant?.id) ?? null;
  return (
    <>
      <PageHeading
        eyebrow="COMPLETED-ORDER ESTIMATE"
        title="Estimated ingredient usage — current recipes"
        description="Estimate ingredient usage from completed orders for an explicit date range. Recipe edits can change estimates for earlier periods."
        action={<Badge tone="neutral">Read-only</Badge>}
      />
      <Panel
        title="Restaurant"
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
      {selected && <ReportingForm key={selected.id} restaurant={selected} />}
      <p className="connection-note">
        This estimate uses current recipes. It is not a historical consumption
        ledger and does not deduct or change saved stock. Quantities stay in
        their recorded units.{' '}
        <Link className="text-link" to="/inventory/live">
          View saved inventory
        </Link>{' '}
        or{' '}
        <Link className="text-link" to="/dashboard/live">
          view completed sales
        </Link>
        .
      </p>
    </>
  );
}
