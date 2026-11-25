import { Icon, ICONS, Panel } from '../../jutti/app';
import { isDemo } from '../../services/apiClient';
import { SegGroup } from '../finance/PageKit';
import {
  ALL_DISHES,
  LOW_MARGIN,
  STATUS,
  int,
  money,
  money2,
  monogram,
  pct,
  type Dish,
  type Filters,
  type SortKey,
} from './menuModel';

const SORTS: ReadonlyArray<{ value: SortKey; label: string }> = [
  { value: 'sold', label: 'Most ordered' },
  { value: 'margin', label: 'Highest margin' },
  { value: 'name', label: 'Name A–Z' },
];

interface DishesProps {
  dishes: ReadonlyArray<Dish>;
  rows: ReadonlyArray<Dish>;
  filters: Filters;
  onFilters: (next: Partial<Filters>) => void;
  onClear: () => void;
  onOpen: (id: number) => void;
}

const marginClass = (m: number) =>
  m < LOW_MARGIN ? 'jt-mn-margin jt-mn-margin--low' : 'jt-mn-margin';

/** "Every dish": category + search + sort, table on desktop, stacked rows on phone. */
export function MenuDishes({
  dishes,
  rows,
  filters,
  onFilters,
  onClear,
  onOpen,
}: DishesProps) {
  const categories = [ALL_DISHES, ...new Set(dishes.map((d) => d.category))];
  return (
    <Panel
      title="Every dish"
      ariaLabel="Dishes"
      actions={<span>{`${rows.length} of ${dishes.length} dishes`}</span>}
      className="jt-pk-dense jt-mn-dishes"
      delay={0.7}
    >
      <div className="jt-mn-toolbar">
        <SegGroup
          label="Category"
          options={categories.map((c) => ({ value: c, label: c }))}
          value={filters.category}
          onChange={(category) => onFilters({ category })}
          scroll
        />
        <div className="jt-mn-search-row">
          <input
            className="jt-mn-search"
            aria-label="Search menu"
            type="search"
            placeholder="Find a dish…"
            value={filters.query}
            onChange={(e) => onFilters({ query: e.target.value })}
          />
          <SegGroup
            label="Sort menu"
            look="tab"
            options={SORTS}
            value={filters.sort}
            onChange={(sort) => onFilters({ sort })}
            scroll
          />
        </div>
      </div>
      {rows.length > 0 ? (
        <>
          <div
            className="jt-only-desk jt-mn-scroll"
            role="region"
            aria-label="Menu table"
            tabIndex={0}
          >
            <div role="table" aria-label="Dishes" className="jt-mn-table">
              <div role="row" className="jt-mn-grid jt-mn-thead">
                <span role="columnheader">Dish</span>
                <span role="columnheader">Group</span>
                <span role="columnheader" className="jt-mn-r">
                  Price
                </span>
                <span role="columnheader" className="jt-mn-r">
                  Food cost
                </span>
                <span role="columnheader" className="jt-mn-r">
                  Contribution
                </span>
                <span role="columnheader" className="jt-mn-r">
                  Margin
                </span>
                <span role="columnheader" className="jt-mn-r">
                  Orders
                </span>
                <span role="columnheader" className="jt-mn-r">
                  Revenue
                </span>
              </div>
              {rows.map((d, k) => (
                <div
                  key={d.id}
                  role="row"
                  className="jt-mn-grid jt-mn-row"
                  style={{ animationDelay: `${0.8 + Math.min(k, 10) * 0.03}s` }}
                  onClick={() => onOpen(d.id)}
                >
                  <span role="cell">
                    <button
                      type="button"
                      className="jt-mn-dish"
                      aria-label={`Open ${d.name} details`}
                      onClick={(e) => {
                        e.stopPropagation();
                        onOpen(d.id);
                      }}
                    >
                      <span className="jt-mn-mono" aria-hidden="true">
                        {monogram(d.name)}
                      </span>
                      <span className="jt-mn-dish__text">
                        <span className="jt-mn-dish__name">{d.name}</span>
                        <span className="jt-mn-dish__cat">{d.category}</span>
                      </span>
                    </button>
                  </span>
                  <span role="cell">
                    <span
                      className={`jt-pk-pill jt-pk-pill--${STATUS[d.status].tone} jt-mn-status`}
                    >
                      {d.status}
                    </span>
                  </span>
                  <span role="cell" className="jt-mn-r jt-mn-mono-num">
                    {money2(d.price)}
                  </span>
                  <span role="cell" className="jt-mn-r jt-mn-mono-num">
                    {money2(d.food)}
                  </span>
                  <span role="cell" className="jt-mn-r jt-mn-mono-num">
                    {money2(d.contribution)}
                  </span>
                  <span role="cell" className="jt-mn-r">
                    <span className={marginClass(d.margin)}>
                      {pct(d.margin)}
                    </span>
                  </span>
                  <span role="cell" className="jt-mn-r jt-mn-mono-num">
                    {int(d.sold)}
                  </span>
                  <span role="cell" className="jt-mn-r jt-mn-mono-num">
                    {money(d.revenue)}
                  </span>
                </div>
              ))}
            </div>
          </div>
          <div
            className="jt-only-phone jt-mn-list"
            role="list"
            aria-label="Dishes"
          >
            {rows.map((d) => (
              <div key={d.id} role="listitem" className="jt-mn-item">
                <button
                  type="button"
                  className="jt-mn-item__btn"
                  aria-label={`Open ${d.name} details`}
                  onClick={() => onOpen(d.id)}
                >
                  <span className="jt-mn-mono" aria-hidden="true">
                    {monogram(d.name)}
                  </span>
                  <span className="jt-mn-item__text">
                    <span className="jt-mn-item__top">
                      <span className="jt-mn-item__name">{d.name}</span>
                      <span
                        className={`jt-pk-pill jt-pk-pill--${STATUS[d.status].tone}`}
                      >
                        {d.status}
                      </span>
                    </span>
                    <span className="jt-mn-item__line">
                      <span
                        className={
                          d.margin < LOW_MARGIN ? 'jt-mn-low' : undefined
                        }
                      >
                        {pct(d.margin)}
                      </span>{' '}
                      · {int(d.sold)} sold · {money2(d.contribution)} ea
                    </span>
                  </span>
                  <Icon
                    d={ICONS.chevronRight}
                    size={16}
                    strokeWidth={2.2}
                    color="#55565C"
                  />
                </button>
              </div>
            ))}
          </div>
        </>
      ) : (
        <div role="status" className="jt-mn-none">
          <span className="jt-mn-none__title">No dishes found</span>
          <span className="jt-mn-none__body">
            Try another category or search.
          </span>
          <button
            type="button"
            className="jt-pk-btn jt-pk-btn--small-glass"
            onClick={onClear}
          >
            Clear filters
          </button>
        </div>
      )}
      <p className="jt-mn-foot">
        {isDemo ? 'Sample menu snapshot · contribution' : 'Contribution'} before
        labor and overhead.
      </p>
    </Panel>
  );
}
