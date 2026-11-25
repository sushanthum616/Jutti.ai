import { useCallback, useState, type CSSProperties } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { JuttiRoot, LOGO_PATH } from '../../../jutti';
import { useHoverPill } from '../../public/useHoverPill';
import { PHONE_QUERY, useMediaQuery } from '../../public/useMediaQuery';
import { AuthCard, type AuthMode } from './AuthCard';
import { DemoDialog } from './DemoDialog';
import { ArrowIcon, CalendarIcon } from './icons';
import './auth-welcome.css';
import './demo-dialog.css';

const SPRING_DELAY = (base: number, step: number, i: number) =>
  `${base + i * step}s`;

/** "Welcome to JUTTI.AI": words rise, then the brand drops in letter by letter, then the gold underline draws. */
function WelcomeTitle() {
  return (
    <h1 id="au-title" aria-label="Welcome to JUTTI.AI" className="jt-au-h1">
      {['Welcome', 'to'].map((w, i) => (
        <span
          key={w}
          aria-hidden="true"
          className="jt-au-word"
          style={
            { animationDelay: SPRING_DELAY(0.2, 0.12, i) } as CSSProperties
          }
        >
          {w}
        </span>
      ))}
      <span aria-hidden="true" className="jt-au-brand">
        {'JUTTI.AI'.split('').map((ch, i) => (
          <span
            key={i}
            className="jt-au-letter"
            style={
              { animationDelay: SPRING_DELAY(0.5, 0.05, i) } as CSSProperties
            }
          >
            {ch}
          </span>
        ))}
        <span className="jt-au-underline" />
      </span>
    </h1>
  );
}

function CtaBar({ isPhone, onDemo }: { isPhone: boolean; onDemo: () => void }) {
  const pill = useHoverPill();
  const cls = (i: number) =>
    pill.isHovered(i) ? 'jt-au-cta is-hovered' : 'jt-au-cta';
  return (
    <div className="jt-au-ctas" onMouseLeave={pill.leave}>
      {!isPhone && (
        <span
          aria-hidden="true"
          className="jt-au-ctas__pill"
          style={pill.pillStyle}
        />
      )}
      <Link to="/dashboard/demo" className={cls(0)} {...pill.itemProps(0)}>
        Explore now
        {!isPhone && <ArrowIcon />}
      </Link>
      <button
        type="button"
        aria-haspopup="dialog"
        onClick={onDemo}
        className={`${cls(1)} jt-au-cta--demo`}
        {...pill.itemProps(1)}
      >
        <CalendarIcon size={isPhone ? 15 : 16} />
        Schedule a demo
      </button>
    </div>
  );
}

/**
 * Auth.dc.html (desktop) and MAuth.dc.html (≤600px) in one responsive component.
 * On phone the CTA bar moves below the form and the demo calendar becomes a bottom sheet.
 */
export function AuthWelcome({ initialMode }: { initialMode: AuthMode }) {
  const isPhone = useMediaQuery(PHONE_QUERY);
  const location = useLocation();
  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [demoOpen, setDemoOpen] = useState(
    () => !!(location.state as { openDemo?: boolean } | null)?.openDemo,
  );
  const closeDemo = useCallback(() => setDemoOpen(false), []);
  const ctas = <CtaBar isPhone={isPhone} onDemo={() => setDemoOpen(true)} />;
  return (
    <JuttiRoot canvas className="jt-au-page">
      <main className="jt-au-main">
        <section aria-labelledby="au-title" className="jt-au-hero">
          <span aria-hidden="true" className="jt-au-logo">
            <svg viewBox="0 0 24 24" className="jt-au-logo__svg">
              <path
                d={LOGO_PATH}
                pathLength={1}
                fill="none"
                stroke="#F3C969"
                strokeWidth="2.6"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="jt-au-logo__path"
              />
            </svg>
          </span>
          <WelcomeTitle />
          <p className="jt-au-sub">
            {isPhone
              ? 'Answers with the reason and the source.'
              : 'Ask about sales, stock and food cost. Get the answer, the reason and the source.'}
          </p>
          {!isPhone && ctas}
        </section>
        <AuthCard mode={mode} onModeChange={setMode} isPhone={isPhone} />
        {isPhone && ctas}
      </main>
      {demoOpen && <DemoDialog isPhone={isPhone} onClose={closeDemo} />}
    </JuttiRoot>
  );
}
