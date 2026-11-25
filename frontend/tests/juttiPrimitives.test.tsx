import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import {
  Button,
  GlassPanel,
  IconButton,
  JuttiRoot,
  Logo,
  LOGO_PATH,
  SourceChip,
  StatusChip,
  SyncChip,
  ThinkingDots,
  Toast,
} from '../src/jutti';

describe('JuttiRoot', () => {
  it('renders the isolation wrapper, with the canvas only when asked', () => {
    // Arrange / Act
    const { container, rerender } = render(<JuttiRoot>content</JuttiRoot>);
    // Assert
    expect(container.firstChild).toHaveClass('jt-root');
    expect(container.firstChild).not.toHaveClass('jt-canvas');
    rerender(<JuttiRoot canvas>content</JuttiRoot>);
    expect(container.firstChild).toHaveClass('jt-root', 'jt-canvas');
  });
});

describe('Logo', () => {
  it('draws the exact J. path from the design in gold', () => {
    const { container } = render(<Logo />);
    const path = container.querySelector('path');
    expect(LOGO_PATH).toBe(
      'M14 4v10.5a4.5 4.5 0 0 1-9 0M19 17.6a.6.6 0 1 0 0 1.2a.6.6 0 1 0 0-1.2',
    );
    expect(path).toHaveAttribute('d', LOGO_PATH);
    expect(path).toHaveAttribute('stroke', '#F3C969');
    expect(path).toHaveAttribute('stroke-width', '2.8');
  });

  it('is an image named JUTTI.AI without a wordmark', () => {
    render(<Logo />);
    expect(screen.getByRole('img', { name: 'JUTTI.AI' })).toBeInTheDocument();
  });

  it('shows the wordmark as text and hides the tile from assistive tech', () => {
    render(<Logo wordmark />);
    expect(screen.getByText('JUTTI.AI')).toBeInTheDocument();
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });

  it('uses the Auth draw animation on the large animated logo', () => {
    const { container } = render(<Logo size="lg" animated />);
    const path = container.querySelector('path');
    expect(path).toHaveAttribute('pathLength', '1');
    expect(path).toHaveClass('jt-logo__path--animated');
    expect(container.querySelector('svg')).toHaveAttribute('width', '44');
  });
});

describe('GlassPanel', () => {
  it.each([
    ['frost', 'mg'],
    ['tile', 'mg'],
    ['menu', 'mg'],
    ['thick', 'mg'],
    ['smoke', 'mg-smoke'],
  ] as const)(
    '%s carries its recipe class and the design fallback hook',
    (variant, hook) => {
      render(<GlassPanel variant={variant}>panel</GlassPanel>);
      expect(screen.getByText('panel')).toHaveClass(
        'jt-glass',
        `jt-glass--${variant}`,
        hook,
      );
    },
  );

  it('marks smoked glass as Control Center so focus rings turn white', () => {
    render(<GlassPanel variant="smoke">cc</GlassPanel>);
    expect(screen.getByText('cc')).toHaveClass('jt-cc');
  });

  it('renders the requested landmark element and entrance delay', () => {
    render(
      <GlassPanel as="nav" aria-label="Main" enter="panel" enterDelay={0.3}>
        links
      </GlassPanel>,
    );
    const nav = screen.getByRole('navigation', { name: 'Main' });
    expect(nav).toHaveClass('jt-glass--enter-panel');
    expect(nav.style.getPropertyValue('--jt-enter-delay')).toBe('0.3s');
  });
});

describe('Button', () => {
  it('defaults to a primary md button of type button', () => {
    render(<Button>Save insight</Button>);
    const button = screen.getByRole('button', { name: 'Save insight' });
    expect(button).toHaveAttribute('type', 'button');
    expect(button).toHaveClass('jt-btn', 'jt-btn--primary', 'jt-btn--md');
  });

  it('is disabled and does not fire clicks when disabled', () => {
    let clicks = 0;
    render(
      <Button disabled onClick={() => (clicks += 1)}>
        Disabled
      </Button>,
    );
    const button = screen.getByRole('button', { name: 'Disabled' });
    expect(button).toBeDisabled();
    button.click();
    expect(clicks).toBe(0);
  });

  it('renders the decorative sheen only when asked, hidden from assistive tech', () => {
    const { container } = render(<Button sheen>Start free</Button>);
    const clip = container.querySelector('.jt-btn__clip');
    expect(clip).toHaveAttribute('aria-hidden', 'true');
    expect(container.querySelector('.jt-btn__sheen')).toHaveClass('mg-motion');
    expect(
      screen.getByRole('button', { name: 'Start free' }),
    ).toBeInTheDocument();
  });

  it('gives icon buttons an accessible name and an unread dot', () => {
    const { container } = render(
      <IconButton label="Notifications, 3 unread" dot>
        <svg />
      </IconButton>,
    );
    expect(
      screen.getByRole('button', { name: 'Notifications, 3 unread' }),
    ).toHaveClass('jt-icon-btn--md');
    expect(container.querySelector('.jt-icon-btn__dot')).toHaveAttribute(
      'aria-hidden',
      'true',
    );
  });
});

describe('ThinkingDots', () => {
  it('announces an accessible status with three agent dots', () => {
    const { container } = render(<ThinkingDots />);
    const status = screen.getByRole('status', {
      name: 'JUTTI.AI is thinking across 3 agents…',
    });
    expect(status).toHaveAttribute('aria-live', 'polite');
    const dots = container.querySelectorAll('.jt-thinking__dot');
    expect(dots).toHaveLength(3);
    expect(dots[0]).toHaveClass('jt-thinking__dot--gold');
    expect(dots[1]).toHaveClass('jt-thinking__dot--sage');
    expect(dots[2]).toHaveClass('jt-thinking__dot--amber');
  });

  it('keeps the accessible label when the visible text is hidden', () => {
    render(<ThinkingDots label="Checking stock" hideLabel />);
    expect(
      screen.getByRole('status', { name: 'Checking stock' }),
    ).toBeInTheDocument();
    expect(screen.queryByText('Checking stock')).not.toBeInTheDocument();
  });
});

describe('Toast', () => {
  it('is a polite status for success', () => {
    render(<Toast>Sent to Restaurant Depot</Toast>);
    expect(screen.getByRole('status')).toHaveTextContent(
      'Sent to Restaurant Depot',
    );
  });

  it('is an alert for errors', () => {
    render(<Toast tone="error">Couldn’t reach QuickBooks</Toast>);
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Couldn’t reach QuickBooks',
    );
  });
});

describe('Chips', () => {
  it('renders status chips with tone and size classes', () => {
    render(
      <StatusChip tone="bad" size="md">
        +1.8 pts
      </StatusChip>,
    );
    expect(screen.getByText('+1.8 pts')).toHaveClass(
      'jt-chip--status',
      'jt-chip--bad',
      'jt-chip--md',
    );
  });

  it('renders POS / QuickBooks source chips as pill and tag', () => {
    render(
      <>
        <SourceChip>POS</SourceChip>
        <SourceChip kind="tag">Invoices · QuickBooks</SourceChip>
      </>,
    );
    expect(screen.getByText('POS')).toHaveClass('jt-chip--source');
    expect(screen.getByText('Invoices · QuickBooks')).toHaveClass(
      'jt-chip--evidence',
    );
  });

  it('renders the sync chip with a decorative dot', () => {
    const { container } = render(<SyncChip>synced 4 min ago</SyncChip>);
    expect(screen.getByText('synced 4 min ago')).toHaveClass('jt-chip--sync');
    expect(container.querySelector('.jt-chip__dot')).toHaveAttribute(
      'aria-hidden',
      'true',
    );
  });
});
