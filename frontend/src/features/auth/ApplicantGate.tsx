import { useSyncExternalStore, type ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { getSession, subscribeSession } from './session';

export function ApplicantGate({ children }: { children: ReactNode }) {
  const session = useSyncExternalStore(subscribeSession, getSession);
  return session.applicant ? <Navigate to="/onboarding" replace /> : children;
}
