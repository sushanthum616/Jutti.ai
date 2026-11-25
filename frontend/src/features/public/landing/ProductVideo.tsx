import { useEffect, useState, type CSSProperties } from 'react';
import { Mark } from '../Mark';
import { matchesMedia, REDUCED_MOTION_QUERY } from '../useMediaQuery';
import { VIDEO_LENGTH, VIDEO_STILL, videoFrame } from './videoFrame';

const TICK_MS = 100;
const TICK_S = 0.1;

/** The 13 s product "video": a clock (vt) drives four cards, a toast and a cursor. */
function useVideoClock() {
  // Reduced motion: freeze the demo on its finished frame, paused.
  const [reduced] = useState(() => matchesMedia(REDUCED_MOTION_QUERY));
  const [vt, setVt] = useState(reduced ? VIDEO_STILL : 0);
  const [paused, setPaused] = useState(reduced);
  useEffect(() => {
    if (paused) return;
    const id = window.setInterval(
      () => setVt((t) => (t + TICK_S) % VIDEO_LENGTH),
      TICK_MS,
    );
    return () => window.clearInterval(id);
  }, [paused]);
  return { vt, setVt, paused, setPaused };
}

const cardClass = (base: string, on: boolean) =>
  `jt-card jtl-vcard ${base}${on ? ' is-on' : ''}`;

export function ProductVideo() {
  const { vt, setVt, paused, setPaused } = useVideoClock();
  const v = videoFrame(vt);
  return (
    <section id="agents" aria-label="Product demo" className="jtl-video">
      <div className="jtl-video__bar">
        <div
          role="group"
          aria-label="Demo chapters"
          className="jtl-chapters jtl-frost"
        >
          {v.chapters.map((c) => (
            <button
              key={c.n}
              type="button"
              aria-pressed={c.active}
              onClick={() => setVt(c.start)}
              className={c.active ? 'jtl-chapter is-active' : 'jtl-chapter'}
            >
              <span className="jtl-chapter__n">{c.n}</span>
              {c.label}
              <span aria-hidden="true" className="jtl-chapter__track">
                <span style={{ width: `${Math.round(c.progress * 100)}%` }} />
              </span>
            </button>
          ))}
        </div>
        <button
          type="button"
          aria-label={paused ? 'Play demo' : 'Pause demo'}
          onClick={() => setPaused(!paused)}
          className="jtl-video__play jtl-gloss"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
            <path
              d={paused ? 'M8 5v14l11-7z' : 'M7 5h4v14H7zM13 5h4v14h-4z'}
              fill="currentColor"
            />
          </svg>
        </button>
      </div>

      <div
        className="jt-tilt jt-stage jtl-stage jtl-frost"
        role="img"
        aria-label="Demo: the owner asks what to reorder, the Inventory agent checks stock until the next delivery, builds an order for chicken thigh, romaine and fryer oil, and the owner approves it."
      >
        <AskCard v={v} />
        <StockCard v={v} />
        <OrderCard v={v} />
        <RecommendationCard v={v} />
        <div
          aria-hidden="true"
          className={`jt-card jtl-vtoast jtl-gloss${v.toast ? ' is-on' : ''}`}
        >
          <span className="jtl-vtoast__ok">
            <svg width="13" height="13" viewBox="0 0 24 24">
              <path
                d="M5 12.5l4.5 4.5L19 7"
                fill="none"
                stroke="#FFFFFF"
                strokeWidth="2.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </span>
          <span className="jtl-vtoast__t">Sent to Restaurant Depot</span>
        </div>
        <svg
          aria-hidden="true"
          className={[
            'jt-cursor jtl-vcursor',
            v.cursorOn && 'is-on',
            v.cursorMoved && 'is-moved',
            v.pressing && 'is-pressing',
          ]
            .filter(Boolean)
            .join(' ')}
          width="26"
          height="26"
          viewBox="0 0 24 24"
        >
          <path
            d="M4 3l15 7.5-6.5 1.8L9.8 19z"
            fill="#111114"
            stroke="#FFFFFF"
            strokeWidth="1.5"
            strokeLinejoin="round"
          />
        </svg>
      </div>
    </section>
  );
}

type CardProps = { v: ReturnType<typeof videoFrame> };

function AskCard({ v }: CardProps) {
  return (
    <div
      aria-hidden="true"
      className={cardClass('jtl-vask jtl-thick', v.cards.a)}
    >
      <div className="jtl-vask__head">
        <span className="jtl-vask__tile jtl-gloss">
          <Mark size={12} />
        </span>
        Ask JUTTI.AI
      </div>
      <div className="jtl-vask__q jtl-gloss">
        {v.typed}
        <span
          className={v.caretBlinking ? 'jtl-caret is-blinking' : 'jtl-caret'}
        />
      </div>
      <div
        className={
          v.statusVisible ? 'jtl-vask__status is-on' : 'jtl-vask__status'
        }
      >
        <span
          aria-hidden="true"
          className={v.relayHopping ? 'jtl-relay is-hopping' : 'jtl-relay'}
        >
          <span />
          <span />
          <span />
        </span>
        {v.status}
      </div>
    </div>
  );
}

function StockCard({ v }: CardProps) {
  return (
    <div
      aria-hidden="true"
      className={cardClass('jtl-vstock jtl-tile', v.cards.b)}
    >
      <div className="jtl-vcard__head">
        Chicken thigh · stock until next delivery
      </div>
      <div className="jtl-vstock__rows">
        {v.stock.map((r) => (
          <div key={r.day}>
            <span className="jtl-vstock__day">{r.day}</span>
            <div className="jtl-vstock__line">
              <span className="jtl-vstock__track">
                <span
                  className={
                    r.low ? 'jtl-vstock__bar is-low' : 'jtl-vstock__bar'
                  }
                  style={{
                    width: `${r.barWidth}%`,
                    padding: `0 ${r.grown ? 10 : 0}px`,
                  }}
                >
                  {r.left}
                </span>
                <span
                  className={
                    r.added ? 'jtl-vstock__add is-on' : 'jtl-vstock__add'
                  }
                >
                  +120 lb on order
                </span>
              </span>
              <span className="jtl-vstock__used">{r.used}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function OrderCard({ v }: CardProps) {
  return (
    <div
      aria-hidden="true"
      className={cardClass('jtl-vorder jtl-thick', v.cards.c)}
    >
      <div className="jtl-vcard__head">
        Order for Thursday 10 AM · Restaurant Depot
      </div>
      <div className="jtl-vorder__cols">
        <span>Items</span>
        <span>Days covered</span>
        <span className="jtl-right">Qty</span>
      </div>
      {v.order.map((o) => (
        <div key={o.name} className="jtl-vorder__row">
          <span className="jtl-vorder__name">
            {o.name}
            <span className="jtl-vorder__unit">{o.unit}</span>
          </span>
          <span className="jtl-vorder__days">
            {o.days.map((d, j) => (
              <span key={j} className={d.lit ? 'is-lit' : undefined}>
                {d.l}
              </span>
            ))}
          </span>
          <span className="jtl-vorder__qty">
            <span className="jtl-vorder__step">−</span>
            <span className="jtl-vorder__n">{o.qty}</span>
            <span className="jtl-vorder__step">+</span>
          </span>
        </div>
      ))}
      <div className="jtl-vorder__foot">
        <span>3 items · cheapest: Restaurant Depot</span>
        <span className="jtl-vorder__send">
          <svg width="14" height="14" viewBox="0 0 24 24">
            <path
              d="M3 4h2l2.4 11h10.2L20 7H6.2M9 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2zM17 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2z"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          Send order
        </span>
      </div>
    </div>
  );
}

function RecommendationCard({ v }: CardProps) {
  const btnClass = [
    'jtl-vrec__btn',
    v.sent ? 'is-sent' : 'jtl-gloss',
    v.pressing && 'is-pressing',
  ]
    .filter(Boolean)
    .join(' ');
  return (
    <div
      aria-hidden="true"
      className={cardClass('jtl-vrec jtl-tile', v.cards.d)}
    >
      <div className="jtl-vrec__top">
        <span className="jtl-kicker">Recommendation</span>
        <span className="jtl-agent-chip">Inventory agent</span>
      </div>
      <span className="jtl-vrec__title">Order 3 items before Friday</span>
      <div className="jtl-vrec__items">
        {v.keyItems.map((k) => (
          <div key={k.name} className="jtl-vrec__item">
            <span className="jtl-ink2">{k.name}</span>
            <span className="jtl-vrec__qty">{k.qty}</span>
            <span className="jtl-vrec__track">
              <span style={{ width: `${k.width}%` } as CSSProperties} />
            </span>
          </div>
        ))}
      </div>
      <span className="jtl-vrec__note">
        Estimated $418 · arrives Thursday 10 AM
      </span>
      <span className={btnClass}>
        {v.sent ? 'Order sent ✓' : 'Approve order'}
      </span>
    </div>
  );
}
