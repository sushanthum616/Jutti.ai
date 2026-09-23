import { useState } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import {
  ArrowUpRight,
  Download,
  Package,
  SearchCheck,
  TriangleAlert,
} from 'lucide-react';
import { getInventory } from './api';
import { useResource } from '../../hooks/useResource';
import {
  Badge,
  Modal,
  PageHeading,
  Panel,
  ResourceState,
  SearchInput,
  StatusBadge,
} from '../../components/UI';
import type { InventoryItem } from '../../types/contracts';
import { exportCsv, shortDate } from '../../utils/format';
export default function InventoryPage() {
  const { data, loading, error, retry } = useResource(getInventory);
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('All categories');
  const [view, setView] = useState('Stock levels');
  const [selected, setSelected] = useState<InventoryItem | null>(null);
  const attention = params.get('status') === 'attention';
  const filtered = (data ?? []).filter(
    (i) =>
      (!attention || i.low_stock) &&
      (category === 'All categories' || i.category === category) &&
      i.ingredient_name.toLowerCase().includes(query.toLowerCase()),
  );
  return (
    <>
      <PageHeading
        eyebrow="READY FOR EVERY SERVICE"
        title="Good food starts with good stock."
        description="Know what’s on hand, what’s running low, and what needs your attention."
        action={
          <button
            className="button"
            disabled={!data}
            onClick={() =>
              exportCsv(
                'restropilot-inventory.csv',
                [
                  'Ingredient',
                  'Quantity',
                  'Unit',
                  'Status',
                  'Required',
                  'Shortage',
                ],
                filtered.map((i) => [
                  i.ingredient_name,
                  i.quantity,
                  i.unit,
                  i.status,
                  i.required,
                  i.shortage,
                ]),
              )
            }
          >
            <Download size={15} />
            Export inventory
          </button>
        }
      />
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <>
          <div className="mini-metrics">
            <div>
              <span className="mini-icon">
                <Package />
              </span>
              <div>
                <small>Tracked ingredients</small>
                <strong>{data.length}</strong>
              </div>
            </div>
            <div>
              <span className="mini-icon amber">
                <TriangleAlert />
              </span>
              <div>
                <small>Need attention</small>
                <strong>{data.filter((i) => i.low_stock).length}</strong>
              </div>
            </div>
            <div>
              <span className="mini-icon green">
                <SearchCheck />
              </span>
              <div>
                <small>Healthy stock levels</small>
                <strong>{data.filter((i) => !i.low_stock).length}</strong>
              </div>
            </div>
          </div>
          {data.some((i) => i.low_stock) && (
            <div className="notice">
              <TriangleAlert size={19} />
              <div>
                <strong>A quick stock check before the weekend.</strong>
                <span>
                  Review low-stock ingredients against projected demand.
                </span>
              </div>
              <Link to="/forecast">
                See forecast <ArrowUpRight size={15} />
              </Link>
            </div>
          )}
          <Panel
            title="Your inventory"
            subtitle="Canonical ingredient units · sample snapshot, Sep 22"
          >
            <div className="table-toolbar">
              <div className="tabs" aria-label="Inventory view">
                {['Stock levels', 'Usage & waste'].map((v) => (
                  <button
                    key={v}
                    className={view === v ? 'active' : ''}
                    onClick={() => setView(v)}
                  >
                    {v}
                  </button>
                ))}
              </div>
              <div className="filter-controls">
                <SearchInput
                  value={query}
                  onChange={setQuery}
                  label="Search ingredients"
                  placeholder="Search ingredients…"
                />
                <select
                  aria-label="Ingredient category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                >
                  <option>All categories</option>
                  {Array.from(new Set(data.map((i) => i.category))).map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
                <button
                  className={`button small ${attention ? 'filter-active' : ''}`}
                  aria-pressed={attention}
                  onClick={() =>
                    setParams((p) => {
                      if (attention) p.delete('status');
                      else p.set('status', 'attention');
                      return p;
                    })
                  }
                >
                  Needs attention
                </button>
              </div>
            </div>
            <ResourceState
              loading={false}
              error={null}
              retry={retry}
              empty={!filtered.length}
              emptyTitle="No ingredients found"
              emptyDescription="Try another search or clear your filters."
            />
            {!!filtered.length && (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Ingredient</th>
                      <th>On hand</th>
                      {view === 'Stock levels' ? (
                        <>
                          <th>Stock level</th>
                          <th>Minimum</th>
                          <th>Status</th>
                        </>
                      ) : (
                        <>
                          <th>7-day usage</th>
                          <th>7-day waste</th>
                          <th>Projected shortage</th>
                        </>
                      )}
                      <th aria-label="Details" />
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map((i) => (
                      <tr key={i.id}>
                        <td>
                          <div className="item-cell">
                            <span className="ingredient-icon">
                              <Package size={17} />
                            </span>
                            <div>
                              <strong>{i.ingredient_name}</strong>
                              <small>{i.category}</small>
                            </div>
                          </div>
                        </td>
                        <td className="text-strong">
                          {i.quantity} <span className="muted">{i.unit}</span>
                        </td>
                        {view === 'Stock levels' ? (
                          <>
                            <td>
                              <div
                                className={`stock-bar ${i.low_stock ? 'low' : ''}`}
                              >
                                <span
                                  style={{
                                    width: `${Math.min(100, (i.quantity / i.capacity) * 100)}%`,
                                  }}
                                />
                              </div>
                            </td>
                            <td>
                              {i.minimum} {i.unit}
                            </td>
                            <td>
                              <StatusBadge status={i.status} />
                            </td>
                          </>
                        ) : (
                          <>
                            <td>
                              {i.usage} {i.unit}
                            </td>
                            <td>
                              {i.waste} {i.unit}
                            </td>
                            <td>
                              {i.shortage > 0 ? (
                                <Badge tone="warning">
                                  {i.shortage} {i.unit}
                                </Badge>
                              ) : (
                                <span className="muted">No shortage</span>
                              )}
                            </td>
                          </>
                        )}
                        <td>
                          <button
                            className="icon-button"
                            aria-label={`View ${i.ingredient_name}`}
                            onClick={() => setSelected(i)}
                          >
                            <ArrowUpRight size={16} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="table-footer">
              Showing {filtered.length} of {data.length} ingredients
              <span>Stock status supplied by the service</span>
            </div>
          </Panel>
        </>
      )}
      {selected && (
        <Modal
          title={selected.ingredient_name}
          onClose={() => setSelected(null)}
        >
          <div className="detail-content">
            <StatusBadge status={selected.status} />
            <div className="detail-big">
              {selected.quantity}
              <span>{selected.unit} on hand</span>
            </div>
            <dl className="detail-list">
              <div>
                <dt>Minimum stock</dt>
                <dd>
                  {selected.minimum} {selected.unit}
                </dd>
              </div>
              <div>
                <dt>Projected requirement</dt>
                <dd>
                  {selected.required} {selected.unit}
                </dd>
              </div>
              <div>
                <dt>Projected shortage</dt>
                <dd>
                  {selected.shortage} {selected.unit}
                </dd>
              </div>
              <div>
                <dt>Supplier</dt>
                <dd>{selected.supplier}</dd>
              </div>
              <div>
                <dt>Snapshot</dt>
                <dd>{shortDate(selected.updated_at)}</dd>
              </div>
            </dl>
            <p className="info-box">
              Quantities and risk come from the inventory service. Replenishment
              requires a manager’s review.
            </p>
            <Link
              className="button primary"
              to={`/assistant?question=${encodeURIComponent(`Review ${selected.ingredient_name} inventory`)}`}
            >
              Ask about stock <ArrowUpRight size={16} />
            </Link>
          </div>
        </Modal>
      )}
    </>
  );
}
