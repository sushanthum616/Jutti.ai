import '../styles';
import './feedback.css';
import { cx } from './cx';

export interface ThinkingDotsProps {
  /** Announced to screen readers and shown next to the dots unless `hideLabel`. */
  label?: string;
  hideLabel?: boolean;
  className?: string;
}

/** Relay of the agent's specialist roles: Orchestrator (gold), Inventory (sage), Analyst (amber). */
export function ThinkingDots({
  label = 'JUTTI.AI is thinking…',
  hideLabel = false,
  className,
}: ThinkingDotsProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-label={label}
      className={cx('jt-thinking', className)}
    >
      <span className="jt-thinking__dots" aria-hidden="true">
        <span className="jt-thinking__dot jt-thinking__dot--gold" />
        <span className="jt-thinking__dot jt-thinking__dot--sage" />
        <span className="jt-thinking__dot jt-thinking__dot--amber" />
      </span>
      {!hideLabel && <span aria-hidden="true">{label}</span>}
    </div>
  );
}
