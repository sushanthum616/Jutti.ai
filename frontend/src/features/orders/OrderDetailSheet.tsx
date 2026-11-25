import type { ReactNode } from 'react';
import { Sheet } from '../../jutti/app';
import { ToneChip } from './pageParts';
import { STATUS_META, timeFormatters, type OrderRow } from './orderModel';

export interface ItemLine {
  key: string | number;
  name: string;
  /** "Line #11 · Item #3" (live) */
  meta?: string;
  quantity: number;
  /** "USD 12.00" (live captured unit price) */
  price?: string;
}

/** The items module grid ("Menu item / Qty / Unit price") + optional order total. */
export function ItemLines({
  lines,
  total,
}: {
  lines: ReadonlyArray<ItemLine>;
  total?: string;
}) {
  const priced = lines.some((l) => l.price !== undefined);
  const cls = priced ? 'jt-od__row' : 'jt-od__row jt-od__row--two';
  return (
    <div role="table" aria-label="Order items" className="jt-od__table">
      <div role="row" className={`${cls} jt-od__row--head`}>
        <span role="columnheader">Menu item</span>
        <span role="columnheader" className="jt-od__num">
          Qty
        </span>
        {priced ? (
          <span role="columnheader" className="jt-od__num">
            Unit price
          </span>
        ) : null}
      </div>
      {lines.map((l) => (
        <div role="row" key={l.key} className={`${cls} jt-od__line`}>
          <span role="cell" className="jt-od__name">
            <span className="jt-od__dish">{l.name}</span>
            {l.meta ? <span className="jt-od__meta">{l.meta}</span> : null}
          </span>
          <span role="cell" className="jt-od__num jt-od__mono">
            × {l.quantity}
          </span>
          {priced ? (
            <span role="cell" className="jt-od__num jt-od__mono">
              {l.price}
            </span>
          ) : null}
        </div>
      ))}
      {total ? (
        <div className="jt-od__total">
          <span>Order total</span>
          <span className="jt-od__total-num">{total}</span>
        </div>
      ) : null}
    </div>
  );
}

/** Order detail (design `det` dialog): facts, items module, POS note, Done. */
export function OrderDetailSheet({
  order,
  restaurantName,
  timezone,
  currency,
  itemsTitle,
  itemsAction,
  note = 'Each line keeps the price it sold at, not today’s menu price. Completing or cancelling happens in your POS.',
  onClose,
  children,
}: {
  order: OrderRow;
  restaurantName: string;
  timezone: string;
  currency: string;
  itemsTitle: string;
  itemsAction?: ReactNode;
  note?: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const t = timeFormatters(timezone);
  const meta = STATUS_META[order.status];
  const facts: Array<[string, string]> = [
    ...(order.channel ? [['Channel', order.channel] as [string, string]] : []),
    ['Placed', t.full(order.placedAt)],
    [
      'Completed',
      order.completedAt ? t.full(order.completedAt) : 'Not recorded',
    ],
    [
      'Recorded by',
      typeof order.recordedBy === 'number'
        ? `User #${order.recordedBy}`
        : 'Not recorded',
    ],
    ['Currency', currency],
  ];
  return (
    <Sheet
      open
      onClose={onClose}
      width={560}
      className="jt-od"
      title={order.code}
      subtitle={`Order ${order.code.startsWith('#') ? order.code : `#${order.code}`} · ${restaurantName}`}
      footer={
        <button type="button" className="jt-od__done" onClick={onClose}>
          Done
        </button>
      }
    >
      <span className="jt-od__status">
        <ToneChip tone={meta.tone}>{meta.label}</ToneChip>
      </span>
      <dl className="jt-od__facts">
        {facts.map(([label, value]) => (
          <div key={label} className="jt-od__fact">
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <div className="jt-od__items">
        <div className="jt-od__items-head">
          <h3>{itemsTitle}</h3>
          {itemsAction}
        </div>
        {children}
      </div>
      <p className="jt-od__note">{note}</p>
    </Sheet>
  );
}
