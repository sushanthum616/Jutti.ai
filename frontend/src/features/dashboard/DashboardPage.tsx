import { useCallback, useState } from 'react';
import {
  ArrowUpRight,
  Download,
  Package,
  Sparkles,
  TrendingUp,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { getDashboard } from './api';
import { useResource } from '../../hooks/useResource';
import { usePeriod } from '../../app/period';
import {
  FoodMark,
  MetricCards,
  PageHeading,
  Panel,
  ResourceState,
  TextLink,
} from '../../components/UI';
import { ChannelChart, RevenueChart, TrendData } from '../../components/Charts';
import { currency, exportCsv } from '../../utils/format';
export default function DashboardPage() {
  const [period] = usePeriod();
  const load = useCallback(
    (signal: AbortSignal) => getDashboard(period, signal),
    [period],
  );
  const { data, loading, error, retry } = useResource(load);
  const [metric, setMetric] = useState<'revenue' | 'orders'>('revenue');
  return (
    <>
      <PageHeading
        eyebrow="YOUR RESTAURANT, AT A GLANCE"
        title="A fresh perspective on your day."
        description="Track sales, review your menu, and prepare for service. This overview uses sample data."
        action={
          <button
            className="button"
            disabled={!data}
            onClick={() =>
              data &&
              exportCsv(
                'restropilot-overview.csv',
                [
                  'Date',
                  'Revenue USD',
                  'Previous revenue USD',
                  'Operating profit USD',
                  'Orders',
                ],
                data.trend.map((d) => [
                  d.date,
                  d.revenue,
                  d.previous,
                  d.profit,
                  d.orders,
                ]),
              )
            }
          >
            <Download size={15} />
            Export report
          </button>
        }
      />
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <>
          <MetricCards metrics={data.metrics} />
          <div className="dashboard-grid">
            <Panel
              title="Revenue overview"
              subtitle={data.period_label}
              action={
                <div className="segmented" aria-label="Chart metric">
                  <button
                    aria-pressed={metric === 'revenue'}
                    className={metric === 'revenue' ? 'selected' : ''}
                    onClick={() => setMetric('revenue')}
                  >
                    Revenue
                  </button>
                  <button
                    aria-pressed={metric === 'orders'}
                    className={metric === 'orders' ? 'selected' : ''}
                    onClick={() => setMetric('orders')}
                  >
                    Orders
                  </button>
                </div>
              }
            >
              <div className="chart-meta">
                <span>
                  <i className="legend-dot coral" />
                  This period
                </span>
                {metric === 'revenue' && (
                  <span>
                    <i className="legend-line" />
                    Previous period
                  </span>
                )}
              </div>
              <RevenueChart data={data.trend} metric={metric} />
              <TrendData data={data.trend} />
            </Panel>
            <Panel
              title="Where orders come from"
              subtitle="A healthy mix, across every channel"
            >
              <ChannelChart
                data={data.channels}
                total={data.metrics[1].value}
              />
            </Panel>
          </div>
          <div className="insight-banner">
            <span className="insight-icon">
              <Sparkles size={23} />
            </span>
            <div>
              <div className="eyebrow">A LITTLE FORESIGHT GOES A LONG WAY</div>
              <h2>Your weekend is looking busy. Let’s get ready.</h2>
              <p>
                Review the demand forecast and ingredient needs before Saturday
                service.
              </p>
            </div>
            <Link
              to="/assistant?question=Are%20we%20prepared%20for%20Saturday%3F"
              className="button dark"
            >
              Check weekend readiness <ArrowUpRight size={16} />
            </Link>
            <span className="banner-orbit" aria-hidden="true" />
          </div>
          <div className="dashboard-grid lower-grid">
            <Panel
              title="The crowd favorites"
              subtitle="Top dishes · sample menu snapshot"
              action={<TextLink to="/menu">View menu</TextLink>}
            >
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Menu item</th>
                      <th>Orders</th>
                      <th>Revenue</th>
                      <th>Margin</th>
                      <th>
                        <span className="sr-only">Details</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.top_items.map((m) => (
                      <tr key={m.id}>
                        <td>
                          <div className="item-cell">
                            <FoodMark name={m.name} color={m.color} />
                            <div>
                              <strong>{m.name}</strong>
                              <small>{m.category}</small>
                            </div>
                          </div>
                        </td>
                        <td>{m.sold}</td>
                        <td className="text-strong">{currency(m.revenue)}</td>
                        <td>
                          <span className="margin-pill">{m.margin}%</span>
                        </td>
                        <td>
                          <Link
                            className="icon-button"
                            to={`/menu?item=${m.id}`}
                            aria-label={`View ${m.name}`}
                          >
                            <ArrowUpRight size={15} />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
            <Panel
              title="On your radar"
              subtitle="Small things worth a closer look"
            >
              <div className="radar-list">
                {data.alerts.map((a) => (
                  <Link key={a.id} to={a.href} className="radar-item">
                    <span className={`radar-icon ${a.severity}`}>
                      {a.severity === 'warning' ? (
                        <Package size={18} />
                      ) : (
                        <TrendingUp size={18} />
                      )}
                    </span>
                    <div>
                      <strong>{a.title}</strong>
                      <p>{a.detail}</p>
                      <span>
                        Take a look <ArrowUpRight size={12} />
                      </span>
                    </div>
                  </Link>
                ))}
              </div>
              <div className="radar-footer">
                <span className="live-dot" />
                Sample insights for your next service
              </div>
            </Panel>
          </div>
        </>
      )}
    </>
  );
}
