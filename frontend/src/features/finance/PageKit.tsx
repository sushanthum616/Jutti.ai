/**
 * Page-local building blocks shared by the W4 pages (Menu, Profit & loss, Connections,
 * Account). They port design pieces that `src/jutti/app` does not provide yet:
 *   - SegGroup: the design's aria-pressed button groups (`seg()` gloss / `tab()` white)
 *   - PageLoading / PageError / PageEmpty: the shell's `isLoading` / `isError` / `isEmpty` cards
 *   - PageToast + useFlash: the dark Control Center toast ("Downloaded jutti-menu.csv")
 * Styles live in page-kit.css (`jt-pk-*`).
 */
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ThinkingDots } from '../../jutti';
import { Icon, ICONS } from '../../jutti/app';
import './page-kit.css';

const cx = (...parts: Array<string | false | null | undefined>) =>
  parts.filter(Boolean).join(' ');

/* -------------------------------------------------------------- SegGroup */

export interface SegOption<T extends string> {
  value: T;
  label: ReactNode;
}

export interface SegGroupProps<T extends string> {
  /** Accessible group name ("Category", "Sort menu"). */
  label: string;
  options: ReadonlyArray<SegOption<T>>;
  value: T;
  onChange: (value: T) => void;
  /** seg = glossy black selected pill; tab = white selected pill. */
  look?: 'seg' | 'tab';
  /** Track tint: .06 (default for seg) or .07 (default for tab). */
  track?: 'soft' | 'mid';
  /** Fully round track (999px) instead of the wrapping 22px track. */
  round?: boolean;
  /** Phone: scroll horizontally instead of wrapping (`jt-hscroll`). */
  scroll?: boolean;
  /** ARIA pattern: pressed buttons (default) or tabs. */
  role?: 'group' | 'tablist';
  className?: string;
}

/** Design `seg()` / `tab()` button group: each option is a button with aria-pressed. */
export function SegGroup<T extends string>({
  label,
  options,
  value,
  onChange,
  look = 'seg',
  track,
  round = false,
  scroll = false,
  role = 'group',
  className,
}: SegGroupProps<T>) {
  const tint = track ?? (look === 'tab' ? 'mid' : 'soft');
  return (
    <div
      role={role}
      aria-label={label}
      className={cx(
        'jt-pk-seg',
        `jt-pk-seg--${look}`,
        `jt-pk-seg--${tint}`,
        round && 'jt-pk-seg--round',
        scroll && 'jt-pk-seg--scroll',
        className,
      )}
    >
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            type="button"
            className="jt-pk-seg__btn"
            {...(role === 'tablist'
              ? { role: 'tab', 'aria-selected': on }
              : { 'aria-pressed': on })}
            onClick={() => onChange(o.value)}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------ Page states */

const SKELETON_ROWS = ['62%', '48%', '70%', '40%', '56%'];

/** Shell `isLoading`: title card with relay dots, four skeleton tiles, skeleton rows. */
export function PageLoading({ title, text }: { title: string; text: string }) {
  return (
    <div aria-busy="true" className="jt-pk-loading">
      <section className="jt-pk-state jt-pk-card mg" aria-label="Loading">
        <h1 className="jt-pk-state__title">{title}</h1>
        <ThinkingDots label={text} />
        <div className="jt-pk-skel" style={{ width: '62%' }} />
        <div className="jt-pk-skel" style={{ width: '44%' }} />
      </section>
      <section aria-hidden="true" className="jt-pk-skel-tiles">
        {[0, 1, 2, 3].map((i) => (
          <div
            key={i}
            className="jt-pk-skel-tile jt-pk-card mg"
            style={{ animationDelay: `${0.3 + i * 0.06}s` }}
          >
            <div className="jt-pk-skel" style={{ width: '50%', height: 10 }} />
            <div className="jt-pk-skel jt-pk-skel--big" />
            <div className="jt-pk-skel" style={{ width: '36%', height: 10 }} />
          </div>
        ))}
      </section>
      <section aria-hidden="true" className="jt-pk-skel-rows jt-pk-card mg">
        <div className="jt-pk-skel jt-pk-skel--head" />
        {SKELETON_ROWS.map((w) => (
          <div key={w} className="jt-pk-skel-row">
            <div className="jt-pk-skel-row__dot" />
            <div
              className="jt-pk-skel jt-pk-skel-row__bar"
              style={{ maxWidth: w }}
            />
            <div className="jt-pk-skel jt-pk-skel-row__end" />
          </div>
        ))}
      </section>
    </div>
  );
}

const WARN_PATH =
  'M12 8v5M12 16.5v.5M10.3 3.9L2.6 17.5A2 2 0 0 0 4.3 20.5h15.4a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z';

/** Shell `isError`: red badge, friendly copy, the API's own message, Try again + link. */
export function PageError({
  title,
  body,
  detail,
  onRetry,
  linkTo = '/connection',
  linkLabel = 'Check connections',
}: {
  title: string;
  body: string;
  /** The error message returned by the API call (kept from the old page). */
  detail?: string | null;
  onRetry: () => void;
  linkTo?: string;
  linkLabel?: string;
}) {
  return (
    <section
      className="jt-pk-state jt-pk-state--row jt-pk-card mg"
      role="alert"
    >
      <span className="jt-pk-state__badge-icon">
        <Icon d={WARN_PATH} size={22} strokeWidth={2} color="#C42F2F" />
      </span>
      <div className="jt-pk-state__body">
        <span className="jt-pk-state__flag">Couldn’t load</span>
        <h1 className="jt-pk-state__title">{title}</h1>
        <p className="jt-pk-state__copy">{body}</p>
        {detail ? <span className="jt-pk-chip">{detail}</span> : null}
        <div className="jt-pk-state__actions">
          <button
            type="button"
            className="jt-pk-btn jt-pk-btn--gloss"
            onClick={onRetry}
          >
            Try again
          </button>
          <Link to={linkTo} className="jt-pk-btn jt-pk-btn--glass">
            {linkLabel}
          </Link>
        </div>
      </div>
    </section>
  );
}

/** Shell `isEmpty`: J. tile with the page icon, copy, one glossy call to action. */
export function PageEmpty({
  title,
  body,
  icon = ICONS.plug,
  ctaTo = '/connection',
  ctaLabel,
}: {
  title: string;
  body: string;
  icon?: string;
  ctaTo?: string;
  ctaLabel: string;
}) {
  return (
    <section className="jt-pk-state jt-pk-state--row jt-pk-card mg">
      <span className="jt-pk-state__tile">
        <Icon d={icon} size={22} strokeWidth={2} color="#F3C969" />
      </span>
      <div className="jt-pk-state__body">
        <h1 className="jt-pk-state__title">{title}</h1>
        <p className="jt-pk-state__copy">{body}</p>
        <div className="jt-pk-state__actions">
          <Link to={ctaTo} className="jt-pk-btn jt-pk-btn--gloss">
            {ctaLabel}
          </Link>
        </div>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ Toast */

/** Dark Control Center toast pinned to the bottom (above the phone tab bar). */
export function PageToast({ message }: { message: string }) {
  if (!message) return null;
  return (
    <div className="jt-pk-toast mg-smoke" role="status">
      <Icon
        d="M5 12.5l4.5 4.5L19 7"
        size={15}
        strokeWidth={3}
        color="#F3C969"
      />
      {message}
    </div>
  );
}
