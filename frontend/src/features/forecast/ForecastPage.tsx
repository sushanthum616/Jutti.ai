import { Download, CalendarDays, TrendingUp, Target } from 'lucide-react';
import { Link } from 'react-router-dom';
import { getForecast } from './api';
import { useResource } from '../../hooks/useResource';
import { Badge, PageHeading, Panel, ResourceState } from '../../components/UI';
import { ForecastChart } from '../../components/Charts';
import { exportCsv, shortDate } from '../../utils/format';
import { isDemo } from '../../services/apiClient';
export default function ForecastPage() {
  const { data, loading, error, retry } = useResource(getForecast);
  return (
    <>
      <PageHeading
        eyebrow="AHEAD OF THE NEXT RUSH"
        title="A little foresight for your next service."
        description="Turn expected demand into a practical plan for the week ahead."
        action={
          <button
            className="button"
            disabled={!data}
            onClick={() =>
              data &&
              exportCsv(
                'restropilot-forecast.csv',
                [
                  'Date',
                  'Last week',
                  'Predicted orders',
                  'Lower estimate',
                  'Upper estimate',
                ],
                data.series.map((d) => [
                  d.date,
                  d.historical,
                  d.predicted,
                  d.lower,
                  d.upper,
                ]),
              )
            }
          >
            <Download size={15} />
            Export forecast
          </button>
        }
      />
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <>
          <div className="mini-metrics">
            <div>
              <span className="mini-icon">
                <TrendingUp />
              </span>
              <div>
                <small>Next 7 days</small>
                <strong>
                  {data.total_orders.toLocaleString()} <em>orders</em>
                </strong>
              </div>
            </div>
            <div>
              <span className="mini-icon amber">
                <CalendarDays />
              </span>
              <div>
                <small>Peak day · {data.peak_day}</small>
                <strong>
                  {data.peak_orders} <em>orders</em>
                </strong>
              </div>
            </div>
            <div>
              <span className="mini-icon green">
                <Target />
              </span>
              <div>
                <small>Compared with last week</small>
                <strong>{data.change}</strong>
              </div>
            </div>
          </div>
          <div className="dashboard-grid">
            <Panel
              title="The week ahead"
              subtitle={`${data.series.length ? shortDate(data.series[0].date) + ' – ' + shortDate(data.series[data.series.length - 1].date) : 'No forecast dates'} · predicted orders vs. the previous week`}
              action={<Badge tone="coral">7-day outlook</Badge>}
            >
              <div className="chart-meta">
                <span>
                  <i className="legend-dot coral" />
                  Forecast
                </span>
                <span>
                  <i className="legend-dot gray" />
                  Last week
                </span>
                <span>
                  <i className="legend-line" />
                  Estimate range
                </span>
              </div>
              <ForecastChart data={data.series} />
              <details className="chart-details">
                <summary>View forecast data</summary>
                <div
                  className="table-scroll"
                  tabIndex={0}
                  role="region"
                  aria-label="Forecast details"
                >
                  <table>
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Last week</th>
                        <th>Predicted</th>
                        <th>Range</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.series.map((d) => (
                        <tr key={d.date}>
                          <td>{shortDate(d.date)}</td>
                          <td>{d.historical}</td>
                          <td>{d.predicted}</td>
                          <td>
                            {d.lower}–{d.upper}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            </Panel>
            <Panel
              title="Know the model"
              subtitle={
                isDemo
                  ? 'Illustrative evaluation, not measured results'
                  : 'Evaluation supplied by the forecast service'
              }
            >
              <div className="model-details">
                <span className="model-version">{data.model_version}</span>
                <div className="model-score">
                  <strong>
                    {data.mae}
                    <span> orders</span>
                  </strong>
                  <small>Mean absolute error</small>
                </div>
                <dl className="detail-list">
                  <div>
                    <dt>Baseline MAE</dt>
                    <dd>{data.baseline_mae} orders</dd>
                  </div>
                  <div>
                    <dt>Model MAPE</dt>
                    <dd>{data.mape}%</dd>
                  </div>
                  <div>
                    <dt>Training period</dt>
                    <dd>{data.training_range}</dd>
                  </div>
                  <div>
                    <dt>Evaluation period</dt>
                    <dd>{data.evaluation_range}</dd>
                  </div>
                </dl>
                <p className="muted fine-print">
                  Estimates are not guarantees.{' '}
                  {isDemo
                    ? 'Intervals and metrics are synthetic demo values.'
                    : 'Review the model methodology for interval calibration.'}
                </p>
              </div>
            </Panel>
          </div>
          <Panel
            title="From forecast to prep list"
            subtitle="Ingredient requirements for Saturday service"
            action={
              <Link
                to="/assistant?question=Are%20we%20prepared%20for%20Saturday%3F"
                className="button small"
              >
                Review with assistant
              </Link>
            }
          >
            <div
              className="table-scroll"
              tabIndex={0}
              role="region"
              aria-label="Forecast details"
            >
              <table>
                <thead>
                  <tr>
                    <th>Ingredient</th>
                    <th>Required</th>
                    <th>Available</th>
                    <th>Shortage</th>
                    <th>Readiness</th>
                  </tr>
                </thead>
                <tbody>
                  {data.requirements.map((r) => (
                    <tr key={r.ingredient_name}>
                      <td className="text-strong">{r.ingredient_name}</td>
                      <td>
                        {r.required} {r.unit}
                      </td>
                      <td>
                        {r.available} {r.unit}
                      </td>
                      <td>
                        {r.shortage} {r.unit}
                      </td>
                      <td>
                        <Badge tone={r.shortage ? 'warning' : 'success'}>
                          {r.shortage ? 'Review stock' : 'Ready'}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </>
      )}
    </>
  );
}
