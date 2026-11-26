import { useEffect, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../../../jutti';
import { Icon, useIsPhone } from '../../../jutti/app';
import { useResource } from '../../../hooks/useResource';
import { exportCsv } from '../../../utils/format';
import {
  LoadingCard,
  MessageCard,
  PAGE_ICONS,
  ToneChip,
} from '../../orders/pageParts';
import { ReportInspector, type HistoryLoader } from './ReportInspector';
import {
  KPI_HINT,
  KPI_ORDER,
  STATUS_LABEL,
  STATUS_TONE,
  savedQuantity,
  when,
  type LowStock,
  type ReportRestaurant,
  type StockRow,
  type StockStatus,
} from './reportModel';

const COLS =
  'minmax(150px,1.6fr) minmax(120px,1.25fr) minmax(76px,.8fr) minmax(76px,.85fr) minmax(118px,1.1fr) 44px';

/** Intro card ("Inventory records · {restaurant}"). */
export function ReportIntro({
  restaurantName,
  actions,
}: {
  restaurantName: string | null;
  actions?: ReactNode;
}) {
  return (
    <section className="jt-rp-intro mg" aria-labelledby="rp-title">
      <div className="jt-rp-intro__text">
        <span className="jt-rp-eyebrow">
          Inventory records{restaurantName ? ` · ${restaurantName}` : ''}
        </span>
        <h1 id="rp-title" className="jt-rp-h1">
          Stock, movements &amp; waste
        </h1>
        <p className="jt-rp-lede">
          Check saved stock against your thresholds, then open any ingredient to
          see its movement history and recorded waste.
        </p>
      </div>
      {actions ? <div className="jt-rp-intro__actions">{actions}</div> : null}
    </section>
  );
}

function Kpis({
  rows,
  filter,
  onFilter,
}: {
  rows: StockRow[];
  filter: StockStatus | 'all';
  onFilter: (s: StockStatus | 'all') => void;
}) {
  return (
    <section aria-label="Stock status counts" className="jt-rp-kpis">
      {KPI_ORDER.map((s, i) => {
        const on = filter === s;
        return (
          <button
            key={s}
            type="button"
            aria-pressed={on}
            className={on ? 'jt-rp-kpi mg is-on' : 'jt-rp-kpi mg'}
            style={{ animationDelay: `${0.3 + i * 0.06}s` }}
            onClick={() => onFilter(on ? 'all' : s)}
          >
            <span className="jt-rp-kpi__top">
              <span className="jt-rp-kpi__label">
                {s === 'above_threshold' ? 'Healthy' : STATUS_LABEL[s]}
              </span>
              <span className={`jt-rp-kpi__dot jt-dot--${STATUS_TONE[s]}`} />
            </span>
            <span className="jt-rp-kpi__num">
              {rows.filter((r) => r.status === s).length}
            </span>
            <span className="jt-rp-kpi__hint">{KPI_HINT[s]}</span>
          </button>
        );
      })}
    </section>
  );
}

function StockTable({
  rows,
  all,
  restaurant,
  selected,
  onPick,
  phone,
  filter,
  onClearFilter,
  query,
  onQuery,
}: {
  rows: StockRow[];
  all: number;
  restaurant: ReportRestaurant;
  selected: number | null;
  onPick: (id: number) => void;
  phone: boolean;
  filter: StockStatus | 'all';
  onClearFilter: () => void;
  query: string;
  onQuery: (q: string) => void;
}) {
  const name = (r: StockRow) => r.name.trim() || 'Name not recorded';
  const threshold = (r: StockRow) =>
    r.threshold_quantity === null
      ? 'Not configured'
      : savedQuantity(r.threshold_quantity, r.threshold_unit ?? r.unit);
  const none = <>No ingredients match. Try another name, ID or status.</>;
  return (
    <section
      className="jt-rp-panel-dense mg"
      aria-label="Saved stock assessment"
    >
      <div className="jt-rp-panel__head">
        <div className="jt-rp-panel__titles">
          <h2 className="jt-rp-h2">Saved stock assessment</h2>
          <span className="jt-rp-sub">
            {restaurant.name} · {restaurant.timezone} ·{' '}
            {rows.length === all
              ? `${all} ingredients`
              : `${rows.length} of ${all} ingredients`}
          </span>
        </div>
        <div className="jt-rp-find">
          {filter !== 'all' ? (
            <Button variant="glass" onClick={onClearFilter}>
              {STATUS_LABEL[filter]}
              <Icon d="M7 7l10 10M17 7L7 17" size={13} strokeWidth={2.2} />
              <span className="jt-vh">Clear filter</span>
            </Button>
          ) : null}
          <label className="jt-vh" htmlFor="rp-find">
            Find an ingredient
          </label>
          <input
            id="rp-find"
            type="search"
            className="jt-rp-find__input"
            placeholder="Find ingredient or #ID"
            value={query}
            onChange={(e) => onQuery(e.target.value)}
          />
        </div>
      </div>
      {phone ? (
        <ul aria-label="Stock assessment" className="jt-rp-list">
          {rows.map((r) => {
            const nums = `${savedQuantity(r.quantity_on_hand, r.unit)} · ${
              r.threshold_quantity === null
                ? 'no threshold'
                : `threshold ${threshold(r)}`
            }`;
            return (
              <li key={r.ingredient_id}>
                <button
                  type="button"
                  className="jt-rp-mrow"
                  aria-label={`Inspect ${name(r)}, ${STATUS_LABEL[r.status]}, ${nums}`}
                  onClick={() => onPick(r.ingredient_id)}
                >
                  <span className="jt-rp-mrow__body">
                    <span className="jt-rp-mrow__top">
                      <span className="jt-rp-mrow__name">{name(r)}</span>
                      <ToneChip tone={STATUS_TONE[r.status]}>
                        {STATUS_LABEL[r.status]}
                      </ToneChip>
                    </span>
                    <span className="jt-rp-mrow__nums">{nums}</span>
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
          {rows.length === 0 ? (
            <li className="jt-rp-none jt-rp-none--phone">{none}</li>
          ) : null}
        </ul>
      ) : (
        <div
          className="jt-rp-scroll"
          role="region"
          aria-label="Stock assessment"
          tabIndex={0}
        >
          <div role="table" aria-label="Stock assessment" className="jt-rp-tbl">
            <div
              role="row"
              className="jt-rp-tr jt-rp-tr--head"
              style={{ gridTemplateColumns: COLS }}
            >
              <span role="columnheader">Ingredient</span>
              <span role="columnheader">Status</span>
              <span role="columnheader" className="jt-rp-r">
                Saved stock
              </span>
              <span role="columnheader" className="jt-rp-r">
                Threshold
              </span>
              <span role="columnheader">Stock updated</span>
              <span role="columnheader">
                <span className="jt-vh">Details</span>
              </span>
            </div>
            {rows.map((r, i) => {
              const on = selected === r.ingredient_id;
              return (
                <div
                  role="row"
                  key={r.ingredient_id}
                  className={on ? 'jt-rp-tr is-on' : 'jt-rp-tr'}
                  style={{
                    gridTemplateColumns: COLS,
                    animationDelay: `${0.5 + i * 0.03}s`,
                  }}
                >
                  <span role="rowheader" className="jt-rp-stack">
                    <span className="jt-rp-name">{name(r)}</span>
                    <span className="jt-rp-idline">
                      #{r.ingredient_id} · {r.unit}
                    </span>
                  </span>
                  <span role="cell">
                    <ToneChip tone={STATUS_TONE[r.status]}>
                      {STATUS_LABEL[r.status]}
                    </ToneChip>
                  </span>
                  <span
                    role="cell"
                    className={
                      r.quantity_on_hand === null
                        ? 'jt-rp-r jt-rp-missing'
                        : 'jt-rp-r jt-rp-qty'
                    }
                  >
                    {savedQuantity(r.quantity_on_hand, r.unit)}
                  </span>
                  <span
                    role="cell"
                    className={
                      r.threshold_quantity === null
                        ? 'jt-rp-r jt-rp-missing'
                        : 'jt-rp-r jt-rp-qty'
                    }
                  >
                    {threshold(r)}
                  </span>
                  <span role="cell" className="jt-rp-updated">
                    {r.stock_updated_at === null ? (
                      'Not recorded'
                    ) : (
                      <time
                        dateTime={r.stock_updated_at}
                        title={when(
                          r.stock_updated_at,
                          restaurant.timezone,
                          'long',
                        )}
                      >
                        {when(r.stock_updated_at, restaurant.timezone, 'bare')}
                      </time>
                    )}
                  </span>
                  <span role="cell" className="jt-rp-endcell">
                    <button
                      type="button"
                      aria-label={`Inspect ingredient #${r.ingredient_id}, ${name(r)}`}
                      aria-pressed={on}
                      className={on ? 'jt-round is-on' : 'jt-round'}
                      onClick={() => onPick(r.ingredient_id)}
                    >
                      <Icon d={PAGE_ICONS.arrow} size={15} strokeWidth={2.2} />
                    </button>
                  </span>
                </div>
              );
            })}
            {rows.length === 0 ? (
              <div role="row" className="jt-rp-none">
                <span role="cell">{none}</span>
              </div>
            ) : null}
          </div>
        </div>
      )}
      <p className="jt-rp-note">
        Statuses compare saved stock with configured thresholds. They do not
        certify freshness, ledger reconciliation, or future demand. A missing
        balance or threshold is never treated as zero.
      </p>
    </section>
  );
}

/**
 * Saved stock assessment (GET …/inventory/low-stock) + ingredient inspector. Same loaders as
 * the old page; `loadHistory` is only given to signed-in owners/managers of this restaurant.
 */
export function ReportAssessment({
  restaurant,
  loader,
  loadHistory,
  introActions,
  footer,
  onExportChange,
}: {
  restaurant: ReportRestaurant;
  loader: (signal: AbortSignal) => Promise<LowStock>;
  loadHistory?: HistoryLoader;
  introActions?: ReactNode;
  footer: ReactNode;
  onExportChange: (exporter: (() => void) | null) => void;
}) {
  const { data, loading, error, retry } = useResource(loader);
  const phone = useIsPhone();
  const [ingredientId, setIngredientId] = useState<number | null>(null);
  const [filter, setFilter] = useState<StockStatus | 'all'>('all');
  const [query, setQuery] = useState('');
  const all = data?.ingredients ?? [];
  const needle = query.trim().toLowerCase().replace(/^#/, '');
  const shown = all.filter(
    (x) =>
      (filter === 'all' || x.status === filter) &&
      (!needle ||
        x.name.toLowerCase().includes(needle) ||
        String(x.ingredient_id).includes(needle)),
  );
  const selected =
    data?.ingredients.find((row) => row.ingredient_id === ingredientId) ?? null;

  useEffect(() => {
    if (!data || data.ingredients.length === 0) {
      onExportChange(null);
      return;
    }
    onExportChange(() =>
      exportCsv(
        `jutti-stock-assessment-${restaurant.id}.csv`,
        [
          'Ingredient ID',
          'Name',
          'Status',
          'Saved stock',
          'Threshold',
          'Unit',
          'Stock updated',
        ],
        shown.map((x) => [
          x.ingredient_id,
          x.name,
          STATUS_LABEL[x.status],
          x.quantity_on_hand ?? '',
          x.threshold_quantity ?? '',
          x.unit,
          x.stock_updated_at ?? '',
        ]),
      ),
    );
    return () => onExportChange(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- re-register when the visible rows change
  }, [data, filter, needle, restaurant.id]);

  const ready = data && data.ingredients.length > 0;
  return (
    <div className="jt-rp-wrap">
      {/* A div, not <main>: the app shell already provides the page's one main landmark. */}
      <div className="jt-rp-main">
        <ReportIntro
          restaurantName={restaurant.name}
          actions={
            <>
              {introActions}
              <Button
                variant="glass"
                icon={<Icon d={PAGE_ICONS.refresh} size={15} strokeWidth={2} />}
                disabled={loading}
                onClick={() => {
                  setIngredientId(null);
                  retry();
                }}
              >
                Refresh assessment
              </Button>
            </>
          }
        />
        {loading ? (
          <LoadingCard label="Inventory agent is reading saved stock…" />
        ) : null}
        {error ? (
          <MessageCard
            kind="error"
            title="Couldn’t load the stock assessment"
            actions={<Button onClick={retry}>Try again</Button>}
          >
            <p>{error}</p>
          </MessageCard>
        ) : null}
        {data && data.ingredients.length === 0 ? (
          <MessageCard
            kind="empty"
            title="No ingredients recorded"
            actions={
              <>
                <Link className="jt-pbtn jt-pbtn--primary" to="/inventory/live">
                  Go to Inventory
                </Link>
                <Link className="jt-pbtn jt-pbtn--glass" to="/connection">
                  Connect POS
                </Link>
              </>
            }
          >
            <p>This restaurant has no ingredients to assess yet.</p>
          </MessageCard>
        ) : null}
        {ready ? (
          <>
            <Kpis rows={all} filter={filter} onFilter={setFilter} />
            <StockTable
              rows={shown}
              all={all.length}
              restaurant={restaurant}
              selected={selected?.ingredient_id ?? null}
              onPick={setIngredientId}
              phone={phone}
              filter={filter}
              onClearFilter={() => setFilter('all')}
              query={query}
              onQuery={setQuery}
            />
          </>
        ) : null}
        {footer}
      </div>
      {ready ? (
        <ReportInspector
          restaurant={restaurant}
          row={selected}
          loadHistory={loadHistory}
          onClose={() => setIngredientId(null)}
          phone={phone}
        />
      ) : null}
    </div>
  );
}
