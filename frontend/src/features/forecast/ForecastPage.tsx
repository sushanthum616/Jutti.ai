import { useState } from 'react';
import { Download } from 'lucide-react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { getForecast } from './api';
import { useResource } from '../../hooks/useResource';
import { Badge, PageHeading, Panel, ResourceState } from '../../components/UI';
import { exportCsv, shortDate } from '../../utils/format';

const number = (value: number | null | undefined) =>
  value == null ? 'Unavailable' : value.toFixed(2);

export default function ForecastPage() {
  const { data, loading, error, retry } = useResource(getForecast);
  const [selected, setSelected] = useState('');
  const item =
    data?.items.find((i) => i.menu_item_key === selected) ?? data?.items[0];
  const series =
    data?.series.filter((r) => r.menu_item_key === item?.menu_item_key) ?? [];
  const calendar =
    data?.coverage.reduce((sum, r) => sum + r.calendar_days, 0) ?? 0;
  return (
    <div className="takeaway-model">
      <PageHeading
        eyebrow="TAKEAWAY DATA · HISTORICAL ANALYSIS"
        title="Forecasting from recorded orders."
        description="Measured model results from the supplied restaurant datasets. Historical predictions are shown on their original dates."
        action={
          <button
            className="button"
            disabled={!series.length}
            onClick={() =>
              exportCsv(
                'takeaway-historical-predictions.csv',
                [
                  'Date',
                  'Recorded quantity',
                  'Weekly baseline',
                  'Model prediction',
                ],
                series.map((r) => [
                  r.date,
                  r.quantity_observed ?? '',
                  r.baseline_prediction ?? '',
                  r.model_prediction ?? '',
                ]),
              )
            }
          >
            <Download size={15} /> Export historical results
          </button>
        }
      />
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <>
          <div className="info-box">
            <strong>Current forecast unavailable.</strong> The source ends on{' '}
            {data.source_end}. Missing days remain unknown. These historical
            results cannot establish today's demand or ingredient shortages.
          </div>
          <div className="mini-metrics">
            <div>
              <div>
                <small>
                  Source order lines · {data.source_restaurants} restaurants
                </small>
                <strong>{data.source_rows.toLocaleString()}</strong>
              </div>
            </div>
            <div>
              <div>
                <small>
                  Test MAE · baseline {number(data.test.baseline?.mae_units)}
                </small>
                <strong>
                  {number(data.test.model?.mae_units)} <em>units</em>
                </strong>
              </div>
            </div>
            <div>
              <div>
                <small>Evaluated calendar coverage</small>
                <strong>
                  {data.test.rows} / {calendar} <em>item-days</em>
                </strong>
              </div>
            </div>
          </div>
          <div className="dashboard-grid">
            <Panel
              title="Historical predictions"
              subtitle={`${data.test_range[0]} to ${data.test_range[1]} · recorded item quantities`}
              action={
                <label>
                  Menu item{' '}
                  <select
                    aria-label="Forecast menu item"
                    value={item?.menu_item_key ?? ''}
                    onChange={(e) => setSelected(e.target.value)}
                  >
                    {data.items.map((i) => (
                      <option key={i.menu_item_key} value={i.menu_item_key}>
                        {i.name}
                      </option>
                    ))}
                  </select>
                </label>
              }
            >
              <p className="muted">
                {item?.restaurant_key} · {item?.name}. Gaps indicate unavailable
                quantities or insufficient history.
              </p>
              {item?.validation_days === 0 && (
                <p className="info-box">
                  This item has no eligible validation examples. New inference
                  requests are blocked.
                </p>
              )}
              <div className="chart-meta">
                <span>
                  <i className="legend-dot gray" />
                  Recorded
                </span>
                <span>
                  <i className="legend-dot coral" />
                  Model
                </span>
                <span>Dashed: weekly baseline</span>
              </div>
              <div
                className="chart"
                role="img"
                aria-label="Historical recorded quantities and model comparison. Exact values are in the table below."
              >
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={series}
                    margin={{ top: 15, right: 12, left: -12, bottom: 0 }}
                  >
                    <CartesianGrid
                      vertical={false}
                      stroke="var(--chart-grid)"
                    />
                    <XAxis
                      dataKey="date"
                      tickFormatter={shortDate}
                      minTickGap={35}
                      tick={{ fontSize: 11, fill: 'var(--muted)' }}
                    />
                    <YAxis tick={{ fontSize: 11, fill: 'var(--muted)' }} />
                    <Tooltip
                      labelFormatter={(v) => String(v)}
                      contentStyle={{
                        background: 'var(--surface)',
                        color: 'var(--text)',
                      }}
                    />
                    <Line
                      dataKey="quantity_observed"
                      name="Recorded units"
                      stroke="var(--muted)"
                      dot={false}
                      connectNulls={false}
                    />
                    <Line
                      dataKey="baseline_prediction"
                      name="Weekly baseline"
                      stroke="#4e9c9b"
                      strokeDasharray="4 4"
                      dot={false}
                      connectNulls={false}
                    />
                    <Line
                      dataKey="model_prediction"
                      name="Model units"
                      stroke="#ec8065"
                      strokeWidth={2}
                      dot={false}
                      connectNulls={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <details className="chart-details">
                <summary>View historical quantities</summary>
                <div
                  className="table-scroll"
                  tabIndex={0}
                  role="region"
                  aria-label="Historical prediction details"
                >
                  <table>
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Recorded</th>
                        <th>Baseline</th>
                        <th>Model</th>
                      </tr>
                    </thead>
                    <tbody>
                      {series.map((r) => (
                        <tr key={r.date}>
                          <td>{r.date}</td>
                          <td>{number(r.quantity_observed)}</td>
                          <td>{number(r.baseline_prediction)}</td>
                          <td>{number(r.model_prediction)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            </Panel>
            <Panel
              title="Active model"
              subtitle={data.model_version}
              action={<Badge tone="warning">Historical evaluation</Badge>}
            >
              <dl className="detail-list">
                <div>
                  <dt>Training window</dt>
                  <dd>{data.training_range.join(' to ')}</dd>
                </div>
                <div>
                  <dt>Training examples</dt>
                  <dd>{data.training_rows}</dd>
                </div>
                <div>
                  <dt>Test model WAPE</dt>
                  <dd>{number(data.test.model?.wape_percent)}%</dd>
                </div>
                <div>
                  <dt>Test baseline WAPE</dt>
                  <dd>{number(data.test.baseline?.wape_percent)}%</dd>
                </div>
                <div>
                  <dt>Source menu entries</dt>
                  <dd>{data.source_items}</dd>
                </div>
                <div>
                  <dt>Source dates</dt>
                  <dd>
                    {data.source_start} to {data.source_end}
                  </dd>
                </div>
              </dl>
              <p className="muted">
                MAE is average error in item units. WAPE is an error percentage,
                not accuracy. Both methods use the same eligible days.
              </p>
              <p className="muted">
                Order completion, timezone and daily completeness are
                unverified. Database menu IDs and recipes have not been mapped
                to these source items.
              </p>
            </Panel>
          </div>
          <Panel
            title="Coverage and per-item results"
            subtitle="No missing day was converted into zero sales."
          >
            <div
              className="table-scroll"
              tabIndex={0}
              role="region"
              aria-label="Item evaluation coverage"
            >
              <table>
                <thead>
                  <tr>
                    <th>Item</th>
                    <th>Scored days</th>
                    <th>Unknown labels</th>
                    <th>Insufficient history</th>
                    <th>Baseline MAE</th>
                    <th>Model MAE</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((i) => {
                    const coverage = data.coverage.find(
                      (c) => c.menu_item_key === i.menu_item_key,
                    );
                    const scores = data.test.by_item.find(
                      (c) => c.menu_item_key === i.menu_item_key,
                    );
                    return (
                      <tr key={i.menu_item_key}>
                        <td>{i.name}</td>
                        <td>
                          {coverage?.scored_days} / {coverage?.calendar_days}
                        </td>
                        <td>{coverage?.unknown_label_days}</td>
                        <td>
                          {coverage?.observed_label_insufficient_history_days}
                        </td>
                        <td>{number(scores?.baseline?.mae_units)}</td>
                        <td>{number(scores?.model?.mae_units)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Panel>
        </>
      )}
    </div>
  );
}
