import { useCallback, useState } from 'react';
import { Link } from 'react-router-dom';
import { SourceChip } from '../../../jutti';
import { Sheet } from '../../../jutti/app';
import { useResource } from '../../../hooks/useResource';
import type { getHistory } from '../reportApi';
import { RoundButton, ToneChip } from '../../orders/pageParts';
import { HistoryGate, ReportHistory, type HistoryState } from './ReportHistory';
import { ReportWaste } from './ReportWaste';
import {
  REC_LABEL,
  savedQuantity,
  signedQuantity,
  when,
  type ReportRestaurant,
  type StockRow,
} from './reportModel';

export type HistoryLoader = (
  ingredientId: number,
  before: number | null,
  signal: AbortSignal,
) => ReturnType<typeof getHistory>;

type Tab = 'history' | 'waste';
const TABS: ReadonlyArray<{ id: Tab; label: string }> = [
  { id: 'history', label: 'Movement history' },
  { id: 'waste', label: 'Recorded waste' },
];

interface BodyProps {
  restaurant: ReportRestaurant;
  row: StockRow;
  history: HistoryState | null;
  onClose: () => void;
  phone: boolean;
}

function Recount({ name, gap }: { name: string; gap: string }) {
  const [shown, setShown] = useState(true);
  if (!shown) return null;
  return (
    <div className="jt-insight jt-rp-rec">
      <div className="jt-insight__top">
        <span className="jt-insight__eyebrow">
          Suggestion · Inventory agent
        </span>
        <ToneChip tone="bad">{gap} gap</ToneChip>
      </div>
      <span className="jt-insight__title">
        Recount {name} before tomorrow’s prep
      </span>
      <span className="jt-insight__body">
        Saved stock and the ledger disagree by {gap}. A count will show which
        number is right. Nothing changes until you record it.
      </span>
      <div className="jt-insight__tags">
        <SourceChip kind="tag">Stock ledger · Inventory</SourceChip>
      </div>
      <div className="jt-insight__actions">
        <Link
          className="jt-pbtn jt-pbtn--primary"
          to={`/assistant?question=${encodeURIComponent(`Why is ${name} different from the ledger?`)}`}
        >
          Ask why
        </Link>
        <button
          type="button"
          className="jt-pbtn jt-pbtn--ghost"
          onClick={() => setShown(false)}
        >
          Dismiss
        </button>
      </div>
    </div>
  );
}

function InspectorBody({
  restaurant,
  row,
  history,
  onClose,
  phone,
}: BodyProps) {
  const [tab, setTab] = useState<Tab>('history');
  const rec = history?.data?.reconciliation;
  const name = row.name.trim() || 'Name not recorded';
  const facts: Array<{ label: string; value: string; bad?: boolean }> = rec
    ? [
        {
          label: 'Saved balance',
          value: savedQuantity(rec.quantity_on_hand, row.unit),
        },
        {
          label: 'Ledger balance',
          value: savedQuantity(rec.ledger_quantity, row.unit),
        },
        {
          label: 'Difference',
          value:
            rec.difference === null
              ? 'Not recorded'
              : signedQuantity(rec.difference, row.unit),
          bad: rec.difference !== null && rec.difference !== '0.0000',
        },
        {
          label: 'Stock updated',
          value: when(rec.stock_updated_at, restaurant.timezone, 'short'),
        },
        { label: 'Total movements', value: String(rec.movement_count) },
      ]
    : [
        {
          label: 'Saved balance',
          value: savedQuantity(row.quantity_on_hand, row.unit),
        },
        {
          label: 'Threshold',
          value:
            row.threshold_quantity === null
              ? 'Not configured'
              : savedQuantity(
                  row.threshold_quantity,
                  row.threshold_unit ?? row.unit,
                ),
        },
        {
          label: 'Stock updated',
          value: when(row.stock_updated_at, restaurant.timezone, 'short'),
        },
      ];
  const gap =
    rec?.status === 'discrepancy' && rec.difference
      ? signedQuantity(rec.difference, row.unit)
      : null;
  return (
    <>
      {phone ? null : (
        <div className="jt-rp-insp__head">
          <div className="jt-rp-insp__titles">
            <span className="jt-rp-eyebrow">
              Ingredient #{row.ingredient_id}
            </span>
            <h2 className="jt-rp-insp__name">{name}</h2>
          </div>
          <RoundButton
            label="Close ingredient"
            icon="M7 7l10 10M17 7L7 17"
            onClick={onClose}
          />
        </div>
      )}
      <span className="jt-rp-chips">
        <ToneChip tone={row.is_active ? 'ink' : 'info'}>
          {row.is_active ? 'Active' : 'Inactive'}
        </ToneChip>
        {rec ? (
          <ToneChip tone={REC_LABEL[rec.status].tone}>
            {REC_LABEL[rec.status].label}
          </ToneChip>
        ) : null}
      </span>
      <dl className="jt-rp-facts">
        {facts.map((f) => (
          <div key={f.label}>
            <dt>{f.label}</dt>
            <dd className={f.bad ? 'is-bad' : undefined}>{f.value}</dd>
          </div>
        ))}
      </dl>
      {gap ? <Recount name={name} gap={gap} /> : null}
      <div
        role="tablist"
        aria-label="Ingredient report"
        className="jt-fseg jt-rp-tabs"
      >
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            className={tab === t.id ? 'jt-fseg__btn is-on' : 'jt-fseg__btn'}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div
        role="tabpanel"
        aria-label={tab === 'history' ? 'Movement history' : 'Recorded waste'}
        className="jt-rp-panel"
      >
        {tab === 'history' ? (
          history ? (
            <ReportHistory
              restaurant={restaurant}
              ingredientId={row.ingredient_id}
              state={history}
            />
          ) : (
            <HistoryGate />
          )
        ) : (
          <ReportWaste
            restaurant={restaurant}
            ingredientId={row.ingredient_id}
          />
        )}
      </div>
    </>
  );
}

function WithHistory(
  props: Omit<BodyProps, 'history'> & { loadPage: HistoryLoader },
) {
  const { loadPage, row } = props;
  const ingredientId = row.ingredient_id;
  const [cursors, setCursors] = useState<(number | null)[]>([null]);
  const before = cursors.at(-1) ?? null;
  const loader = useCallback(
    (signal: AbortSignal) => loadPage(ingredientId, before, signal),
    [loadPage, ingredientId, before],
  );
  const { data, loading, error, retry } = useResource(loader);
  const state: HistoryState = {
    data,
    loading,
    error,
    retry,
    page: cursors.length,
    newer: () => setCursors((c) => c.slice(0, -1)),
    older: () => {
      const next = data?.next_before_movement_id;
      if (next) setCursors((c) => [...c, next]);
    },
    refresh: () => {
      setCursors([null]);
      retry();
    },
  };
  return <InspectorBody {...props} history={state} />;
}

function Body(
  props: Omit<BodyProps, 'history'> & { loadHistory?: HistoryLoader },
) {
  const { loadHistory, ...rest } = props;
  return loadHistory ? (
    <WithHistory {...rest} loadPage={loadHistory} />
  ) : (
    <InspectorBody {...rest} history={null} />
  );
}

/** Ingredient inspector: frosted aside on desktop, bottom sheet on phone. */
export function ReportInspector({
  restaurant,
  row,
  loadHistory,
  onClose,
  phone,
}: {
  restaurant: ReportRestaurant;
  row: StockRow | null;
  loadHistory?: HistoryLoader;
  onClose: () => void;
  phone: boolean;
}) {
  if (phone)
    return row ? (
      <Sheet
        open
        onClose={onClose}
        tone="light"
        title={row.name.trim() || 'Name not recorded'}
        subtitle={`Ingredient #${row.ingredient_id}`}
        className="jt-rp-sheet"
      >
        <Body
          key={row.ingredient_id}
          restaurant={restaurant}
          row={row}
          loadHistory={loadHistory}
          onClose={onClose}
          phone
        />
      </Sheet>
    ) : null;
  return (
    <aside className="jt-rp-insp mg" aria-label="Ingredient inspector">
      {row ? (
        <Body
          key={row.ingredient_id}
          restaurant={restaurant}
          row={row}
          loadHistory={loadHistory}
          onClose={onClose}
          phone={false}
        />
      ) : (
        <div className="jt-rp-insp__empty">
          <h2 className="jt-rp-insp__pick">Pick an ingredient</h2>
          <p>
            Use the arrow on any row to see its ledger balance, movement history
            and recorded waste.
          </p>
        </div>
      )}
    </aside>
  );
}
