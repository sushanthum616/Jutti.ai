import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {
  Input,
  NavRail,
  SegmentedControl,
  type NavRailItem,
} from '../src/jutti';

const MODES = [
  { value: 'login', label: 'Log in' },
  { value: 'signup', label: 'Sign up' },
] as const;
type Mode = (typeof MODES)[number]['value'];

const LOCATIONS = [
  { value: '1', label: 'Just one' },
  { value: '2-5', label: '2 to 5' },
  { value: '6+', label: '6 or more' },
] as const;

function ControlledModes({ onChange }: { onChange?: (mode: Mode) => void }) {
  const [mode, setMode] = useState<Mode>('login');
  return (
    <SegmentedControl
      label="Log in or sign up"
      tone="cc"
      options={MODES}
      value={mode}
      onChange={(next) => {
        setMode(next);
        onChange?.(next);
      }}
    />
  );
}

describe('SegmentedControl', () => {
  it('exposes a named radiogroup with the selected option checked', () => {
    render(<ControlledModes />);
    expect(
      screen.getByRole('radiogroup', { name: 'Log in or sign up' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'Log in' })).toHaveAttribute(
      'aria-checked',
      'true',
    );
    expect(screen.getByRole('radio', { name: 'Sign up' })).toHaveAttribute(
      'aria-checked',
      'false',
    );
  });

  it('has a single tab stop on the selected option', () => {
    render(<ControlledModes />);
    expect(screen.getByRole('radio', { name: 'Log in' })).toHaveAttribute(
      'tabindex',
      '0',
    );
    expect(screen.getByRole('radio', { name: 'Sign up' })).toHaveAttribute(
      'tabindex',
      '-1',
    );
  });

  it('calls onChange on click and slides the indicator', async () => {
    const onChange = vi.fn();
    const { container } = render(<ControlledModes onChange={onChange} />);
    await userEvent.click(screen.getByRole('radio', { name: 'Sign up' }));
    expect(onChange).toHaveBeenCalledWith('signup');
    expect(screen.getByRole('radio', { name: 'Sign up' })).toHaveAttribute(
      'aria-checked',
      'true',
    );
    const group = container.querySelector('.jt-seg') as HTMLElement;
    expect(group.style.getPropertyValue('--jt-seg-i')).toBe('1');
    expect(group.style.getPropertyValue('--jt-seg-n')).toBe('2');
  });

  it('moves selection and focus with arrow keys, wrapping around', async () => {
    const onChange = vi.fn();
    render(<ControlledModes onChange={onChange} />);
    const login = screen.getByRole('radio', { name: 'Log in' });
    login.focus();
    await userEvent.keyboard('{ArrowRight}');
    const signup = screen.getByRole('radio', { name: 'Sign up' });
    expect(onChange).toHaveBeenLastCalledWith('signup');
    expect(signup).toHaveFocus();
    await userEvent.keyboard('{ArrowRight}');
    expect(onChange).toHaveBeenLastCalledWith('login');
    expect(login).toHaveFocus();
    await userEvent.keyboard('{ArrowLeft}');
    expect(onChange).toHaveBeenLastCalledWith('signup');
  });

  it('supports Home and End and ignores other keys', () => {
    const onChange = vi.fn();
    render(
      <SegmentedControl
        label="Locations"
        options={LOCATIONS}
        value="2-5"
        onChange={onChange}
      />,
    );
    const middle = screen.getByRole('radio', { name: '2 to 5' });
    fireEvent.keyDown(middle, { key: 'End' });
    expect(onChange).toHaveBeenLastCalledWith('6+');
    fireEvent.keyDown(middle, { key: 'Home' });
    expect(onChange).toHaveBeenLastCalledWith('1');
    fireEvent.keyDown(middle, { key: 'a' });
    expect(onChange).toHaveBeenCalledTimes(2);
  });
});

describe('Input', () => {
  it('associates the label, hint and input', () => {
    render(<Input label="Email" hint="We never share it." type="email" />);
    const input = screen.getByLabelText('Email');
    expect(input).toHaveAttribute('type', 'email');
    expect(input).toHaveAccessibleDescription('We never share it.');
    expect(input).toHaveClass('jt-input', 'jt-input--light');
  });

  it('keeps a hidden label available to screen readers', () => {
    render(<Input label="Search or ask JUTTI.AI" hideLabel type="search" />);
    expect(
      screen.getByRole('searchbox', { name: 'Search or ask JUTTI.AI' }),
    ).toBeInTheDocument();
    expect(screen.getByText('Search or ask JUTTI.AI')).toHaveClass(
      'jt-sr-only',
    );
  });

  it('toggles password visibility with an accessible eye button (cc variant)', async () => {
    render(<Input label="Password" variant="cc" type="password" revealable />);
    const input = screen.getByLabelText('Password');
    expect(input).toHaveAttribute('type', 'password');
    expect(input).toHaveClass('jt-input--cc', 'jt-input--with-toggle');
    const toggle = screen.getByRole('button', { name: 'Show password' });
    expect(toggle).toHaveAttribute('aria-pressed', 'false');
    await userEvent.click(toggle);
    expect(input).toHaveAttribute('type', 'text');
    expect(
      screen.getByRole('button', { name: 'Hide password' }),
    ).toHaveAttribute('aria-pressed', 'true');
  });

  it('does not add the eye button to non-password fields', () => {
    render(<Input label="Name" revealable />);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });
});

const ITEMS: ReadonlyArray<NavRailItem> = [
  { label: 'Home', href: '#home', icon: 'M3 11l9-7', active: true },
  { label: 'Shortages', href: '#shortages', icon: 'M6 16V11', badge: 3 },
  { label: 'Orders', href: '#orders', icon: 'M3 4h2' },
];

describe('NavRail', () => {
  it('renders links with the active page marked', () => {
    render(<NavRail items={ITEMS} />);
    expect(screen.getByRole('link', { name: 'Home' })).toHaveAttribute(
      'aria-current',
      'page',
    );
    expect(screen.getByRole('link', { name: 'Orders' })).not.toHaveAttribute(
      'aria-current',
    );
    expect(
      screen.getByRole('link', { name: 'Shortages, 3 new' }),
    ).toHaveAttribute('href', '#shortages');
  });

  it('shows the liquid-glass pill on hover/focus and hides it on leave', () => {
    const { container } = render(<NavRail items={ITEMS} />);
    const pill = container.querySelector('.jt-nav__pill') as HTMLElement;
    expect(pill).toHaveAttribute('aria-hidden', 'true');
    expect(pill).not.toHaveClass('jt-nav__pill--on');
    fireEvent.mouseEnter(screen.getByRole('link', { name: 'Orders' }));
    expect(pill).toHaveClass('jt-nav__pill--on');
    fireEvent.mouseLeave(container.querySelector('.jt-nav') as HTMLElement);
    expect(pill).not.toHaveClass('jt-nav__pill--on');
    fireEvent.focus(screen.getByRole('link', { name: 'Home' }));
    expect(pill).toHaveClass('jt-nav__pill--on');
  });
});
