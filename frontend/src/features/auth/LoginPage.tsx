import { useState, useSyncExternalStore } from 'react';
import { ArrowRight, ArrowLeft, LockKeyhole } from 'lucide-react';
import { Link, Navigate } from 'react-router-dom';
import {
  authSettings,
  startSignIn,
  getSession,
  subscribeSession,
} from './session';
import PublicHeader from '../public/PublicHeader';
import './login.css';

export default function LoginPage() {
  const { account } = useSyncExternalStore(subscribeSession, getSession);
  const enabled = !!authSettings();
  const [mode, setMode] = useState<'account' | 'demo'>('account');
  const [showSetup, setShowSetup] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function signIn() {
    if (!enabled) {
      setShowSetup(true);
      return;
    }
    setBusy(true);
    setError('');
    try {
      await startSignIn();
    } catch {
      setBusy(false);
      setError(
        'Unable to start sign-in. Please check the configured service and try again.',
      );
    }
  }
  if (account) return <Navigate to="/account" replace />;
  return (
    <div className="login-page">
      <a className="skip-link" href="#sign-in">
        Skip to sign in
      </a>
      <PublicHeader />
      <main id="sign-in" className="login-main account-entry">
        <aside className="account-story">
          <span>RESTROPILOT / YOUR WORKSPACE</span>
          <h2>
            Less admin.
            <br />
            More service.
          </h2>
          <p>
            Pick up where you left off. Your orders, inventory and restaurant
            questions belong in one place.
          </p>
          <ol>
            <li>
              <strong>01</strong> Review the service
            </li>
            <li>
              <strong>02</strong> Understand your stock
            </li>
            <li>
              <strong>03</strong> Ask. Follow the evidence.
            </li>
          </ol>
        </aside>
        <section className="login-card" aria-labelledby="login-title">
          <span className="login-lock">
            <LockKeyhole size={24} aria-hidden="true" />
          </span>
          <h1 id="login-title">Welcome back.</h1>
          <p className="login-intro">Your restaurant workspace starts here.</p>
          <div
            className="account-switch"
            role="group"
            aria-label="Choose account or demo"
          >
            <button
              aria-pressed={mode === 'account'}
              onClick={() => setMode('account')}
            >
              Restaurant account
            </button>
            <button
              aria-pressed={mode === 'demo'}
              onClick={() => setMode('demo')}
            >
              Explore demo
            </button>
          </div>
          {mode === 'account' ? (
            <>
              <div className="login-availability">
                <strong>
                  {enabled ? 'Sign in securely' : 'Sign-in is being set up'}
                </strong>
                <p>
                  {enabled
                    ? 'Continue to your restaurant’s identity provider for your password and verification. We’ll confirm your restaurant access afterward.'
                    : 'Your team needs to activate the sign-in connection before real accounts can be used here.'}
                </p>
              </div>
              <button
                className="button primary login-submit"
                disabled={busy}
                onClick={() => void signIn()}
              >
                {busy
                  ? 'Opening sign-in…'
                  : enabled
                    ? 'Continue to sign in'
                    : 'Check account access'}
                <ArrowRight size={18} aria-hidden="true" />
              </button>
              {showSetup && (
                <div className="account-setup" role="status">
                  <strong>What’s needed to connect your account</strong>
                  <p>
                    The team must configure the Cognito login address, register
                    the callback and sign-out URLs, and enable the backend
                    connection. This browser cannot activate those settings.
                  </p>
                  <button className="button" onClick={() => setMode('demo')}>
                    Try the interactive demo instead
                  </button>
                </div>
              )}
              {error && <p role="alert">{error}</p>}
              <p className="login-account-help">
                New to RestroPilot?{' '}
                <Link to="/register">Create an account with an invitation</Link>
                .
              </p>
            </>
          ) : (
            <>
              <h2>Take a look around</h2>
              <p className="login-intro">
                Try the workspace with sample data, or practice signup and
                verification with fictional details.
              </p>
              <Link
                className="button primary login-submit"
                to="/dashboard/demo"
              >
                Open demo workspace <ArrowRight size={18} />
              </Link>
              <Link className="button login-submit" to="/account-demo">
                Try the local account demo <ArrowRight size={18} />
              </Link>
              <p className="login-account-help">
                No real account, password verification or email is created. Demo
                data stays separate from live records.
              </p>
            </>
          )}
          <div className="login-back">
            <Link to="/">
              <ArrowLeft size={16} />
              Back to RestroPilot
            </Link>
            <Link to="/dashboard/demo">
              Explore the demo <ArrowRight size={16} />
            </Link>
          </div>
        </section>
      </main>
      <footer className="login-footer">
        RestroPilot · Restaurant operations
      </footer>
    </div>
  );
}
