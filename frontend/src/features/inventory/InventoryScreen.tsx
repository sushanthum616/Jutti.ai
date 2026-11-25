import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ICONS, KpiGrid, Panel, useIsPhone } from '../../jutti/app';
import { exportCsv } from '../../utils/format';
import { InventoryAside } from './InventoryAside';
import { InventoryDetailSheet } from './InventoryDetailSheet';
import { InventoryHeader } from './InventoryHeader';
import { InventorySummary, InventoryKpis } from './InventorySummary';
import {
  InventoryPhoneList,
  InventoryTable,
  type InvView,
} from './InventoryTable';
import {
  EmptyCard,
  ErrorCard,
  LoadingCard,
  Notice,
  PageToast,
  SkeletonRows,
} from './InventoryStates';
import { matches, type InvRow } from './inventoryRows';
import type { RestaurantScope } from './useRestaurantScope';
import './inventory-common.css';
import './inventory.css';

const ALL = 'All categories';
const TOAST_MS = 2600;

export interface InventoryScreenProps {
  source: 'demo' | 'live';
  scope?: RestaurantScope;
  /** Shown instead of content (live: no restaurant chosen yet / list states). */
  gate?: ReactNode;
  restaurantName: string;
  sync: string;
  rows: InvRow[] | null;
  loading: boolean;
  error: string | null;
  retry: () => void;
  onRefresh: () => void;
  /** Demo "Needs attention" filter lives in the URL (?status=attention). */
  attention: boolean;
  setAttention: (on: boolean) => void;
  footnote: ReactNode;
}

function useToast() {
  const [toast, setToast] = useState('');
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  return {
    toast,
    say: (msg: string) => {
      window.clearTimeout(timer.current);
      setToast(msg);
      timer.current = window.setTimeout(() => setToast(''), TOAST_MS);
    },
  };
}

/** The shared Inventory screen: one view for the demo fixtures and the live backend. */
export function InventoryScreen(props: InventoryScreenProps) {
  const { source, scope, gate, rows, loading, error, retry, attention } = props;
  const live = source === 'live';
  const phone = useIsPhone();
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState(ALL);
  const [view, setView] = useState<InvView>('stock');
  const [selected, setSelected] = useState<InvRow | null>(null);
  const { toast, say } = useToast();

  const all = rows ?? [];
  const filtered = all.filter(
    (r) =>
      (!attention || !!r.demo?.low) &&
      (category === ALL || r.demo?.category === category) &&
      matches(r, query),
  );
  const ready = !gate && !!rows && rows.length > 0;

  const doExport = () => {
    if (live)
      exportCsv(
        `jutti-inventory-${props.restaurantName.toLowerCase().replace(/\W+/g, '-')}.csv`,
        [
          'Ingredient',
          'Ingredient ID',
          'Status',
          'Quantity',
          'Unit',
          'Updated',
        ],
        filtered.map((r) => [
          r.name,
          r.id,
          r.status.label,
          r.qty ?? 'Not recorded',
          r.unit,
          r.updated ?? 'Not recorded',
        ]),
      );
    else
      exportCsv(
        'jutti-inventory.csv',
        ['Ingredient', 'Quantity', 'Unit', 'Status', 'Required', 'Shortage'],
        filtered.map((r) => [
          r.name,
          r.qty ?? '',
          r.unit,
          r.status.label,
          r.demo!.required,
          r.demo!.shortage,
        ]),
      );
    say(`Exported ${filtered.length} rows`);
  };

  const syncState =
    error || scope?.error
      ? 'error'
      : loading || scope?.loading
        ? 'loading'
        : 'ready';

  let content: ReactNode;
  if (gate) content = gate;
  else if (loading)
    content = (
      <LoadingCard message="Inventory agent is reading ingredients and saved balances…">
        <div className="jt-inv-skel-kpis" aria-hidden="true">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="jt-inv-skel-kpi" />
          ))}
        </div>
        <SkeletonRows />
      </LoadingCard>
    );
  else if (error)
    content = (
      <ErrorCard
        chip="Couldn't load inventory"
        title="Balances didn't come through"
        message={
          live
            ? 'Ingredient details and balances are read together. One of them failed, so we’re not showing a partial list. Nothing was changed.'
            : 'The sample inventory couldn’t be read. Nothing was changed.'
        }
        detail={error}
        retry={retry}
        extra={
          <Link to="/connection" className="jt-inv-btn jt-inv-btn--glass">
            Check connections
          </Link>
        }
      />
    );
  else if (rows && rows.length === 0)
    content = (
      <EmptyCard
        icon={ICONS.box}
        title="No inventory records yet"
        label="No inventory"
        actions={
          <>
            <Link to="/connection" className="jt-inv-btn jt-inv-btn--gloss">
              Open connections
            </Link>
            <button
              type="button"
              className="jt-inv-btn jt-inv-btn--glass"
              onClick={retry}
            >
              Refresh balances
            </button>
          </>
        }
      >
        {props.restaurantName} has no saved ingredients or balances. Connect
        your POS or import a stock count to start.
      </EmptyCard>
    );
  else if (rows) {
    const orphans = all.filter((r) => r.missing);
    const categories = [
      ALL,
      ...new Set(all.flatMap((r) => (r.demo ? [r.demo.category] : []))),
    ];
    content = (
      <div className="jt-inv-cols">
        <div className="jt-inv-cols__main">
          <InventorySummary
            rows={all}
            live={live}
            restaurantName={props.restaurantName}
            attention={attention}
            toggleAttention={() => props.setAttention(!attention)}
          />
          <KpiGrid>
            <InventoryKpis rows={all} live={live} />
          </KpiGrid>
          <Panel
            title="Your inventory"
            className="jt-inv-panel"
            delay={0.6}
            actions={
              <span>
                Saved quantities in recorded units · no unit conversion
              </span>
            }
          >
            <div className="jt-inv-toolbar">
              {!live ? (
                <div
                  role="group"
                  aria-label="Inventory view"
                  className="jt-inv-tabs"
                >
                  {(
                    [
                      ['stock', 'Stock levels'],
                      ['usage', 'Usage & waste'],
                    ] as const
                  ).map(([id, label]) => (
                    <button
                      key={id}
                      type="button"
                      className="jt-inv-tab"
                      aria-pressed={view === id}
                      onClick={() => setView(id)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              ) : null}
              <label htmlFor="inv-q" className="jt-inv-sr">
                Search name or ingredient ID
              </label>
              <input
                id="inv-q"
                type="search"
                className="jt-inv-search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search name or ingredient ID…"
              />
              {!live ? (
                <>
                  <label htmlFor="inv-cat" className="jt-inv-sr">
                    Ingredient category
                  </label>
                  <select
                    id="inv-cat"
                    className="jt-inv-select"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                  >
                    {categories.map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                  <button
                    type="button"
                    className="jt-inv-attn"
                    aria-pressed={attention}
                    onClick={() => props.setAttention(!attention)}
                  >
                    <span aria-hidden="true" className="jt-inv-attn__dot" />
                    Needs attention
                  </button>
                </>
              ) : null}
            </div>
            {orphans.length > 0 ? (
              <Notice tone="warn">
                {orphans.length === 1
                  ? `One balance has no matching ingredient details. Its quantity is still shown below. Ask whoever manages your records to check ingredient #${orphans[0].id}.`
                  : `${orphans.length} balances have no matching ingredient details. Their quantities are still shown below. Ask whoever manages your records to check ingredients ${orphans.map((o) => `#${o.id}`).join(', ')}.`}
              </Notice>
            ) : null}
            {filtered.length > 0 ? (
              phone ? (
                <InventoryPhoneList
                  rows={filtered}
                  view={view}
                  onOpen={setSelected}
                />
              ) : (
                <InventoryTable
                  rows={filtered}
                  live={live}
                  view={view}
                  onOpen={setSelected}
                />
              )
            ) : (
              <div role="status" className="jt-inv-nomatch">
                <span className="jt-inv-nomatch__title">
                  No matching ingredients
                </span>
                <span className="jt-inv-nomatch__copy">
                  Try another name or ingredient ID, or clear your filters.
                </span>
                <button
                  type="button"
                  className="jt-inv-btn jt-inv-btn--glass jt-inv-btn--sm"
                  onClick={() => {
                    setQuery('');
                    setCategory(ALL);
                    props.setAttention(false);
                  }}
                >
                  Clear filters
                </button>
              </div>
            )}
            <div className="jt-inv-foot">
              <span>
                Showing {filtered.length} of {all.length} ingredients
              </span>
              <span>
                {live
                  ? 'Saved quantities · no unit conversion'
                  : 'Stock status from the inventory service'}
              </span>
            </div>
          </Panel>
          <p className="jt-inv-note">{props.footnote}</p>
        </div>
        <InventoryAside rows={all} live={live} onView={setSelected} say={say} />
      </div>
    );
  }

  return (
    <>
      <InventoryHeader
        title="Inventory"
        scope={scope}
        sync={props.sync}
        syncState={syncState}
        refreshLabel={
          live ? 'Refresh restaurants and balances' : 'Refresh inventory'
        }
        onRefresh={props.onRefresh}
        onExport={doExport}
        exportDisabled={!ready}
      />
      {content}
      {gate ? <p className="jt-inv-note">{props.footnote}</p> : null}
      <InventoryDetailSheet
        row={selected}
        restaurantName={props.restaurantName}
        onClose={() => setSelected(null)}
      />
      <PageToast message={toast} />
    </>
  );
}
