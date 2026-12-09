import { useCallback, useMemo, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useResource } from '../../hooks/useResource';
import type { Restaurant } from '../connection/api';
import { getLiveInventory } from './liveApi';
import { InventoryScreen } from './InventoryScreen';
import { liveRows } from './inventoryRows';
import { RestaurantGate } from './RestaurantScope';
import { useRestaurantScope, type RestaurantScope } from './useRestaurantScope';

const FOOTNOTE: ReactNode = (
  <>
    A missing balance is not zero stock. Ingredient details and balances load
    separately, so a change made while loading may need a refresh.{' '}
    <Link to="/inventory/consumption">
      Estimate ingredient usage from completed orders
    </Link>{' '}
    or <Link to="/inventory/shortages">check a menu plan for shortages</Link>.
    Neither changes saved stock. Looking for the sample analytics?{' '}
    <Link to="/inventory">Open inventory demo</Link>.
  </>
);

const noop = () => undefined;

function SavedInventory({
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
  const loader = useCallback(
    (signal: AbortSignal) => getLiveInventory(restaurant.id, signal),
    // refreshKey re-reads the balances when the header refresh is pressed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [restaurant.id, refreshKey],
  );
  const { data, loading, error, retry } = useResource(loader);
  const rows = useMemo(
    () => (data ? liveRows(data, restaurant.timezone, restaurant.id) : null),
    [data, restaurant.timezone, restaurant.id],
  );
  return (
    <InventoryScreen
      source="live"
      scope={scope}
      restaurantName={restaurant.name.trim() || `Restaurant #${restaurant.id}`}
      sync={`Saved balances · ${restaurant.currency} · ${restaurant.timezone}`}
      rows={rows}
      loading={loading}
      error={error}
      retry={retry}
      onRefresh={onRefresh}
      attention={false}
      setAttention={noop}
      footnote={FOOTNOTE}
    />
  );
}

/** /inventory/live: the shared Inventory view on saved ingredients + balances (liveApi.ts). */
export default function LiveInventoryPage() {
  const scope = useRestaurantScope();
  const [refreshKey, setRefreshKey] = useState(0);
  const refresh = () => {
    scope.retry();
    setRefreshKey((k) => k + 1);
  };
  const selected = scope.selected;
  if (selected)
    return (
      <SavedInventory
        key={selected.id}
        scope={scope}
        restaurant={selected}
        refreshKey={refreshKey}
        onRefresh={refresh}
      />
    );
  return (
    <InventoryScreen
      source="live"
      scope={scope}
      gate={
        <RestaurantGate
          scope={scope}
          emptyCopy="Ask your backend teammate to prepare the intended demo restaurant."
          chooseCopy="Choose a restaurant to see its saved ingredients and balances. This view always reads your backend."
        />
      }
      restaurantName=""
      sync={scope.error ? 'Restaurants unavailable' : 'Choose a restaurant'}
      rows={null}
      loading={false}
      error={null}
      retry={scope.retry}
      onRefresh={refresh}
      attention={false}
      setAttention={noop}
      footnote={FOOTNOTE}
    />
  );
}
