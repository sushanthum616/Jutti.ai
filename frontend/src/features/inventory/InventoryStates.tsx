import type { ReactNode } from 'react';
import { cx } from '../../jutti/components/cx';
import { Icon } from '../../jutti/app';
import './inventory-common.css';

/** Relay dots + message + skeleton (design `isLoading`). role=status "Loading data". */
export function LoadingCard({
  message,
  inline = false,
  children,
}: {
  message: ReactNode;
  inline?: boolean;
  /** Skeleton shapes; defaults to the inventory rows. */
  children?: ReactNode;
}) {
  return (
    <section
      role="status"
      aria-live="polite"
      aria-label="Loading data"
      className={cx(
        'jt-inv-loading',
        !inline && 'mg',
        inline && 'jt-inv-loading--inline',
      )}
    >
      <div className="jt-inv-loading__msg">
        <span aria-hidden="true" className="jt-inv-dots">
          <span />
          <span />
          <span />
        </span>
        {message}
      </div>
      {children ?? <SkeletonRows />}
    </section>
  );
}

const ROW_WIDTHS = [220, 180, 240, 160, 200, 190];

export function SkeletonRows({ count = 6 }: { count?: number }) {
  return (
    <>
      {ROW_WIDTHS.slice(0, count).map((w) => (
        <div key={w} className="jt-inv-skel-row" aria-hidden="true">
          <span />
          <span style={{ maxWidth: w }} />
          <span />
          <span />
          <span />
        </div>
      ))}
    </>
  );
}

export function SkeletonLines() {
  return (
    <>
      {['90%', '70%', '82%', '64%', '76%'].map((w) => (
        <div
          key={w}
          className="jt-inv-skel-line"
          style={{ maxWidth: w }}
          aria-hidden="true"
        />
      ))}
    </>
  );
}

/** Red-chip error card (design `isError`). role=alert, always offers "Try again". */
export function ErrorCard({
  chip,
  title,
  message,
  retry,
  retryLabel = 'Try again',
  extra,
  detail,
  inline = false,
}: {
  chip: string;
  title: string;
  message: string;
  /** The real error text from the API layer, shown as a mono tag. */
  detail?: string;
  retry: () => void;
  retryLabel?: string;
  extra?: ReactNode;
  inline?: boolean;
}) {
  // A page-level card replaces the whole page, so its title is the page's h1.
  const Title = inline ? 'h2' : 'h1';
  return (
    <section
      role="alert"
      className={cx(
        'jt-inv-state jt-inv-state--error',
        !inline && 'mg',
        inline && 'jt-inv-state--inline',
      )}
    >
      <span className="jt-inv-state__chip">{chip}</span>
      <Title className="jt-inv-state__title">{title}</Title>
      <p className="jt-inv-state__copy">{message}</p>
      {detail ? <span className="jt-inv-state__detail">{detail}</span> : null}
      <div className="jt-inv-state__actions">
        <button
          type="button"
          className="jt-inv-btn jt-inv-btn--gloss"
          onClick={retry}
        >
          {retryLabel}
        </button>
        {extra}
      </div>
    </section>
  );
}

/** Icon tile + title + copy + actions (design `isEmpty`). */
export function EmptyCard({
  icon,
  title,
  children,
  actions,
  label,
  inline = false,
}: {
  icon: string;
  title: string;
  children: ReactNode;
  actions?: ReactNode;
  label?: string;
  inline?: boolean;
}) {
  // A page-level card replaces the whole page, so its title is the page's h1.
  const Title = inline ? 'h2' : 'h1';
  return (
    <section
      aria-label={label}
      className={cx(
        'jt-inv-state',
        !inline && 'mg',
        inline && 'jt-inv-state--inline',
      )}
    >
      <span className="jt-inv-state__icon" aria-hidden="true">
        <Icon d={icon} size={24} strokeWidth={1.8} />
      </span>
      <Title className="jt-inv-state__title">{title}</Title>
      <p className="jt-inv-state__copy">{children}</p>
      {actions ? <div className="jt-inv-state__actions">{actions}</div> : null}
    </section>
  );
}

/** Dashed placeholder inside a panel ("No preview yet"). */
export function IdleBox({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div role="status" className="jt-inv-idle">
      <span className="jt-inv-idle__title">{title}</span>
      <span className="jt-inv-idle__copy">{children}</span>
    </div>
  );
}

export const WARN_ICON = 'M12 4l9 16H3zM12 10v4M12 17v.5';

/** Amber notice (orphan balances) or red notice (validation). */
export function Notice({
  tone,
  children,
}: {
  tone: 'warn' | 'error';
  children: ReactNode;
}) {
  return (
    <p
      role="alert"
      className={tone === 'warn' ? 'jt-inv-warnbox' : 'jt-inv-errbox'}
    >
      <Icon d={WARN_ICON} size={16} strokeWidth={2} />
      <span>{children}</span>
    </p>
  );
}

/** Design toast (dark Control Center pill, bottom centre). */
export function PageToast({ message }: { message: string }) {
  if (!message) return null;
  return (
    <div role="status" aria-live="polite" className="jt-inv-toast jt-cc">
      {message}
    </div>
  );
}
