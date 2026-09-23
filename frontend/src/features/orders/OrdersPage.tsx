import { useState } from 'react';
import { ArrowUpRight, Download, ShoppingBag } from 'lucide-react';
import { getOrders } from './api';
import { useResource } from '../../hooks/useResource';
import {
  Modal,
  PageHeading,
  Panel,
  ResourceState,
  SearchInput,
  StatusBadge,
} from '../../components/UI';
import type { Order } from '../../types/contracts';
import { currency, exportCsv, shortDate } from '../../utils/format';
export default function OrdersPage() {
  const { data, loading, error, retry } = useResource(getOrders);
  const [query, setQuery] = useState('');
  const [channel, setChannel] = useState('All channels');
  const [status, setStatus] = useState('All statuses');
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState<Order | null>(null);
  const filtered = (data ?? []).filter(
    (o) =>
      (channel === 'All channels' || o.channel === channel) &&
      (status === 'All statuses' || o.status === status) &&
      (o.id.toLowerCase().includes(query.toLowerCase()) ||
        o.items.some((i) =>
          i.name.toLowerCase().includes(query.toLowerCase()),
        )),
  );
  const visible = filtered.slice(page * 8, page * 8 + 8);
  return (
    <>
      <PageHeading
        eyebrow="EVERY ORDER TELLS A STORY"
        title="A clear view of every service."
        description="Browse orders, follow your sales channels, and look into the details."
        action={
          <button
            className="button"
            disabled={!data}
            onClick={() =>
              exportCsv(
                'restropilot-orders.csv',
                ['Order', 'Date UTC', 'Channel', 'Total USD', 'Status'],
                filtered.map((o) => [
                  o.id,
                  o.placed_at,
                  o.channel,
                  o.total,
                  o.status,
                ]),
              )
            }
          >
            <Download size={15} />
            Export orders
          </button>
        }
      />
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <Panel
          title="Recent orders"
          subtitle="Illustrative recent-order sample · not a full revenue ledger"
        >
          <div className="table-toolbar">
            <SearchInput
              value={query}
              onChange={(v) => {
                setQuery(v);
                setPage(0);
              }}
              label="Search orders"
              placeholder="Search order or dish…"
            />
            <div className="filter-controls">
              <select
                aria-label="Order channel"
                value={channel}
                onChange={(e) => {
                  setChannel(e.target.value);
                  setPage(0);
                }}
              >
                {['All channels', 'Dine-in', 'Takeaway', 'Delivery'].map(
                  (v) => (
                    <option key={v}>{v}</option>
                  ),
                )}
              </select>
              <select
                aria-label="Order status"
                value={status}
                onChange={(e) => {
                  setStatus(e.target.value);
                  setPage(0);
                }}
              >
                {['All statuses', 'Completed', 'Preparing', 'Cancelled'].map(
                  (v) => (
                    <option key={v}>{v}</option>
                  ),
                )}
              </select>
            </div>
          </div>
          <ResourceState
            loading={false}
            error={null}
            retry={retry}
            empty={!filtered.length}
            emptyTitle="No matching orders"
            emptyDescription="Try a different order number, dish, or filter."
          />
          {visible.length > 0 && (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Order</th>
                    <th>Date</th>
                    <th>Channel</th>
                    <th>Items</th>
                    <th>Total</th>
                    <th>Status</th>
                    <th aria-label="Details" />
                  </tr>
                </thead>
                <tbody>
                  {visible.map((o) => (
                    <tr key={o.id}>
                      <td>
                        <span className="order-id">{o.id}</span>
                      </td>
                      <td>
                        {shortDate(o.placed_at)}
                        <small className="cell-subtitle">
                          {new Date(o.placed_at).toLocaleTimeString('en-US', {
                            hour: '2-digit',
                            minute: '2-digit',
                            timeZone: 'UTC',
                          })}{' '}
                          UTC
                        </small>
                      </td>
                      <td>{o.channel}</td>
                      <td>
                        {o.items
                          .map((i) => `${i.quantity} × ${i.name}`)
                          .join(', ')}
                      </td>
                      <td className="text-strong">{currency(o.total)}</td>
                      <td>
                        <StatusBadge status={o.status} />
                      </td>
                      <td>
                        <button
                          className="icon-button"
                          aria-label={`View order ${o.id}`}
                          onClick={() => setSelected(o)}
                        >
                          <ArrowUpRight size={15} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="table-footer">
            <span>
              {filtered.length
                ? `${page * 8 + 1}–${Math.min(page * 8 + 8, filtered.length)} of ${filtered.length} orders`
                : '0 orders'}
            </span>
            <div className="pagination">
              <button
                className="button small"
                disabled={page === 0}
                onClick={() => setPage((p) => p - 1)}
              >
                Previous
              </button>
              <span>
                Page {page + 1} of {Math.max(1, Math.ceil(filtered.length / 8))}
              </span>
              <button
                className="button small"
                disabled={(page + 1) * 8 >= filtered.length}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </button>
            </div>
          </div>
        </Panel>
      )}
      {selected && (
        <Modal title={`Order ${selected.id}`} onClose={() => setSelected(null)}>
          <div className="detail-content">
            <StatusBadge status={selected.status} />
            <dl className="detail-list">
              <div>
                <dt>Channel</dt>
                <dd>{selected.channel}</dd>
              </div>
              <div>
                <dt>Date</dt>
                <dd>{shortDate(selected.placed_at)}</dd>
              </div>
            </dl>
            <h3>Items</h3>
            {selected.items.map((i) => (
              <div className="order-line" key={i.name}>
                <ShoppingBag size={18} />
                <span>{i.name}</span>
                <strong>× {i.quantity}</strong>
              </div>
            ))}
            <div className="order-total">
              <span>Order total</span>
              <strong>{currency(selected.total)}</strong>
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}
