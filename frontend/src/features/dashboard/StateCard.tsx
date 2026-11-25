import type { ReactNode } from 'react';
import { Icon } from '../../jutti/app';

const ALERT_PATH = 'M12 8v5M12 16.5v.01M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z';
const RETRY_PATH = 'M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7';

/**
 * Loading / error / empty states in the design's card language. Keeps the old
 * ResourceState contract: role="status" "Loading data", role="alert" + "Try again".
 */
export function LoadingCard({ label = 'Loading data' }: { label?: string }) {
  return (
    <div className="jt-dash-state" role="status" aria-label={label}>
      <span className="jt-sr-only">{label}…</span>
      {[0, 1, 2, 3].map((i) => (
        <span key={i} className="jt-dash-skeleton" aria-hidden="true" />
      ))}
    </div>
  );
}

export function ErrorCard({
  title = 'We couldn’t load this view',
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry: () => void;
}) {
  return (
    <div className="jt-dash-state jt-dash-state--msg mg" role="alert">
      <span className="jt-dash-state__icon jt-dash-state__icon--bad">
        <Icon d={ALERT_PATH} size={18} strokeWidth={2} />
      </span>
      <span className="jt-dash-state__text">
        <h2 className="jt-dash-state__title">{title}</h2>
        <p className="jt-dash-state__body">{message}</p>
      </span>
      <button type="button" className="jt-dash-glass-btn" onClick={onRetry}>
        <Icon d={RETRY_PATH} size={16} strokeWidth={2} />
        Try again
      </button>
    </div>
  );
}

export function EmptyCard({
  title,
  children,
  actions,
}: {
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="jt-dash-state jt-dash-state--msg mg">
      <span className="jt-dash-state__text">
        <h2 className="jt-dash-state__title">{title}</h2>
        {children ? <p className="jt-dash-state__body">{children}</p> : null}
      </span>
      {actions}
    </div>
  );
}
