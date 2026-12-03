import type { CSSProperties } from 'react';
import { Mark } from '../Mark';
import { useCycle } from './useCycle';

const CYCLE_MS = 4200;

const SHEET_ROWS: ReadonlyArray<readonly [string, string, string]> = [
  ['Food cost · Downtown', '33.8%', '+1.8 pts'],
  ['Lunch covers · Mission', '212', '−19%'],
  ['Salmon waste', '22 lb', '+22%'],
];
const CALLOUTS = [
  {
    row: 'food cost',
    why: 'Chicken thigh rose 18%, and it’s in your best seller.',
    act: 'Switch supplier, save ~$410/wk',
  },
  {
    row: 'lunch covers',
    why: 'Dinner held steady. The drop is all lunch delivery.',
    act: 'Check Tuesday delivery hours',
  },
  {
    row: 'salmon waste',
    why: 'Weekdays are prepped for Saturday volume.',
    act: 'Prep 30% less Mon–Thu',
  },
];

/** "Reports show what changed. JUTTI.AI shows why." sample report + rotating callout. */
export function ReportWhy() {
  const cmp = useCycle(SHEET_ROWS.length, CYCLE_MS);
  return (
    <section
      id="product"
      aria-labelledby="jt-diff"
      className="jt-reveal jtl-section jtl-section--28"
    >
      <h2 id="jt-diff" className="jt-pophead jtl-h2">
        Reports show what changed.
        <br />
        JUTTI.AI shows why.
      </h2>
      <div className="jtl-why">
        <div className="jtl-sheet">
          <div className="jtl-sheet__head">
            <span>WEEKLY REPORT</span>
            <span className="jtl-sample">sample</span>
          </div>
          {SHEET_ROWS.map(([label, value, delta], f) => (
            <button
              key={label}
              type="button"
              aria-pressed={f === cmp.index}
              onClick={() => cmp.set(f)}
              onMouseEnter={() => cmp.set(f)}
              className={
                f === cmp.index ? 'jtl-sheet__row is-on' : 'jtl-sheet__row'
              }
            >
              <span className="jtl-minw0">{label}</span>
              <span className="jtl-sheet__v">{value}</span>
              <span className="jtl-sheet__d">{delta}</span>
            </button>
          ))}
        </div>
        <div className="jtl-callouts">
          {CALLOUTS.map((c, i) => (
            <div
              key={c.row}
              aria-hidden={i !== cmp.index}
              className={i === cmp.index ? 'jtl-callout is-on' : 'jtl-callout'}
            >
              <div className="jtl-callout__card jtl-slab">
                <span className="jtl-callout__why">
                  <Mark size={14} />
                  Why: {c.row}
                </span>
                <span className="jtl-callout__t">{c.why}</span>
                <span className="jtl-callout__act">→ {c.act}</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

const STEPS = [
  {
    t: 'Connect',
    d: 'M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1',
  },
  { t: 'Ask', d: 'M4 5h16v11H9l-5 4z' },
  { t: 'Act', d: 'M5 12.5l4.5 4.5L19 7' },
];
const FACTS: ReadonlyArray<readonly [string, string]> = [
  ['3', 'Specialists, one answer'],
  ['POS', 'Works with the POS you already use'],
  ['1', 'Chat for every location'],
  ['100%', 'Answers that show their source'],
];

/** "Connect. Ask. Act." pill row and the numbers band. */
export function HowAndNumbers() {
  return (
    <>
      <section aria-labelledby="jt-how" className="jt-reveal jtl-section">
        <h2 id="jt-how" className="jt-pophead jtl-h2">
          Connect. Ask. Act.
        </h2>
        <div className="jtl-steps jtl-frost">
          {STEPS.map((s, i) => {
            const last = i === STEPS.length - 1;
            return (
              <div key={s.t} className={last ? 'jtl-step is-last' : 'jtl-step'}>
                <span
                  className={
                    last ? 'jtl-step__icon jtl-gloss' : 'jtl-step__icon'
                  }
                >
                  <svg
                    width="19"
                    height="19"
                    viewBox="0 0 24 24"
                    aria-hidden="true"
                  >
                    <path
                      d={s.d}
                      fill="none"
                      stroke={last ? '#F3C969' : '#111114'}
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                </span>
                <span className="jtl-step__t">{s.t}</span>
              </div>
            );
          })}
        </div>
      </section>
      <section
        aria-label="JUTTI.AI in numbers"
        className="jt-reveal jtl-section--plain"
      >
        <div className="jtl-facts jtl-frost">
          {FACTS.map(([n, l]) => (
            <div key={l} className="jtl-fact">
              <span className="jt-pophead jtl-fact__n">{n}</span>
              <span className="jtl-fact__l">{l}</span>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}

type DocLine = { k: string; v: string; mark?: boolean };
const DOCS: { title: string; src: string; lines: DocLine[] }[] = [
  {
    title: 'FOOD COST',
    src: 'POS + QuickBooks',
    lines: [
      { k: 'Purchases', v: '$12,486' },
      { k: 'Net sales', v: '$36,940' },
      { k: 'Food cost', v: '33.8%', mark: true },
    ],
  },
  {
    title: 'INVOICE #88213',
    src: 'QuickBooks',
    lines: [
      { k: 'Chicken thigh', v: '$3.41/lb' },
      { k: 'Last invoice', v: '$2.89/lb' },
      { k: 'Change', v: '+18%', mark: true },
    ],
  },
  {
    title: 'ITEM SALES',
    src: 'POS',
    lines: [
      { k: 'Last week', v: '1,039' },
      { k: 'This week', v: '1,184' },
      { k: 'Change', v: '+14%', mark: true },
    ],
  },
];
const DOC_OPACITY = [1, 0.92, 0.8];

/** "Every number shows its source." numbers in the sentence pick a stacked document. */
export function TrustSection() {
  const tr = useCycle(DOCS.length, CYCLE_MS);
  const num = (i: number, text: string) => (
    <button
      type="button"
      aria-pressed={i === tr.index}
      onClick={() => tr.set(i)}
      onMouseEnter={() => tr.set(i)}
      className={i === tr.index ? 'jtl-num is-on jtl-gloss' : 'jtl-num'}
    >
      {text}
    </button>
  );
  return (
    <section
      id="trust"
      aria-labelledby="jt-trust"
      className="jt-reveal jtl-trust"
    >
      <div className="jtl-trust__copy">
        <h2 id="jt-trust" className="jt-pophead jtl-h2 jtl-left">
          Every number shows its source.
        </h2>
        <p className="jtl-trust__p">
          Food cost hit {num(0, '33.8%')} because chicken rose {num(1, '18%')}{' '}
          and sandwich sales rose {num(2, '14%')}.
        </p>
        <span className="jtl-trust__hint">
          Tap a number to see its document.
        </span>
      </div>
      <div className="jtl-docs">
        {DOCS.map((doc, i) => {
          const pos = (i - tr.index + 3) % 3;
          const style = {
            zIndex: 3 - pos,
            transform: `translate(${pos * 20}px, ${pos * 14}px) rotate(${pos * 2.5 - 1}deg)`,
            opacity: DOC_OPACITY[pos],
          } as CSSProperties;
          return (
            <div
              key={doc.title}
              aria-hidden={pos !== 0}
              className="jtl-doc"
              style={style}
            >
              <div className="jtl-doc__head">
                <span>{doc.title}</span>
                <span className="jtl-sample">sample</span>
              </div>
              {doc.lines.map((li) => (
                <div
                  key={li.k}
                  className={
                    li.mark ? 'jtl-doc__line is-mark' : 'jtl-doc__line'
                  }
                >
                  <span>{li.k}</span>
                  <span className="jtl-w500">{li.v}</span>
                </div>
              ))}
              <span className="jtl-doc__src">{doc.src}</span>
            </div>
          );
        })}
      </div>
    </section>
  );
}
