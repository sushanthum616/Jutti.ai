import { Link, useLocation } from 'react-router-dom';
import '../styles';
import './phone.css';
import { cx } from '../components/cx';
import { Icon } from './Icon';
import {
  ACCOUNT_PATH,
  APP_PAGES,
  ICONS,
  activePageKey,
  type PageKey,
} from './nav';
import { useOrgIdentity, type OrgIdentity } from './org';
import { Sheet } from './Sheet';

export interface MoreSheetProps {
  open: boolean;
  onClose: () => void;
  /** Count badges per page (design: Shortages 3). */
  badges?: Partial<Record<PageKey, number>>;
  /** Org row content. Defaults to the signed-in account / selected restaurant. */
  org?: OrgIdentity;
}

/**
 * Phone "All pages" sheet (DaylightGlass `moreSheet`): every page, current route as the
 * white pill, hairline dividers between rows, and the org row linking to /account.
 */
export function MoreSheet({ open, onClose, badges, org }: MoreSheetProps) {
  const { pathname } = useLocation();
  const fallbackOrg = useOrgIdentity();
  const identity = org ?? fallbackOrg;
  const current = activePageKey(pathname);
  const at = APP_PAGES.findIndex((p) => p.key === current);
  const orgOn = pathname === ACCOUNT_PATH;
  return (
    <Sheet open={open} onClose={onClose} title="All pages" phoneOnly>
      <nav aria-label="All pages" className="jt-more__list">
        {APP_PAGES.map((page, i) => {
          const on = i === at;
          const divider = i > 0 && !on && i - 1 !== at;
          const badge = badges?.[page.key];
          return (
            <div key={page.key} className="jt-more__item">
              {divider && <span aria-hidden="true" className="jt-more__div" />}
              <Link
                to={page.to}
                aria-current={on ? 'page' : undefined}
                className={cx('jt-more__row', on && 'jt-more__row--on')}
                onClick={onClose}
              >
                <Icon
                  d={page.icon}
                  size={20}
                  strokeWidth={1.8}
                  style={{ flex: 'none' }}
                />
                <span className="jt-more__label">{page.label}</span>
                {badge ? (
                  <span className="jt-more__badge">
                    {badge}
                    <span className="jt-sr-only"> new</span>
                  </span>
                ) : null}
              </Link>
            </div>
          );
        })}
      </nav>
      <Link
        to={ACCOUNT_PATH}
        aria-current={orgOn ? 'page' : undefined}
        className={cx('jt-more__org', orgOn && 'jt-more__org--on')}
        onClick={onClose}
      >
        <span className="jt-more__org-text">
          <span className="jt-more__org-name">{identity.name}</span>
          <span className="jt-more__org-sub">{identity.detail}</span>
        </span>
        <Icon d={ICONS.chevronRight} size={16} strokeWidth={2.2} />
      </Link>
    </Sheet>
  );
}
