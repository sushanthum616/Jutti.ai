import { useState, type ReactNode } from 'react';
import { RestaurantContext } from './restaurantContext';
import type { Restaurant } from '../features/connection/api';

export default function RestaurantProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [restaurant, selectRestaurant] = useState<Restaurant | null>(null);
  return (
    <RestaurantContext.Provider value={{ restaurant, selectRestaurant }}>
      {children}
    </RestaurantContext.Provider>
  );
}
