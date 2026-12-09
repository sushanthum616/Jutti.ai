import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Icon, Sheet, SheetModule } from '../../jutti/app';
import type { InventoryFrontendState } from '../../types/phaseAContracts';
import { n, type InvRow } from './inventoryRows';
import { WasteQuickSheet } from './WasteQuickSheet';

const FACET_META: Record<
  InventoryFrontendState,
  { label: string; tone: 'good' | 'warn' | 'bad' | 'info' } | null
> = {
  CONFIGURED: null,
  LOW_STOCK: { label: 'Low stock', tone: 'warn' },
  UNKNOWN_STOCK: { label: 'Unknown stock', tone: 'warn' },
  THRESHOLD_UNCONFIGURED: { label: 'Threshold not set', tone: 'info' },
  MISSING_CATEGORY: { label: 'Missing category', tone: 'warn' },
  MISSING_CONVERSION: { label: 'Missing conversion', tone: 'warn' },
  INACTIVE: { label: 'Inactive', tone: 'info' },
};

/** Inventory.dc.html ingredient dialog: dark sheet with the quantity, facts and "Ask". */
export function InventoryDetailSheet({
  row,
  restaurantName,
  onClose,
}: {
  row: InvRow | null;
  restaurantName: string;
  onClose: () => void;
}) {
  const [wasteOpen, setWasteOpen] = useState(false);
  if (!row) return null;
  if (wasteOpen) {
    return (
      <WasteQuickSheet
        row={row}
        restaurantName={restaurantName}
        onClose={() => setWasteOpen(false)}
      />
    );
  }
  const d = row.demo;
  const unitText = (v: number) => `${n(v)} ${row.unit}`;
  const facts: Array<[string, string]> = d
    ? [
        ['Minimum stock', unitText(d.minimum)],
        ['Capacity', unitText(d.capacity)],
        ['Projected requirement', unitText(d.required)],
        ['Projected shortage', unitText(d.shortage)],
        ['7-day usage / waste', `${n(d.usage)} / ${n(d.waste)} ${row.unit}`],
        ['Supplier', d.supplier],
        ['Snapshot', row.updated ?? 'Not recorded'],
      ]
    : [
        ['Saved quantity', row.qty ?? 'Not recorded'],
        ['Unit', row.unit || 'Unit unavailable'],
        ['Ingredient record', row.missing ? 'Missing' : 'Found'],
        ['Balance updated', row.updated ?? 'Not recorded'],
      ];
  const sub = d ? d.category : row.unit || 'Unit unavailable';
  const question = `Review ${row.name} inventory at ${restaurantName}`;
  const extraFacets = (row.facets ?? [])
    .map((f) => ({ code: f, meta: FACET_META[f] }))
    .filter(
      (
        item,
      ): item is {
        code: InventoryFrontendState;
        meta: NonNullable<(typeof FACET_META)[InventoryFrontendState]>;
      } =>
        item.meta !== null &&
        item.meta.label.toLowerCase() !== row.status.label.toLowerCase(),
    );
  return (
    <Sheet
      open
      onClose={onClose}
      title={row.name}
      subtitle={
        <>
          <span className="jt-inv-mono">Ingredient #{row.id}</span> · {sub} ·{' '}
          {restaurantName}
        </>
      }
      footer={
        <div className="jt-inv-sheet-actions">
          <button
            type="button"
            className="jt-inv-sheet-close"
            onClick={onClose}
          >
            Close
          </button>
          {!row.inactive && !row.missing ? (
            <button
              type="button"
              className="jt-inv-sheet-close"
              onClick={() => setWasteOpen(true)}
            >
              Record waste
            </button>
          ) : null}
          <Link
            className="jt-inv-sheet-ask"
            to={`/assistant?question=${encodeURIComponent(question)}`}
          >
            Ask about this stock
            <Icon d="M7 17L17 7M9 7h8v8" size={14} strokeWidth={2.2} />
          </Link>
        </div>
      }
    >
      <SheetModule className="jt-inv-hero">
        <div className="jt-inv-hero__qty">
          <span className="jt-inv-hero__num">{row.qty ?? 'Not recorded'}</span>
          {row.qty !== null && row.unit ? (
            <span className="jt-inv-hero__unit">{row.unit} on hand</span>
          ) : null}
        </div>
        <div className="jt-inv-hero__chips">
          <span className={`jt-inv-chip jt-inv-chip--${row.status.tone}`}>
            {row.status.label}
          </span>
          {extraFacets.map((f) => (
            <span
              key={f.code}
              className={`jt-inv-chip jt-inv-chip--${f.meta.tone}`}
            >
              {f.meta.label}
            </span>
          ))}
        </div>
      </SheetModule>
      <SheetModule>
        <dl className="jt-inv-facts">
          {facts.map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      </SheetModule>
      <p className="jt-inv-sheet-note">
        {d
          ? 'Quantities and risk come from the inventory service. Restocking needs a manager’s review.'
          : 'A missing balance is not zero stock. These reads don’t include thresholds, usage, waste or stock value.'}
      </p>
    </Sheet>
  );
}
