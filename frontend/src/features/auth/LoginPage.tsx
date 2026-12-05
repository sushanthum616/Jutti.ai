import { useSyncExternalStore } from 'react';
import { Navigate } from 'react-router-dom';
import { getSession, subscribeSession } from './session';
import { AuthWelcome } from './welcome/AuthWelcome';
import { onboardingEnabled } from './restaurantVerificationApi';
import { ApplicantWelcome } from './CreateAccountPage';

/** /login: JUTTI.AI welcome screen in "Log in" mode. A signed-in account goes to /account. */
export default function LoginPage() {
  const { account, applicant } = useSyncExternalStore(
    subscribeSession,
    getSession,
  );
  if (applicant) return <Navigate to="/onboarding" replace />;
  if (account) return <Navigate to="/account" replace />;
  return onboardingEnabled() ? (
    <ApplicantWelcome signup={false} />
  ) : (
    <AuthWelcome initialMode="login" />
  );
}
