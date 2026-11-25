import { useCallback, useState } from 'react';
import { Link } from 'react-router-dom';
import { useResource } from '../../hooks/useResource';
import { useRestaurant } from '../../app/restaurantContext';
import { exportCsv } from '../../utils/format';
import { Button } from '../../jutti';
import { RelayDots, ToneChip } from './pageParts';
import { getRestaurants, type Restaurant } from '../connection/api';
import { getRestaurantOrders, getOrderItems } from './liveApi';
import { OrdersView, type OrdersBody } from './OrdersView';
import { ItemLines, OrderDetailSheet } from './OrderDetailSheet';
import { fromSavedOrder, STATUS_META, type OrderRow } from './orderModel';

/** Saved item lines of one order (GET /restaurants/{id}/orders/{orderId}/items). */
function OrderItems({
  restaurant,
  order,
  onClose,
}: {
  restaurant: Restaurant;
  order: OrderRow;
  onClose: () => void;
}) {
  const orderId = Number(order.key);
  const loader = useCallback(
    (signal: AbortSignal) => getOrderItems(restaurant.id, orderId, signal),
    [restaurant.id, orderId],
  );
  const { data, loading, error, retry } = useResource(loader);
  return (
    <OrderDetailSheet
      order={order}
      restaurantName={restaurant.name}
      timezone={restaurant.timezone}
      currency={restaurant.currency}
      itemsTitle="Items · captured unit prices"
      itemsAction={
        <button
          type="button"
          className="jt-od__ccbtn"
          onClick={retry}
          disabled={loading}
        >
          Refresh items
        </button>
      }
      onClose={onClose}
    >
      {loading ? (
        <div
          role="status"
          aria-label="Loading saved lines…"
          className="jt-od__status-line"
        >
          <RelayDots />
          Loading saved lines…
        </div>
      ) : null}
      {error ? (
        <div role="alert" className="jt-od__msg">
          <strong>Couldn’t load the saved lines</strong>
          <span>{error}</span>
          <button type="button" className="jt-od__ccbtn" onClick={retry}>
            Try again
          </button>
        </div>
      ) : null}
      {data && data.length === 0 ? (
        <div className="jt-od__msg">
          <strong>No saved items</strong>
          <span>This order has no saved item lines.</span>
        </div>
      ) : null}
      {data && data.length > 0 ? (
        <ItemLines
          lines={data.map((item) => ({
            key: item.id,
            name: `Item #${item.menu_item_id}`,
            meta: `Line #${item.id}`,
            quantity: item.quantity,
            price: `${restaurant.currency} ${item.sale_price}`,
          }))}
        />
      ) : null}
    </OrderDetailSheet>
  );
}

function exportSaved(restaurant: Restaurant, list: OrderRow[]) {
  exportCsv(
    `jutti-orders-${restaurant.id}.csv`,
    ['Order ID', 'Status', 'Created UTC', 'Completed UTC', 'Recorded by user'],
    list.map((o) => [
      o.key,
      STATUS_META[o.status].label,
      o.placedAt,
      o.completedAt ?? '',
      typeof o.recordedBy === 'number' ? o.recordedBy : '',
    ]),
  );
}

/** Orders list for the selected restaurant (keyed by restaurant so switching resets it). */
function SavedOrders({
  restaurant,
  picker,
}: {
  restaurant: Restaurant;
  picker: Parameters<typeof OrdersView>[0]['picker'];
}) {
  const loader = useCallback(
    (signal: AbortSignal) => getRestaurantOrders(restaurant.id, signal),
    [restaurant.id],
  );
  const { data, loading, error, retry } = useResource(loader);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const rows = data ? data.map(fromSavedOrder) : null;
  const selected = rows?.find((r) => r.key === openKey) ?? null;
  const body: OrdersBody = loading
    ? { kind: 'loading', label: 'Reading saved orders from your POS…' }
    : error
      ? {
          kind: 'message',
          tone: 'error',
          title: 'Couldn’t load orders',
          body: <p>{error}</p>,
          actions: <Button onClick={retry}>Try again</Button>,
        }
      : rows && rows.length === 0
        ? {
            kind: 'message',
            tone: 'empty',
            title: 'No saved orders yet',
            body: (
              <p>
                This restaurant has no saved orders. Once your POS is connected,
                new orders show up here within a few minutes.
              </p>
            ),
            actions: (
              <>
                <Link className="jt-pbtn jt-pbtn--primary" to="/connection">
                  Connect POS
                </Link>
                <Button variant="glass" onClick={retry}>
                  Check again
                </Button>
              </>
            ),
          }
        : { kind: 'ready', rows: rows ?? [] };
  return (
    <OrdersView
      restaurantName={restaurant.name}
      timezone={restaurant.timezone}
      currency={restaurant.currency}
      picker={picker}
      chips={[
        {
          tone: 'muted',
          label: `${restaurant.currency} · ${restaurant.timezone}`,
        },
      ]}
      body={body}
      onRefresh={() => {
        setOpenKey(null);
        retry();
      }}
      refreshing={loading}
      onExport={
        rows && rows.length
          ? (list) => exportSaved(restaurant, list)
          : undefined
      }
      onOpen={(row) => setOpenKey(row.key)}
      detail={
        selected ? (
          <OrderItems
            key={selected.key}
            restaurant={restaurant}
            order={selected}
            onClose={() => setOpenKey(null)}
          />
        ) : null
      }
    />
  );
}

/** /orders/live: saved orders from the backend (read-only, no demo fallback). */
export default function LiveOrdersPage() {
  const { restaurant, selectRestaurant } = useRestaurant();
  const { data, loading, error, retry } = useResource(getRestaurants);
  const selected = data?.find((item) => item.id === restaurant?.id);
  const picker = {
    options: (data ?? []).map((r) => ({ id: r.id, label: r.name })),
    value: selected?.id ?? null,
    onPick: (id: number) =>
      selectRestaurant(data?.find((r) => r.id === id) ?? null),
    onRefresh: retry,
    refreshing: loading,
  };
  if (selected)
    return (
      <SavedOrders key={selected.id} restaurant={selected} picker={picker} />
    );

  const missing = !!data && data.length > 0 && !!restaurant;
  const body: OrdersBody = loading
    ? { kind: 'loading', label: 'Reading your restaurants…' }
    : error
      ? {
          kind: 'message',
          tone: 'error',
          title: 'Couldn’t load restaurants',
          body: <p>{error}</p>,
          actions: <Button onClick={retry}>Try again</Button>,
        }
      : data && data.length === 0
        ? {
            kind: 'message',
            tone: 'empty',
            title: 'No restaurants yet',
            body: (
              <p>
                Ask your backend teammate to prepare the intended demo
                restaurant.
              </p>
            ),
          }
        : {
            kind: 'message',
            tone: 'empty',
            title: 'Choose a restaurant',
            body: <p>Pick a restaurant above to see its saved orders.</p>,
          };
  return (
    <OrdersView
      restaurantName={null}
      timezone="UTC"
      currency=""
      picker={picker}
      chips={[]}
      banner={
        missing ? (
          <div role="status" className="jt-or-banner">
            <ToneChip tone="warn">Restaurant removed</ToneChip>
            <span>
              The restaurant you had open is no longer in the list. Choose
              another one above.
            </span>
          </div>
        ) : null
      }
      body={body}
      onOpen={() => undefined}
    />
  );
}
