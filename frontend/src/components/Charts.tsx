import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { Dashboard, Forecast } from '../types/contracts';
import { compactCurrency, shortDate, currency } from '../utils/format';
const grid = 'var(--chart-grid)';
const tick = { fontSize: 12, fill: 'var(--muted)' };
const tooltipStyle = {
  backgroundColor: 'var(--surface)',
  color: 'var(--text)',
  border: '1px solid var(--line)',
  borderRadius: 12,
  fontSize: 12,
};
export function RevenueChart({
  data,
  metric = 'revenue',
}: {
  data: Dashboard['trend'];
  metric?: 'revenue' | 'orders' | 'profit';
}) {
  return (
    <div
      className="chart"
      role="img"
      aria-label={`${metric} trend. Exact values are available in the chart data table.`}
    >
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={data}
          margin={{ top: 20, right: 12, left: -12, bottom: 0 }}
        >
          <defs>
            <linearGradient id={`fill-${metric}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#f28b70" stopOpacity={0.22} />
              <stop offset="100%" stopColor="#f28b70" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke={grid} strokeDasharray="3 4" />
          <XAxis
            dataKey="date"
            tickFormatter={shortDate}
            tickLine={false}
            axisLine={false}
            tick={tick}
            minTickGap={35}
            dy={10}
          />
          <YAxis
            tickFormatter={metric === 'orders' ? undefined : compactCurrency}
            tickLine={false}
            axisLine={false}
            tick={tick}
          />
          <Tooltip
            labelFormatter={(v) => shortDate(String(v))}
            formatter={(v, name) => [
              metric === 'orders' ? v : currency(Number(v)),
              name,
            ]}
            contentStyle={tooltipStyle}
          />
          {metric === 'revenue' && (
            <Area
              type="monotone"
              dataKey="previous"
              name="Previous period"
              stroke="var(--chart-previous)"
              strokeWidth={2}
              strokeDasharray="5 5"
              fill="transparent"
            />
          )}
          <Area
            type="monotone"
            dataKey={metric}
            name="Current period"
            stroke="#ec8065"
            strokeWidth={3}
            fill={`url(#fill-${metric})`}
            activeDot={{ r: 6, strokeWidth: 3, stroke: 'white' }}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
export function ChannelChart({
  data,
  total,
}: {
  data: Dashboard['channels'];
  total: string;
}) {
  return (
    <div className="donut-wrap">
      <div className="donut">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="value"
              nameKey="name"
              innerRadius="70%"
              outerRadius="93%"
              paddingAngle={4}
              cornerRadius={5}
              stroke="none"
              startAngle={90}
              endAngle={-270}
            >
              {data.map((d) => (
                <Cell fill={d.color} key={d.name} />
              ))}
            </Pie>
            <Tooltip formatter={(v) => `${v}%`} contentStyle={tooltipStyle} />
          </PieChart>
        </ResponsiveContainer>
        <div className="donut-center">
          <small>Total orders</small>
          <strong>{total}</strong>
          <span>across all channels</span>
        </div>
      </div>
      <div className="channel-legend">
        {data.map((d) => (
          <div key={d.name}>
            <span className="legend-name">
              <i style={{ background: d.color }} />
              {d.name}
            </span>
            <strong>{d.value}%</strong>
            <span>{currency(d.revenue)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
export function ForecastChart({ data }: { data: Forecast['series'] }) {
  return (
    <div
      className="chart forecast-chart"
      role="img"
      aria-label="Forecast versus last week. Expand the forecast data table for exact estimates and intervals."
    >
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart
          data={data}
          margin={{ top: 20, left: -20, right: 12, bottom: 0 }}
        >
          <CartesianGrid vertical={false} stroke={grid} strokeDasharray="3 4" />
          <XAxis
            dataKey="date"
            tickFormatter={shortDate}
            tick={tick}
            axisLine={false}
            tickLine={false}
            dy={10}
          />
          <YAxis tick={tick} axisLine={false} tickLine={false} />
          <Tooltip
            labelFormatter={(v) => shortDate(String(v))}
            contentStyle={tooltipStyle}
          />
          <Bar
            dataKey="historical"
            name="Last week"
            fill="var(--chart-bar)"
            radius={[5, 5, 0, 0]}
            barSize={36}
          />
          <Line
            dataKey="upper"
            name="Upper estimate"
            stroke="#d1c0a2"
            strokeDasharray="3 3"
            dot={false}
          />
          <Line
            dataKey="lower"
            name="Lower estimate"
            stroke="#d1c0a2"
            strokeDasharray="3 3"
            dot={false}
          />
          <Line
            type="monotone"
            dataKey="predicted"
            name="Predicted orders"
            stroke="#e97b61"
            strokeWidth={3}
            dot={{ r: 4, fill: '#e97b61', stroke: '#fff', strokeWidth: 2 }}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
export function ExpenseChart({
  data,
}: {
  data: { category: string; amount: string; color: string }[];
}) {
  return (
    <div
      className="expense-chart"
      role="group"
      aria-label="Operating expenses by category"
    >
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data.map((d) => ({ ...d, amount: Number(d.amount) }))}
          layout="vertical"
          margin={{ left: 0, right: 25 }}
        >
          <XAxis type="number" hide />
          <YAxis
            type="category"
            dataKey="category"
            axisLine={false}
            tickLine={false}
            tick={tick}
            width={80}
          />
          <Tooltip
            contentStyle={tooltipStyle}
            formatter={(v) => currency(Number(v))}
          />
          <Bar dataKey="amount" barSize={22} radius={[0, 5, 5, 0]}>
            {data.map((d) => (
              <Cell key={d.category} fill={d.color} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
export function TrendData({ data }: { data: Dashboard['trend'] }) {
  return (
    <details className="chart-details">
      <summary>View chart data</summary>
      <div
        className="table-scroll"
        tabIndex={0}
        role="region"
        aria-label="Chart data"
      >
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Revenue</th>
              <th>Previous</th>
              <th>Profit</th>
              <th>Orders</th>
            </tr>
          </thead>
          <tbody>
            {data.map((d) => (
              <tr key={d.date}>
                <td>{shortDate(d.date)}</td>
                <td>{currency(d.revenue)}</td>
                <td>{currency(d.previous)}</td>
                <td>{currency(d.profit)}</td>
                <td>{d.orders}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
