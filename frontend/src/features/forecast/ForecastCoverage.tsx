import { Icon } from '../../jutti/app';
import { PAGE_ICONS, ToneChip } from '../orders/pageParts';
import { n2, verdict, type Takeaway } from './forecastModel';

const COV_COLS =
  'minmax(130px,1.5fr) minmax(100px,1fr) 62px 56px 74px 66px 96px';

/** "Coverage and per-item results": table on desktop, tappable rows on phone. */
export function ForecastCoverage({
  data,
  selected,
  onPick,
}: {
  data: Takeaway;
  selected: string;
  onPick: (key: string) => void;
}) {
  const rows = data.items.map((i) => {
    const c = data.coverage.find((x) => x.menu_item_key === i.menu_item_key);
    const sc = data.test.by_item.find(
      (x) => x.menu_item_key === i.menu_item_key,
    );
    const v = verdict(sc);
    const scored = c ? `${c.scored_days} / ${c.calendar_days}` : '—';
    return {
      key: i.menu_item_key,
      name: i.name,
      loc: i.restaurant_key,
      on: i.menu_item_key === selected,
      scored,
      share:
        c && c.calendar_days
          ? `${((c.scored_days / c.calendar_days) * 100).toFixed(1)}%`
          : '0%',
      unknown: c ? String(c.unknown_label_days) : '—',
      short: c ? String(c.observed_label_insufficient_history_days) : '—',
      bmae: sc?.baseline ? n2(sc.baseline.mae_units) : '—',
      mae: sc?.model ? n2(sc.model.mae_units) : '—',
      verdict:
        v.label === 'Model better'
          ? 'Model'
          : v.label === 'Baseline better'
            ? 'Baseline'
            : v.label,
      tone: v.tone,
      mNums: `${c ? `${c.scored_days}/${c.calendar_days}` : '—'} days · ${
        sc?.model && sc.baseline
          ? `MAE ${n2(sc.model.mae_units)} vs ${n2(sc.baseline.mae_units)}`
          : 'no MAE yet'
      }`,
    };
  });
  return (
    <section
      className="jt-fc-cov mg"
      aria-label="Coverage and per-item results"
    >
      <div className="jt-fc-cov__head">
        <h2 className="jt-fc-h2">Coverage and per-item results</h2>
        <span className="jt-fc-sub">
          {data.forward
            ? 'Days with no recorded orders stay unknown. On days the restaurant recorded orders, an unsold dish counts as zero.'
            : 'No missing day was turned into zero sales.'}{' '}
          “—” means not scored.
        </span>
      </div>
      <div
        className="jt-only-desk jt-fc-scroll"
        role="region"
        aria-label="Item evaluation coverage"
        tabIndex={0}
      >
        <div role="table" aria-label="Per-item results" className="jt-fc-tbl">
          <div
            role="row"
            className="jt-fc-tr jt-fc-tr--head"
            style={{ gridTemplateColumns: COV_COLS }}
          >
            <span role="columnheader">Item</span>
            <span role="columnheader">Scored days</span>
            <span role="columnheader" className="jt-fc-r">
              Unknown
            </span>
            <span role="columnheader" className="jt-fc-r">
              Short hist.
            </span>
            <span role="columnheader" className="jt-fc-r">
              Baseline MAE
            </span>
            <span role="columnheader" className="jt-fc-r">
              Model MAE
            </span>
            <span role="columnheader">Closer</span>
          </div>
          {rows.map((r) => (
            <div
              role="row"
              key={r.key}
              className={r.on ? 'jt-fc-tr is-on' : 'jt-fc-tr'}
              style={{ gridTemplateColumns: COV_COLS }}
            >
              <span role="rowheader" className="jt-fc-stack">
                <button
                  type="button"
                  className="jt-fc-linkbtn"
                  onClick={() => onPick(r.key)}
                >
                  {r.name}
                </button>
                <span className="jt-fc-small">{r.loc}</span>
              </span>
              <span role="cell" className="jt-fc-scored">
                <span className="jt-fc-track">
                  <span className="jt-fc-bar" style={{ width: r.share }} />
                </span>
                <span className="jt-fc-mono12">{r.scored}</span>
              </span>
              <span role="cell" className="jt-fc-r jt-fc-mono13">
                {r.unknown}
              </span>
              <span role="cell" className="jt-fc-r jt-fc-mono13">
                {r.short}
              </span>
              <span role="cell" className="jt-fc-r jt-fc-mono13">
                {r.bmae}
              </span>
              <span role="cell" className="jt-fc-r jt-fc-mono13 jt-fc-strong">
                {r.mae}
              </span>
              <span role="cell">
                <ToneChip tone={r.tone}>{r.verdict}</ToneChip>
              </span>
            </div>
          ))}
        </div>
      </div>
      <ul className="jt-only-phone jt-fc-list" aria-label="Per-item results">
        {rows.map((r) => (
          <li key={r.key}>
            <button
              type="button"
              aria-pressed={r.on}
              aria-label={`Show ${r.name} in the chart. ${r.mNums}, ${r.verdict}`}
              className={r.on ? 'jt-fc-mrow is-on' : 'jt-fc-mrow'}
              onClick={() => onPick(r.key)}
            >
              <span className="jt-fc-mrow__body">
                <span className="jt-fc-mrow__top">
                  <span className="jt-fc-mrow__title">
                    <strong>{r.name}</strong>{' '}
                    <span className="jt-fc-soft">· {r.loc}</span>
                  </span>
                  <ToneChip tone={r.tone}>{r.verdict}</ToneChip>
                </span>
                <span className="jt-fc-mrow__nums">{r.mNums}</span>
              </span>
              <Icon
                d={PAGE_ICONS.chevron}
                size={16}
                strokeWidth={2.2}
                color="#55565C"
              />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
