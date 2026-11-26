import { isAgentDemo, isDemo } from '../services/apiClient';

/** Routes that read saved backend records (no demo fallback). */
const LIVE_ROUTES = [
  '/orders/live',
  '/dashboard/live',
  '/inventory/live',
  '/inventory/reports',
  '/inventory/consumption',
  '/inventory/shortages',
  '/connection',
];

/** Routes that render AccountPage: real /auth/me data or a sign-in prompt, never samples. */
const ACCOUNT_ROUTES = ['/account', '/dashboard'];

/** One honest line about where the page's data comes from (old shell footer/context row). */
export function dataSourceNote(pathname: string, signedIn = false): string {
  if (ACCOUNT_ROUTES.includes(pathname))
    return signedIn
      ? 'Signed-in account · Verified by your backend'
      : 'Not signed in · No account data shown';
  if (pathname === '/assistant')
    return isAgentDemo
      ? 'Scripted assistant · Demo responses'
      : 'Agent service · No demo fallback';
  if (pathname === '/forecast')
    return 'Supplied datasets · Historical evaluation';
  if (LIVE_ROUTES.includes(pathname))
    return 'Saved backend records · Read-only · No demo fallback';
  return isDemo
    ? 'Demo workspace · Illustrative sample data'
    : 'Connected services · No demo fallback';
}
