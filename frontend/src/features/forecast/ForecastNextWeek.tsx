import { ToneChip } from '../orders/pageParts';
import { n2, shortDay, weekDay, type Takeaway } from './forecastModel';

type Forward = NonNullable<Takeaway['forward']>;

/** v3 only: the selected item's forecast for the 7 days after the last replayed day. */
export function ForecastNextWeek({
  forward,
  itemKey,
  itemName,
}: {
  forward: Forward;
  itemKey: string;
  itemName: string;
}) {
  const rows = forward.rows
    .filter((r) => r.menu_item_key === itemKey)
    .sort((a, b) => a.horizon - b.horizon);
  if (!rows.length) return null;
  const total = (k: 'model_prediction' | 'baseline_prediction') =>
    rows.reduce((s, r) => s + r[k], 0);
  const first = rows[0].date;
  const last = rows[rows.length - 1].date;
  return (
    <section
      className="jt-fc-chartpanel jt-fc-next mg"
      aria-labelledby="fc-next-title"
    >
      <div className="jt-fc-row jt-fc-row--base">
        <h2 id="fc-next-title" className="jt-fc-h2">
          Next 7 days · {itemName}
        </h2>
        <ToneChip tone="warn">Research forecast</ToneChip>
      </div>
      <span className="jt-fc-sub">
        {shortDay(first)} – {shortDay(last)}, made from sales up to{' '}
        {weekDay(forward.origin_date)}. Units per day.
        {forward.dates_shifted
          ? ' Replayed 2015-2019 history with dates shifted for the demo.'
          : ''}
      </span>
      <div className="jt-fc-days jt-fc-next__days">
        <div
          role="table"
          aria-label={`Next 7 days forecast for ${itemName}`}
          className="jt-fc-days__tbl"
        >
          <div role="row" className="jt-fc-days__row jt-fc-days__row--head">
            <span role="columnheader">Day</span>
            <span role="columnheader" className="jt-fc-r">
              Days ahead
            </span>
            <span role="columnheader" className="jt-fc-r">
              Weekly baseline
            </span>
            <span role="columnheader" className="jt-fc-r">
              Model forecast
            </span>
          </div>
          {rows.map((r) => (
            <div
              role="row"
              key={r.date}
              className={`jt-fc-days__row${r.weekday === 'Saturday' ? ' jt-fc-next__sat' : ''}`}
            >
              <span role="cell">{weekDay(r.date)}</span>
              <span role="cell" className="jt-fc-r">
                {r.horizon}
              </span>
              <span role="cell" className="jt-fc-r">
                {n2(r.baseline_prediction)}
              </span>
              <span role="cell" className="jt-fc-r">
                <strong>{n2(r.model_prediction)}</strong>
              </span>
            </div>
          ))}
          <div role="row" className="jt-fc-days__row jt-fc-next__total">
            <span role="cell">7-day total</span>
            <span role="cell" />
            <span role="cell" className="jt-fc-r">
              {n2(total('baseline_prediction'))}
            </span>
            <span role="cell" className="jt-fc-r">
              <strong>{n2(total('model_prediction'))}</strong>
            </span>
          </div>
        </div>
      </div>
      <span className="jt-fc-sub">
        No actual sales exist for these days yet, so this forecast can’t be
        checked. Weekly baseline = the same weekday one week earlier.
      </span>
    </section>
  );
}
