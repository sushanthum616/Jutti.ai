import type { CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { ARROW_RIGHT, Mark, PathIcon } from '../Mark';
import { useCycle } from './useCycle';

const PHRASES = [
  'why they moved.',
  'what to reorder.',
  'what’s losing money.',
  'what to do next.',
];
const PHRASE_MS = 2600;
const CONNECTORS = [
  { initial: 'Sq', name: 'Square' },
  { initial: 'T', name: 'Toast' },
  { initial: 'QB', name: 'QuickBooks' },
];

/** Words pop in one after another: delay = base + i * 0.07 s. */
function PopWords({ words, base }: { words: string[]; base: number }) {
  return (
    <>
      {words.map((w, i) => (
        <span
          key={w}
          className={i < words.length - 1 ? 'jtl-word has-gap' : 'jtl-word'}
          style={
            {
              animationDelay: `${(base + i * 0.07).toFixed(2)}s`,
            } as CSSProperties
          }
        >
          {w}
        </span>
      ))}
    </>
  );
}

function phraseClass(i: number, index: number, prev: number | null) {
  if (i === index) return 'jtl-phrase is-now';
  if (i === prev) return 'jtl-phrase is-prev';
  return 'jtl-phrase';
}

export function LandingHero() {
  const phrase = useCycle(PHRASES.length, PHRASE_MS);
  return (
    <header className="jtl-hero">
      <span className="jtl-hero__badge jtl-frost">
        <span className="jtl-hero__dot" />
        AI agents for restaurant groups
      </span>
      <h1
        className="jtl-hero__h1"
        aria-label="Your POS shows the numbers. JUTTI.AI tells you why they moved, what to reorder, what's losing money and what to do next."
      >
        <span aria-hidden="true" className="jtl-hero__line">
          <PopWords
            words={['Your', 'POS', 'shows', 'the', 'numbers.']}
            base={0.15}
          />
        </span>
        <span aria-hidden="true" className="jtl-hero__line2">
          <span className="jtl-hero__line">
            <PopWords words={['JUTTI.AI', 'tells', 'you']} base={0.5} />
          </span>
          <span className="jtl-hero__phrases jtl-gloss">
            {PHRASES.map((p, i) => (
              <span
                key={p}
                className={phraseClass(i, phrase.index, phrase.prev)}
              >
                {p}
              </span>
            ))}
          </span>
        </span>
      </h1>
      <p className="jtl-hero__sub">
        Every answer comes with the reason and the source.
      </p>
      <div className="jtl-hero__ctas">
        <Link
          to="/register"
          className="jt-l-cta jtl-btn jtl-btn--dark jtl-gloss"
        >
          <span className="jtl-shine mg-motion" aria-hidden="true" />
          <span className="jtl-rel">Start free</span>
          <span className="jtl-rel">
            <PathIcon d={ARROW_RIGHT} size={15} width={2.2} />
          </span>
        </Link>
        <Link
          to="/login"
          state={{ openDemo: true }}
          className="jt-l-cta jtl-btn jtl-btn--frost jtl-frost"
        >
          Book a demo
        </Link>
      </div>
      <div className="jtl-hero__conns">
        {CONNECTORS.map((c) => (
          <span key={c.name} className="jtl-conn jtl-frost">
            <span className="jtl-conn__mark">{c.initial}</span>
            {c.name}
          </span>
        ))}
        <span aria-hidden="true" className="jtl-beam">
          <span className="mg-motion" />
        </span>
        <span aria-hidden="true" className="jtl-hero__logo jtl-gloss">
          <Mark size={18} />
        </span>
      </div>
    </header>
  );
}
