import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ICONS, Icon } from '../../jutti/app';
import { SourceChip } from '../../jutti';
import { cx } from '../../jutti/components/cx';
import { n, type InvRow } from './inventoryRows';

const SOURCES = [
  'Counts · Inventory',
  'Sales mix · POS',
  'Invoices · QuickBooks',
];
type Decision = 'approved' | 'dismissed';

/**
 * "Suggested reorders" aside. Demo data only: reorder suggestions come from the sample
 * thresholds. Live mode says plainly that the backend has no suggestions.
 */
export function InventoryAside({
  rows,
  live,
  onView,
  say,
}: {
  rows: InvRow[];
  live: boolean;
  onView: (r: InvRow) => void;
  say: (msg: string) => void;
}) {
  const [decisions, setDecisions] = useState<Record<number, Decision>>({});
  const recs = live
    ? []
    : rows
        .filter((r) => r.demo && r.demo.low && r.demo.shortage > 0)
        .slice(0, 2);
  const decide = (id: number, d: Decision | null) =>
    setDecisions((prev) => {
      const next = { ...prev };
      if (d) next[id] = d;
      else delete next[id];
      return next;
    });
  return (
    <aside className="jt-inv-aside mg" aria-label="Inventory agent">
      <div className="jt-inv-aside__head">
        <h2 className="jt-inv-aside__title">Suggested reorders</h2>
        <span className="jt-inv-agent">
          <span className="jt-inv-agent__icon" aria-hidden="true">
            <Icon d={ICONS.box} size={11} strokeWidth={2.6} color="#FFFFFF" />
          </span>
          Inventory agent
        </span>
      </div>
      <span className="jt-inv-aside__copy">
        {live
          ? 'Reorder suggestions aren’t available from the current backend. Saved balances have no thresholds, so nothing is flagged.'
          : 'The agent suggests. You decide. Nothing is ordered until you approve.'}
      </span>
      {recs.map((r) => {
        const d = r.demo!;
        const critical = d.critical;
        const decision = decisions[r.id];
        return (
          <article key={r.id} className="jt-rec">
            <div className="jt-rec__top">
              <span className="jt-rec__eyebrow">
                Recommendation · Inventory
              </span>
              <span className={cx('jt-inv-sev', critical && 'jt-inv-sev--bad')}>
                {critical ? 'Critical' : 'Low'}
              </span>
            </div>
            <h3 className="jt-rec__title">
              Reorder {n(Math.ceil(d.capacity - d.quantity))} {r.unit}{' '}
              {r.name.toLowerCase()} from {d.supplier}
            </h3>
            <span className="jt-inv-rec-why">
              On hand {r.qty} {r.unit}, minimum {n(d.minimum)}. Projected
              requirement is about {n(d.required)} {r.unit}.
            </span>
            <div className="jt-rec__sources">
              {SOURCES.map((s) => (
                <SourceChip key={s} kind="tag">
                  {s}
                </SourceChip>
              ))}
            </div>
            {decision ? (
              <div role="status" className="jt-inv-rec-done">
                <span
                  className={cx(
                    'jt-inv-chip',
                    decision === 'approved' && 'jt-inv-chip--good',
                  )}
                >
                  {decision === 'approved' ? 'Approved' : 'Dismissed'}
                </span>
                <span>
                  {decision === 'approved'
                    ? 'Added to a draft order (sample data).'
                    : 'Hidden for this count.'}
                </span>
                <button
                  type="button"
                  className="jt-inv-rec-done__undo"
                  onClick={() => decide(r.id, null)}
                >
                  Undo
                </button>
              </div>
            ) : (
              <div className="jt-rec__actions">
                <button
                  type="button"
                  className="jt-rec__btn jt-rec__btn--primary"
                  onClick={() => {
                    decide(r.id, 'approved');
                    say(`Draft order updated · ${r.name}`);
                  }}
                >
                  Approve
                </button>
                <button
                  type="button"
                  className="jt-rec__btn jt-rec__btn--secondary"
                  onClick={() => onView(r)}
                >
                  View
                </button>
                <button
                  type="button"
                  className="jt-rec__btn jt-rec__btn--dismiss"
                  onClick={() => decide(r.id, 'dismissed')}
                >
                  Dismiss
                </button>
              </div>
            )}
          </article>
        );
      })}
      <Link
        to={`/assistant?question=${encodeURIComponent('Review my stock levels')}`}
        className="jt-inv-btn jt-inv-btn--glass"
      >
        Ask JUTTI.AI about stock
      </Link>
    </aside>
  );
}
