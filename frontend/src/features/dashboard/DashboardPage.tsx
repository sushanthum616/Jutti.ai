import { useCallback, useState } from 'react';
import { ArrowUpRight, Download, ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { getDashboard } from './api';
import { useResource } from '../../hooks/useResource';
import { usePeriod } from '../../app/period';
import { ResourceState } from '../../components/UI';
import { RevenueChart, TrendData } from '../../components/Charts';
import { currency, exportCsv } from '../../utils/format';
import './service-desk.css';

export default function DashboardPage() {
  const [period] = usePeriod();
  const load = useCallback(
    (signal: AbortSignal) => getDashboard(period, signal),
    [period],
  );
  const { data, loading, error, retry } = useResource(load);
  const [metric, setMetric] = useState<'revenue' | 'orders'>('revenue');
  return (
    <div className="service-desk">
      <header className="desk-heading">
        <div>
          <span className="desk-index">THE OLIVE TABLE / SAMPLE WORKSPACE</span>
          <h1>
            The service desk<span>.</span>
          </h1>
        </div>
        <p>
          A record of the week.
          <br />A place to plan the next service.
        </p>
      </header>
      <nav className="desk-tabs" aria-label="Dashboard workspaces">
        <Link to="/dashboard/demo" aria-current="page">
          Weekly review
        </Link>
        <Link to="/dashboard/live">
          Live records <ArrowUpRight size={14} />
        </Link>
        <Link to="/orders/live">
          Order book <ArrowUpRight size={14} />
        </Link>
        <Link to="/inventory/live">
          Stockroom <ArrowUpRight size={14} />
        </Link>
      </nav>
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <>
          <div className="desk-body">
            <section className="desk-ledger" aria-labelledby="ledger-title">
              <div className="desk-section-heading">
                <h2 id="ledger-title">01 / Sales ledger</h2>
                <span>
                  <span>{data.period_label}</span> · Sample data
                </span>
              </div>
              <div className="desk-sales-total">
                <div>
                  <span>{data.metrics[0].label}</span>
                  <strong>{data.metrics[0].value}</strong>
                </div>
                <button
                  className="button small"
                  onClick={() =>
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
              </div>
              <div className="desk-chart-toolbar">
                <div className="segmented" aria-label="Chart metric">
                  {(['revenue', 'orders'] as const).map((value) => (
                    <button
                      key={value}
                      aria-pressed={metric === value}
                      className={metric === value ? 'selected' : ''}
                      onClick={() => setMetric(value)}
                    >
                      {value === 'revenue' ? 'Revenue' : 'Orders'}
                    </button>
                  ))}
                </div>
                <span>
                  This period{metric === 'revenue' ? ' / Previous period' : ''}
                </span>
              </div>
              <RevenueChart data={data.trend} metric={metric} />
              <TrendData data={data.trend} />
              <dl className="desk-totals">
                {data.metrics.slice(1).map((m) => (
                  <div key={m.label}>
                    <dt>{m.label}</dt>
                    <dd>
                      {m.value}
                      <small>{m.change} vs. previous period</small>
                    </dd>
                  </div>
                ))}
              </dl>
              <div className="desk-channels">
                <h3>Order channels</h3>
                {data.channels.map((c) => (
                  <div key={c.name}>
                    <span>{c.name}</span>
                    <strong>{c.value}%</strong>
                  </div>
                ))}
              </div>
            </section>
            <aside className="desk-notes" aria-labelledby="notes-title">
              <div className="desk-section-heading">
                <h2 id="notes-title">02 / Service notes</h2>
                <span>Sample insights</span>
              </div>
              {data.alerts.map((a, i) => (
                <Link to={a.href} key={a.id} className="desk-note">
                  <span className="desk-note-number">
                    {String(i + 1).padStart(2, '0')}
                  </span>
                  <div>
                    <h3>{a.title}</h3>
                    <p>{a.detail}</p>
                    <span>
                      Review details <ArrowRight size={14} />
                    </span>
                  </div>
                </Link>
              ))}
              <Link to="/assistant" className="desk-assistant">
                <span>NEED THE CONTEXT?</span>
                <h3>
                  Ask about
                  <br />
                  the numbers.
                </h3>
                <p>
                  Open the Assistant and follow its evidence back to the
                  records.
                </p>
                <strong>
                  Ask RestroPilot <ArrowUpRight size={18} />
                </strong>
              </Link>
              <Link className="desk-model-link" to="/forecast">
                Historical model results <ArrowUpRight size={16} />
              </Link>
              <p className="desk-smallprint">
                Current forecasts are unavailable. Model results use historical
                takeaway data.
              </p>
            </aside>
          </div>
          <section className="desk-menu" aria-labelledby="menu-ledger-title">
            <div className="desk-section-heading">
              <h2 id="menu-ledger-title">03 / What’s selling</h2>
              <Link to="/menu">
                Full menu <ArrowUpRight size={15} />
              </Link>
            </div>
            <div className="table-scroll">
              <table>
                <caption>
                  Sample menu snapshot · captured demo performance
                </caption>
                <thead>
                  <tr>
                    <th>Dish</th>
                    <th>Category</th>
                    <th>Orders</th>
                    <th>Revenue</th>
                    <th>Margin</th>
                    <th>
                      <span className="sr-only">Details</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.top_items.map((m, i) => (
                    <tr key={m.id}>
                      <td>
                        <span className="desk-rank">
                          {String(i + 1).padStart(2, '0')}
                        </span>
                        <strong>{m.name}</strong>
                      </td>
                      <td>{m.category}</td>
                      <td>{m.sold}</td>
                      <td>{currency(m.revenue)}</td>
                      <td>{m.margin}%</td>
                      <td>
                        <Link
                          className="icon-button"
                          to={`/menu?item=${m.id}`}
                          aria-label={`View ${m.name}`}
                        >
                          <ArrowUpRight size={16} />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
