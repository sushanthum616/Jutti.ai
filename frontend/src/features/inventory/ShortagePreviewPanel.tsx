import { useState, type CSSProperties } from 'react';
import { Panel, useIsPhone } from '../../jutti/app';
import { cx } from '../../jutti/components/cx';
import { inventoryQuantity } from '../../utils/format';
import { coveragePercent } from './decimal';
import {
  ErrorCard,
  IdleBox,
  LoadingCard,
  SkeletonLines,
} from './InventoryStates';
import { stampFormatter } from './inventoryRows';
import { menuName } from './menuName';
import { RefreshRound } from './RestaurantScope';
import type { MenuItem, ShortagePlan, ShortagePreview } from './shortageApi';

type Status = ShortagePreview['ingredients'][number]['status'];
type Filter = 'all' | Status;
const STATUS: Record<Status, { label: string; tone: 'bad' | 'good' | 'warn' }> =
  {
    shortage: { label: 'Short', tone: 'bad' },
    unknown_stock: { label: 'Unknown', tone: 'warn' },
    sufficient: { label: 'Enough', tone: 'good' },
  };
const ORDER: Record<Status, number> = {
  shortage: 0,
  unknown_stock: 1,
  sufficient: 2,
};
const FILTERS: Array<[Filter, string]> = [
  ['all', 'All'],
  ['shortage', 'Short'],
  ['unknown_stock', 'Unknown'],
  ['sufficient', 'Enough'],
];
const COLS =
  'minmax(150px, 1.4fr) minmax(120px, 1fr) minmax(120px, 1fr) minmax(100px, 1.1fr) minmax(112px, .8fr)';

export interface PreviewState {
  plan: ShortagePlan | null;
  /** The plan was edited after a result (idle copy says "Plan changed"). */
  stale: boolean;
  data: ShortagePreview | null;
  loading: boolean;
  error: string | null;
  retry: () => void;
}

/** Shortage preview card: idle / loading / error / result with status filter. */
export function ShortagePreviewPanel({
  preview,
  menus,
  timeZone,
}: {
  preview: PreviewState;
  menus: MenuItem[];
  timeZone: string;
}) {
  const { plan, data, loading, error, retry } = preview;
  const ready = !!plan && !!data && !loading;
  return (
    <Panel
      title="Shortage preview"
      ariaLabel="Shortage preview"
      className="jt-inv-panel jt-inv-panel--h22 jt-sh-preview"
      delay={0.5}
      actions={
        <RefreshRound
          label="Refresh preview"
          onClick={retry}
          disabled={!plan || loading}
        />
      }
    >
      {!plan ? (
        <IdleBox title={preview.stale ? 'Plan changed' : 'No preview yet'}>
          {preview.stale
            ? 'Preview again to see shortages for the edited plan.'
            : 'Add dishes and quantities, then preview shortages.'}
        </IdleBox>
      ) : loading ? (
        <LoadingCard
          inline
          message="Inventory agent is multiplying recipes and checking saved stock…"
        >
          <SkeletonLines />
        </LoadingCard>
      ) : error ? (
        <ErrorCard
          inline
          chip="Preview failed"
          title="We couldn't check this plan"
          message="Your plan was not saved and no stock changed."
          detail={error}
          retry={retry}
        />
      ) : ready ? (
        <PreviewResult
          plan={plan}
          data={data}
          menus={menus}
          timeZone={timeZone}
        />
      ) : null}
    </Panel>
  );
}

function PreviewResult({
  plan,
  data,
  menus,
  timeZone,
}: {
  plan: ShortagePlan;
  data: ShortagePreview;
  menus: MenuItem[];
  timeZone: string;
}) {
  const phone = useIsPhone();
  const [filter, setFilter] = useState<Filter>('all');
  const stamp = stampFormatter(timeZone);
  const rows = data.ingredients
    .filter((r) => filter === 'all' || r.status === filter)
    .slice()
    .sort((a, b) => ORDER[a.status] - ORDER[b.status])
    .map((r) => {
      const known = r.quantity_on_hand !== null;
      const pct = known
        ? coveragePercent(r.quantity_on_hand!, r.required_quantity)
        : null;
      return {
        id: r.ingredient_id,
        name: r.name.trim() ? r.name : 'Name not recorded',
        unit: r.unit,
        req: inventoryQuantity(r.required_quantity),
        stock: known ? inventoryQuantity(r.quantity_on_hand!) : null,
        short:
          r.status === 'shortage' && r.shortage_quantity
            ? inventoryQuantity(r.shortage_quantity)
            : null,
        pct,
        status: STATUS[r.status],
        updated: r.stock_updated_at
          ? `stock ${stamp(r.stock_updated_at)}`
          : 'no saved stock record',
      };
    });
  const count = (f: Filter) =>
    f === 'all'
      ? data.ingredients.length
      : data.ingredients.filter((r) => r.status === f).length;
  return (
    <div className="jt-sh-result">
      <div className="jt-sh-submitted">
        <span className="jt-sh-submitted__label">Submitted plan:</span>
        {plan.items.map((item) => {
          const menu = menus.find((m) => m.id === item.menu_item_id);
          return (
            <span key={item.menu_item_id} className="jt-sh-submitted__chip">
              {menu ? menuName(menu) : 'Name not recorded'} #{item.menu_item_id}{' '}
              × {item.quantity}
            </span>
          );
        })}
      </div>
      <div
        role="group"
        aria-label="Filter by status"
        className="jt-inv-tabs jt-sh-filters"
      >
        {FILTERS.map(([id, label]) => (
          <button
            key={id}
            type="button"
            className="jt-inv-tab"
            aria-pressed={filter === id}
            onClick={() => setFilter(id)}
          >
            {label} <span className="jt-inv-tab__count">{count(id)}</span>
          </button>
        ))}
      </div>
      {phone ? (
        <ul aria-label="Ingredients for this plan" className="jt-inv-plist">
          {rows.map((r) => (
            <li key={r.id}>
              <div className="jt-inv-prow jt-inv-prow--static">
                <span className="jt-inv-prow__body">
                  <span className="jt-inv-prow__top">
                    <span className="jt-inv-prow__name">{r.name}</span>
                    <span
                      className={`jt-inv-chip jt-inv-chip--${r.status.tone}`}
                    >
                      {r.status.label}
                    </span>
                  </span>
                  <span className="jt-inv-prow__facts">
                    <span>
                      <span className="jt-inv-prow__n jt-inv-prow__n--ink">
                        {r.req} {r.unit}
                      </span>{' '}
                      need
                    </span>
                    <span>
                      <span
                        className={cx(
                          'jt-inv-prow__n',
                          !r.stock && 'jt-sh-stock--unknown',
                        )}
                      >
                        {r.stock ? `${r.stock} ${r.unit}` : 'Unknown'}
                      </span>{' '}
                      {r.stock ? 'have' : 'stock'}
                    </span>
                    <span>
                      <span
                        className={cx('jt-inv-prow__n', r.short && 'jt-sh-bad')}
                      >
                        {r.short
                          ? `${r.short} ${r.unit}`
                          : r.pct === null
                            ? '—'
                            : `${r.pct}%`}
                      </span>{' '}
                      {r.short
                        ? 'short'
                        : r.pct === null
                          ? 'no stock record'
                          : 'covered'}
                    </span>
                  </span>
                </span>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <div
          className="jt-inv-table jt-sh-table"
          role="region"
          aria-label="Ingredient shortage results"
          tabIndex={0}
        >
          <div
            role="table"
            aria-label="Ingredients for this plan"
            className="jt-inv-table__inner"
            style={{ '--jt-inv-cols': COLS, minWidth: 560 } as CSSProperties}
          >
            <div role="row" className="jt-inv-tr jt-inv-tr--head">
              <span role="columnheader">Ingredient</span>
              <span role="columnheader" className="jt-inv-right">
                Required
              </span>
              <span role="columnheader" className="jt-inv-right">
                Saved stock
              </span>
              <span role="columnheader">Coverage</span>
              <span role="columnheader">For this plan</span>
            </div>
            {rows.map((r, i) => (
              <div
                key={r.id}
                role="row"
                className="jt-inv-tr jt-inv-tr--body jt-inv-tr--anim"
                style={{ '--jt-inv-d': `${0.1 + i * 0.04}s` } as CSSProperties}
              >
                <span role="rowheader" className="jt-inv-name">
                  <span className="jt-inv-name__main">{r.name}</span>
                  <span className="jt-inv-name__sub">
                    <span className="jt-inv-mono">#{r.id}</span> · {r.updated}
                  </span>
                </span>
                <span role="cell" className="jt-inv-num">
                  {r.req} <span className="jt-inv-num__unit">{r.unit}</span>
                </span>
                <span
                  role="cell"
                  className={cx(
                    'jt-sh-stock',
                    !r.stock && 'jt-sh-stock--unknown',
                  )}
                >
                  {r.stock ?? 'Unknown'}
                  {r.stock ? (
                    <span className="jt-inv-num__unit"> {r.unit}</span>
                  ) : null}
                </span>
                <span role="cell" className="jt-inv-bar">
                  <span className="jt-inv-bar__track">
                    <span
                      className={cx(
                        'jt-inv-bar__fill',
                        r.status.tone !== 'good' &&
                          `jt-inv-bar__fill--${r.status.tone}`,
                      )}
                      style={{ width: `${r.pct ?? 0}%` }}
                    />
                  </span>
                  <span className="jt-inv-bar__pct">
                    {r.pct === null ? '—' : `${r.pct}%`}
                  </span>
                </span>
                <span role="cell" className="jt-sh-plan-cell">
                  <span className={`jt-inv-chip jt-inv-chip--${r.status.tone}`}>
                    {r.status.label}
                  </span>
                  {r.short ? (
                    <span className="jt-sh-short">
                      −{r.short} {r.unit}
                    </span>
                  ) : null}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
      <span className="jt-inv-caption">
        Stock times in {timeZone}. Refreshing doesn’t make an old balance
        current. Unknown stock is not zero.
      </span>
    </div>
  );
}
