import { useState, useSyncExternalStore } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { JuttiRoot } from '../../jutti';
import {
  getSession,
  subscribeSession,
  authSettings,
  startSignIn,
  startSignUp,
} from './session';
import { onboardingEnabled } from './restaurantVerificationApi';
import { AuthWelcome } from './welcome/AuthWelcome';
import './onboarding.css';

/** Enabled auth entry collects credentials only at the configured provider. */
export function ApplicantWelcome({ signup = true }: { signup?: boolean }) {
  const session = useSyncExternalStore(subscribeSession, getSession);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (session.account) return <Navigate to="/account" replace />;
  if (session.applicant) return <Navigate to="/onboarding" replace />;
  const registration =
    import.meta.env.VITE_COGNITO_SELF_REGISTRATION_ENABLED === 'true';
  async function begin(create: boolean) {
    setBusy(true);
    setError('');
    try {
      await (create ? startSignUp() : startSignIn());
    } catch {
      setError(
        'Unable to open secure sign-in. Please try again or contact the team.',
      );
      setBusy(false);
    }
  }
  return (
    <JuttiRoot canvas>
      <main className="jt-onboard">
        <section className="jt-onboard__card mg">
          <Link to="/">JUTTI.AI</Link>
          <h1>
            {signup ? 'Bring your restaurant to JUTTI.AI' : 'Welcome back'}
          </h1>
          <p>
            {signup
              ? 'Create a secure login, tell us about your restaurant, and submit your application for review.'
              : 'Sign in to open your restaurant workspace or continue your restaurant application.'}{' '}
            A login alone does not unlock restaurant information.
          </p>
          {signup && (
            <ol className="jt-onboard__steps">
              <li>Secure login</li>
              <li>Restaurant application</li>
              <li>Review and account setup</li>
            </ol>
          )}
          {signup && !registration && (
            <p>
              New logins are currently invitation-only. Ask the team for a
              login, then sign in to apply.
            </p>
          )}
          {!authSettings() && (
            <p role="status">
              Secure sign-in is being set up. Please contact the team.
            </p>
          )}
          {error && <p role="alert">{error}</p>}
          <div className="jt-onboard__actions">
            {signup && registration && (
              <button
                type="button"
                disabled={busy || !authSettings()}
                onClick={() => void begin(true)}
                className="jt-onboard__primary"
              >
                Create a secure login
              </button>
            )}
            <button
              type="button"
              disabled={busy || !authSettings()}
              onClick={() => void begin(false)}
            >
              {signup ? 'Sign in to apply' : 'Continue to secure sign-in'}
            </button>
          </div>
          {signup ? (
            <Link to="/login">Already have a login? Sign in</Link>
          ) : (
            <Link to="/register">Sign up for restaurant access</Link>
          )}
          <p className="jt-onboard__small">
            Enter passwords only on the secure identity-provider page.
            Restaurant ownership and authority are checked separately.
          </p>
        </section>
      </main>
    </JuttiRoot>
  );
}
export default function CreateAccountPage() {
  return onboardingEnabled() ? (
    <ApplicantWelcome />
  ) : (
    <AuthWelcome initialMode="signup" />
  );
}
