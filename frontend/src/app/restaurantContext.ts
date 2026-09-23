import { createContext, useContext } from 'react';
import type { Restaurant } from '../features/connection/api';

export const RestaurantContext = createContext<{
  restaurant: Restaurant | null;
  selectRestaurant: (restaurant: Restaurant | null) => void;
} | null>(null);

export function useRestaurant() {
  const context = useContext(RestaurantContext);
  if (!context) throw new Error('RestaurantProvider is required');
  return context;
}
