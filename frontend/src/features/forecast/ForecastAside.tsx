import { useState } from 'react';
import { Link } from 'react-router-dom';
import { SourceChip } from '../../jutti';
import { ToneChip } from '../orders/pageParts';
import { beatCount, n2, type Takeaway } from './forecastModel';

/** "Active model" aside: facts, metric explainer, known limits, Analyst next step. */
export function ForecastAside({ data }: { data: Takeaway }) {
  const [tipShown, setTipShown] = useState(true);
  const m = data.test.model;
  const bl = data.test.baseline;
  const facts: Array<{
    label: string;
    value: string;
    mono: boolean;
    title?: string;
  }> = [
    {
      label: 'Status',
      value: data.forward ? 'Research forecast' : 'Historical evaluation',
      mono: false,
    },
    {
      label: 'Training window',
      value: data.training_range.join(' to '),
      mono: true,
    },
    {
      label: 'Training examples',
      value: data.training_rows.toLocaleString('en-US'),
      mono: true,
    },
    { label: 'Test window', value: data.test_range.join(' to '), mono: true },
    { label: 'Test model WAPE', value: `${n2(m?.wape_percent)}%`, mono: true },
    {
      label: 'Test baseline WAPE',
      value: `${n2(bl?.wape_percent)}%`,
      mono: true,
    },
    {
      label: 'Source menu entries',
      value: String(data.source_items),
      mono: true,
    },
    {
      label: 'Source dates',
      value: `${data.source_start} to ${data.source_end}`,
      mono: true,
    },
    {
      label: 'Source manifest',
      value: `${data.source_manifest_sha256.slice(0, 12)}…`,
      mono: true,
      title: `SHA-256 ${data.source_manifest_sha256}`,
    },
  ];
  const { better, scored } = beatCount(data);
  return (
    <aside
      className="jt-fc-aside mg"
      aria-label={data.forward ? 'Forecast model' : 'Active model'}
    >
      <div className="jt-fc-aside__head">
        <div className="jt-fc-aside__titles">
          <h2 className="jt-fc-aside__title">
            {data.forward ? 'Forecast model' : 'Active model'}
          </h2>
          <span className="jt-fc-aside__ver">{data.model_version}</span>
        </div>
        <ToneChip tone="warn">Not production ready</ToneChip>
      </div>
      <dl className="jt-fc-facts">
        {facts.map((f) => (
          <div key={f.label} className="jt-fc-fact">
            <dt>{f.label}</dt>
            <dd className={f.mono ? 'is-mono' : undefined} title={f.title}>
              {f.value}
            </dd>
          </div>
        ))}
      </dl>
      <p className="jt-fc-explain">
        MAE is the average miss in units per day. WAPE is the miss as a share of
        what sold, not accuracy. Both use the same eligible days.
      </p>
      {data.limitations.length ? (
        <div className="jt-fc-limits">
          <h3>Known limits</h3>
          <ol>
            {data.limitations.map((text, i) => (
              <li key={text}>
                <span className="jt-fc-limits__n">{i + 1}</span>
                {text}
              </li>
            ))}
          </ol>
        </div>
      ) : null}
      {tipShown && scored > 0 ? (
        <div className="jt-insight jt-fc-tipcard">
          <div className="jt-insight__top">
            <span className="jt-insight__eyebrow">Next step · Analyst</span>
            <ToneChip tone="good">
              {better} of {scored} items beat baseline
            </ToneChip>
          </div>
          <span className="jt-insight__title">
            Connect live POS orders to turn this into a real forecast
          </span>
          <span className="jt-insight__body">
            On past takeaway orders the model beat the simple weekly baseline
            for {better} of {scored} scored items.{' '}
            {data.forward
              ? 'Its next-7-days forecast is built from replayed history, so it needs current orders before it can forecast your real week.'
              : 'It needs current orders before it can forecast this week.'}
          </span>
          <div className="jt-insight__tags">
            <SourceChip kind="tag">Takeaway orders · CSV</SourceChip>
            <SourceChip kind="tag">Model eval · test set</SourceChip>
          </div>
          <div className="jt-insight__actions">
            <Link className="jt-pbtn jt-pbtn--primary" to="/connection">
              Connect POS
            </Link>
            <button
              type="button"
              className="jt-pbtn jt-pbtn--ghost"
              onClick={() => setTipShown(false)}
            >
              Dismiss
            </button>
          </div>
        </div>
      ) : null}
    </aside>
  );
}
