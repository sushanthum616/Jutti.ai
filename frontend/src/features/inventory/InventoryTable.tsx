import type { CSSProperties } from 'react';
import { ICONS, Icon } from '../../jutti/app';
import { cx } from '../../jutti/components/cx';
import { n, type InvRow } from './inventoryRows';

export type InvView = 'stock' | 'usage';
const OPEN_ICON = 'M7 17L17 7M9 7h8v8';

// Inventory.dc.html `cols` (demo) and the live variant (no thresholds or usage).
const DEMO_COLS =
  'minmax(170px, 2fr) minmax(80px, 1fr) minmax(120px, 1.3fr) minmax(80px, .9fr) minmax(100px, 1fr) minmax(110px, 1fr) 36px';
const LIVE_COLS =
  'minmax(170px, 2fr) minmax(130px, 1fr) minmax(100px, .9fr) minmax(150px, 1.2fr) 36px';

const cols = (c: string) => ({ '--jt-inv-cols': c }) as CSSProperties;
const delay = (i: number) =>
  ({ '--jt-inv-d': `${0.7 + Math.min(i, 10) * 0.035}s` }) as CSSProperties;

function shortageText(r: InvRow) {
  const s = r.demo!.shortage;
  return s > 0 ? `${n(s)} ${r.unit}` : 'No shortage';
}

function NameCell({ r }: { r: InvRow }) {
  const tone = r.status.tone;
  const calm = tone === 'good' || tone === 'info';
  return (
    <div role="rowheader" className="jt-inv-ingr">
      <span
        aria-hidden="true"
        className={cx(
          'jt-inv-ingr__icon',
          !calm && `jt-inv-ingr__icon--${tone}`,
        )}
      >
        <Icon d={ICONS.box} size={16} strokeWidth={2} />
      </span>
      <span className="jt-inv-name">
        <span
          className={cx(
            'jt-inv-name__main',
            r.missing && 'jt-inv-name__main--missing',
          )}
        >
          {r.name}
        </span>
        <span className="jt-inv-name__sub">
          <span className="jt-inv-mono">#{r.id}</span> · {r.sub}
        </span>
      </span>
    </div>
  );
}

function Qty({ r }: { r: InvRow }) {
  if (r.qty === null)
    return (
      <span role="cell" className="jt-inv-num jt-inv-num--none">
        Not recorded
      </span>
    );
  return (
    <span role="cell" className="jt-inv-num">
      {r.qty}{' '}
      {r.unit ? <span className="jt-inv-num__unit">{r.unit}</span> : null}
    </span>
  );
}

function StatusCell({ r }: { r: InvRow }) {
  return (
    <span role="cell" className="jt-inv-chips">
      <span className={`jt-inv-chip jt-inv-chip--${r.status.tone}`}>
        {r.status.label}
      </span>
      {r.inactive ? (
        <span className="jt-inv-chip jt-inv-chip--soft">Inactive</span>
      ) : null}
    </span>
  );
}

function OpenCell({ r, onOpen }: { r: InvRow; onOpen: (r: InvRow) => void }) {
  return (
    <span role="cell" className="jt-inv-end">
      <button
        type="button"
        className="jt-inv-open"
        aria-label={`View ${r.name}`}
        onClick={() => onOpen(r)}
      >
        <Icon d={OPEN_ICON} size={15} strokeWidth={2} />
      </button>
    </span>
  );
}

function DemoCells({ r, view }: { r: InvRow; view: InvView }) {
  const d = r.demo!;
  if (view === 'usage')
    return (
      <>
        <span role="cell" className="jt-inv-num jt-inv-num--plain">
          {n(d.usage)} {r.unit}
        </span>
        <span role="cell" className="jt-inv-num jt-inv-num--muted">
          {n(d.waste)} {r.unit}
        </span>
        <span role="cell" className="jt-inv-chips">
          <span
            className={cx(
              'jt-inv-chip jt-inv-chip--mono',
              d.shortage > 0 ? 'jt-inv-chip--warn' : 'jt-inv-chip--plain',
            )}
          >
            {shortageText(r)}
          </span>
        </span>
      </>
    );
  const barTone = d.critical ? 'bad' : d.low ? 'warn' : null;
  return (
    <>
      <span role="cell" className="jt-inv-bar">
        <span className="jt-inv-bar__track">
          <span
            className={cx(
              'jt-inv-bar__fill',
              barTone && `jt-inv-bar__fill--${barTone}`,
            )}
            style={{ width: `${d.capacityPct}%` }}
          />
        </span>
        <span className="jt-inv-bar__pct">{d.capacityPct}%</span>
      </span>
      <span role="cell" className="jt-inv-num jt-inv-num--muted">
        {n(d.minimum)} {r.unit}
      </span>
      <StatusCell r={r} />
    </>
  );
}

const DEMO_HEADS: Record<InvView, string[]> = {
  stock: [
    'Ingredient',
    'On hand',
    'Stock level',
    'Minimum',
    'Status',
    'Updated',
    '',
  ],
  usage: [
    'Ingredient',
    'On hand',
    '7-day usage',
    '7-day waste',
    'Projected shortage',
    'Updated',
    '',
  ],
};
const LIVE_HEADS = ['Ingredient', 'On hand', 'Status', 'Updated', ''];

/** Desktop grid table (design role="table" of grid rows). */
export function InventoryTable({
  rows,
  live,
  view,
  onOpen,
}: {
  rows: InvRow[];
  live: boolean;
  view: InvView;
  onOpen: (r: InvRow) => void;
}) {
  const heads = live ? LIVE_HEADS : DEMO_HEADS[view];
  const right = live
    ? [false, true, false, false, false]
    : [false, true, view === 'usage', true, false, false, false];
  return (
    <div
      className="jt-inv-table"
      tabIndex={0}
      role="region"
      aria-label="Inventory table"
    >
      <div
        role="table"
        aria-label="Ingredients"
        className="jt-inv-table__inner"
        style={{ ...cols(live ? LIVE_COLS : DEMO_COLS), minWidth: 740 }}
      >
        <div role="row" className="jt-inv-tr jt-inv-tr--head">
          {heads.map((h, i) => (
            <span
              key={`${h}-${i}`}
              role="columnheader"
              className={cx(right[i] && 'jt-inv-right')}
            >
              {h || <span className="jt-inv-sr">Details</span>}
            </span>
          ))}
        </div>
        {rows.map((r, i) => (
          <div
            key={r.id}
            role="row"
            className="jt-inv-tr jt-inv-tr--body jt-inv-tr--anim"
            style={delay(i)}
          >
            <NameCell r={r} />
            <Qty r={r} />
            {live ? <StatusCell r={r} /> : <DemoCells r={r} view={view} />}
            <span role="cell" className="jt-inv-updated">
              {r.updated ?? 'Not recorded'}
            </span>
            <OpenCell r={r} onOpen={onOpen} />
          </div>
        ))}
      </div>
    </div>
  );
}

/** Phone list: one tappable row per ingredient (design `pRows`). */
export function InventoryPhoneList({
  rows,
  view,
  onOpen,
}: {
  rows: InvRow[];
  view: InvView;
  onOpen: (r: InvRow) => void;
}) {
  return (
    <ul aria-label="Ingredients" className="jt-inv-plist">
      {rows.map((r) => {
        const qty =
          r.qty === null
            ? 'Not recorded'
            : `${r.qty}${r.unit ? ` ${r.unit}` : ''}`;
        const d = r.demo;
        const facts: Array<[string, string]> = d
          ? view === 'stock'
            ? [
                [`${n(d.minimum)} ${r.unit}`, 'min'],
                [`${d.capacityPct}%`, 'of capacity'],
              ]
            : [
                [`${n(d.usage)} ${r.unit}`, 'used 7d'],
                [`${n(d.waste)} ${r.unit}`, 'waste 7d'],
              ]
          : [[r.updated ?? 'Not recorded', 'updated']];
        const chip =
          d && view === 'usage'
            ? {
                label:
                  d.shortage > 0 ? `Short ${shortageText(r)}` : 'No shortage',
                tone: d.shortage > 0 ? 'warn' : 'plain',
              }
            : {
                label: r.inactive
                  ? `${r.status.label} · Inactive`
                  : r.status.label,
                tone: r.status.tone,
              };
        return (
          <li key={r.id}>
            <button
              type="button"
              className="jt-inv-prow"
              onClick={() => onOpen(r)}
            >
              <span className="jt-inv-prow__body">
                <span className="jt-inv-prow__top">
                  <span
                    className={cx(
                      'jt-inv-prow__name',
                      r.missing && 'jt-inv-name__main--missing',
                    )}
                  >
                    {r.name}
                  </span>
                  <span className={`jt-inv-chip jt-inv-chip--${chip.tone}`}>
                    {chip.label}
                  </span>
                </span>
                <span className="jt-inv-prow__facts">
                  <span>
                    <span className="jt-inv-prow__n jt-inv-prow__n--ink">
                      {qty}
                    </span>{' '}
                    on hand
                  </span>
                  {facts.map(([num, label]) => (
                    <span key={label}>
                      <span className="jt-inv-prow__n">{num}</span> {label}
                    </span>
                  ))}
                </span>
              </span>
              <Icon
                d={ICONS.chevronRight}
                size={14}
                strokeWidth={2.2}
                className="jt-inv-prow__chev"
              />
            </button>
          </li>
        );
      })}
    </ul>
  );
}
