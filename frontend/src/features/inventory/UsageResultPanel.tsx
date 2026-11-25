import { useState, type CSSProperties } from 'react';
import { ICONS, Icon, Panel, useIsPhone } from '../../jutti/app';
import type { UsageRow } from './usageRows';
import type { IngredientConsumption } from './consumptionApi';

type Sort = 'unit' | 'az';
const COLS =
  '28px minmax(170px, 2fr) minmax(110px, 1fr) minmax(90px, .8fr) 80px';

/** "Estimated usage" card: sort tabs, search, ranked table / phone rows. */
export function UsageResultPanel({
  data,
  rows,
  onChangeDates,
}: {
  data: IngredientConsumption;
  rows: UsageRow[];
  onChangeDates: () => void;
}) {
  const phone = useIsPhone();
  const [sort, setSort] = useState<Sort>('unit');
  const [query, setQuery] = useState('');
  const needle = query.toLowerCase().trim();
  const list = (
    sort === 'az'
      ? rows.slice().sort((a, b) => a.name.localeCompare(b.name))
      : rows
  ).filter((r) => `${r.name} ${r.id}`.toLowerCase().includes(needle));
  const sub = `${data.start_date} through ${data.end_date}, inclusive · ${data.timezone} · Current recipes`;
  return (
    <Panel
      title="Estimated usage"
      ariaLabel="Estimated usage"
      className="jt-inv-panel"
      delay={0.45}
      actions={<span>{sub}</span>}
    >
      {rows.length === 0 ? (
        <div role="status" className="jt-inv-idle jt-co-empty">
          <span className="jt-co-empty__icon" aria-hidden="true">
            <Icon d={ICONS.pct} size={22} strokeWidth={1.8} />
          </span>
          <span className="jt-inv-idle__title">
            No completed-order usage for this period.
          </span>
          <span className="jt-inv-idle__copy">
            No completed orders used a recipe ingredient between these dates.
            Try a wider range, or check that your POS is syncing.
          </span>
          <div className="jt-inv-state__actions">
            <button
              type="button"
              className="jt-inv-btn jt-inv-btn--gloss jt-inv-btn--sm"
              onClick={onChangeDates}
            >
              Change dates
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className="jt-inv-toolbar">
            <div role="group" aria-label="Sort" className="jt-inv-tabs">
              {(
                [
                  ['unit', 'By unit'],
                  ['az', 'A–Z'],
                ] as const
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  className="jt-inv-tab"
                  aria-pressed={sort === id}
                  onClick={() => setSort(id)}
                >
                  {label}
                </button>
              ))}
            </div>
            <label htmlFor="co-q" className="jt-inv-sr">
              Search name or ingredient ID
            </label>
            <input
              id="co-q"
              type="search"
              className="jt-inv-search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search name or ingredient ID…"
            />
          </div>
          {list.length === 0 ? (
            <div role="status" className="jt-inv-nomatch">
              <span className="jt-inv-nomatch__title">
                No matching ingredients
              </span>
              <span className="jt-inv-nomatch__copy">
                Try another name or ingredient ID.
              </span>
              <button
                type="button"
                className="jt-inv-btn jt-inv-btn--glass jt-inv-btn--sm"
                onClick={() => setQuery('')}
              >
                Clear search
              </button>
            </div>
          ) : phone ? (
            <ol
              aria-label="Estimated ingredient usage"
              className="jt-inv-plist"
            >
              {list.map((r) => (
                <li key={r.id} className="jt-co-prow">
                  <span className="jt-co-rank" aria-hidden="true">
                    {r.rank}
                  </span>
                  <span className="jt-inv-prow__body">
                    <span className="jt-inv-prow__top">
                      <span className="jt-inv-prow__name">{r.name}</span>
                      <span className="jt-co-unit">{r.unit}</span>
                    </span>
                    <span className="jt-inv-prow__facts">
                      <span>
                        <span className="jt-inv-prow__n jt-inv-prow__n--ink">
                          {r.qty}
                        </span>{' '}
                        total
                      </span>
                      <span>
                        <span className="jt-inv-prow__n">{r.perDay}</span> per
                        day
                      </span>
                    </span>
                  </span>
                </li>
              ))}
            </ol>
          ) : (
            <div
              className="jt-inv-table jt-co-table"
              tabIndex={0}
              role="region"
              aria-label="Estimated ingredient usage table"
            >
              <div
                role="table"
                aria-label="Estimated ingredient usage"
                className="jt-inv-table__inner"
                style={
                  { '--jt-inv-cols': COLS, minWidth: 520 } as CSSProperties
                }
              >
                <div role="row" className="jt-inv-tr jt-inv-tr--head">
                  <span role="columnheader">
                    <span className="jt-inv-sr">Rank</span>
                  </span>
                  <span role="columnheader">Ingredient</span>
                  <span role="columnheader" className="jt-inv-right">
                    Estimated quantity
                  </span>
                  <span role="columnheader" className="jt-inv-right">
                    Per day
                  </span>
                  <span role="columnheader">Unit</span>
                </div>
                {list.map((r, i) => (
                  <div
                    key={r.id}
                    role="row"
                    className="jt-inv-tr jt-inv-tr--body jt-inv-tr--anim"
                    style={
                      {
                        '--jt-inv-d': `${0.55 + Math.min(i, 10) * 0.035}s`,
                      } as CSSProperties
                    }
                  >
                    <span role="cell" className="jt-co-rank">
                      {r.rank}
                    </span>
                    <span role="rowheader" className="jt-inv-name">
                      <span className="jt-inv-name__main">{r.name}</span>
                      <span className="jt-inv-name__sub jt-co-id">
                        Ingredient #{r.id}
                      </span>
                    </span>
                    <span role="cell" className="jt-co-qty">
                      {r.qty}
                    </span>
                    <span role="cell" className="jt-co-perday">
                      {r.perDay}
                    </span>
                    <span role="cell">
                      <span className="jt-co-unit">{r.unit}</span>
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
          <div className="jt-inv-foot">
            <span>
              Showing {list.length} of {rows.length} ingredients
            </span>
            <span>Grouped by recorded unit · no unit conversion</span>
          </div>
        </>
      )}
    </Panel>
  );
}
