import { useEffect, useState, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { JuttiRoot, LOGO_PATH } from '../../jutti';
import { completeSignIn, cancelSignInCallback } from './session';
import { AccountError } from './currentUserApi';
import './auth-callback.css';

type Failure = { message: string; denied: boolean };

/** Steps shown while the callback finishes (States.dc.html view=callback). */
const STEPS = [
  { label: 'Signed in', state: 'Done', kind: 'done' },
  { label: 'Checking restaurant access', state: 'Working…', kind: 'now' },
  { label: 'Opening your workspace', state: '', kind: 'next' },
] as const;

export default function AuthCallbackPage() {
  const navigate = useNavigate();
  const [failure, setFailure] = useState<Failure | null>(null);
  const active = useRef(false);
  const callbackUrl = useRef(window.location.href);
  useEffect(() => {
    let mounted = true;
    let settled = false;
    active.current = true;
    window.history.replaceState(null, '', '/auth/callback');
    const completion = completeSignIn(callbackUrl.current);
    void completion
      .then((account) => {
        settled = true;
        if (mounted)
          navigate(account === null ? '/onboarding' : '/account', {
            replace: true,
          });
      })
      .catch((err: Error) => {
        settled = true;
        if (mounted)
          setFailure({
            message: err.message,
            denied: err instanceof AccountError && err.kind === 'denied',
          });
      });
    return () => {
      mounted = false;
      active.current = false;
      queueMicrotask(() => {
        if (!active.current && !settled) cancelSignInCallback(completion);
      });
    };
  }, [navigate]);
  return (
    <JuttiRoot canvas>
      <main className="jt-cb-page">
        <section aria-labelledby="cb-title" className="mg jt-cb-card">
          {failure ? <Failed failure={failure} /> : <Working />}
        </section>
      </main>
    </JuttiRoot>
  );
}

function Working() {
  return (
    <>
      <span aria-hidden="true" className="jt-cb-logo">
        <svg width="28" height="28" viewBox="0 0 24 24">
          <path
            d={LOGO_PATH}
            fill="none"
            stroke="#F3C969"
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </span>
      <h1 id="cb-title" className="jt-cb-title">
        Signing you in…
      </h1>
      <p role="status" className="jt-cb-status">
        <span aria-hidden="true" className="jt-cb-relay">
          <span />
          <span />
          <span />
        </span>
        Verifying your account and restaurant access…
      </p>
      <ol className="jt-cb-steps">
        {STEPS.map((s, i) => (
          <li
            key={s.label}
            className={`jt-cb-step is-${s.kind}`}
            style={{ animationDelay: `${0.3 + i * 0.1}s` }}
          >
            <span className="jt-cb-step__dot">
              <svg
                width="12"
                height="12"
                viewBox="0 0 24 24"
                aria-hidden="true"
              >
                <path
                  d="M5 12.5l4.5 4.5L19 7"
                  fill="none"
                  stroke={s.kind === 'done' ? '#F3C969' : 'transparent'}
                  strokeWidth="3.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </span>
            <span className="jt-cb-step__label">{s.label}</span>
            <span className="jt-cb-step__state">{s.state}</span>
          </li>
        ))}
      </ol>
    </>
  );
}

/** Failed (expired/cancelled/blocked) or denied (no restaurant access). The message is the sanitized session error. */
function Failed({ failure }: { failure: Failure }) {
  return (
    <>
      <span className="jt-cb-lock">
        <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">
          <path
            d="M6 11h12v9H6zM9 11V8a3 3 0 0 1 6 0v3"
            fill="none"
            stroke="#C42F2F"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </span>
      <h1 id="cb-title" className="jt-cb-title">
        {failure.denied ? 'No restaurant access' : 'Sign-in didn’t finish'}
      </h1>
      <p role="alert" className="jt-cb-msg">
        {failure.message}
      </p>
      <div className="jt-cb-actions">
        <Link to="/login" className="jt-cb-btn is-primary">
          Start sign-in again
        </Link>
        <Link to="/" className="jt-cb-btn is-glass">
          Back to website
        </Link>
      </div>
    </>
  );
}
