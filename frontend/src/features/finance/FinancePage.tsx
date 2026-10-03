import { useCallback } from 'react';
import { Download, Info } from 'lucide-react';
import { usePeriod } from '../../app/period';
import { getFinance } from './api';
import { useResource } from '../../hooks/useResource';
import {
  MetricCards,
  PageHeading,
  Panel,
  ResourceState,
  TextLink,
} from '../../components/UI';
import { ExpenseChart, RevenueChart, TrendData } from '../../components/Charts';
import { currency, exportCsv, shortDate } from '../../utils/format';
export default function FinancePage() {
  const [period] = usePeriod();
  const loader = useCallback(
    (signal: AbortSignal) => getFinance(period, signal),
    [period],
  );
  const { data, loading, error, retry } = useResource(loader);
  return (
    <>
      <PageHeading
        eyebrow="EVERY DOLLAR, A CLEARER PICTURE"
        title="Healthy numbers. Better decisions."
        description="Understand what’s coming in, what’s going out, and what stays with you."
        action={
          <button
            className="button"
            disabled={!data}
            onClick={() =>
              data &&
              exportCsv(
                'restropilot-finance.csv',
                ['Category', 'Amount USD'],
                [
                  ['Revenue', data.revenue],
                  ['Food cost', data.food_cost],
                  ['Gross profit', data.gross_profit],
                  ['Operating expenses', data.operating_expenses],
                  ['Operating profit', data.operating_profit],
                ],
              )
            }
          >
            <Download size={15} />
            Export statement
          </button>
        }
      />
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <>
          <MetricCards metrics={data.metrics} />
          <div className="dashboard-grid">
            <Panel
              title="Operating profit trend"
              subtitle="Revenue after food cost and operating expenses"
            >
              <RevenueChart data={data.trend} metric="profit" />
              <TrendData data={data.trend} />
            </Panel>
            <Panel
              title="The path to your profit"
              subtitle="Period summary · USD"
            >
              <div className="profit-statement">
                {[
                  ['Revenue', data.revenue],
                  ['Food cost', data.food_cost],
                  ['Gross profit', data.gross_profit],
                  ['Operating expenses', data.operating_expenses],
                  ['Operating profit', data.operating_profit],
                ].map(([label, value], i) => (
                  <div
                    className={i === 4 ? 'total' : i === 2 ? 'subtotal' : ''}
                    key={label}
                  >
                    <span>{label}</span>
                    <strong>
                      {[1, 3].includes(i) ? '− ' : ''}
                      {currency(value)}
                    </strong>
                  </div>
                ))}
              </div>
            </Panel>
          </div>
          <div className="dashboard-grid lower-grid">
            <Panel
              title="Operating expenses"
              subtitle="The costs behind your service"
            >
              <div
                className="table-scroll"
                tabIndex={0}
                role="region"
                aria-label="Profit and loss details"
              >
                <table>
                  <thead>
                    <tr>
                      <th>Category</th>
                      <th>Period end</th>
                      <th>Amount</th>
                      <th>Share</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.expenses.map((e) => (
                      <tr key={e.id}>
                        <td>
                          <strong>{e.category}</strong>
                          <small className="cell-subtitle">
                            {e.description}
                          </small>
                        </td>
                        <td>{shortDate(e.date)}</td>
                        <td className="text-strong">{currency(e.amount)}</td>
                        <td>{e.share}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
            <Panel title="Where it goes" subtitle="Operating expense mix">
              <ExpenseChart data={data.expenses} />
              <div className="panel-bottom">
                <TextLink to="/menu">Explore menu profitability</TextLink>
              </div>
            </Panel>
          </div>
          <div className="info-strip">
            <Info size={17} />
            <p>
              <strong>Know your numbers.</strong> Gross profit = revenue − food
              cost. Operating profit = gross profit − operating expenses.
              Contribution margin on the menu excludes labor and overhead. All
              calculations belong to the backend.
            </p>
          </div>
        </>
      )}
    </>
  );
}
