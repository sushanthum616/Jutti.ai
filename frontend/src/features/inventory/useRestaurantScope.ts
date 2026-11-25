import { useState } from 'react';
import { useRestaurant } from '../../app/restaurantContext';
import { useResource } from '../../hooks/useResource';
import { getRestaurants, type Restaurant } from '../connection/api';

/**
 * Restaurant list + remembered selection for the live inventory pages.
 *
 * Same semantics as the old pages: the remembered restaurant is revalidated against the
 * freshly returned list (a removed one is no longer "selected"), errors clear the list,
 * and an empty list is a real empty state. One addition for the single header refresh
 * button: while the list is re-read, the previous list stays on screen, so a refresh does
 * not unmount the page's draft (shortage plan, usage dates) unless the restaurant is gone.
 */
export function useRestaurantScope() {
  const { restaurant, selectRestaurant } = useRestaurant();
  const { data, loading, error, retry } = useResource(getRestaurants);
  const [kept, setKept] = useState<Restaurant[] | null>(null);
  // Adjust state while rendering (React's documented pattern), no effect needed.
  if (data && data !== kept) setKept(data);
  if (error && kept) setKept(null);
  const list = data ?? (loading ? kept : null);
  const selected = list?.find((r) => r.id === restaurant?.id) ?? null;
  return {
    restaurants: list,
    /** First load only (a refresh keeps the previous list). */
    loading: loading && !list,
    refreshing: loading,
    error,
    retry,
    selected,
    /** A restaurant was remembered but is not in the returned list. */
    stale: !!list && !!restaurant && !selected,
    select: (r: Restaurant) => selectRestaurant(r),
  };
}

export type RestaurantScope = ReturnType<typeof useRestaurantScope>;

/** Name shown in the chooser; adds the id when two restaurants share a name. */
export function restaurantLabel(r: Restaurant, all: Restaurant[]): string {
  const name = r.name.trim() || 'Name not recorded';
  const twins = all.filter((x) => x.name.trim() === r.name.trim()).length;
  return twins > 1 ? `${name} #${r.id}` : name;
}
