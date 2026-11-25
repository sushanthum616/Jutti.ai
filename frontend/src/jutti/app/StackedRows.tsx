import type { ReactNode } from 'react';
import '../styles';
import './layout.css';
import './stacked.css';
import { cx } from '../components/cx';

/**
 * "Table on desktop / stacked rows on phone". Render BOTH from the same data:
 *   <div className="jt-only-desk jt-table-wrap"><table className="jt-table">…</table></div>
 *   <StackedList label="Locations this week">{rows.map(r => <StackedRow key=…>…</StackedRow>)}</StackedList>
 * CSS shows exactly one of them (layout.css), so screen readers only meet one copy.
 */
export function StackedList({
  label,
  className,
  children,
}: {
  label: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div
      role="list"
      aria-label={label}
      className={cx('jt-stack jt-only-phone', className)}
    >
      {children}
    </div>
  );
}

/** One phone row: min-height 64, hairline on top (DaylightGlass locations listitem). */
export function StackedRow({
  className,
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  return (
    <div role="listitem" className={cx('jt-stack__row', className)}>
      {children}
    </div>
  );
}
