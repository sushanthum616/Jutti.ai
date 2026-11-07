import { useEffect, useState, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { completeSignIn, cancelSignInCallback } from './session';
export default function AuthCallbackPage() {
  const navigate = useNavigate();
  const [error, setError] = useState('');
  const active = useRef(false);
  const callbackUrl = useRef(window.location.href);
  useEffect(() => {
    let mounted = true;
    let settled = false;
    active.current = true;
    window.history.replaceState(null, '', '/auth/callback');
    const completion = completeSignIn(callbackUrl.current);
    void completion
      .then(() => {
        settled = true;
        if (mounted) navigate('/account', { replace: true });
      })
      .catch((err: Error) => {
        settled = true;
        if (mounted) setError(err.message);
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
    <main className="public-container" style={{ paddingBlock: 64 }}>
      <h1>Completing sign-in</h1>
      {error ? (
        <>
          <p role="alert">{error}</p>
          <Link className="button" to="/login">
            Start sign-in again
          </Link>
        </>
      ) : (
        <p role="status">Verifying your account and restaurant access…</p>
      )}
    </main>
  );
}
