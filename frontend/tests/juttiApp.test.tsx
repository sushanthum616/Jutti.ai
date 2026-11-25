import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import Shell from '../src/app/Shell';
import { RestaurantContext } from '../src/app/restaurantContext';
import {
  DateRangePicker,
  MoreSheet,
  PhoneTabBar,
  Sheet,
  activePageKey,
  activePhoneTab,
  orgIdentity,
  type DateRangeValue,
} from '../src/jutti/app';
import {
  buildMonth,
  dayCount,
  draftText,
  isoToKey,
  keyToIso,
  monthOffset,
  pickDay,
  presetDefs,
  rangeText,
  toKey,
} from '../src/jutti/app/dateRange';

// Wednesday 25 November 2026
const TODAY = new Date(2026, 10, 25);
const k = (y: number, m: number, d: number) => toKey(new Date(y, m - 1, d));

describe('date-range logic', () => {
  it('builds presets with Monday-first weeks', () => {
    const p = Object.fromEntries(presetDefs(TODAY).map((x) => [x.label, x]));
    expect(p['Today']).toMatchObject({
      s: k(2026, 11, 25),
      e: k(2026, 11, 25),
    });
    expect(p['Yesterday']).toMatchObject({ s: k(2026, 11, 24) });
    expect(p['This week']).toMatchObject({
      s: k(2026, 11, 23),
      e: k(2026, 11, 25),
    });
    expect(p['Last week']).toMatchObject({
      s: k(2026, 11, 16),
      e: k(2026, 11, 22),
    });
    expect(p['Last 7 days']).toMatchObject({ s: k(2026, 11, 19) });
    expect(p['This month']).toMatchObject({ s: k(2026, 11, 1) });
    expect(p['Last month']).toMatchObject({
      s: k(2026, 10, 1),
      e: k(2026, 10, 31),
    });
    expect(p['Last 30 days']).toMatchObject({ s: k(2026, 10, 27) });
  });

  it('treats Sunday as the end of the week', () => {
    const sunday = new Date(2026, 10, 29);
    const week = presetDefs(sunday)[2];
    expect(week.s).toBe(k(2026, 11, 23));
  });

  it('formats ranges, adding years only when needed', () => {
    expect(rangeText(k(2026, 11, 23), k(2026, 11, 25), TODAY)).toBe(
      'Nov 23 – Nov 25',
    );
    expect(rangeText(k(2026, 11, 25), k(2026, 11, 25), TODAY)).toBe('Nov 25');
    expect(rangeText(k(2025, 12, 28), k(2026, 1, 3), TODAY)).toBe(
      'Dec 28, 2025 – Jan 3, 2026',
    );
  });

  it('counts days inclusively across a DST change', () => {
    expect(dayCount(k(2026, 11, 1), k(2026, 11, 7))).toBe(7);
    expect(dayCount(k(2026, 3, 7), k(2026, 3, 9))).toBe(3);
  });

  it('starts, ends and restarts a draft range', () => {
    const a = pickDay(null, k(2026, 11, 10));
    expect(a).toEqual({ s: k(2026, 11, 10), e: null });
    expect(draftText(a, TODAY)).toBe('Pick an end date');
    const b = pickDay(a, k(2026, 11, 12));
    expect(b).toEqual({ s: k(2026, 11, 10), e: k(2026, 11, 12) });
    expect(draftText(b, TODAY)).toBe('Nov 10 – Nov 12 · 3 days');
    expect(pickDay(b, k(2026, 11, 20))).toEqual({
      s: k(2026, 11, 20),
      e: null,
    });
    expect(pickDay(a, k(2026, 11, 2))).toEqual({ s: k(2026, 11, 2), e: null });
  });

  it('paints the month grid and disables the future', () => {
    const m = buildMonth(0, { s: k(2026, 11, 23), e: k(2026, 11, 25) }, TODAY);
    expect(m.label).toBe('November 2026');
    expect(m.lead).toBe(6); // 1 Nov 2026 is a Sunday
    expect(m.days).toHaveLength(30);
    const day = (d: number) => m.days[d - 1];
    expect(day(23)).toMatchObject({ edge: true, band: 'start', pressed: true });
    expect(day(24)).toMatchObject({ edge: false, band: 'mid', pressed: true });
    expect(day(25)).toMatchObject({ band: 'end', today: true, future: false });
    expect(day(26)).toMatchObject({ future: true });
    expect(day(26).aria).toBe('Thursday, November 26, no sales yet');
    expect(m.canNext).toBe(false);
    expect(buildMonth(-12, { s: 1, e: null }, TODAY).canPrev).toBe(false);
    expect(monthOffset(k(2025, 12, 1), TODAY)).toBe(-11);
  });

  it('round-trips ISO dates and rejects bad input', () => {
    expect(keyToIso(k(2026, 1, 5))).toBe('2026-01-05');
    expect(isoToKey('2026-01-05')).toBe(k(2026, 1, 5));
    expect(isoToKey('2026-02-30')).toBeNull();
    expect(isoToKey('nope')).toBeNull();
  });
});

function Picker({ onChange }: { onChange: (v: DateRangeValue) => void }) {
  const [value, setValue] = useState<DateRangeValue>({
    start: '2026-11-23',
    end: '2026-11-25',
    compare: 'prev',
  });
  return (
    <DateRangePicker
      value={value}
      today={TODAY}
      onChange={(v) => {
        setValue(v);
        onChange(v);
      }}
    />
  );
}

describe('DateRangePicker', () => {
  it('edits a draft and only applies on "Show sales"', async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Picker onChange={onChange} />);
    const trigger = screen.getByRole('button', { name: /Nov 23 – Nov 25/ });
    expect(trigger).toHaveTextContent('vs previous period');
    await user.click(trigger);
    const dialog = screen.getByRole('dialog', { name: 'Choose sales dates' });
    await user.click(within(dialog).getByRole('button', { name: 'Last week' }));
    await user.click(within(dialog).getByRole('button', { name: 'Last year' }));
    expect(dialog).toHaveTextContent('Nov 16 – Nov 22 · 7 days');
    // future days are disabled
    const future = within(dialog).getByRole('button', {
      name: 'Thursday, November 26, no sales yet',
    });
    expect(future).toHaveAttribute('aria-disabled', 'true');
    expect(onChange).not.toHaveBeenCalled();
    await user.click(
      within(dialog).getByRole('button', { name: 'Show sales' }),
    );
    expect(onChange).toHaveBeenCalledWith({
      start: '2026-11-16',
      end: '2026-11-22',
      compare: 'year',
    });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /Nov 16 – Nov 22.*vs last year/ }),
    ).toBeInTheDocument();
  });

  it('cancel and Escape drop the draft', async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Picker onChange={onChange} />);
    await user.click(screen.getByRole('button', { name: /Nov 23/ }));
    await user.click(screen.getByRole('button', { name: 'Yesterday' }));
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Nov 23/ }));
    expect(screen.getByRole('dialog')).toHaveTextContent(
      'Nov 23 – Nov 25 · 3 days',
    );
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });
});

describe('Sheet', () => {
  function Harness() {
    const [open, setOpen] = useState(false);
    return (
      <>
        <button type="button" onClick={() => setOpen(true)}>
          Open details
        </button>
        <Sheet open={open} onClose={() => setOpen(false)} title="Chicken thigh">
          <button type="button">Inside</button>
        </Sheet>
      </>
    );
  }

  it('moves focus in, closes on Escape and returns focus', async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const opener = screen.getByRole('button', { name: 'Open details' });
    await user.click(opener);
    const dialog = screen.getByRole('dialog', { name: 'Chicken thigh' });
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(dialog.closest('.jt-root')).not.toBeNull();
    expect(within(dialog).getByRole('button', { name: 'Close' })).toHaveFocus();
    await user.tab();
    expect(
      within(dialog).getByRole('button', { name: 'Inside' }),
    ).toHaveFocus();
    await user.tab();
    expect(within(dialog).getByRole('button', { name: 'Close' })).toHaveFocus();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it('closes on a scrim click but not on a click inside', async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole('button', { name: 'Open details' }));
    await user.click(screen.getByRole('button', { name: 'Inside' }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    await user.click(screen.getByTestId('jt-sheet-scrim'));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});

describe('route mapping', () => {
  it('highlights the section for live and demo routes', () => {
    expect(activePageKey('/dashboard/live')).toBe('home');
    expect(activePageKey('/dashboard/demo')).toBe('home');
    expect(activePageKey('/inventory')).toBe('inventory');
    expect(activePageKey('/orders')).toBe('orders');
    expect(activePageKey('/inventory/consumption')).toBe('usage');
    expect(activePageKey('/missing')).toBeNull();
    expect(activePhoneTab('/assistant')).toBe('chat');
    expect(activePhoneTab('/inventory/shortages')).toBe('alerts');
    expect(activePhoneTab('/finance')).toBe('more');
  });

  it('describes the org from the account, never inventing one', () => {
    expect(
      orgIdentity({
        account: {
          user: { id: 1, name: 'Maya', role: 'owner' },
          restaurant: {
            id: 2,
            name: 'Harbor Cafe',
            currency: 'USD',
            timezone: 'UTC',
          },
        },
      }),
    ).toEqual({ name: 'Harbor Cafe', detail: 'Maya · Owner' });
    expect(
      orgIdentity({ accountReports: true, restaurantName: 'X' }).name,
    ).toBe('Account workspace');
    expect(orgIdentity({ restaurantName: 'Olive' }).name).toBe('Olive');
  });
});

describe('PhoneTabBar and MoreSheet', () => {
  it('links the tabs and opens "All pages" from More', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/finance']}>
        <PhoneTabBar />
      </MemoryRouter>,
    );
    const tabs = screen.getByRole('navigation', { name: 'Tabs' });
    expect(within(tabs).getByRole('link', { name: 'Chat' })).toHaveAttribute(
      'href',
      '/assistant',
    );
    expect(
      within(tabs).getByRole('link', { name: 'Dashboard' }),
    ).toHaveAttribute('href', '/dashboard/live');
    expect(
      within(tabs).getByRole('link', { name: /Alerts.*3 new/ }),
    ).toHaveAttribute('href', '/inventory/shortages');
    const more = within(tabs).getByRole('button', { name: 'More' });
    expect(more).toHaveAttribute('aria-current', 'page');
    await user.click(more);
    const sheet = screen.getByRole('dialog', { name: 'All pages' });
    const list = within(sheet).getByRole('navigation', { name: 'All pages' });
    expect(within(list).getAllByRole('link')).toHaveLength(11);
    expect(
      within(list).getByRole('link', { name: 'Profit & loss' }),
    ).toHaveAttribute('aria-current', 'page');
    expect(
      within(sheet).getByRole('link', {
        name: /Choose a restaurant|Demo restaurant/,
      }),
    ).toHaveAttribute('href', '/account');
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(more).toHaveFocus();
  });

  it('closes the sheet after picking a page', async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(
      <MemoryRouter initialEntries={['/menu']}>
        <MoreSheet
          open
          onClose={onClose}
          org={{ name: 'Olive', detail: 'Owner' }}
        />
      </MemoryRouter>,
    );
    await user.click(screen.getByRole('link', { name: 'Orders' }));
    expect(onClose).toHaveBeenCalled();
  });
});

describe('Shell', () => {
  const renderShell = (path: string, restaurant: string | null = null) =>
    render(
      <MemoryRouter initialEntries={[path]}>
        <RestaurantContext.Provider
          value={{
            restaurant: restaurant
              ? ({
                  id: 3,
                  name: restaurant,
                  created_at: '2026-01-01T00:00:00Z',
                } as never)
              : null,
            selectRestaurant: vi.fn(),
          }}
        >
          <Shell />
        </RestaurantContext.Provider>
      </MemoryRouter>,
    );

  it('renders the JUTTI.AI sidebar with real routes and the active section', () => {
    renderShell('/orders', 'Harbor Cafe');
    const nav = screen.getByRole('navigation', { name: 'Main' });
    expect(within(nav).getByText('JUTTI.AI')).toBeInTheDocument();
    const orders = within(nav).getByRole('link', { name: 'Orders' });
    expect(orders).toHaveAttribute('href', '/orders/live');
    expect(orders).toHaveAttribute('aria-current', 'page');
    expect(within(nav).getByRole('link', { name: 'Home' })).toHaveAttribute(
      'href',
      '/dashboard/live',
    );
    expect(
      within(nav).getByRole('link', { name: 'Account and team, Harbor Cafe' }),
    ).toHaveAttribute('href', '/account');
    expect(screen.queryByText(/RestroPilot/)).not.toBeInTheDocument();
    expect(screen.getByRole('main')).toBeInTheDocument();
  });
});
