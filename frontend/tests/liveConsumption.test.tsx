import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import RestaurantProvider from '../src/app/RestaurantProvider';
import LiveConsumptionPage from '../src/features/inventory/LiveConsumptionPage';
import LiveInventoryPage from '../src/features/inventory/LiveInventoryPage';
import { apiResponse, json, restaurants } from './liveFixtures';

const usage = {
  restaurant_id: 7,
  timezone: 'America/Los_Angeles',
  start_date: '2026-01-15',
  end_date: '2026-01-15',
  calculation_basis: 'current_recipes',
  ingredients: [
    {
      ingredient_id: 3,
      name: 'Rice',
      unit: 'grams',
      estimated_quantity: '400.0000',
    },
  ],
};
// Only Date is faked: "today" in Los Angeles is Tue Jan 20, 2026; timers stay real.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-01-20T20:00:00Z'));
});
afterEach(() => {
  vi.useRealTimers();
});
function mount() {
  render(
    <MemoryRouter initialEntries={['/inventory/consumption']}>
      <RestaurantProvider>
        <Routes>
          <Route
            path="/inventory/consumption"
            element={<LiveConsumptionPage />}
          />
          <Route path="/inventory/live" element={<LiveInventoryPage />} />
        </Routes>
      </RestaurantProvider>
    </MemoryRouter>,
  );
}
type User = ReturnType<typeof userEvent.setup>;
const restaurantButton = async (name: string) =>
  within(await screen.findByRole('group', { name: 'Restaurant' })).getByRole(
    'button',
    { name },
  );
async function select() {
  const user = userEvent.setup();
  await user.click(await restaurantButton('River Kitchen'));
  return user;
}
/** The header date trigger (the only aria-haspopup="dialog" button). */
const dateTrigger = () =>
  screen
    .getAllByRole('button')
    .find((b) => b.getAttribute('aria-haspopup') === 'dialog')!;
/** Open the usage-date picker and pick days by their calendar labels. */
async function dates(user: User, ...days: string[]) {
  await user.click(dateTrigger());
  const picker = screen.getByRole('dialog', { name: 'Choose usage dates' });
  for (const day of days)
    await user.click(within(picker).getByRole('button', { name: day }));
  return picker;
}
async function load(user: User, ...days: string[]) {
  const picker = await dates(
    user,
    ...(days.length ? days : ['Thursday, January 15']),
  );
  await user.click(within(picker).getByRole('button', { name: 'Load usage' }));
}
/** Echo the requested dates (the API checks they match the request). */
function echo(url: string, body: typeof usage = usage) {
  const q = new URL(url, 'http://x').searchParams;
  return json({
    ...body,
    start_date: q.get('start_date'),
    end_date: q.get('end_date'),
  });
}
function mockUsage(body: typeof usage = usage) {
  const mock = vi.fn((url: string) =>
    Promise.resolve(
      url.includes('/consumption?') ? echo(url, body) : apiResponse(url),
    ),
  );
  vi.stubGlobal('fetch', mock);
  return mock;
}
const usageTable = () =>
  screen.findByRole('table', { name: 'Estimated ingredient usage' });

describe('Live ingredient usage', () => {
  it('requires explicit inputs and preserves exact quantities, distinct IDs, units and missing names', async () => {
    const mock = mockUsage({
      ...usage,
      ingredients: [
        {
          ...usage.ingredients[0],
          estimated_quantity: '9007199254740993.0001',
        },
        {
          ingredient_id: 4,
          name: 'Rice',
          unit: 'bags',
          estimated_quantity: '2.0000',
        },
        {
          ingredient_id: 5,
          name: ' ',
          unit: 'grams',
          estimated_quantity: '0.0001',
        },
      ],
    });
    mount();
    const user = await select();
    expect(mock).toHaveBeenCalledTimes(1);
    expect(screen.getByText('No dates chosen yet')).toBeInTheDocument();
    const picker = await dates(user, 'Thursday, January 15');
    expect(
      within(picker).getByRole('button', { name: 'Thursday, January 15' }),
    ).toHaveAttribute('aria-pressed', 'true');
    expect(mock).toHaveBeenCalledTimes(1); // a draft is not a request
    await user.click(
      within(picker).getByRole('button', { name: 'Load usage' }),
    );
    const table = await usageTable();
    await within(table).findByText('9007199254740993.0001');
    expect(mock.mock.calls[1][0]).toContain(
      'start_date=2026-01-15&end_date=2026-01-15',
    );
    expect(within(table).getAllByText('Rice')).toHaveLength(2);
    expect(within(table).getByText('Name not recorded')).toBeInTheDocument();
    expect(within(table).getByText('bags')).toBeInTheDocument();
    // 2.0000 bags over one day: quantity and per-day are both 2.00.
    expect(within(table).getAllByText('2.00')).toHaveLength(2);
    expect(within(table).getByText('0.0001')).toBeVisible();
    expect(
      screen.getByText(/2026-01-15 through 2026-01-15, inclusive/),
    ).toHaveTextContent('America/Los_Angeles · Current recipes');
    expect(
      screen.getByRole('heading', { name: '3 ingredients used over 1 day.' }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/does not deduct or change saved stock/),
    ).toBeInTheDocument();
    await user.click(
      screen.getByRole('link', { name: 'View saved inventory' }),
    );
    expect(await restaurantButton('River Kitchen')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await within(
      await screen.findByRole('table', { name: 'Ingredients' }),
    ).findByText('99999999.9999');
  });
  it('distinguishes a contextual empty report from fabricated zero rows', async () => {
    mockUsage({ ...usage, ingredients: [] });
    mount();
    const user = await select();
    await load(user);
    await screen.findByText('No completed-order usage for this period.');
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(screen.queryByText('0.00')).not.toBeInTheDocument();
    expect(screen.getByText(/2026-01-15 through/)).toBeInTheDocument();
  });
  it.each(['404', '422', '500', 'network', 'json', 'scope'])(
    'keeps dates and retries a %s failure without empty/demo fallback',
    async (failure) => {
      let fail = true;
      vi.stubGlobal(
        'fetch',
        vi.fn((url: string) => {
          if (!url.includes('/consumption?'))
            return Promise.resolve(apiResponse(url));
          if (!fail) return Promise.resolve(echo(url));
          if (failure === 'network')
            return Promise.reject(new TypeError('failed'));
          if (failure === 'json')
            return Promise.resolve(new Response('<html>bad</html>'));
          if (failure === 'scope')
            return Promise.resolve(json({ ...usage, restaurant_id: 12 }));
          return Promise.resolve(
            json(
              { detail: failure === '404' ? 'Restaurant not found.' : [] },
              Number(failure),
            ),
          );
        }),
      );
      mount();
      const user = await select();
      await load(user);
      const alert = await screen.findByRole('alert');
      // The applied dates are kept on the trigger.
      expect(dateTrigger()).toHaveTextContent('Jan 15');
      expect(
        screen.queryByText('No completed-order usage for this period.'),
      ).not.toBeInTheDocument();
      expect(screen.queryByRole('table')).not.toBeInTheDocument();
      fail = false;
      await user.click(
        within(alert).getByRole('button', { name: 'Try again' }),
      );
      expect(
        (await within(await usageTable()).findAllByText('400.00')).length,
      ).toBeGreaterThan(0);
    },
  );
  it('validates the 366-day limit before HTTP', async () => {
    const mock = mockUsage();
    mount();
    const user = await select();
    const picker = await dates(user);
    for (let i = 0; i < 12; i++)
      await user.click(
        within(picker).getByRole('button', { name: 'Previous month' }),
      );
    await user.click(
      within(picker).getByRole('button', { name: 'Wednesday, January 1' }),
    );
    for (let i = 0; i < 12; i++)
      await user.click(
        within(picker).getByRole('button', { name: 'Next month' }),
      );
    await user.click(
      within(picker).getByRole('button', { name: 'Tuesday, January 20' }),
    );
    expect(within(picker).getByRole('alert')).toHaveTextContent('366');
    const apply = within(picker).getByRole('button', { name: 'Load usage' });
    expect(apply).toHaveAttribute('aria-disabled', 'true');
    await user.click(apply);
    expect(mock).toHaveBeenCalledTimes(1);
    // A later start restarts the range; future days can't be picked.
    expect(
      within(picker).getByRole('button', { name: /Wednesday, January 21/ }),
    ).toHaveAttribute('aria-disabled', 'true');
  });
  it.each(['date', 'restaurant'])(
    'cancels pending usage and ignores late success after a %s change',
    async (change) => {
      let finish!: (response: Response) => void;
      let signal: AbortSignal | undefined;
      vi.stubGlobal(
        'fetch',
        vi.fn((url: string, options: RequestInit) => {
          if (!url.includes('/consumption?'))
            return Promise.resolve(apiResponse(url));
          signal = options.signal as AbortSignal;
          return new Promise<Response>((resolve) => {
            finish = resolve;
          });
        }),
      );
      mount();
      const user = await select();
      await load(user);
      expect(
        screen.getByRole('status', { name: 'Loading data' }),
      ).toBeInTheDocument();
      const first = signal;
      if (change === 'date') await load(user, 'Friday, January 16');
      else await user.click(await restaurantButton('Harbor Cafe'));
      expect(first?.aborted).toBe(true);
      await act(async () => {
        finish(json(usage));
      });
      expect(screen.queryByText('400.00')).not.toBeInTheDocument();
      expect(screen.queryByRole('table')).not.toBeInTheDocument();
      if (change === 'restaurant')
        expect(dateTrigger()).toHaveTextContent('Choose dates');
    },
  );
  it('refreshes usage and clears results if the selected restaurant disappears on list refresh', async () => {
    let removed = false;
    let quantity = '400.0000';
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith('/restaurants')
            ? json(removed ? restaurants.slice(1) : restaurants)
            : echo(url, {
                ...usage,
                ingredients: [
                  { ...usage.ingredients[0], estimated_quantity: quantity },
                ],
              }),
        ),
      ),
    );
    mount();
    const user = await select();
    await load(user);
    expect(
      (await within(await usageTable()).findAllByText('400.00')).length,
    ).toBeGreaterThan(0);
    quantity = '500.0000';
    await user.click(screen.getByRole('button', { name: 'Refresh usage' }));
    expect(
      (await within(await usageTable()).findAllByText('500.00')).length,
    ).toBeGreaterThan(0);
    removed = true;
    await user.click(screen.getByRole('button', { name: 'Refresh usage' }));
    await screen.findByText(/previous restaurant is no longer/);
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(await restaurantButton('Harbor Cafe')).toHaveAttribute(
      'aria-pressed',
      'false',
    );
  });
  it('shows an empty restaurant list without requesting usage', async () => {
    const mock = vi.fn().mockResolvedValue(json([]));
    vi.stubGlobal('fetch', mock);
    mount();
    await screen.findByText('No restaurants yet');
    expect(
      screen.queryByRole('button', { name: /Choose dates/ }),
    ).not.toBeInTheDocument();
    expect(mock).toHaveBeenCalledTimes(1);
  });
});
