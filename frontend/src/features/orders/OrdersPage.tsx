import { useState } from 'react';
import { getOrders } from './api';
import { useResource } from '../../hooks/useResource';
import { exportCsv } from '../../utils/format';
import { Button } from '../../jutti';
import { OrdersView, type OrdersBody } from './OrdersView';
import { ItemLines, OrderDetailSheet } from './OrderDetailSheet';
import { fromDemoOrder, money, STATUS_META, type OrderRow } from './orderModel';

/** Demo fixtures are recorded in UTC and USD. */
const TIMEZONE = 'UTC';
const CURRENCY = 'USD';
const SAMPLE_NAME = 'Demo sample';

/** /orders: the illustrative recent-order sample (demo fixtures, or GET /orders in api mode). */
export default function OrdersPage() {
  const { data, loading, error, retry } = useResource(getOrders);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const rows = data ? data.map(fromDemoOrder) : null;
  const selected = rows?.find((r) => r.key === openKey) ?? null;

  const body: OrdersBody = loading
    ? { kind: 'loading', label: 'Reading saved orders…' }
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
            body: <p>This sample has no orders yet.</p>,
          }
        : { kind: 'ready', rows: rows ?? [] };

  const exportRows = (list: OrderRow[]) =>
    exportCsv(
      'jutti-orders.csv',
      ['Order', 'Date UTC', 'Channel', 'Items', 'Total USD', 'Status'],
      list.map((o) => [
        o.code,
        o.placedAt,
        o.channel ?? '',
        (o.lines ?? []).map((l) => `${l.quantity} x ${l.name}`).join('; '),
        o.total !== null ? o.total.toFixed(2) : '',
        STATUS_META[o.status].label,
      ]),
    );

  return (
    <OrdersView
      restaurantName={SAMPLE_NAME}
      timezone={TIMEZONE}
      currency={CURRENCY}
      chips={[
        {
          tone: 'warn',
          label: 'Illustrative sample · not a full revenue ledger',
        },
        { tone: 'muted', label: `${CURRENCY} · UTC` },
      ]}
      body={body}
      onRefresh={() => {
        setOpenKey(null);
        retry();
      }}
      refreshing={loading}
      onExport={data ? exportRows : undefined}
      onOpen={(row) => setOpenKey(row.key)}
      detail={
        selected ? (
          <OrderDetailSheet
            order={selected}
            restaurantName={SAMPLE_NAME}
            timezone={TIMEZONE}
            currency={CURRENCY}
            itemsTitle="Items"
            note="This sample lists dishes and quantities; unit prices are not recorded. Completing or cancelling happens in your POS."
            onClose={() => setOpenKey(null)}
          >
            <ItemLines
              lines={(selected.lines ?? []).map((l) => ({
                key: l.name,
                name: l.name,
                quantity: l.quantity,
              }))}
              total={
                selected.total !== null ? money(selected.total) : undefined
              }
            />
          </OrderDetailSheet>
        ) : null
      }
    />
  );
}
