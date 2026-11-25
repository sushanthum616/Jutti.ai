import { useSyncExternalStore } from 'react';
import { Navigate } from 'react-router-dom';
import { getSession, subscribeSession } from './session';
import { AuthWelcome } from './welcome/AuthWelcome';

/** /login: JUTTI.AI welcome screen in "Log in" mode. A signed-in account goes to /account. */
export default function LoginPage() {
  const { account } = useSyncExternalStore(subscribeSession, getSession);
  if (account) return <Navigate to="/account" replace />;
  return <AuthWelcome initialMode="login" />;
}
