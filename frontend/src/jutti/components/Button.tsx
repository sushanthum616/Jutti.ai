import type { ButtonHTMLAttributes, ReactNode } from 'react';
import '../styles';
import './button.css';
import { cx } from './cx';

export type ButtonVariant = 'primary' | 'glass' | 'white';
export type ButtonSize = 'sm' | 'md' | 'lg';

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  /** sm 36px, md 40px, lg 46px (all keep a 44px hit area). */
  size?: ButtonSize;
  /** Landing-page light sweep across the pill (hidden under reduced motion). */
  sheen?: boolean;
  /** Optional leading icon (decorative; give the button a text label). */
  icon?: ReactNode;
}

export function Button({
  variant = 'primary',
  size = 'md',
  sheen = false,
  icon,
  type = 'button',
  className,
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={cx(
        'jt-btn',
        `jt-btn--${variant}`,
        `jt-btn--${size}`,
        className,
      )}
      {...rest}
    >
      {sheen && (
        <span className="jt-btn__clip" aria-hidden="true">
          <span className="jt-btn__sheen mg-motion" />
        </span>
      )}
      <span className="jt-btn__label">
        {icon}
        {children}
      </span>
    </button>
  );
}

export type IconButtonVariant = 'glass' | 'primary';

export interface IconButtonProps extends Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  'aria-label'
> {
  /** Required: icon-only buttons need an accessible name. */
  label: string;
  variant?: IconButtonVariant;
  /** md 44px (bell), sm 40px (glassRound / send, with a 44px hit area). */
  size?: 'sm' | 'md';
  /** Unread dot (notifications bell). */
  dot?: boolean;
  children: ReactNode;
}

export function IconButton({
  label,
  variant = 'glass',
  size = 'md',
  dot = false,
  type = 'button',
  className,
  children,
  ...rest
}: IconButtonProps) {
  return (
    <button
      type={type}
      aria-label={label}
      className={cx(
        'jt-icon-btn',
        `jt-icon-btn--${variant}`,
        `jt-icon-btn--${size}`,
        className,
      )}
      {...rest}
    >
      {children}
      {dot && <span className="jt-icon-btn__dot" aria-hidden="true" />}
    </button>
  );
}
