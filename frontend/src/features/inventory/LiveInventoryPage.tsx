import { useCallback, useState } from 'react';
import { Link } from 'react-router-dom';
import { RefreshCw } from 'lucide-react';
import {
  Badge,
  PageHeading,
  Panel,
  ResourceState,
  SearchInput,
} from '../../components/UI';
import { useResource } from '../../hooks/useResource';
import { useRestaurant } from '../../app/restaurantContext';
import { getRestaurants, type Restaurant } from '../connection/api';
import { getLiveInventory } from './liveApi';
import { inventoryQuantity } from '../../utils/format';

function SavedInventory({ restaurant }: { restaurant: Restaurant }) {
  const loader = useCallback(
    (signal: AbortSignal) => getLiveInventory(restaurant.id, signal),
    [restaurant.id],
  );
  const { data, loading, error, retry } = useResource(loader);
  const [query, setQuery] = useState('');
  const filtered =
    data?.filter((row) =>
      `${row.ingredient?.name ?? ''} ${row.ingredientId}`
        .toLowerCase()
        .includes(query.toLowerCase().trim()),
    ) ?? [];
  const dateFormat = new Intl.DateTimeFormat('en-US', {
    timeZone: restaurant.timezone,
    dateStyle: 'medium',
    timeStyle: 'long',
  });
  return (
    <Panel
      title="Saved inventory"
      subtitle={`${restaurant.name} · timestamps in ${restaurant.timezone}`}
      action={
        <button className="button small" onClick={retry} disabled={loading}>
          <RefreshCw size={14} />
          Refresh balances
        </button>
      }
    >
      <ResourceState
        {...{ loading, error, retry }}
        empty={data?.length === 0}
        emptyTitle="No inventory records"
        emptyDescription="This restaurant has no saved ingredients or balances."
      />
      {data && data.length > 0 && (
        <>
          <div className="table-toolbar">
            <SearchInput
              value={query}
              onChange={setQuery}
              label="Search live ingredients"
              placeholder="Search name or ingredient ID…"
            />
          </div>
          {data.some((row) => !row.ingredient) && (
            <p className="info-box" role="alert">
              Some balances have no matching ingredient details. Their
              quantities are shown below; ask your backend teammate to check the
              records.
            </p>
          )}
          <ResourceState
            loading={false}
            error={null}
            retry={retry}
            empty={filtered.length === 0}
            emptyTitle="No matching ingredients"
            emptyDescription="Try another name or ingredient ID, or clear the search."
          />
          {filtered.length > 0 && (
            <div
              className="table-scroll"
              tabIndex={0}
              role="region"
              aria-label="Saved inventory table"
            >
              <table>
                <thead>
                  <tr>
                    <th scope="col">Ingredient</th>
                    <th scope="col">Status</th>
                    <th scope="col">On hand</th>
                    <th scope="col">Unit</th>
                    <th scope="col">Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map(({ ingredientId, ingredient, balance }) => (
                    <tr key={ingredientId}>
                      <th scope="row">
                        <span className="live-ingredient-name">
                          {ingredient
                            ? ingredient.name.trim()
                              ? ingredient.name
                              : 'Name not recorded'
                            : 'Missing ingredient details'}
                        </span>
                        <small className="muted">
                          Ingredient #{ingredientId}
                        </small>
                      </th>
                      <td>
                        {ingredient ? (
                          <Badge
                            tone={ingredient.is_active ? 'success' : 'neutral'}
                          >
                            {ingredient.is_active ? 'Active' : 'Inactive'}
                          </Badge>
                        ) : (
                          <Badge tone="warning">Unknown</Badge>
                        )}
                      </td>
                      <td className="text-strong">
                        {balance
                          ? inventoryQuantity(balance.quantity_on_hand)
                          : 'Not recorded'}
                      </td>
                      <td className="live-ingredient-name">
                        {ingredient?.unit.trim()
                          ? ingredient.unit
                          : 'Unit unavailable'}
                      </td>
                      <td>
                        {balance ? (
                          <time dateTime={balance.updated_at}>
                            {dateFormat.format(new Date(balance.updated_at))}
                          </time>
                        ) : (
                          'Not recorded'
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="table-footer">
            Showing {filtered.length} of {data.length} ingredients
            <span>Saved quantities · no unit conversion</span>
          </div>
        </>
      )}
      <p className="connection-note">
        A missing balance is not zero stock. These reads do not include
        low-stock thresholds, usage, waste, forecasts or stock value. Ingredient
        details and balances are loaded separately, so updates made during
        loading may need a refresh.
      </p>
    </Panel>
  );
}

export default function LiveInventoryPage() {
  const { restaurant, selectRestaurant } = useRestaurant();
  const { data, loading, error, retry } = useResource(getRestaurants);
  // Revalidate the remembered selection against the newly returned list.
  const selected = data?.find((r) => r.id === restaurant?.id) ?? null;
  return (
    <>
      <PageHeading
        eyebrow="SAVED STOCK"
        title="Your live inventory."
        description="Choose a restaurant to see its saved ingredients and balances. This view always reads your backend."
        action={<Badge tone="neutral">Read-only</Badge>}
      />
      <Panel
        title="Restaurant"
        action={
          <button className="button small" disabled={loading} onClick={retry}>
            <RefreshCw size={14} />
            Refresh restaurants
          </button>
        }
      >
        <ResourceState
          {...{ loading, error, retry }}
          empty={data?.length === 0}
          emptyTitle="No restaurants yet"
          emptyDescription="Ask your backend teammate to prepare the intended demo restaurant."
        />
        {data && data.length > 0 && (
          <div className="table-toolbar filter-controls">
            <label className="live-restaurant-picker">
              Restaurant
              <select
                aria-label="Restaurant"
                value={selected?.id ?? ''}
                onChange={(event) =>
                  selectRestaurant(
                    data.find((r) => String(r.id) === event.target.value) ??
                      null,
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
            {selected && (
              <span className="muted">
                {selected.currency} · {selected.timezone}
              </span>
            )}
          </div>
        )}
        {data && restaurant && !selected && (
          <p className="info-box">
            The previous restaurant is no longer in the returned list. Choose
            another restaurant.
          </p>
        )}
      </Panel>
      {selected && <SavedInventory key={selected.id} restaurant={selected} />}
      <p className="connection-note">
        <Link className="text-link" to="/inventory/consumption">
          Estimate ingredient usage from completed orders
        </Link>{' '}
        using current recipes. This does not change saved stock.
      </p>
      <p className="connection-note">
        Looking for the sample analytics?{' '}
        <Link className="text-link" to="/inventory">
          Open inventory demo
        </Link>
        . Its stock risks and usage figures are illustrative.
      </p>
    </>
  );
}
