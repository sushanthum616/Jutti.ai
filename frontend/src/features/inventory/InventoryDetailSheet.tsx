import { Link } from 'react-router-dom';
import { Icon, Sheet, SheetModule } from '../../jutti/app';
import { n, type InvRow } from './inventoryRows';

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
  if (!row) return null;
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
