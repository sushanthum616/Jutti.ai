import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../../jutti';
import {
  Icon,
  KpiTile,
  NotificationBell,
  PageHeader,
  PhoneHeader,
  PhoneHeaderButton,
  PillRow,
  SlabButton,
  useIsPhone,
} from '../../jutti/app';
import { getForecast } from './api';
import { useResource } from '../../hooks/useResource';
import { exportCsv } from '../../utils/format';
import {
  AskField,
  DotChip,
  LoadingCard,
  MessageCard,
  PAGE_ICONS,
  ToneChip,
} from '../orders/pageParts';
import { ForecastChart } from './ForecastChart';
import { ForecastCoverage } from './ForecastCoverage';
import { ForecastAside } from './ForecastAside';
import { ItemPicker } from './ItemPicker';
import { ForecastNextWeek } from './ForecastNextWeek';
import {
  DESK_BOX,
  n2,
  niceDay,
  PHONE_BOX,
  shortDay,
  verdict,
  type SeriesRow,
  type Takeaway,
} from './forecastModel';
import './forecast.css';

function exportSeries(itemKey: string, rows: ReadonlyArray<SeriesRow>) {
  exportCsv(
    `takeaway-historical-predictions-${itemKey}.csv`,
    ['Date', 'Recorded quantity', 'Weekly baseline', 'Model prediction'],
    rows.map((r) => [
      r.date,
      r.quantity_observed ?? '',
      r.baseline_prediction ?? '',
      r.model_prediction ?? '',
    ]),
  );
}

function Kpis({ d }: { d: Takeaway }) {
  const m = d.test.model;
  const bl = d.test.baseline;
  const calendar = d.coverage.reduce((s, c) => s + c.calendar_days, 0);
  const better = m && bl ? m.mae_units < bl.mae_units : null;
  const unit = (u: string) => <span className="jt-fc-unit">{u}</span>;
  const tiles = [
    {
      label: 'Source order lines',
      value: d.source_rows.toLocaleString('en-US'),
      hint: `${d.source_restaurants} restaurants`,
      source: 'CSV',
    },
    {
      label: 'Test MAE',
      value: (
        <>
          {n2(m?.mae_units)}
          {m ? unit(' units') : null}
        </>
      ),
      hint: `baseline ${n2(bl?.mae_units)}`,
      delta: better === null ? null : better ? 'better' : 'worse',
      tone: better ? ('good' as const) : ('bad' as const),
      source: 'Test set',
    },
    {
      label: 'Test WAPE',
      value: (
        <>
          {m?.wape_percent == null ? 'Unavailable' : m.wape_percent.toFixed(1)}
          {m?.wape_percent == null ? null : unit('%')}
        </>
      ),
      hint: `baseline ${bl?.wape_percent == null ? 'unavailable' : `${bl.wape_percent.toFixed(1)}%`}`,
      source: 'Test set',
    },
    {
      label: 'Evaluated coverage',
      value: (
        <>
          {d.test.rows}
          {unit(` / ${calendar}`)}
        </>
      ),
      hint: 'item-days scored',
      source: 'Test set',
    },
    {
      label: 'Training examples',
      value: d.training_rows.toLocaleString('en-US'),
      hint: `${shortDay(d.training_range[0])} – ${shortDay(d.training_range[1])}`,
      source: 'Model',
    },
  ];
  return (
    <section aria-label="Evaluation numbers" className="jt-fc-kpis">
      {tiles.map((k, i) => (
        <KpiTile
          key={k.label}
          label={k.label}
          value={k.value}
          source={k.source}
          delay={0.3 + i * 0.06}
          note={
            <span className="jt-fc-hint">
              {'delta' in k && k.delta ? (
                <ToneChip tone={k.tone ?? 'info'}>{k.delta}</ToneChip>
              ) : null}
              {k.hint}
            </span>
          }
        />
      ))}
    </section>
  );
}

function ChartPanel({
  d,
  itemKey,
  onPick,
}: {
  d: Takeaway;
  itemKey: string;
  onPick: (k: string) => void;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const [tableOpen, setTableOpen] = useState(false);
  const item = d.items.find((i) => i.menu_item_key === itemKey) ?? d.items[0];
  const rows = d.series.filter((r) => r.menu_item_key === item.menu_item_key);
  const score = d.test.by_item.find(
    (x) => x.menu_item_key === item.menu_item_key,
  );
  const v = verdict(score);
  const aria = `Line chart of ${item.name} daily units from ${d.test_range[0]} to ${d.test_range[1]}: recorded quantity, model prediction and weekly baseline. Open the daily table for exact values.`;
  const pick = (k: string) => {
    setHover(null);
    onPick(k);
  };
  const cell = (val: number | null) =>
    val == null ? 'jt-fc-muted' : undefined;
  return (
    <section
      className="jt-fc-chartpanel mg"
      aria-label="Historical predictions"
    >
      <div className="jt-fc-row">
        <ItemPicker items={d.items} value={item.menu_item_key} onPick={pick} />
        <div className="jt-fc-legend">
          <span>
            <span className="jt-fc-key jt-fc-key--obs" />
            Recorded
          </span>
          <span>
            <span className="jt-fc-key jt-fc-key--model" />
            Model
          </span>
          <span>
            <span className="jt-fc-key jt-fc-key--base" />
            Weekly baseline
          </span>
        </div>
      </div>
      <div className="jt-fc-row jt-fc-row--base">
        <h2 className="jt-fc-item">
          {item.name}{' '}
          <span className="jt-fc-item__loc">· {item.restaurant_key}</span>
        </h2>
        <span className="jt-fc-sub">
          {shortDay(d.test_range[0])} – {niceDay(d.test_range[1])} · units sold
          per day
          {d.series_horizon_days
            ? ` · predicted ${d.series_horizon_days} day${d.series_horizon_days > 1 ? 's' : ''} ahead`
            : ''}
        </span>
      </div>
      {item.validation_days === 0 ? (
        <div role="status" className="jt-fc-note">
          <ToneChip tone="warn">Not scored</ToneChip>
          <span>
            This item has no eligible validation days, so the model can’t be
            judged on it. New forecasts for it are blocked until more history is
            recorded.
          </span>
        </div>
      ) : null}
      {rows.length ? (
        <>
          <div className="jt-only-phone jt-fc-phonechart">
            <ForecastChart
              rows={rows}
              box={PHONE_BOX}
              phone
              hover={hover}
              onHover={setHover}
              ariaLabel={aria}
            />
            <span className="jt-fc-sub">Tap a day to see its numbers.</span>
          </div>
          <div className="jt-only-desk jt-fc-deskchart">
            <ForecastChart
              rows={rows}
              box={DESK_BOX}
              phone={false}
              hover={hover}
              onHover={setHover}
              ariaLabel={aria}
            />
          </div>
          <span className="jt-fc-sub">
            Shaded gaps are days with no recorded quantity or not enough
            history. They are not zero sales.
          </span>
        </>
      ) : (
        <span className="jt-fc-sub">
          No historical days were exported for this item.
        </span>
      )}
      <div className="jt-fc-rule" />
      <div className="jt-fc-row">
        <span className="jt-fc-scores">
          <span>
            Model MAE <strong>{n2(score?.model?.mae_units)}</strong>
          </span>
          <span>
            Baseline MAE <strong>{n2(score?.baseline?.mae_units)}</strong>
          </span>
          <ToneChip tone={v.tone}>{v.label}</ToneChip>
        </span>
        <Button
          variant="glass"
          aria-expanded={tableOpen}
          aria-controls="fc-days"
          disabled={!rows.length}
          onClick={() => setTableOpen((o) => !o)}
        >
          {tableOpen ? 'Hide daily table' : 'View daily quantities'}
        </Button>
      </div>
      {tableOpen ? (
        <div
          id="fc-days"
          role="region"
          aria-label="Historical prediction details"
          tabIndex={0}
          className="jt-fc-days"
        >
          <div
            role="table"
            aria-label="Daily quantities"
            className="jt-fc-days__tbl"
          >
            <div role="row" className="jt-fc-days__row jt-fc-days__row--head">
              <span role="columnheader">Date</span>
              <span role="columnheader" className="jt-fc-r">
                Recorded
              </span>
              <span role="columnheader" className="jt-fc-r">
                Baseline
              </span>
              <span role="columnheader" className="jt-fc-r">
                Model
              </span>
            </div>
            {rows.map((r) => (
              <div role="row" key={r.date} className="jt-fc-days__row">
                <span role="cell">{r.date}</span>
                <span
                  role="cell"
                  className={`jt-fc-r ${cell(r.quantity_observed) ?? ''}`}
                >
                  {r.quantity_observed == null
                    ? 'Unknown'
                    : String(r.quantity_observed)}
                </span>
                <span
                  role="cell"
                  className={`jt-fc-r ${cell(r.baseline_prediction) ?? ''}`}
                >
                  {n2(r.baseline_prediction)}
                </span>
                <span
                  role="cell"
                  className={`jt-fc-r ${cell(r.model_prediction) ?? ''}`}
                >
                  {n2(r.model_prediction)}
                </span>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}

function Ready({
  d,
  itemKey,
  onPick,
  onExport,
}: {
  d: Takeaway;
  itemKey: string;
  onPick: (k: string) => void;
  onExport: () => void;
}) {
  const fwd = d.forward;
  const question = fwd
    ? 'How reliable is the takeaway forecast for next week?'
    : 'Why can’t the takeaway model forecast this week yet?';
  const item = d.items.find((i) => i.menu_item_key === itemKey) ?? d.items[0];
  const fwdDates = fwd ? fwd.rows.map((r) => r.date).sort() : [];
  return (
    <>
      <section
        className="jt-slab mg-smoke jt-cc jt-fc-slab"
        aria-labelledby="fc-title"
      >
        <span className="jt-slab__sheen mg-motion" aria-hidden="true" />
        <div className="jt-slab__main">
          <div className="jt-fc-slab__top">
            <span className="jt-slab__eyebrow">
              <Icon
                d={
                  'M14 4v10.5a4.5 4.5 0 0 1-9 0M19 17.6a.6.6 0 1 0 0 1.2a.6.6 0 1 0 0-1.2'
                }
                size={14}
                strokeWidth={2.8}
                color="#F3C969"
              />
              Takeaway data · historical analysis
            </span>
            <span className="jt-fc-slab__chip">
              {fwd
                ? 'Research forecast · not production'
                : 'Historical evaluation only'}
            </span>
          </div>
          {fwd ? (
            <>
              <h1 id="fc-title" className="jt-slab__title">
                Next 7 days, {shortDay(fwdDates[0])} –{' '}
                {shortDay(fwdDates[fwdDates.length - 1])}.{' '}
                <span className="jt-slab__hl">
                  {d.items.length} best-selling dishes forecast.
                </span>
              </h1>
              <p className="jt-slab__body jt-fc-slab__body">
                A research model trained on replayed 2015-2019 takeaway orders,
                with dates shifted so the history ends{' '}
                {niceDay(fwd.origin_date)}. On past orders it missed by{' '}
                {n2(d.test.model?.mae_units)} units a day versus{' '}
                {n2(d.test.baseline?.mae_units)} for the weekly baseline. It
                covers these dishes only and isn’t production-ready.
              </p>
            </>
          ) : (
            <>
              <h1 id="fc-title" className="jt-slab__title">
                No live forecast yet.{' '}
                <span className="jt-slab__hl">
                  Here’s how the model did on past orders.
                </span>
              </h1>
              <p className="jt-slab__body jt-fc-slab__body">
                The source data ends on {niceDay(d.source_end)}. Missing days
                stay unknown, so these results can’t tell you today’s demand or
                ingredient shortages. Predictions are shown on their original
                dates.
              </p>
            </>
          )}
        </div>
        <div className="jt-slab__actions jt-fc-slab__actions">
          <Link to={`/assistant?question=${encodeURIComponent(question)}`}>
            Ask JUTTI.AI why
          </Link>
          <SlabButton onClick={onExport}>
            <Icon d={PAGE_ICONS.down} size={15} strokeWidth={2} />
            Export results
          </SlabButton>
        </div>
      </section>
      <Kpis d={d} />
      <div className="jt-fc-wrap">
        <div className="jt-fc-col">
          <ChartPanel d={d} itemKey={itemKey} onPick={onPick} />
          {fwd ? (
            <ForecastNextWeek
              forward={fwd}
              itemKey={item.menu_item_key}
              itemName={item.name}
            />
          ) : null}
          <ForecastCoverage data={d} selected={itemKey} onPick={onPick} />
        </div>
        <ForecastAside data={d} />
      </div>
    </>
  );
}

/** /forecast: measured takeaway-model results on past orders (historical evaluation only). */
export default function ForecastPage() {
  const { data, loading, error, retry } = useResource(getForecast);
  const [selected, setSelected] = useState('');
  const phone = useIsPhone();
  const itemKey =
    data?.items.find((i) => i.menu_item_key === selected)?.menu_item_key ??
    data?.items[0]?.menu_item_key ??
    '';
  const series = data?.series.filter((r) => r.menu_item_key === itemKey) ?? [];
  const onExport = series.length
    ? () => exportSeries(itemKey, series)
    : undefined;
  const status = data?.forward
    ? 'Research forecast · not live'
    : 'Historical evaluation · not live';
  const chips = data
    ? [
        { tone: 'warn' as const, label: status },
        {
          tone: 'muted' as const,
          label: `${data.source_restaurants} locations · takeaway only`,
        },
      ]
    : [{ tone: 'warn' as const, label: 'Historical evaluation · not live' }];
  return (
    <>
      <PageHeader
        left={chips.map((c) => (
          <DotChip key={c.label} tone={c.tone}>
            {c.label}
          </DotChip>
        ))}
        right={
          <>
            <AskField />
            <NotificationBell />
            <Button
              className="jt-fc-primary"
              icon={<Icon d={PAGE_ICONS.down} size={15} strokeWidth={2} />}
              disabled={!onExport}
              onClick={onExport}
            >
              Export CSV
            </Button>
          </>
        }
      />
      <PhoneHeader
        title="Forecasts"
        actions={
          <>
            <PhoneHeaderButton
              label="Export results as CSV"
              disabled={!onExport}
              onClick={onExport}
            >
              <Icon d={PAGE_ICONS.down} size={18} strokeWidth={1.9} />
            </PhoneHeaderButton>
            <NotificationBell variant="phone" />
          </>
        }
      />
      {phone ? (
        <PillRow label="Data source">
          {chips.map((c) => (
            <DotChip key={c.label} tone={c.tone} phone>
              {c.label}
            </DotChip>
          ))}
        </PillRow>
      ) : null}
      {loading ? (
        <LoadingCard label="Analyst is loading the takeaway model results…" />
      ) : null}
      {error ? (
        <MessageCard
          kind="error"
          headingLevel={1}
          title="Couldn’t read the model results"
          actions={<Button onClick={retry}>Try again</Button>}
        >
          <p>{error}</p>
        </MessageCard>
      ) : null}
      {data ? (
        <Ready
          d={data}
          itemKey={itemKey}
          onPick={setSelected}
          onExport={() => onExport?.()}
        />
      ) : null}
    </>
  );
}
