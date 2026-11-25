import type {
  ButtonHTMLAttributes,
  CSSProperties,
  ElementType,
  ReactNode,
} from 'react';
import '../styles';
import './layout.css';
import './cards.css';
import { cx } from '../components/cx';
import { SourceChip, type ChipTone } from '../components/Chip';

const enterDelay = (delay?: number): CSSProperties | undefined =>
  delay === undefined
    ? undefined
    : ({ '--jt-enter-delay': `${delay}s` } as CSSProperties);

/* ------------------------------------------------------------------ Panel */

export interface PanelProps {
  /** Section heading (Space Grotesk 22px). Omit for a bare card. */
  title?: ReactNode;
  /** Small text or controls on the right of the title row. */
  actions?: ReactNode;
  /** Accessible name when there is no visible title (or to override it). */
  ariaLabel?: string;
  /** Element: section (default), div, aside, article. */
  as?: ElementType;
  /** Heading level for the title (default 2). */
  headingLevel?: 2 | 3;
  /** Frost-card entrance delay in seconds (design staggers .55s–.8s). */
  delay?: number;
  className?: string;
  children?: ReactNode;
}

/** Frosted content card (design `CARD`, radius 34, padding 20, gap 12). */
export function Panel({
  title,
  actions,
  ariaLabel,
  as: Tag = 'section',
  headingLevel = 2,
  delay,
  className,
  children,
}: PanelProps) {
  const H = headingLevel === 3 ? 'h3' : 'h2';
  return (
    <Tag
      className={cx('jt-panel mg', className)}
      aria-label={ariaLabel}
      style={enterDelay(delay)}
    >
      {title || actions ? (
        <div className="jt-panel__head">
          {title ? <H className="jt-panel__title">{title}</H> : <span />}
          {actions ? <div className="jt-panel__actions">{actions}</div> : null}
        </div>
      ) : null}
      {children}
    </Tag>
  );
}

/* ---------------------------------------------------------------- KpiTile */

export interface KpiTileProps {
  label: string;
  value: ReactNode;
  /** Source pill: "POS", "QB", "POS+QB". */
  source?: string;
  /** Delta pill text ("+6.2%", "−0.6 pts"). */
  delta?: ReactNode;
  /** good / bad / warn / info: colours the delta pill and sparkline. */
  tone?: ChipTone;
  /** Sparkline path on a 72x22 viewBox ("M2 18 L13 16 …"). */
  spark?: string;
  /** Entrance delay in seconds (design: .35 + i * .06). */
  delay?: number;
  /** Extra line under the value (e.g. "of 42 ingredients"). */
  note?: ReactNode;
  className?: string;
}

/** KPI card (DaylightGlass `kpis`). Lay several out in <KpiGrid>. */
export function KpiTile({
  label,
  value,
  source,
  delta,
  tone = 'info',
  spark,
  delay,
  note,
  className,
}: KpiTileProps) {
  return (
    <div
      className={cx('jt-kpi mg', `jt-kpi--${tone}`, className)}
      style={enterDelay(delay)}
    >
      <div className="jt-kpi__top">
        <span className="jt-kpi__label">{label}</span>
        {source ? <span className="jt-kpi__source">{source}</span> : null}
      </div>
      <div className="jt-kpi__value">{value}</div>
      {note ? <div className="jt-kpi__note">{note}</div> : null}
      {delta || spark ? (
        <div className="jt-kpi__bottom">
          {delta ? <span className="jt-kpi__delta">{delta}</span> : <span />}
          {spark ? (
            <svg width="64" height="20" viewBox="0 0 72 22" aria-hidden="true">
              <path
                className="jt-kpi__spark"
                d={spark}
                fill="none"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                style={enterDelay(
                  delay === undefined ? undefined : delay + 0.35,
                )}
              />
            </svg>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/** Auto-fit grid of KpiTiles (minmax 160px; on phone an odd last tile spans the row). */
export function KpiGrid({
  ariaLabel = 'Key numbers',
  className,
  children,
}: {
  ariaLabel?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section className={cx('jt-kpis', className)} aria-label={ariaLabel}>
      {children}
    </section>
  );
}

/* ----------------------------------------------------------- BriefingSlab */

export interface BriefingSlabProps {
  /** Accessible name of the section ("Morning briefing"). */
  ariaLabel: string;
  /** Top row, left: e.g. a dark segmented control. */
  controls?: ReactNode;
  /** Top row, right: the eyebrow ("Morning briefing · 6:02 AM"); gets the J. mark. */
  eyebrow?: ReactNode;
  /** Headline (h1 by default). Wrap the highlight in <SlabHighlight>. */
  title: ReactNode;
  headingLevel?: 1 | 2;
  body?: ReactNode;
  /** Right column buttons: use <Button variant="white" size="lg"> and <SlabButton>. */
  actions?: ReactNode;
  /** Play the one-time light sheen across the slab. */
  sheen?: boolean;
  className?: string;
}

/** Glossy black slab (design `SLAB`): headline, body, actions. */
export function BriefingSlab({
  ariaLabel,
  controls,
  eyebrow,
  title,
  headingLevel = 1,
  body,
  actions,
  sheen = true,
  className,
}: BriefingSlabProps) {
  const H = headingLevel === 2 ? 'h2' : 'h1';
  return (
    <section
      className={cx('jt-slab mg-smoke jt-cc', className)}
      aria-label={ariaLabel}
    >
      {sheen ? (
        <span className="jt-slab__sheen mg-motion" aria-hidden="true" />
      ) : null}
      <div className="jt-slab__main">
        {controls || eyebrow ? (
          <div className="jt-slab__top">
            {controls ?? <span />}
            {eyebrow ? (
              <span className="jt-slab__eyebrow">
                <svg
                  width="14"
                  height="14"
                  viewBox="0 0 24 24"
                  aria-hidden="true"
                >
                  <path
                    d="M14 4v10.5a4.5 4.5 0 0 1-9 0M19 17.6a.6.6 0 1 0 0 1.2a.6.6 0 1 0 0-1.2"
                    fill="none"
                    stroke="#F3C969"
                    strokeWidth="2.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
                {eyebrow}
              </span>
            ) : null}
          </div>
        ) : null}
        <H className="jt-slab__title">{title}</H>
        {body ? <p className="jt-slab__body">{body}</p> : null}
      </div>
      {actions ? <div className="jt-slab__actions">{actions}</div> : null}
    </section>
  );
}

/** Gold highlight inside a slab headline ("drifting up."). */
export function SlabHighlight({ children }: { children: ReactNode }) {
  return <span className="jt-slab__hl">{children}</span>;
}

/** Frosted secondary button on dark glass (design `frostBtn`). Renders a <button>. */
export function SlabButton({
  className,
  type = 'button',
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type={type} className={cx('jt-frost-btn', className)} {...rest} />
  );
}

/* ----------------------------------------------------- RecommendationCard */

export interface RecommendationAction {
  label: string;
  onClick: () => void;
  disabled?: boolean;
}

export interface RecommendationCardProps {
  /** Eyebrow, e.g. "Recommendation · Analyst" (amber caps). */
  eyebrow: ReactNode;
  /** Green impact tag on the right ("saves ~$410/wk"). Leave out when unknown. */
  impact?: ReactNode;
  title: ReactNode;
  /** Body text and/or comparison bars. */
  children?: ReactNode;
  /** Evidence tags ("Invoices · QuickBooks"). */
  sources?: ReadonlyArray<string>;
  /** Glossy black primary ("Approve", "Save insight"). */
  primary?: RecommendationAction;
  /** White secondary ("Ask more", "Modify"). */
  secondary?: RecommendationAction;
  /** Plain text dismiss ("Dismiss"). */
  dismiss?: RecommendationAction;
  className?: string;
}

/** Agent recommendation card (DaylightGlass aside: white glass, radius 20). */
export function RecommendationCard({
  eyebrow,
  impact,
  title,
  children,
  sources,
  primary,
  secondary,
  dismiss,
  className,
}: RecommendationCardProps) {
  const hasActions = primary || secondary || dismiss;
  return (
    <article className={cx('jt-rec', className)}>
      <div className="jt-rec__top">
        <span className="jt-rec__eyebrow">{eyebrow}</span>
        {impact ? <span className="jt-rec__impact">{impact}</span> : null}
      </div>
      <h3 className="jt-rec__title">{title}</h3>
      {children ? <div className="jt-rec__body">{children}</div> : null}
      {sources && sources.length > 0 ? (
        <div className="jt-rec__sources">
          {sources.map((s) => (
            <SourceChip key={s} kind="tag">
              {s}
            </SourceChip>
          ))}
        </div>
      ) : null}
      {hasActions ? (
        <div className="jt-rec__actions">
          {primary ? (
            <button
              type="button"
              className="jt-rec__btn jt-rec__btn--primary"
              onClick={primary.onClick}
              disabled={primary.disabled}
            >
              {primary.label}
            </button>
          ) : null}
          {secondary ? (
            <button
              type="button"
              className="jt-rec__btn jt-rec__btn--secondary"
              onClick={secondary.onClick}
              disabled={secondary.disabled}
            >
              {secondary.label}
            </button>
          ) : null}
          {dismiss ? (
            <button
              type="button"
              className="jt-rec__btn jt-rec__btn--dismiss"
              onClick={dismiss.onClick}
              disabled={dismiss.disabled}
            >
              {dismiss.label}
            </button>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}
