import { useState, type CSSProperties } from 'react';
import { Link, useLocation } from 'react-router-dom';
import '../styles';
import './phone.css';
import { cx } from '../components/cx';
import { Icon } from './Icon';
import { MoreSheet } from './MoreSheet';
import { ICONS, activePhoneTab, type PageKey, type PhoneTab } from './nav';
import type { OrgIdentity } from './org';
import { isDemo } from '../../services/apiClient';

/**
 * Sample shortage count for the Alerts tab, shown only with demo data.
 * Live mode shows no badge until the backend provides a real count (never invent numbers).
 */
export const DEFAULT_ALERT_BADGE = isDemo ? 3 : 0;

export interface PhoneTabBarProps {
  /** Highlighted tab. Defaults to the tab that owns the current route. */
  active?: PhoneTab;
  /** Alerts tab + Shortages row badge. 0 hides it. */
  alertBadge?: number;
  /** Org row in the More sheet (defaults to session/restaurant). */
  org?: OrgIdentity;
}

const TABS: ReadonlyArray<{
  id: PhoneTab;
  label: string;
  to: string | null;
  icon: string;
}> = [
  { id: 'chat', label: 'Chat', to: '/assistant', icon: ICONS.chat },
  {
    id: 'dashboard',
    label: 'Dashboard',
    to: '/dashboard/live',
    icon: ICONS.dashboard,
  },
  {
    id: 'alerts',
    label: 'Alerts',
    to: '/inventory/shortages',
    icon: ICONS.bell,
  },
  { id: 'more', label: 'More', to: null, icon: ICONS.more },
];

/**
 * Floating frosted tab bar, phone only (CSS hides it above 600px). Chat, Dashboard,
 * Alerts link to routes; More opens the "All pages" sheet.
 */
export function PhoneTabBar({
  active,
  alertBadge = DEFAULT_ALERT_BADGE,
  org,
}: PhoneTabBarProps) {
  const { pathname } = useLocation();
  const [moreOpen, setMoreOpen] = useState(false);
  const current = active ?? activePhoneTab(pathname);
  const index = TABS.findIndex((t) => t.id === current);
  const indicator = { '--jt-tab-i': index } as CSSProperties;
  const badges: Partial<Record<PageKey, number>> = alertBadge
    ? { shortages: alertBadge }
    : {};
  return (
    <>
      <nav className="jt-tabbar mg" aria-label="Tabs">
        <span aria-hidden="true" className="jt-tabbar__ind" style={indicator} />
        {TABS.map((tab) => {
          const on = tab.id === current;
          const badge = tab.id === 'alerts' && alertBadge ? alertBadge : 0;
          const body = (
            <>
              <span className="jt-tabbar__icon">
                <Icon d={tab.icon} size={20} strokeWidth={1.8} />
                {badge ? (
                  <span className="jt-tabbar__badge" aria-hidden="true">
                    {badge}
                  </span>
                ) : null}
              </span>
              <span className="jt-tabbar__label">{tab.label}</span>
              {badge ? <span className="jt-sr-only">, {badge} new</span> : null}
            </>
          );
          const className = cx('jt-tabbar__tab', on && 'jt-tabbar__tab--on');
          return tab.to ? (
            <Link
              key={tab.id}
              to={tab.to}
              aria-current={on ? 'page' : undefined}
              className={className}
            >
              {body}
            </Link>
          ) : (
            <button
              key={tab.id}
              type="button"
              aria-haspopup="dialog"
              aria-expanded={moreOpen}
              aria-current={on ? 'page' : undefined}
              className={className}
              onClick={() => setMoreOpen(true)}
            >
              {body}
            </button>
          );
        })}
      </nav>
      <MoreSheet
        open={moreOpen}
        onClose={() => setMoreOpen(false)}
        badges={badges}
        org={org}
      />
    </>
  );
}
