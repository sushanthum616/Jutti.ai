import type { ButtonHTMLAttributes, ReactNode } from 'react';
import '../styles';
import './layout.css';
import './header.css';
import { cx } from '../components/cx';
import { Icon } from './Icon';
import { ICONS } from './nav';

export interface PageHeaderProps {
  /** Left cluster: location segmented control, date picker, sync chip… */
  left?: ReactNode;
  /** Right cluster (pushed right): search, bell, primary action. */
  right?: ReactNode;
  className?: string;
}

/**
 * Desktop frosted header bar (DaylightGlass `<header class="mg jt-only-desk">`).
 * Hidden at <= 600px: pair it with <PhoneHeader>.
 */
export function PageHeader({ left, right, className }: PageHeaderProps) {
  return (
    <header className={cx('jt-page-header mg jt-only-desk', className)}>
      {left}
      {right ? <div className="jt-page-header__right">{right}</div> : null}
    </header>
  );
}

export interface PhoneHeaderProps {
  /** Page name in Space Grotesk 20px ("Home", "Inventory"). */
  title: ReactNode;
  /** Round 44px glass actions on the right (use <PhoneHeaderButton>). */
  actions?: ReactNode;
  className?: string;
}

/** Compact phone header: J. tile, page title, round actions. Hidden above 600px. */
export function PhoneHeader({ title, actions, className }: PhoneHeaderProps) {
  return (
    <header className={cx('jt-phone-header mg jt-only-phone', className)}>
      <span aria-hidden="true" className="jt-phone-header__logo">
        <Icon d={ICONS.logo} size={18} strokeWidth={2.8} color="#F3C969" />
      </span>
      <span className="jt-phone-header__title">{title}</span>
      {actions}
    </header>
  );
}

export interface PhoneHeaderButtonProps extends Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  'aria-label'
> {
  /** Required accessible name. */
  label: string;
  /** Red unread dot (notifications). */
  dot?: boolean;
  children: ReactNode;
}

/** 44px round glass button for PhoneHeader actions (design `roundGlass`). */
export function PhoneHeaderButton({
  label,
  dot = false,
  className,
  children,
  type = 'button',
  ...rest
}: PhoneHeaderButtonProps) {
  return (
    <button
      type={type}
      aria-label={label}
      className={cx('jt-round-glass', className)}
      {...rest}
    >
      {children}
      {dot && <span aria-hidden="true" className="jt-round-glass__dot" />}
    </button>
  );
}

export interface PillRowProps {
  /** Accessible group name ("Location", "Status"). */
  label: string;
  children: ReactNode;
  className?: string;
}

/** Horizontally scrolling pill row that bleeds to the screen edges (phone). */
export function PillRow({ label, children, className }: PillRowProps) {
  return (
    <div
      role="group"
      aria-label={label}
      // The row scrolls sideways on phones; a tab stop lets keyboard users scroll it
      // even when it holds only status chips (axe: scrollable-region-focusable).
      tabIndex={0}
      className={cx('jt-pill-row', className)}
    >
      {children}
    </div>
  );
}

export interface PillProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  /** Selected = glossy black; otherwise white glass. Sets aria-pressed. */
  pressed?: boolean;
  children: ReactNode;
}

/** A pill inside PillRow (Inventory `chip(on)`). 44px tall. */
export function Pill({
  pressed = false,
  className,
  children,
  type = 'button',
  ...rest
}: PillProps) {
  return (
    <button
      type={type}
      aria-pressed={pressed}
      className={cx('jt-pill', pressed && 'jt-pill--on', className)}
      {...rest}
    >
      {children}
    </button>
  );
}
