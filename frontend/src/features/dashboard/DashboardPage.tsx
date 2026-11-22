import { useCallback, useState } from 'react';
import { ArrowUpRight, Download, ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { getDashboard } from './api';
import { useResource } from '../../hooks/useResource';
import { usePeriod } from '../../app/period';
import { ResourceState } from '../../components/UI';
import { RevenueChart, TrendData, ChannelChart } from '../../components/Charts';
import { currency, exportCsv } from '../../utils/format';
import './service-desk.css';
import { WorkspaceBanner } from '../../components/WorkspaceBanner';
import { resolveWorkspaceLinks } from '../../app/destinations';
import { isDemo, isAgentDemo } from '../../services/apiClient';

export default function DashboardPage() {
  const links = resolveWorkspaceLinks({ isDemo, isAgentDemo }, 'workspace');
  const [period] = usePeriod();
  const load = useCallback(
    (signal: AbortSignal) => getDashboard(period, signal),
    [period],
  );
  const { data, loading, error, retry } = useResource(load);
  const [metric, setMetric] = useState<'revenue' | 'orders'>('revenue');
  return (
    <div className="service-desk">
      <WorkspaceBanner
        links={links}
        title="Overview"
        eyebrow={
          isDemo
            ? 'THE OLIVE TABLE / SAMPLE WORKSPACE'
            : 'OVERVIEW / INTEGRATION PREVIEW'
        }
        description="Your restaurant, at a glance. A place to plan the next service."
      />
      <nav className="desk-tabs" aria-label="Dashboard workspaces">
        <Link to={links.overview.to} aria-current="page">
          {links.overview.label}
        </Link>
        <Link to={links.account.to} title={links.account.description}>
          {links.account.label} <ArrowUpRight size={14} />
        </Link>
        <Link to={links.orders.to} title={links.orders.description}>
          {links.orders.label} <ArrowUpRight size={14} />
        </Link>
        <Link to={links.inventory.to} title={links.inventory.description}>
          {links.inventory.label} <ArrowUpRight size={14} />
        </Link>
      </nav>
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <>
          <dl className="overview-metrics">
            {data.metrics.map((m, index) => (
              <div
                key={m.label}
                className={index === 0 ? 'metric-primary' : ''}
              >
                <dt>{m.label}</dt>
                <dd>
                  <strong>{m.value}</strong>
                  <span>{m.change} vs. previous period</span>
                </dd>
              </div>
            ))}
          </dl>
          <div className="desk-body">
            <section className="desk-ledger" aria-labelledby="ledger-title">
              <div className="desk-section-heading">
                <h2 id="ledger-title">Sales performance</h2>
                <span>
                  <span>{data.period_label}</span> ·{' '}
                  {isDemo ? 'Sample data' : 'Integration preview'}
                </span>
              </div>
              <div className="desk-sales-total">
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
            </section>
            <aside className="desk-notes" aria-labelledby="notes-title">
              <div className="desk-section-heading">
                <h2 id="notes-title">Needs your attention</h2>
                <span>
                  {isDemo ? 'Sample insights' : 'Integration preview'}
                </span>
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
              <Link to={links.assistant.to} className="desk-assistant">
                <span>NEED THE CONTEXT?</span>
                <h3>
                  Ask about
                  <br />
                  the numbers.
                </h3>
                <p>{links.assistant.description}</p>
                <strong>
                  {links.assistant.label} <ArrowUpRight size={18} />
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
          <section className="channel-panel" aria-labelledby="channels-title">
            <div>
              <span className="desk-index">THE SHAPE OF YOUR SERVICE</span>
              <h2 id="channels-title">Where orders come from</h2>
              <p>
                {isDemo
                  ? 'Channel mix for the selected sample period.'
                  : 'Channel mix returned for the selected period.'}
              </p>
            </div>
            <ChannelChart data={data.channels} total={data.metrics[1].value} />
          </section>
          <section className="desk-menu" aria-labelledby="menu-ledger-title">
            <div className="desk-section-heading">
              <h2 id="menu-ledger-title">Menu performance</h2>
              <Link to="/menu">
                Full menu <ArrowUpRight size={15} />
              </Link>
            </div>
            <div className="table-scroll">
              <table>
                <caption>
                  {isDemo
                    ? 'Sample menu snapshot · captured demo performance'
                    : 'Menu snapshot · returned performance'}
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
