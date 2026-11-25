import {
  useId,
  useState,
  type ComponentPropsWithRef,
  type ReactNode,
} from 'react';
import '../styles';
import './input.css';
import { cx } from './cx';

export type InputVariant = 'light' | 'cc';

export interface InputProps extends Omit<
  ComponentPropsWithRef<'input'>,
  'size'
> {
  /** Visible (or screen-reader) label. Always required for accessibility. */
  label: ReactNode;
  /** Visually hide the label (the design does this for the header search). */
  hideLabel?: boolean;
  /** light = glass pill on the daylight canvas, cc = field on dark Control Center glass. */
  variant?: InputVariant;
  hint?: ReactNode;
  /** For type="password": adds the Auth show/hide eye button. */
  revealable?: boolean;
}

const EYE_OPEN =
  'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z';
const EYE_OFF =
  'M3 3l18 18M10.6 5.1A9.8 9.8 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4M6.6 6.6C3.8 8.4 2 12 2 12s3.6 7 10 7a9.6 9.6 0 0 0 5.4-1.6M9.9 9.9a3 3 0 0 0 4.2 4.2';

export function Input({
  label,
  hideLabel = false,
  variant = 'light',
  hint,
  revealable = false,
  id,
  type = 'text',
  className,
  ...rest
}: InputProps) {
  const autoId = useId();
  const inputId = id ?? `jt-input-${autoId}`;
  const hintId = hint ? `${inputId}-hint` : undefined;
  const [shown, setShown] = useState(false);
  const hasToggle = revealable && type === 'password';
  const effectiveType = hasToggle && shown ? 'text' : type;

  return (
    <div className={cx('jt-field', `jt-field--${variant}`, className)}>
      <label
        htmlFor={inputId}
        className={hideLabel ? 'jt-sr-only' : 'jt-field__label'}
      >
        {label}
      </label>
      <span className="jt-field__control">
        <input
          id={inputId}
          type={effectiveType}
          aria-describedby={hintId}
          className={cx(
            'jt-input',
            `jt-input--${variant}`,
            hasToggle && 'jt-input--with-toggle',
          )}
          {...rest}
        />
        {hasToggle && (
          <button
            type="button"
            className="jt-field__toggle"
            aria-label={shown ? 'Hide password' : 'Show password'}
            aria-pressed={shown}
            onClick={() => setShown((value) => !value)}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
              <path
                d={shown ? EYE_OFF : EYE_OPEN}
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>
        )}
      </span>
      {hint && (
        <span id={hintId} className="jt-field__hint">
          {hint}
        </span>
      )}
    </div>
  );
}
