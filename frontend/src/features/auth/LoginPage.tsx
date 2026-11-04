import { useState } from 'react';
import { authSettings, startSignIn } from './session';
import {
  ArrowLeft,
  ArrowRight,
  BarChart3,
  LockKeyhole,
  Package,
  Sparkles,
  UtensilsCrossed,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import PublicHeader from '../public/PublicHeader';
import './login.css';

/** Entry-page foundation only. Enable sign-in after the real auth contract exists. */
export default function LoginPage() {
  const enabled = !!authSettings();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  return (
    <div className="login-page">
      <a className="skip-link" href="#sign-in">
        Skip to sign in
      </a>
      <PublicHeader />

      <main id="sign-in" className="login-main">
        <section className="login-story" aria-labelledby="login-story-title">
          <p className="login-eyebrow">A LITTLE CLARITY. A BETTER DAY.</p>
          <h2 id="login-story-title">
            Your restaurant.
            <br />
            <span>All in one place.</span>
          </h2>
          <p className="login-story-copy">
            A clearer view of your sales, stock and daily decisions. More time
            for the people around your table.
          </p>

          <div className="login-preview" aria-hidden="true">
            <div className="login-preview-heading">
              <span className="login-preview-icon">
                <UtensilsCrossed size={21} />
              </span>
              <div>
                <strong>Your daily overview</strong>
                <small>Workspace illustration</small>
              </div>
              <span className="login-preview-dot" />
            </div>
            <div className="login-preview-grid">
              <div>
                <BarChart3 size={19} />
                <strong>Sales</strong>
                <span className="login-mini-bars">
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                </span>
              </div>
              <div>
                <Package size={19} />
                <strong>Inventory</strong>
                <span className="login-mini-stock">
                  <i />
                  <i />
                  <i />
                </span>
              </div>
            </div>
            <div className="login-preview-footer">
              <Sparkles size={18} />
              <span>See the bigger picture.</span>
              <ArrowRight size={17} />
            </div>
          </div>
          <p className="login-story-caption">
            Built for the everyday work of running a restaurant.
          </p>
        </section>

        <section className="login-card" aria-labelledby="login-title">
          <span className="login-lock">
            <LockKeyhole size={25} aria-hidden="true" />
          </span>
          <p className="login-eyebrow">YOUR RESTROPILOT WORKSPACE</p>
          <h1 id="login-title">Welcome back.</h1>
          <p className="login-intro">
            Sign in to access your restaurant workspace when account access is
            available.
          </p>

          <div className="login-availability" id="login-availability">
            <strong>
              {enabled
                ? 'Continue with your restaurant account'
                : 'Sign-in is being set up'}
            </strong>
            <p>
              {enabled
                ? 'Your password and verification are handled by the identity provider. Restaurant access is confirmed by our backend.'
                : 'Personal accounts are not available yet. This page does not sign you in or restrict access to the current workspace.'}
            </p>
          </div>
          <button
            type="button"
            className="button primary login-submit"
            disabled={!enabled || busy}
            onClick={() => {
              setBusy(true);
              setError('');
              void startSignIn().catch(() => {
                setBusy(false);
                setError(
                  'Unable to start sign-in. Please check the configured service and try again.',
                );
              });
            }}
            aria-describedby="login-availability"
          >
            Continue to sign in <ArrowRight size={18} aria-hidden="true" />
          </button>
          {error && <p role="alert">{error}</p>}
          <p className="login-account-help">
            Need an account? Contact your restaurant administrator when account
            access opens.
          </p>
          <Link className="button primary login-submit" to="/account-demo">
            Try the local account demo{' '}
            <ArrowRight size={18} aria-hidden="true" />
          </Link>
          <p className="login-account-help">
            Practice signup, verification and sign-in with fictional details. No
            real account or email is created.
          </p>
          <div className="login-back">
            <Link to="/">
              <ArrowLeft size={16} aria-hidden="true" />
              Back to RestroPilot
            </Link>
            <Link to="/dashboard/demo">
              Explore the demo <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </div>
        </section>
      </main>
      <footer className="login-footer">
        RestroPilot · Restaurant operations, thoughtfully connected.
      </footer>
    </div>
  );
}
