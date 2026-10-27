import { useCallback, useState } from 'react';
import { Link } from 'react-router-dom';
import { Badge, PageHeading, Panel, ResourceState } from '../../components/UI';
import { useResource } from '../../hooks/useResource';
import { useRestaurant } from '../../app/restaurantContext';
import { getRestaurants, type Restaurant } from '../connection/api';
import { getRestaurantOrders, getOrderItems } from './liveApi';

function OrderItems({
  restaurant,
  orderId,
}: {
  restaurant: Restaurant;
  orderId: number;
}) {
  const loader = useCallback(
    (signal: AbortSignal) => getOrderItems(restaurant.id, orderId, signal),
    [restaurant.id, orderId],
  );
  const { data, loading, error, retry } = useResource(loader);
  return (
    <Panel
      title={`Order #${orderId} items`}
      subtitle={`Captured unit prices · ${restaurant.currency}`}
      action={
        <button className="button small" onClick={retry} disabled={loading}>
          Refresh items
        </button>
      }
    >
      <ResourceState
        {...{ loading, error, retry }}
        empty={data?.length === 0}
        emptyTitle="No saved items"
        emptyDescription="This order has no saved item lines."
      />
      {data && data.length > 0 && (
        <div
          className="table-scroll"
          role="region"
          aria-label="Order items"
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                <th scope="col">Line</th>
                <th scope="col">Menu item ID</th>
                <th scope="col">Quantity</th>
                <th scope="col">Captured unit price</th>
              </tr>
            </thead>
            <tbody>
              {data.map((item) => (
                <tr key={item.id}>
                  <th scope="row">#{item.id}</th>
                  <td>#{item.menu_item_id}</td>
                  <td>{item.quantity}</td>
                  <td>
                    {restaurant.currency} {item.sale_price}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="connection-note">
        Each saved line is shown separately at its original unit price. Menu
        names and order totals are not available in this view.
      </p>
    </Panel>
  );
}
function SavedOrders({ restaurant }: { restaurant: Restaurant }) {
  const loader = useCallback(
    (signal: AbortSignal) => getRestaurantOrders(restaurant.id, signal),
    [restaurant.id],
  );
  const { data, loading, error, retry } = useResource(loader);
  const [orderId, setOrderId] = useState<number | null>(null);
  const selected = data?.find((order) => order.id === orderId);
  const dateFormat = new Intl.DateTimeFormat('en-US', {
    timeZone: restaurant.timezone,
    dateStyle: 'medium',
    timeStyle: 'long',
  });
  const timestamp = (value: string | null) =>
    value ? (
      <time dateTime={value}>{dateFormat.format(new Date(value))}</time>
    ) : (
      'Not recorded'
    );
  return (
    <>
      <Panel
        title="Saved orders"
        subtitle={`${restaurant.name} · timestamps in ${restaurant.timezone}`}
        action={
          <button
            className="button small"
            disabled={loading}
            onClick={() => {
              setOrderId(null);
              retry();
            }}
          >
            Refresh orders
          </button>
        }
      >
        <ResourceState
          {...{ loading, error, retry }}
          empty={data?.length === 0}
          emptyTitle="No saved orders"
          emptyDescription="This restaurant has no saved orders."
        />
        {data && data.length > 0 && (
          <div
            className="table-scroll"
            role="region"
            aria-label="Saved orders"
            tabIndex={0}
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">Order</th>
                  <th scope="col">Status</th>
                  <th scope="col">Created</th>
                  <th scope="col">Completed</th>
                  <th scope="col">Recorded by</th>
                </tr>
              </thead>
              <tbody>
                {data.map((order) => (
                  <tr key={order.id}>
                    <th scope="row">
                      <button
                        className="button small"
                        aria-pressed={selected?.id === order.id}
                        onClick={() => setOrderId(order.id)}
                      >
                        View order #{order.id}
                      </button>
                    </th>
                    <td>
                      <Badge
                        tone={
                          order.status === 'completed' ? 'success' : 'neutral'
                        }
                      >
                        {order.status}
                      </Badge>
                    </td>
                    <td>{timestamp(order.created_at)}</td>
                    <td>{timestamp(order.completed_at)}</td>
                    <td>
                      {order.recorded_by_user_id === null
                        ? 'Not recorded'
                        : `User #${order.recorded_by_user_id}`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && data.length > 0 && !selected && (
          <p className="connection-note">
            Select an order to view its saved items.
          </p>
        )}
      </Panel>
      {selected && (
        <OrderItems
          key={selected.id}
          restaurant={restaurant}
          orderId={selected.id}
        />
      )}
    </>
  );
}
export default function LiveOrdersPage() {
  const { restaurant, selectRestaurant } = useRestaurant();
  const { data, loading, error, retry } = useResource(getRestaurants);
  const selected = data?.find((item) => item.id === restaurant?.id);
  return (
    <>
      <PageHeading
        eyebrow="SAVED SALES"
        title="Your live orders."
        description="Inspect saved orders and their captured item prices from your backend."
        action={<Badge tone="neutral">Read-only</Badge>}
      />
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
                    data.find(
                      (item) => String(item.id) === event.target.value,
                    ) ?? null,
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
      {selected && <SavedOrders key={selected.id} restaurant={selected} />}
      <p className="connection-note">
        Order completion and cancellation are not available here.{' '}
        <Link className="text-link" to="/dashboard/live">
          View recorded sales totals
        </Link>{' '}
        or{' '}
        <Link className="text-link" to="/orders">
          explore the orders demo
        </Link>
        .
      </p>
    </>
  );
}
