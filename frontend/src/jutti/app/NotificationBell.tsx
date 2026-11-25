import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import '../styles';
import './notifications.css';
import { cx } from '../components/cx';
import { IconButton } from '../components/Button';
import { isDemo } from '../../services/apiClient';
import { Icon } from './Icon';
import { ICONS } from './nav';
import { Sheet } from './Sheet';
import { useIsPhone } from './useMediaQuery';
import { PhoneHeaderButton } from './PageHeader';

export type NotificationTone = 'bad' | 'good' | 'brand' | 'info';

export interface NotificationItem {
  id: string;
  title: string;
  body: string;
  meta?: string;
  tone?: NotificationTone;
  /** SVG path for the round icon (defaults by tone). */
  icon?: string;
  unread?: boolean;
  /** Route to open; defaults to the shortages list. */
  to?: string;
}

/**
 * Demo-mode notifications (the old shell's sample updates, in the design's look).
 * Live mode has no notifications endpoint, so it shows an honest empty state instead.
 */
export const DEMO_NOTIFICATIONS: ReadonlyArray<NotificationItem> = [
  {
    id: 'stock',
    title: '3 ingredients need attention',
    body: 'Review mozzarella, tomatoes, and basil.',
    meta: 'Sample update',
    tone: 'bad',
    icon: ICONS.box,
    unread: true,
    to: '/inventory?status=attention',
  },
  {
    id: 'model',
    title: 'Takeaway model results',
    body: 'Review measured historical evaluation.',
    meta: 'Sample update',
    tone: 'brand',
    icon: ICONS.trend,
    unread: true,
    to: '/forecast',
  },
];

export const defaultNotifications = (): ReadonlyArray<NotificationItem> =>
  isDemo ? DEMO_NOTIFICATIONS : [];

export interface NotificationBellProps {
  items?: ReadonlyArray<NotificationItem>;
  /** "phone" = 44px round glass for PhoneHeader; "desk" = header bell. */
  variant?: 'desk' | 'phone';
  className?: string;
}

/** Bell with unread dot. Desktop: frosted menu popover. Phone: dark bottom sheet. */
export function NotificationBell({
  items,
  variant = 'desk',
  className,
}: NotificationBellProps) {
  const list = items ?? defaultNotifications();
  const unread = list.filter((n) => n.unread).length;
  const [open, setOpen] = useState(false);
  const phone = useIsPhone();
  const wrapRef = useRef<HTMLSpanElement>(null);
  const label = unread ? `Notifications, ${unread} unread` : 'Notifications';

  useEffect(() => {
    if (!open || phone) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    const onDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node))
        setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onDown);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onDown);
    };
  }, [open, phone]);

  const bellIcon = <Icon d={ICONS.bell} size={18} />;
  const toggle = () => setOpen((v) => !v);

  return (
    <span ref={wrapRef} className={cx('jt-bell', className)}>
      {variant === 'phone' ? (
        <PhoneHeaderButton
          label={label}
          dot={unread > 0}
          aria-haspopup="dialog"
          aria-expanded={open}
          onClick={toggle}
        >
          {bellIcon}
        </PhoneHeaderButton>
      ) : (
        <IconButton
          label={label}
          dot={unread > 0}
          aria-haspopup="dialog"
          aria-expanded={open}
          onClick={toggle}
        >
          {bellIcon}
        </IconButton>
      )}
      {open && !phone ? (
        <div
          role="dialog"
          aria-label="Notifications"
          className="jt-bell__pop mg"
        >
          <div className="jt-bell__head">
            <span className="jt-bell__title">Notifications</span>
          </div>
          {list.length === 0 ? (
            <p className="jt-bell__empty">
              Notifications are not available from the current backend.
            </p>
          ) : (
            list.map((n) => (
              <NotificationRow
                key={n.id}
                item={n}
                onPick={() => setOpen(false)}
              />
            ))
          )}
        </div>
      ) : null}
      <Sheet
        open={open && phone}
        onClose={() => setOpen(false)}
        title="Notifications"
        footer={
          <Link
            to="/inventory/shortages"
            className="jt-bell__all"
            onClick={() => setOpen(false)}
          >
            See all alerts
          </Link>
        }
      >
        <div className="jt-bell__sheet-list">
          {list.length === 0 ? (
            <p className="jt-bell__empty jt-bell__empty--dark">
              Notifications are not available from the current backend.
            </p>
          ) : (
            list.map((n) => (
              <NotificationRow
                key={n.id}
                item={n}
                dark
                onPick={() => setOpen(false)}
              />
            ))
          )}
        </div>
      </Sheet>
    </span>
  );
}

function NotificationRow({
  item,
  dark = false,
  onPick,
}: {
  item: NotificationItem;
  dark?: boolean;
  onPick: () => void;
}) {
  const tone = item.tone ?? 'info';
  return (
    <Link
      to={item.to ?? '/inventory/shortages'}
      onClick={onPick}
      className={cx(
        'jt-bell__row',
        dark && 'jt-bell__row--dark',
        item.unread && 'jt-bell__row--unread',
      )}
    >
      <span className={cx('jt-bell__icon', `jt-bell__icon--${tone}`)}>
        <Icon
          d={item.icon ?? ICONS.bell}
          size={dark ? 15 : 14}
          strokeWidth={2.2}
        />
      </span>
      <span className="jt-bell__text">
        <span className="jt-bell__row-title">{item.title}</span>
        <span className="jt-bell__row-body">{item.body}</span>
        {item.meta ? (
          <span className="jt-bell__row-meta">{item.meta}</span>
        ) : null}
      </span>
    </Link>
  );
}
