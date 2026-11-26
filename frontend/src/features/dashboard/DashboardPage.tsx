import { useCallback, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Button, SyncChip } from '../../jutti';
import {
  BriefingSlab,
  DateRangePicker,
  SlabButton,
  SlabHighlight,
} from '../../jutti/app';
import { dashboardToday, getDashboard } from './api';
import { useResource } from '../../hooks/useResource';
import { usePeriod } from '../../app/period';
import { exportCsv } from '../../utils/format';
import type { Dashboard } from '../../types/contracts';
import { DashboardHeader } from './DashboardHeader';
import { DashboardView } from './DashboardView';
import { ErrorCard, LoadingCard } from './StateCard';
import {
  assistantHref,
  demoAlerts,
  demoChannels,
  demoKpis,
  demoSeries,
  metricSentence,
  periodRange,
  rangePeriod,
  type SalesMetric,
} from './model';

function exportReport(data: Dashboard) {
  exportCsv(
    'jutti-overview.csv',
    [
      'Date',
      'Revenue USD',
      'Previous revenue USD',
      'Operating profit USD',
      'Orders',
    ],
    data.trend.map((d) => [d.date, d.revenue, d.previous, d.profit, d.orders]),
  );
}

function scrollToChart() {
  document
    .getElementById('sales-chart')
    ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function DemoBriefing({ data }: { data: Dashboard | null }) {
  if (!data) {
    return (
      <BriefingSlab
        ariaLabel="Morning briefing"
        eyebrow="Sample briefing"
        title={
          <>
            Your restaurant, <SlabHighlight>at a glance.</SlabHighlight>
          </>
        }
        body="Sample data for illustration. Nothing here is read from your restaurant."
      />
    );
  }
  const lead = data.metrics[0];
  const cost = data.metrics.find((m) => m.label === 'Food cost');
  const question = `Why is ${metricSentence(lead).toLowerCase()} ${data.comparison_label}?`;
  const firstAlert = data.alerts[0];
  return (
    <BriefingSlab
      ariaLabel="Morning briefing"
      eyebrow={`Sample briefing · ${data.period_label}`}
      title={
        <>
          {metricSentence(lead)}.{' '}
          {cost ? (
            <>
              {cost.label} is{' '}
              <SlabHighlight>
                {cost.direction} {cost.change}.
              </SlabHighlight>
            </>
          ) : null}
        </>
      }
      body={
        firstAlert
          ? `${firstAlert.title}: ${firstAlert.detail} Sample data, ${data.comparison_label}.`
          : `Sample data, ${data.comparison_label}.`
      }
      actions={
        <>
          <Link to={assistantHref(question)}>Ask JUTTI.AI why</Link>
          <SlabButton onClick={scrollToChart}>See the evidence</SlabButton>
        </>
      }
    />
  );
}

export default function DashboardPage() {
  const [period, setPeriod] = usePeriod();
  const [metric, setMetric] = useState<SalesMetric>('revenue');
  const load = useCallback(
    (signal: AbortSignal) => getDashboard(period, signal),
    [period],
  );
  const { data, loading, error, retry } = useResource(load);
  // Demo mode: the sample snapshots' last day, so the picker matches the data.
  const today = useMemo(() => dashboardToday(), []);
  const range = useMemo(() => periodRange(period, today), [period, today]);
  const revenue = metric === 'revenue';

  const status = loading ? (
    <LoadingCard />
  ) : error ? (
    <ErrorCard message={error} onRetry={retry} />
  ) : undefined;

  return (
    <>
      <DashboardHeader
        picker={
          <DateRangePicker
            value={range}
            onChange={(next) => setPeriod(rangePeriod(next))}
            today={today}
          />
        }
        sync={
          <SyncChip>
            Sample data{data ? ` · ${data.period_label}` : ''}
          </SyncChip>
        }
        action={
          <Button
            variant="primary"
            disabled={!data}
            onClick={() => data && exportReport(data)}
          >
            Export report
          </Button>
        }
      />
      <DashboardView
        briefing={<DemoBriefing data={data} />}
        status={status}
        kpis={data ? demoKpis(data) : undefined}
        sales={
          data
            ? {
                title: revenue ? 'Net sales' : 'Orders',
                period: { value: period, onChange: setPeriod },
                metric: { value: metric, onChange: setMetric },
                legend: {
                  current: 'This period',
                  previous: revenue ? 'Previous period' : undefined,
                },
                points: demoSeries(data, metric),
                kind: revenue ? 'money' : 'count',
                chartLabel: `Sample daily ${revenue ? 'net sales' : 'orders'} for ${data.period_label}${revenue ? ', with the previous period as a dashed line' : ''}.`,
                askQuestion: `How did ${revenue ? 'sales' : 'orders'} trend ${data.comparison_label}?`,
              }
            : undefined
        }
        alerts={data ? { items: demoAlerts(data) } : undefined}
        table={
          data
            ? {
                title: 'Where orders come from',
                note: `Channel mix · ${data.period_label}`,
                nameHeader: 'Channel',
                valueHeader: 'Revenue',
                rows: demoChannels(data),
              }
            : undefined
        }
        footnote={
          <>
            Sample data for illustration.{' '}
            <Link to="/dashboard/live">Open live records</Link> to see your
            restaurant’s recorded sales.
          </>
        }
        sampleChat
      />
    </>
  );
}
