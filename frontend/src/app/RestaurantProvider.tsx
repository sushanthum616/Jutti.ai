import { getSession, subscribeSession } from '../features/auth/session';
import { useState, useSyncExternalStore, type ReactNode } from 'react';
import { RestaurantContext } from './restaurantContext';
import type { Restaurant } from '../features/connection/api';

export default function RestaurantProvider({
  children,
}: {
  children: ReactNode;
}) {
  const session = useSyncExternalStore(subscribeSession, getSession);
  const [selection, setSelection] = useState<{
    revision: number;
    restaurant: Restaurant | null;
  }>({ revision: session.revision, restaurant: null });
  const restaurant =
    selection.revision === session.revision ? selection.restaurant : null;
  const selectRestaurant = (restaurant: Restaurant | null) =>
    setSelection({ revision: session.revision, restaurant });
  return (
    <RestaurantContext.Provider value={{ restaurant, selectRestaurant }}>
      {children}
    </RestaurantContext.Provider>
  );
}
