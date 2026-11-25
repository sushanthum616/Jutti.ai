import {
  useRef,
  type CSSProperties,
  type KeyboardEvent,
  type ReactNode,
} from 'react';
import '../styles';
import './segmented.css';
import { cx } from './cx';

export interface SegmentOption<T extends string> {
  value: T;
  label: ReactNode;
}

export type SegmentedTone = 'light' | 'dark' | 'cc';

export interface SegmentedControlProps<T extends string> {
  /** Accessible name of the group, e.g. "Log in or sign up". */
  label: string;
  options: ReadonlyArray<SegmentOption<T>>;
  value: T;
  onChange: (value: T) => void;
  /** light = on daylight glass, dark = on the black slab, cc = on Control Center glass. */
  tone?: SegmentedTone;
  /** md = Auth (44px), sm = dashboard (34px, 44px hit area). */
  size?: 'sm' | 'md';
  /** Stretch to the container width (Auth form). */
  fullWidth?: boolean;
  className?: string;
}

const NEXT_KEYS = new Set(['ArrowRight', 'ArrowDown']);
const PREV_KEYS = new Set(['ArrowLeft', 'ArrowUp']);

/** Index the arrow/Home/End key moves to, or null for any other key. */
function targetIndex(
  key: string,
  current: number,
  count: number,
): number | null {
  if (NEXT_KEYS.has(key)) return (current + 1) % count;
  if (PREV_KEYS.has(key)) return (current - 1 + count) % count;
  if (key === 'Home') return 0;
  if (key === 'End') return count - 1;
  return null;
}

/**
 * Radio-group semantics (one tab stop, arrows move and select), which is what a
 * segmented control is to assistive tech.
 */
export function SegmentedControl<T extends string>({
  label,
  options,
  value,
  onChange,
  tone = 'light',
  size = 'md',
  fullWidth = false,
  className,
}: SegmentedControlProps<T>) {
  const refs = useRef<Array<HTMLButtonElement | null>>([]);
  const selected = Math.max(
    0,
    options.findIndex((option) => option.value === value),
  );

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    const next = targetIndex(event.key, selected, options.length);
    if (next === null) return;
    event.preventDefault();
    onChange(options[next].value);
    refs.current[next]?.focus();
  }

  const geometry = {
    '--jt-seg-n': options.length,
    '--jt-seg-i': selected,
  } as CSSProperties;

  return (
    <div
      role="radiogroup"
      aria-label={label}
      className={cx(
        'jt-seg',
        `jt-seg--${tone}`,
        `jt-seg--${size}`,
        fullWidth && 'jt-seg--full',
        className,
      )}
      style={geometry}
    >
      <span className="jt-seg__indicator" aria-hidden="true" />
      {options.map((option, index) => (
        <button
          key={option.value}
          ref={(node) => {
            refs.current[index] = node;
          }}
          type="button"
          role="radio"
          aria-checked={index === selected}
          tabIndex={index === selected ? 0 : -1}
          className="jt-seg__option"
          onClick={() => onChange(option.value)}
          onKeyDown={handleKeyDown}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
