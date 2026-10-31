import type { ReactNode } from 'react';
import { useRestaurant } from '../app/restaurantContext';
import { getRestaurants, type Restaurant } from '../features/connection/api';
import { useResource } from '../hooks/useResource';
import { Panel, ResourceState } from './UI';
export default function RestaurantScope({
  children,
}: {
  children: (restaurant: Restaurant) => ReactNode;
}) {
  const { restaurant, selectRestaurant } = useRestaurant();
  const { data, loading, error, retry } = useResource(getRestaurants);
  const selected = data?.find((item) => item.id === restaurant?.id);
  return (
    <>
      <Panel
        title="Restaurant"
        action={
          <button className="button small" disabled={loading} onClick={retry}>
            Refresh restaurants
          </button>
        }
      >
        <ResourceState
          {...{ loading, error, retry }}
          empty={data?.length === 0}
          emptyTitle="No restaurants yet"
          emptyDescription="No restaurants were returned by the backend."
        />
        {data && data.length > 0 && (
          <label className="live-restaurant-picker">
            Restaurant
            <select
              aria-label="Restaurant"
              value={selected?.id ?? ''}
              onChange={(event) =>
                selectRestaurant(
                  data.find((item) => String(item.id) === event.target.value) ??
                    null,
                )
              }
            >
              <option value="">Choose a restaurant</option>
              {data.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name} (#{item.id})
                </option>
              ))}
            </select>
          </label>
        )}
        {data && restaurant && !selected && (
          <p className="info-box">
            The previous restaurant is no longer available. Choose another
            restaurant.
          </p>
        )}
      </Panel>
      {selected && children(selected)}
    </>
  );
}
