import type { ReactNode } from 'react';
import '../styles';
import './chip.css';
import { cx } from './cx';

export type ChipTone = 'good' | 'bad' | 'warn' | 'info';

export interface StatusChipProps {
  tone: ChipTone;
  /** sm = alert severity (11px), md = KPI delta (12px). */
  size?: 'sm' | 'md';
  children: ReactNode;
  className?: string;
}

/** Severity / delta pill. Colour is never the only signal: the text carries the meaning. */
export function StatusChip({
  tone,
  size = 'sm',
  children,
  className,
}: StatusChipProps) {
  return (
    <span
      className={cx(
        'jt-chip',
        'jt-chip--status',
        `jt-chip--${tone}`,
        `jt-chip--${size}`,
        className,
      )}
    >
      {children}
    </span>
  );
}

export interface SourceChipProps {
  /** pill = KPI card source ("POS", "QB"); tag = evidence ("Invoices · QuickBooks"). */
  kind?: 'pill' | 'tag';
  children: ReactNode;
  className?: string;
}

/** Where a number came from (POS, QuickBooks). */
export function SourceChip({
  kind = 'pill',
  children,
  className,
}: SourceChipProps) {
  return (
    <span
      className={cx(
        'jt-chip',
        kind === 'pill' ? 'jt-chip--source' : 'jt-chip--evidence',
        className,
      )}
    >
      {children}
    </span>
  );
}

export interface SyncChipProps {
  children: ReactNode;
  className?: string;
}

/** Live connection status with the green dot. */
export function SyncChip({ children, className }: SyncChipProps) {
  return (
    <span className={cx('jt-chip', 'jt-chip--sync', className)}>
      <span className="jt-chip__dot" aria-hidden="true" />
      {children}
    </span>
  );
}
