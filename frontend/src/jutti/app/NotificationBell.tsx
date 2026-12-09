import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import '../styles';
import './notifications.css';
import { cx } from '../components/cx';
import { IconButton } from '../components/Button';
import { isDemo } from '../../services/apiClient';
import type { InboxItem } from '../../types/phaseAContracts';
import { Icon } from './Icon';
import { ICONS } from './nav';
import { Sheet } from './Sheet';
import { useIsPhone } from './useMediaQuery';
import { PhoneHeaderButton } from './PageHeader';
import { presentInboxItem, type PresentedInboxItem } from './inboxModel';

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
  /** Phase A operational inbox items (condition state separate from personal state). */
  inboxItems?: ReadonlyArray<InboxItem>;
  inboxLoading?: boolean;
  inboxError?: string | null;
  onInboxRetry?: () => void;
  onAcknowledge?: (incidentId: string) => void;
  onSnooze?: (incidentId: string) => void;
  /** "phone" = 44px round glass for PhoneHeader; "desk" = header bell. */
  variant?: 'desk' | 'phone';
  className?: string;
}

/** Bell with unread dot. Desktop: frosted menu popover. Phone: dark bottom sheet. */
export function NotificationBell({
  items,
  inboxItems,
  inboxLoading = false,
  inboxError = null,
  onInboxRetry,
  onAcknowledge,
  onSnooze,
  variant = 'desk',
  className,
}: NotificationBellProps) {
  const usingInbox =
    inboxItems !== undefined || inboxLoading || inboxError !== null;
  const presentedInbox: ReadonlyArray<PresentedInboxItem> = inboxItems
    ? inboxItems.map((item) => presentInboxItem(item))
    : [];
  const list = items ?? defaultNotifications();
  const unread = usingInbox
    ? presentedInbox.filter((n) => n.unread).length
    : list.filter((n) => n.unread).length;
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

  const renderBody = (dark: boolean) => {
    if (usingInbox) {
      if (inboxLoading) {
        return (
          <p className={cx('jt-bell__empty', dark && 'jt-bell__empty--dark')}>
            Loading operational inbox…
          </p>
        );
      }
      if (inboxError) {
        return (
          <div
            role="alert"
            className={cx('jt-bell__error', dark && 'jt-bell__error--dark')}
          >
            <p className="jt-bell__error-msg">{inboxError}</p>
            {onInboxRetry ? (
              <button
                type="button"
                className="jt-bell__act"
                onClick={onInboxRetry}
              >
                Try again
              </button>
            ) : null}
          </div>
        );
      }
      if (presentedInbox.length === 0) {
        return (
          <p className={cx('jt-bell__empty', dark && 'jt-bell__empty--dark')}>
            No open operational alerts.
          </p>
        );
      }
      return presentedInbox.map((item) => (
        <InboxNotificationRow
          key={item.id}
          item={item}
          dark={dark}
          onPick={() => setOpen(false)}
          onAcknowledge={onAcknowledge}
          onSnooze={onSnooze}
        />
      ));
    }

    if (list.length === 0) {
      return (
        <p className={cx('jt-bell__empty', dark && 'jt-bell__empty--dark')}>
          Notifications are not available from the current backend.
        </p>
      );
    }

    return list.map((n) => (
      <NotificationRow
        key={n.id}
        item={n}
        dark={dark}
        onPick={() => setOpen(false)}
      />
    ));
  };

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
          {renderBody(false)}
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
        <div className="jt-bell__sheet-list">{renderBody(true)}</div>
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

function InboxNotificationRow({
  item,
  dark = false,
  onPick,
  onAcknowledge,
  onSnooze,
}: {
  item: PresentedInboxItem;
  dark?: boolean;
  onPick: () => void;
  onAcknowledge?: (incidentId: string) => void;
  onSnooze?: (incidentId: string) => void;
}) {
  return (
    <div
      className={cx(
        'jt-bell__inbox-card',
        dark && 'jt-bell__inbox-card--dark',
        item.unread && 'jt-bell__row--unread',
      )}
    >
      <Link
        to={item.to}
        onClick={onPick}
        className={cx('jt-bell__row', dark && 'jt-bell__row--dark')}
      >
        <span className={cx('jt-bell__icon', `jt-bell__icon--${item.tone}`)}>
          <Icon d={item.icon} size={dark ? 15 : 14} strokeWidth={2.2} />
        </span>
        <span className="jt-bell__text">
          <span className="jt-bell__row-title">{item.title}</span>
          <span className="jt-bell__row-body">{item.body}</span>
          <span className="jt-bell__row-meta">
            {item.conditionLabel} · {item.personalLabel}
          </span>
          {item.unknownStockNotice ? (
            <span className="jt-bell__row-meta">
              Current stock is unknown; condition remains open until measured.
            </span>
          ) : null}
        </span>
      </Link>
      {onAcknowledge || onSnooze ? (
        <div className="jt-bell__acts">
          {onAcknowledge && item.personalState !== 'ACKNOWLEDGED' ? (
            <button
              type="button"
              className={cx('jt-bell__act', dark && 'jt-bell__act--dark')}
              onClick={() => onAcknowledge(item.id)}
            >
              Acknowledge
            </button>
          ) : null}
          {onSnooze && item.personalState !== 'SNOOZED' ? (
            <button
              type="button"
              className={cx('jt-bell__act', dark && 'jt-bell__act--dark')}
              onClick={() => onSnooze(item.id)}
            >
              Snooze 24h
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
