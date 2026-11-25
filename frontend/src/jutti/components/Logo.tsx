import '../styles';
import './logo.css';
import { cx } from './cx';

/** The "J." mark, verbatim from the design. */
export const LOGO_PATH =
  'M14 4v10.5a4.5 4.5 0 0 1-9 0M19 17.6a.6.6 0 1 0 0 1.2a.6.6 0 1 0 0-1.2';

export type LogoSize = 'sm' | 'md' | 'lg';

/** Per-size tile geometry from the design: icon size and stroke width. */
const MARK: Record<LogoSize, { icon: number; stroke: number }> = {
  sm: { icon: 12, stroke: 3 },
  md: { icon: 18, stroke: 2.8 },
  lg: { icon: 44, stroke: 2.6 },
};

export interface LogoProps {
  size?: LogoSize;
  /** Show the "JUTTI.AI" wordmark next to the tile. */
  wordmark?: boolean;
  /** Auth hero entrance: tile pops in, the J. stroke draws itself. */
  animated?: boolean;
  className?: string;
}

export function Logo({
  size = 'md',
  wordmark = false,
  animated = false,
  className,
}: LogoProps) {
  const { icon, stroke } = MARK[size];
  return (
    <span
      className={cx('jt-logo', className)}
      role={wordmark ? undefined : 'img'}
      aria-label={wordmark ? undefined : 'JUTTI.AI'}
    >
      <span
        className={cx(
          'jt-logo__tile',
          `jt-logo__tile--${size}`,
          animated && 'jt-logo__tile--animated',
        )}
        aria-hidden="true"
      >
        <svg width={icon} height={icon} viewBox="0 0 24 24" aria-hidden="true">
          <path
            d={LOGO_PATH}
            pathLength={animated ? 1 : undefined}
            className={animated ? 'jt-logo__path--animated' : undefined}
            fill="none"
            stroke="#F3C969"
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </span>
      {wordmark && <span className="jt-logo__word">JUTTI.AI</span>}
    </span>
  );
}
