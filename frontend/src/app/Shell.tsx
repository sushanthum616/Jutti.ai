import { Link, Outlet, useLocation } from 'react-router-dom';
import type { CurrentUser } from '../features/auth/currentUserApi';
import { isAgentDemo, isDemo } from '../services/apiClient';
import { useRestaurant } from './restaurantContext';
import { Logo, NavRail, type NavRailItem } from '../jutti';
import {
  ACCOUNT_PATH,
  APP_PAGES,
  DEFAULT_ALERT_BADGE,
  PhoneTabBar,
  RouterAnchor,
  activePageKey,
  orgIdentity,
} from '../jutti/app';
import './shell.css';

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

/** One honest line about where the page's data comes from (old shell footer/context row). */
function dataSourceNote(pathname: string): string {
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

/**
 * The JUTTI.AI app frame: frosted sidebar (desktop), floating tab bar (phone) and the
 * main column. Each page renders its own PageHeader / PhoneHeader + content in <Outlet/>.
 */
export default function Shell({
  account,
  reportsAccountMode = false,
}: {
  account?: CurrentUser | null;
  reportsAccountMode?: boolean;
}) {
  const { pathname } = useLocation();
  const { restaurant } = useRestaurant();
  const accountReports =
    reportsAccountMode && pathname === '/inventory/reports';
  const org = orgIdentity({
    account,
    restaurantName: accountReports ? null : restaurant?.name,
    accountReports,
  });
  const current = activePageKey(pathname);
  const items: NavRailItem[] = APP_PAGES.map((p) => ({
    label: p.label,
    href: p.to,
    icon: p.icon,
    active: p.key === current,
    badge: p.key === 'shortages' ? DEFAULT_ALERT_BADGE : undefined,
  }));
  const orgOn = pathname === ACCOUNT_PATH;

  return (
    <div className="jt-root jt-canvas jt-shell">
      <a className="jt-skip" href="#main-content">
        Skip to content
      </a>
      <div className="jt-page">
        <nav className="jt-side mg" aria-label="Main">
          <Link
            to="/dashboard/live"
            className="jt-side__brand"
            aria-label="JUTTI.AI home"
          >
            <Logo size="md" wordmark />
          </Link>
          <NavRail items={items} linkAs={RouterAnchor} />
          <Link
            to={ACCOUNT_PATH}
            aria-label={`Account and team, ${org.name}`}
            aria-current={orgOn ? 'page' : undefined}
            className="jt-side__org"
          >
            <span className="jt-side__org-name">{org.name}</span>
            <span className="jt-side__org-sub">{org.detail}</span>
          </Link>
        </nav>
        <main id="main-content" tabIndex={-1} className="jt-main">
          <Outlet />
          <p className="jt-shell__note">{dataSourceNote(pathname)}</p>
        </main>
      </div>
      <PhoneTabBar org={org} />
    </div>
  );
}
