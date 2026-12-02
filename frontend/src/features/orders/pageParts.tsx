/**
 * Page-local building blocks shared by the Orders, Forecast and Reports pages.
 * They port design recipes the shared `jutti/app` kit does not have yet:
 * header search ("Search or ask JUTTI.AI"), location segmented track (`locSeg`),
 * header chips with a coloured dot, filter segments (`seg`), status chip (`chip(color)`),
 * the loading / empty / error cards and the round glass icon button (`glassRound`).
 */
import { useState, type FormEvent, type ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { Icon } from '../../jutti/app';
import './page-parts.css';

export const PAGE_ICONS = {
  refresh: 'M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6',
  down: 'M12 4v11M7 10l5 5 5-5M5 20h14',
  arrow: 'M7 17L17 7M9 7h8v8',
  alert:
    'M12 8v5M12 16.5v.01M10.3 4.2L2.8 17.5A2 2 0 0 0 4.5 20.5h15a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0z',
  empty: 'M4 7h16v12H4zM4 7l2-3h12l2 3M9 12h6',
  check: 'M5 12.5l4.5 4.5L19 7',
  chevron: 'M9 6l6 6-6 6',
  lock: 'M6 11h12v9H6zM9 11V8a3 3 0 0 1 6 0v3',
} as const;

/** Design colour pairs (`C` + `BG` maps in every .dc.html). */
export type Tone = 'ink' | 'good' | 'bad' | 'warn' | 'info' | 'muted';

/** Header search: "Search or ask JUTTI.AI…". Enter opens the assistant with the question. */
export function AskField() {
  const navigate = useNavigate();
  const [value, setValue] = useState('');
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const q = value.trim();
    navigate(q ? `/assistant?question=${encodeURIComponent(q)}` : '/assistant');
  };
  return (
    <form role="search" className="jt-hsearch" onSubmit={submit}>
      <label className="jt-vh" htmlFor="jt-hsearch-field">
        Search or ask JUTTI.AI
      </label>
      <input
        id="jt-hsearch-field"
        type="search"
        className="jt-hsearch__input"
        placeholder="Search or ask JUTTI.AI…   ⌘K"
        value={value}
        onChange={(e) => setValue(e.target.value)}
      />
    </form>
  );
}

export interface LocOption<T extends string | number> {
  id: T;
  label: string;
}

/** Desktop location / restaurant picker (`locSeg` buttons on a rgba(17,17,20,.06) track). */
export function LocSeg<T extends string | number>({
  label,
  options,
  value,
  onPick,
}: {
  label: string;
  options: ReadonlyArray<LocOption<T>>;
  value: T | null;
  onPick: (id: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="jt-locseg">
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={o.id === value}
          className={o.id === value ? 'jt-locseg__btn is-on' : 'jt-locseg__btn'}
          onClick={() => onPick(o.id)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Header chip with a coloured dot ("POS synced 4 min ago", "USD · Pacific time"). */
export function DotChip({
  tone = 'good',
  phone = false,
  children,
}: {
  tone?: Tone;
  /** 44px phone variant inside the pill row. */
  phone?: boolean;
  children: ReactNode;
}) {
  return (
    <span className={phone ? 'jt-dotchip jt-dotchip--phone' : 'jt-dotchip'}>
      <span aria-hidden="true" className={`jt-dotchip__dot jt-dot--${tone}`} />
      {children}
    </span>
  );
}

export interface SegOption<T extends string> {
  id: T;
  label: string;
}

/** Filter segments (`seg(on)`: white pill on a rgba(17,17,20,.07) track, aria-pressed). */
export function FilterSeg<T extends string>({
  label,
  options,
  value,
  onPick,
  className,
}: {
  label: string;
  options: ReadonlyArray<SegOption<T>>;
  value: T;
  onPick: (id: T) => void;
  className?: string;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className={className ? `jt-fseg ${className}` : 'jt-fseg'}
    >
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={o.id === value}
          className={o.id === value ? 'jt-fseg__btn is-on' : 'jt-fseg__btn'}
          onClick={() => onPick(o.id)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Status chip (`chip(color)`: 12px, weight 700, tinted pill). */
export function ToneChip({
  tone,
  children,
  className,
}: {
  tone: Tone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={`jt-tchip jt-tchip--${tone}${className ? ` ${className}` : ''}`}
    >
      {children}
    </span>
  );
}

/** Three relay dots (gold, sage, amber), decorative. */
export function RelayDots() {
  return (
    <span aria-hidden="true" className="jt-relay">
      <span className="jt-relay__dot jt-relay__dot--gold" />
      <span className="jt-relay__dot jt-relay__dot--sage" />
      <span className="jt-relay__dot jt-relay__dot--amber" />
    </span>
  );
}

/** Loading card: relay dots + label (role=status) and a table-shaped skeleton. */
export function LoadingCard({
  label,
  rows = 4,
}: {
  label: string;
  rows?: number;
}) {
  return (
    <section className="jt-state mg" aria-label="Loading" aria-busy="true">
      <div role="status" aria-label={label} className="jt-state__status">
        <RelayDots />
        {label}
      </div>
      <div aria-hidden="true" className="jt-skel">
        <span className="jt-skel__bar jt-skel__title" />
        <span className="jt-skel__gap" />
        {Array.from({ length: rows }, (_, i) => (
          <div key={i} className="jt-skel__row">
            <span className="jt-skel__bar" style={{ width: '26%' }} />
            <span className="jt-skel__bar" style={{ width: '14%' }} />
            <span className="jt-skel__bar" style={{ width: '12%' }} />
            <span className="jt-skel__bar" style={{ width: '18%' }} />
          </div>
        ))}
      </div>
    </section>
  );
}

/** Empty / error / notice card (icon disc, 24px heading, copy, actions). */
export function MessageCard({
  kind,
  title,
  children,
  actions,
  headingLevel = 2,
  alert,
}: {
  kind: 'empty' | 'error' | 'locked';
  /** Announce as an alert (errors always are). */
  alert?: boolean;
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
  /** 1 when the card stands in for the whole page (it is then the page's h1). */
  headingLevel?: 1 | 2 | 3;
}) {
  const H = headingLevel === 1 ? 'h1' : headingLevel === 3 ? 'h3' : 'h2';
  const error = kind === 'error';
  return (
    <section
      className="jt-state jt-state--msg mg"
      role={error || alert ? 'alert' : undefined}
      aria-label={title}
    >
      <span
        className={
          error
            ? 'jt-state__icon is-bad'
            : kind === 'locked'
              ? 'jt-state__icon is-warn'
              : 'jt-state__icon'
        }
      >
        <Icon
          d={
            error
              ? PAGE_ICONS.alert
              : kind === 'locked'
                ? PAGE_ICONS.lock
                : PAGE_ICONS.empty
          }
          size={20}
          strokeWidth={2}
          color={error ? '#C42F2F' : kind === 'locked' ? '#8A4A0B' : '#3A3B40'}
        />
      </span>
      <H className="jt-state__title">{title}</H>
      {children ? <div className="jt-state__copy">{children}</div> : null}
      {actions ? <div className="jt-state__actions">{actions}</div> : null}
    </section>
  );
}

/** Round 40px glass icon button (`glassRound`), 44px on phone. */
export function RoundButton({
  label,
  icon,
  onClick,
  disabled,
  size = 15,
}: {
  label: string;
  icon: string;
  onClick: () => void;
  disabled?: boolean;
  size?: number;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      className="jt-round"
      onClick={onClick}
      disabled={disabled}
    >
      <Icon d={icon} size={size} strokeWidth={2.2} />
    </button>
  );
}
