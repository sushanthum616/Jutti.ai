import type { ReactNode } from 'react';
import { Sheet } from '../../jutti/app';
import {
  reconciliationFrontendState,
  type FinancialState,
  type InventoryEffect,
  type ReconciliationFrontendState,
  type ReconciliationState,
} from '../../types/phaseAContracts';
import { ToneChip, type Tone } from './pageParts';
import { STATUS_META, timeFormatters, type OrderRow } from './orderModel';

const RECONCILIATION_UI: Record<
  ReconciliationFrontendState,
  { label: string; tone: Tone }
> = {
  PENDING: { label: 'Pending reconciliation', tone: 'warn' },
  NEEDS_REVIEW: { label: 'Sale needs review', tone: 'bad' },
  RESOLVED: { label: 'Financial review resolved', tone: 'good' },
};

const RECONCILIATION_DETAIL: Record<ReconciliationState, string> = {
  PENDING: 'Waiting for coverage or complete payment evidence',
  MATCHED: 'Matched to POS payment',
  MISSING: 'Completed sale missing payment match',
  MANUALLY_RECORDED: 'Manually recorded',
  COMPLIMENTARY: 'Complimentary (not a stock return)',
  VOIDED: 'Voided (not a stock return)',
  REVIEWED: 'Reviewed',
};

const FINANCIAL_LABEL: Record<FinancialState, string> = {
  ACTIVE: 'Active',
  PARTIALLY_REFUNDED: 'Partially refunded',
  REFUNDED: 'Refunded',
  VOIDED: 'Voided',
};

const INVENTORY_EFFECT_LABEL: Record<InventoryEffect, string> = {
  PENDING_SETUP: 'Pending setup',
  APPLIED: 'Applied to inventory',
  NEEDS_REVIEW: 'Inventory needs review',
  NOT_APPLICABLE: 'Not applicable',
};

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
  const recon = order.reconciliation ?? null;
  const reconUi = recon
    ? RECONCILIATION_UI[reconciliationFrontendState(recon.reconciliationState)]
    : null;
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
      {recon && reconUi ? (
        <dl
          className="jt-od__facts"
          aria-label="Reconciliation and inventory effect"
        >
          <div className="jt-od__fact">
            <dt>Financial reconciliation</dt>
            <dd>
              <ToneChip tone={reconUi.tone}>{reconUi.label}</ToneChip>
            </dd>
          </div>
          <div className="jt-od__fact">
            <dt>Reconciliation status</dt>
            <dd>{RECONCILIATION_DETAIL[recon.reconciliationState]}</dd>
          </div>
          {recon.financialState ? (
            <div className="jt-od__fact">
              <dt>Payment fact</dt>
              <dd>{FINANCIAL_LABEL[recon.financialState]}</dd>
            </div>
          ) : null}
          {recon.reviewedByLabel ? (
            <div className="jt-od__fact">
              <dt>Reviewed by</dt>
              <dd>
                {recon.reviewedByLabel}
                {recon.reviewedAt ? ` · ${t.full(recon.reviewedAt)}` : ''}
              </dd>
            </div>
          ) : null}
          {recon.businessRecordReference ? (
            <div className="jt-od__fact">
              <dt>Business reference</dt>
              <dd>{recon.businessRecordReference}</dd>
            </div>
          ) : null}
          {recon.reasonCode ? (
            <div className="jt-od__fact">
              <dt>Resolution reason</dt>
              <dd>{recon.reasonCode}</dd>
            </div>
          ) : null}
          <div className="jt-od__fact">
            <dt>Inventory effect</dt>
            <dd>
              {INVENTORY_EFFECT_LABEL[recon.inventoryEffect]}
              {recon.inventoryOperationId
                ? ` (Op #${recon.inventoryOperationId})`
                : recon.inventoryReasonCode
                  ? ` (${recon.inventoryReasonCode})`
                  : ''}
            </dd>
          </div>
        </dl>
      ) : null}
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
