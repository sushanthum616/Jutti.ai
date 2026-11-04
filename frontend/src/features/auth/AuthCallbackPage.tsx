import { useEffect, useState, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { completeSignIn, clearSession, getSession } from './session';
export default function AuthCallbackPage() {
  const navigate = useNavigate();
  const [error, setError] = useState('');
  const active = useRef(false);
  useEffect(() => {
    let mounted = true;
    active.current = true;
    const url = window.location.href;
    window.history.replaceState(null, '', '/auth/callback');
    void completeSignIn(url)
      .then(() => {
        if (mounted) navigate('/account', { replace: true });
      })
      .catch((err: Error) => {
        if (mounted) setError(err.message);
      });
    return () => {
      mounted = false;
      active.current = false;
      queueMicrotask(() => {
        if (!active.current && !getSession().account) clearSession();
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
