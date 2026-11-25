import { Button } from '../../jutti';
import { Icon, useIsPhone } from '../../jutti/app';
import { FilterSeg, PAGE_ICONS, RoundButton, ToneChip } from './pageParts';
import {
  CHANNELS,
  EMPTY_FILTERS,
  STATUS_META,
  itemCount,
  itemsText,
  money,
  paginate,
  timeFormatters,
  type ChannelFilter,
  type OrderFilters,
  type OrderRow,
  type StatusFilter,
} from './orderModel';

const CHANNEL_OPTIONS: Array<{ id: ChannelFilter; label: string }> = [
  { id: 'all', label: 'All channels' },
  ...CHANNELS.map((c) => ({ id: c, label: c })),
];
const STATUS_OPTIONS: Array<{ id: StatusFilter; label: string }> = [
  { id: 'all', label: 'All statuses' },
  { id: 'open', label: 'Open' },
  { id: 'completed', label: 'Completed' },
  { id: 'cancelled', label: 'Cancelled' },
];
/** Desktop grid columns (design `cols`); live has no channel / items / total. */
const COLS_FULL =
  '92px minmax(112px,1fr) 78px minmax(150px,2fr) 72px 98px 44px';
const COLS_LIVE = 'minmax(120px,1fr) minmax(150px,1.4fr) 98px 44px';

function NoRows({ onClear, phone }: { onClear: () => void; phone: boolean }) {
  return (
    <div
      role="row"
      className={phone ? 'jt-or-none jt-or-none--phone' : 'jt-or-none'}
    >
      <span role="cell" className="jt-or-none__title">
        No matching orders
      </span>
      <span role="cell" className="jt-or-none__copy">
        Try a different order number, dish or filter.
      </span>
      <Button variant="glass" onClick={onClear}>
        Clear filters
      </Button>
    </div>
  );
}

/** "Saved orders" panel: search, channel/status filters, table (desktop) or rows (phone), pager. */
export function OrdersTable({
  rows,
  filtered,
  filters,
  setFilters,
  page,
  setPage,
  restaurantName,
  timezone,
  onOpen,
}: {
  rows: OrderRow[];
  filtered: OrderRow[];
  filters: OrderFilters;
  setFilters: (update: (f: OrderFilters) => OrderFilters) => void;
  page: number;
  setPage: (page: number) => void;
  restaurantName: string;
  timezone: string;
  onOpen: (row: OrderRow) => void;
}) {
  const phone = useIsPhone();
  const full = rows.every(
    (r) => r.channel !== null && r.lines !== null && r.total !== null,
  );
  const t = timeFormatters(timezone);
  const view = paginate(filtered, page);
  const update = (patch: Partial<OrderFilters>) => {
    setFilters((f) => ({ ...f, ...patch }));
    setPage(0);
  };
  const clear = () => {
    setFilters(() => EMPTY_FILTERS);
    setPage(0);
  };
  const cols = full ? COLS_FULL : COLS_LIVE;
  const doneText = (o: OrderRow) =>
    o.completedAt
      ? `Done ${t.clock(o.completedAt)}`
      : o.status === 'open'
        ? 'In progress'
        : o.status === 'completed'
          ? 'Done'
          : 'Not completed';
  const byText = (o: OrderRow) =>
    o.recordedBy === undefined
      ? null
      : o.recordedBy === null
        ? 'No recorder'
        : `by User #${o.recordedBy}`;
  const phoneNums = (o: OrderRow) =>
    [
      `${t.day(o.placedAt)} ${t.clock(o.placedAt)}`,
      o.lines ? itemCount(o.lines) : null,
      o.total !== null ? money(o.total) : null,
    ]
      .filter(Boolean)
      .join(' · ');

  return (
    <section className="jt-or-panel mg" aria-label="Saved orders">
      <div className="jt-or-panel__head">
        <div className="jt-or-panel__titles">
          <h2 className="jt-or-h2">Saved orders</h2>
          <span className="jt-or-sub">
            {restaurantName ? `${restaurantName} · ` : ''}times in {timezone}
          </span>
        </div>
        <label className="jt-vh" htmlFor="or-find">
          Search orders
        </label>
        <input
          id="or-find"
          type="search"
          className="jt-or-find"
          placeholder={full ? 'Search order or dish…' : 'Search order number…'}
          value={filters.query}
          onChange={(e) => update({ query: e.target.value })}
        />
      </div>
      <div className="jt-or-filters">
        {full ? (
          <FilterSeg
            label="Channel"
            options={CHANNEL_OPTIONS}
            value={filters.channel}
            onPick={(channel) => update({ channel })}
          />
        ) : null}
        <FilterSeg
          label="Status"
          options={STATUS_OPTIONS}
          value={filters.status}
          onPick={(status) => update({ status })}
        />
      </div>

      {phone ? (
        <ul aria-label="Saved orders" className="jt-or-list">
          {view.visible.map((o) => {
            const meta = STATUS_META[o.status];
            return (
              <li key={o.key}>
                <button
                  type="button"
                  className="jt-or-mrow"
                  aria-label={`View order ${o.code}, ${meta.label}, ${phoneNums(o)}`}
                  onClick={() => onOpen(o)}
                >
                  <span className="jt-or-mrow__body">
                    <span className="jt-or-mrow__top">
                      <span className="jt-or-mrow__title">
                        <span className="jt-or-mono">{o.code}</span>
                        {o.channel ? (
                          <span className="jt-or-soft"> · {o.channel}</span>
                        ) : null}
                      </span>
                      <ToneChip tone={meta.tone}>{meta.label}</ToneChip>
                    </span>
                    <span className="jt-or-mrow__nums">{phoneNums(o)}</span>
                  </span>
                  <Icon
                    d={PAGE_ICONS.chevron}
                    size={16}
                    strokeWidth={2.2}
                    color="#55565C"
                  />
                </button>
              </li>
            );
          })}
          {view.visible.length === 0 ? (
            <li>
              <NoRows onClear={clear} phone />
            </li>
          ) : null}
        </ul>
      ) : (
        <div
          className="jt-or-scroll"
          role="region"
          aria-label="Orders table"
          tabIndex={0}
        >
          <div
            role="table"
            aria-label="Saved orders"
            className={full ? 'jt-or-tbl' : 'jt-or-tbl jt-or-tbl--live'}
          >
            <div
              role="row"
              className="jt-or-tr jt-or-tr--head"
              style={{ gridTemplateColumns: cols }}
            >
              <span role="columnheader">Order</span>
              <span role="columnheader">Placed</span>
              {full ? <span role="columnheader">Channel</span> : null}
              {full ? <span role="columnheader">Items</span> : null}
              {full ? (
                <span role="columnheader" className="jt-or-right">
                  Total
                </span>
              ) : null}
              <span role="columnheader">Status</span>
              <span role="columnheader">
                <span className="jt-vh">Details</span>
              </span>
            </div>
            {view.visible.map((o, i) => {
              const meta = STATUS_META[o.status];
              const by = byText(o);
              return (
                <div
                  role="row"
                  key={o.key}
                  className="jt-or-tr"
                  style={{
                    gridTemplateColumns: cols,
                    animationDelay: `${0.5 + i * 0.04}s`,
                  }}
                >
                  <span role="rowheader" className="jt-or-stack">
                    <span className="jt-or-code">{o.code}</span>
                    {by ? <span className="jt-or-small">{by}</span> : null}
                  </span>
                  <span role="cell" className="jt-or-stack jt-or-13">
                    <time dateTime={o.placedAt}>{t.placed(o.placedAt)}</time>
                    <span className="jt-or-small">{doneText(o)}</span>
                  </span>
                  {full ? (
                    <span role="cell" className="jt-or-13">
                      {o.channel}
                    </span>
                  ) : null}
                  {full && o.lines ? (
                    <span
                      role="cell"
                      className="jt-or-items"
                      title={itemsText(o.lines)}
                    >
                      {itemsText(o.lines)}
                    </span>
                  ) : null}
                  {full && o.total !== null ? (
                    <span role="cell" className="jt-or-total">
                      {money(o.total)}
                    </span>
                  ) : null}
                  <span role="cell">
                    <ToneChip tone={meta.tone}>{meta.label}</ToneChip>
                  </span>
                  <span role="cell" className="jt-or-endcell">
                    <RoundButton
                      label={`View order ${o.code}`}
                      icon={PAGE_ICONS.arrow}
                      onClick={() => onOpen(o)}
                    />
                  </span>
                </div>
              );
            })}
            {view.visible.length === 0 ? (
              <NoRows onClear={clear} phone={false} />
            ) : null}
          </div>
        </div>
      )}

      <div className="jt-or-pager">
        <span className="jt-or-13 jt-or-soft">{view.rangeText}</span>
        <div className="jt-or-pager__btns">
          <Button
            variant="glass"
            disabled={view.page === 0}
            onClick={() => setPage(view.page - 1)}
          >
            Previous
          </Button>
          <span className="jt-or-13 jt-or-soft">
            Page {view.page + 1} of {view.pageCount}
          </span>
          <Button
            variant="glass"
            disabled={view.page >= view.pageCount - 1}
            onClick={() => setPage(view.page + 1)}
          >
            Next
          </Button>
        </div>
      </div>
    </section>
  );
}
