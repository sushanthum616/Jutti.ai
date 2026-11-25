import { useCallback, useState } from 'react';
import { Button } from '../../../jutti';
import { DateRangePicker, type DateRangeValue } from '../../../jutti/app';
import { useResource } from '../../../hooks/useResource';
import {
  summaryPeriodSchema,
  type SummaryPeriod,
} from '../../dashboard/summaryApi';
import { getWaste } from '../reportApi';
import { RelayDots, ToneChip } from '../../orders/pageParts';
import {
  REC_LABEL,
  lastWeek,
  savedQuantity,
  when,
  type ReportRestaurant,
} from './reportModel';

function WasteResult({
  restaurant,
  ingredientId,
  period,
}: {
  restaurant: ReportRestaurant;
  ingredientId: number;
  period: SummaryPeriod;
}) {
  const loader = useCallback(
    (signal: AbortSignal) =>
      getWaste(restaurant.id, ingredientId, period, signal),
    [restaurant.id, ingredientId, period],
  );
  const { data, loading, error, retry } = useResource(loader);
  if (loading)
    return (
      <div
        role="status"
        aria-label="Reading the waste report…"
        className="jt-rp-busy"
      >
        <RelayDots />
        Reading the waste report…
      </div>
    );
  if (error)
    return (
      <div role="alert" className="jt-rp-inline-alert">
        <span>{error}</span>
        <Button variant="glass" onClick={retry}>
          Try again
        </Button>
      </div>
    );
  if (!data) return null;
  const initialized = data.gross_recorded_waste_quantity !== null;
  const facts: Array<[string, string]> = [
    [
      'Qualifying waste operations',
      String(data.qualifying_waste_operation_count),
    ],
    ['Currently reversed', String(data.reversed_qualifying_waste_count)],
    [
      'Ledger opening recorded',
      when(data.opening_recorded_at, data.timezone, 'short'),
    ],
    ['Reconciliation', REC_LABEL[data.reconciliation.status].label],
  ];
  return (
    <div aria-live="polite" className="jt-rp-waste">
      <div className="jt-rp-waste__top">
        <span className="jt-rp-waste__label">Gross recorded waste</span>
        <ToneChip tone={initialized ? 'info' : 'warn'}>
          {initialized ? 'Recorded entries only' : 'Ledger unavailable'}
        </ToneChip>
      </div>
      <span
        className={
          initialized ? 'jt-rp-waste__gross' : 'jt-rp-waste__gross is-small'
        }
      >
        {initialized
          ? savedQuantity(data.gross_recorded_waste_quantity, data.unit)
          : 'Unavailable — ledger not initialized'}
      </span>
      <span className="jt-rp-sub">
        {data.start_date} through {data.end_date} · {data.timezone}
      </span>
      <dl className="jt-rp-waste__facts">
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <Button variant="glass" className="jt-rp-self-start" onClick={retry}>
        Refresh waste report
      </Button>
    </div>
  );
}

/** "Recorded waste" tab: shared date-range picker + explicit load. */
export function ReportWaste({
  restaurant,
  ingredientId,
}: {
  restaurant: ReportRestaurant;
  ingredientId: number;
}) {
  const [range, setRange] = useState<DateRangeValue>(() => lastWeek());
  const [period, setPeriod] = useState<SummaryPeriod | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = () => {
    const parsed = summaryPeriodSchema.safeParse({
      start_date: range.start,
      end_date: range.end,
    });
    if (!parsed.success) {
      setError(parsed.error.issues[0].message);
      setPeriod(null);
      return;
    }
    setError(null);
    setPeriod(parsed.data);
  };
  return (
    <>
      <div className="jt-rp-tabhead">
        <h3 className="jt-rp-h3">Recorded waste</h3>
        <span className="jt-rp-sub">
          Gross recorded waste before corrections
        </span>
      </div>
      <div className="jt-rp-wastebar">
        <DateRangePicker
          value={range}
          onChange={(next) => {
            setRange({ ...next, compare: 'none' });
            setPeriod(null);
            setError(null);
          }}
          title="Waste report dates"
          dialogLabel="Choose waste report dates"
          applyLabel="Use these dates"
        />
        <Button className="jt-rp-primary" onClick={load}>
          Load waste report
        </Button>
      </div>
      {error ? (
        <p role="alert" className="jt-rp-err">
          {error}
        </p>
      ) : null}
      {period ? (
        <WasteResult
          restaurant={restaurant}
          ingredientId={ingredientId}
          period={period}
        />
      ) : (
        <p className="jt-rp-idle">Choose dates, then load the report.</p>
      )}
      <p className="jt-rp-note">
        Dates are inclusive and local to the restaurant, up to 366 days. This
        counts recorded waste before corrections, not physical loss or net stock
        change. Missing ledger coverage is not zero waste.
      </p>
    </>
  );
}
