import type { ReactNode } from 'react';
import '../styles';
import './feedback.css';
import { cx } from './cx';

export type ToastTone = 'success' | 'error' | 'info';

const ICON: Record<ToastTone, { d: string; stroke: string }> = {
  success: { d: 'M5 12.5l4.5 4.5L19 7', stroke: '#FFFFFF' },
  error: { d: 'M12 7v6M12 17v.01', stroke: '#FFFFFF' },
  info: {
    d: 'M14 4v10.5a4.5 4.5 0 0 1-9 0M19 17.6a.6.6 0 1 0 0 1.2a.6.6 0 1 0 0-1.2',
    stroke: '#111114',
  },
};

export interface ToastProps {
  tone?: ToastTone;
  children: ReactNode;
  className?: string;
}

/** Glossy pill notification. Errors interrupt (role=alert); others are polite status. */
export function Toast({ tone = 'success', children, className }: ToastProps) {
  const icon = ICON[tone];
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      aria-live={tone === 'error' ? 'assertive' : 'polite'}
      className={cx('jt-toast', className)}
    >
      <span
        className={cx('jt-toast__icon', `jt-toast__icon--${tone}`)}
        aria-hidden="true"
      >
        <svg width="13" height="13" viewBox="0 0 24 24" aria-hidden="true">
          <path
            d={icon.d}
            fill="none"
            stroke={icon.stroke}
            strokeWidth="2.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </span>
      <span className="jt-toast__text">{children}</span>
    </div>
  );
}
