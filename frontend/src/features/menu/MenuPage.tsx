import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Download, ArrowUpRight } from 'lucide-react';
import { getMenu } from './api';
import { useResource } from '../../hooks/useResource';
import {
  FoodMark,
  Modal,
  PageHeading,
  Panel,
  ResourceState,
  SearchInput,
  StatusBadge,
} from '../../components/UI';
import { currency, exportCsv } from '../../utils/format';
export default function MenuPage() {
  const { data, loading, error, retry } = useResource(getMenu);
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('All dishes');
  const [sort, setSort] = useState('sold');
  const selected = data?.find((i) => String(i.id) === params.get('item'));
  const filtered = (data ?? [])
    .filter(
      (i) =>
        (category === 'All dishes' || i.category === category) &&
        i.name.toLowerCase().includes(query.toLowerCase()),
    )
    .sort((a, b) =>
      sort === 'margin'
        ? b.margin - a.margin
        : sort === 'name'
          ? a.name.localeCompare(b.name)
          : b.sold - a.sold,
    );
  return (
    <>
      <PageHeading
        eyebrow="THE DISHES THAT DO THE WORK"
        title="Find the stars on your menu."
        description="A closer look at what guests love and what each dish contributes."
        action={
          <button
            className="button"
            disabled={!data}
            onClick={() =>
              exportCsv(
                'restropilot-menu.csv',
                [
                  'Dish',
                  'Category',
                  'Price USD',
                  'Food cost USD',
                  'Contribution USD',
                  'Margin percent',
                  'Sold',
                ],
                filtered.map((i) => [
                  i.name,
                  i.category,
                  i.price,
                  i.food_cost,
                  i.contribution,
                  i.margin,
                  i.sold,
                ]),
              )
            }
          >
            <Download size={15} />
            Export menu
          </button>
        }
      />
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <Panel
          title="Menu performance"
          subtitle="Sample menu snapshot · contribution before labor and overhead"
        >
          <div className="table-toolbar">
            <div className="category-chips">
              {['All dishes', ...new Set(data.map((i) => i.category))].map(
                (c) => (
                  <button
                    key={c}
                    className={category === c ? 'selected' : ''}
                    onClick={() => setCategory(c)}
                  >
                    {c}
                  </button>
                ),
              )}
            </div>
            <div className="filter-controls">
              <SearchInput
                value={query}
                onChange={setQuery}
                label="Search menu"
                placeholder="Find a dish…"
              />
              <select
                aria-label="Sort menu"
                value={sort}
                onChange={(e) => setSort(e.target.value)}
              >
                <option value="sold">Most ordered</option>
                <option value="margin">Highest margin</option>
                <option value="name">Name A–Z</option>
              </select>
            </div>
          </div>
          <ResourceState
            loading={false}
            error={null}
            retry={retry}
            empty={!filtered.length}
            emptyTitle="No dishes found"
            emptyDescription="Try another category or search."
          />
          <div className="menu-grid">
            {filtered.map((m) => (
              <button
                className="menu-card"
                key={m.id}
                onClick={() => setParams({ item: String(m.id) })}
              >
                <div
                  className="menu-card-art"
                  style={{ background: `${m.color}35` }}
                >
                  <FoodMark name={m.name} color={m.color} size="large" />
                  <span className="menu-card-category">{m.category}</span>
                  <span className="menu-card-arrow">
                    <ArrowUpRight size={18} />
                  </span>
                </div>
                <div className="menu-card-content">
                  <div className="menu-card-title">
                    <h3>{m.name}</h3>
                    <strong>{currency(m.price)}</strong>
                  </div>
                  <StatusBadge status={m.status} />
                  <div className="menu-stats">
                    <div>
                      <small>Orders</small>
                      <strong>{m.sold}</strong>
                    </div>
                    <div>
                      <small>Contribution</small>
                      <strong>{currency(m.contribution)}</strong>
                    </div>
                    <div>
                      <small>Margin</small>
                      <strong className="teal-text">{m.margin}%</strong>
                    </div>
                  </div>
                </div>
              </button>
            ))}
          </div>
        </Panel>
      )}
      {selected && (
        <Modal title={selected.name} onClose={() => setParams({})}>
          <div className="detail-content">
            <div
              className="menu-detail-art"
              style={{ background: `${selected.color}35` }}
            >
              <FoodMark
                name={selected.name}
                color={selected.color}
                size="large"
              />
            </div>
            <dl className="detail-list">
              <div>
                <dt>Selling price</dt>
                <dd>{currency(selected.price)}</dd>
              </div>
              <div>
                <dt>Ingredient cost per dish</dt>
                <dd>{currency(selected.food_cost)}</dd>
              </div>
              <div>
                <dt>Contribution per dish</dt>
                <dd>{currency(selected.contribution)}</dd>
              </div>
              <div>
                <dt>Contribution margin</dt>
                <dd>{selected.margin}%</dd>
              </div>
            </dl>
            <h3>Recipe ingredients</h3>
            <ul className="recipe-list">
              {selected.ingredients.map((i) => (
                <li key={i}>{i}</li>
              ))}
            </ul>
            <p className="fine-print muted">
              Recipe quantities and costs are supplied by the service; demo
              values are illustrative.
            </p>
          </div>
        </Modal>
      )}
    </>
  );
}
