import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import RestaurantProvider from '../src/app/RestaurantProvider';
import LiveDashboardPage from '../src/features/dashboard/LiveDashboardPage';
import LiveInventoryPage from '../src/features/inventory/LiveInventoryPage';
import { apiResponse, json, restaurants } from './liveFixtures';

const summary = {
  restaurant_id: 7,
  currency: 'USD',
  timezone: 'America/Los_Angeles',
  start_date: '2026-01-15',
  end_date: '2026-01-15',
  completed_order_count: 1,
  sales_revenue: '27.00',
};
/** The summary for exactly the dates (and restaurant) the page asked for. */
function echo(url: string, extra: Partial<typeof summary> = {}) {
  const query = new URL(url).searchParams;
  const id = Number(/restaurants\/(\d+)\//.exec(url)?.[1]);
  return json({
    ...summary,
    restaurant_id: id,
    start_date: query.get('start_date'),
    end_date: query.get('end_date'),
    ...extra,
  });
}
const summaryCalls = (fetchMock: ReturnType<typeof vi.fn>) =>
  fetchMock.mock.calls
    .map(([url]) => String(url))
    .filter((url) => url.includes('/dashboard/summary?'));

beforeEach(() => {
  // "Today" is Tuesday 2026-01-20, so the default range ("This week") is Jan 19 – 20.
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date(2026, 0, 20, 12));
});
afterEach(() => {
  vi.useRealTimers();
});

function mount() {
  render(
    <MemoryRouter initialEntries={['/dashboard/live']}>
      <RestaurantProvider>
        <Routes>
          <Route path="/dashboard/live" element={<LiveDashboardPage />} />
          <Route path="/inventory/live" element={<LiveInventoryPage />} />
        </Routes>
      </RestaurantProvider>
    </MemoryRouter>,
  );
}
async function selectRestaurant(
  user: ReturnType<typeof userEvent.setup>,
  name = 'River Kitchen',
) {
  const group = await screen.findByRole('group', { name: 'Restaurant' });
  await user.click(within(group).getByRole('button', { name }));
}
/** Open the sales date picker, click a start and end day, apply. */
async function chooseDates(
  user: ReturnType<typeof userEvent.setup>,
  start: string,
  end: string,
  monthsBack = 0,
) {
  await user.click(screen.getByRole('button', { name: /vs previous period/ }));
  const dialog = screen.getByRole('dialog', { name: 'Choose sales dates' });
  for (let i = 0; i < monthsBack; i++)
    await user.click(
      within(dialog).getByRole('button', { name: 'Previous month' }),
    );
  await user.click(within(dialog).getByRole('button', { name: start }));
  for (let i = 0; i < monthsBack; i++)
    await user.click(
      within(dialog).getByRole('button', { name: 'Next month' }),
    );
  await user.click(within(dialog).getByRole('button', { name: end }));
  await user.click(within(dialog).getByRole('button', { name: 'Show sales' }));
}
async function selectAndLoad() {
  const user = userEvent.setup();
  await selectRestaurant(user);
  await chooseDates(user, 'Thursday, January 15', 'Thursday, January 15');
  return user;
}

describe('Live dashboard reporting', () => {
  it('waits for a restaurant and renders only exact live metrics with returned context', async () => {
    const fetchMock = vi.fn((url: string) =>
      Promise.resolve(
        url.includes('/dashboard/summary?')
          ? echo(url, { currency: 'NPR', sales_revenue: '9007199254740993.01' })
          : apiResponse(url),
      ),
    );
    vi.stubGlobal('fetch', fetchMock);
    mount();
    await screen.findByRole('group', { name: 'Restaurant' });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(
      screen.getByText('One restaurant.', { exact: false }),
    ).toBeInTheDocument();
    const user = await selectAndLoad();
    await screen.findByText('NPR 9007199254740993.01');
    expect(summaryCalls(fetchMock).at(-1)).toContain(
      '/restaurants/7/dashboard/summary?start_date=2026-01-15&end_date=2026-01-15',
    );
    expect(
      within(
        screen.getByRole('article', { name: 'Completed orders' }),
      ).getByText('1'),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        '2026-01-15 through 2026-01-15, inclusive · America/Los_Angeles · NPR',
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText('$29,750')).not.toBeInTheDocument();
    expect(
      screen.queryByRole('article', { name: /profit/i }),
    ).not.toBeInTheDocument();
    expect(
      screen
        .getByRole('link', { name: 'Ask JUTTI.AI why' })
        .getAttribute('href'),
    ).toMatch(/^\/assistant\?question=/);
    await user.click(
      screen.getByRole('link', { name: 'view saved inventory' }),
    );
    expect(
      (await screen.findAllByText(/River Kitchen/)).length,
    ).toBeGreaterThan(0);
  });
  it.each([0, 1])(
    'distinguishes zero completed orders from free sales (count %s)',
    async (completed_order_count) => {
      vi.stubGlobal(
        'fetch',
        vi.fn((url: string) =>
          Promise.resolve(
            url.endsWith('/restaurants')
              ? json(restaurants)
              : echo(url, { completed_order_count, sales_revenue: '0.00' }),
          ),
        ),
      );
      mount();
      await selectAndLoad();
      await screen.findByText('USD 0.00');
      expect(
        Boolean(
          screen.queryByText('No completed sales recorded for this period.'),
        ),
      ).toBe(completed_order_count === 0);
    },
  );
  it('never sends a reversed or oversized range, and explains the oversized one', async () => {
    const fetchMock = vi.fn((url: string) =>
      Promise.resolve(
        url.includes('/dashboard/summary?') ? echo(url) : apiResponse(url),
      ),
    );
    vi.stubGlobal('fetch', fetchMock);
    mount();
    const user = userEvent.setup();
    await selectRestaurant(user);
    await screen.findByText('USD 27.00');
    const before = summaryCalls(fetchMock).length;
    // An earlier second click restarts the range instead of reversing it.
    await user.click(
      screen.getByRole('button', { name: /vs previous period/ }),
    );
    const dialog = screen.getByRole('dialog', { name: 'Choose sales dates' });
    await user.click(
      within(dialog).getByRole('button', { name: 'Thursday, January 15' }),
    );
    await user.click(
      within(dialog).getByRole('button', { name: 'Saturday, January 10' }),
    );
    expect(within(dialog).getByText('Pick an end date')).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    // Jan 1 2025 – Jan 20 2026 is 385 days: rejected before any request.
    await chooseDates(user, 'Wednesday, January 1', 'Tuesday, January 20', 12);
    expect(screen.getByRole('alert')).toHaveTextContent('366 days');
    expect(screen.queryByText('USD 27.00')).not.toBeInTheDocument();
    expect(summaryCalls(fetchMock)).toHaveLength(before);
  });
  it.each(['500', '422', 'network', 'json', 'scope'])(
    'keeps the dates and retries a %s failure without zero/demo fallback',
    async (failure) => {
      let fail = true;
      vi.stubGlobal(
        'fetch',
        vi.fn((url: string) => {
          if (url.endsWith('/restaurants'))
            return Promise.resolve(json(restaurants));
          if (!fail || !url.includes('end_date=2026-01-15'))
            return Promise.resolve(echo(url));
          if (failure === 'network')
            return Promise.reject(new TypeError('Failed to fetch'));
          if (failure === 'json')
            return Promise.resolve(new Response('<html>failure</html>'));
          if (failure === 'scope')
            return Promise.resolve(echo(url, { restaurant_id: 12 }));
          return Promise.resolve(json({ detail: [] }, Number(failure)));
        }),
      );
      mount();
      const user = await selectAndLoad();
      const alert = await screen.findByRole('alert');
      expect(
        screen.getByRole('button', { name: /vs previous period/ }),
      ).toHaveTextContent('Jan 15');
      expect(screen.queryByText('USD 0.00')).not.toBeInTheDocument();
      expect(
        screen.queryByText('No completed sales recorded for this period.'),
      ).not.toBeInTheDocument();
      fail = false;
      await user.click(
        within(alert).getByRole('button', { name: 'Try again' }),
      );
      await screen.findByText('USD 27.00');
    },
  );
  it('aborts an old period and prevents its late totals appearing after a date change', async () => {
    let resolveOld!: (response: Response) => void;
    let signal: AbortSignal | undefined;
    const fetchMock = vi.fn((url: string, options: RequestInit) => {
      if (url.endsWith('/restaurants'))
        return Promise.resolve(json(restaurants));
      if (url.includes('start_date=2026-01-15&end_date=2026-01-15')) {
        signal = options.signal as AbortSignal;
        return new Promise<Response>((resolve) => {
          resolveOld = resolve;
        });
      }
      return Promise.resolve(
        echo(url, {
          sales_revenue: '54.00',
          currency: url.includes('/restaurants/12/') ? 'NPR' : 'USD',
        }),
      );
    });
    vi.stubGlobal('fetch', fetchMock);
    mount();
    const user = await selectAndLoad();
    expect(
      screen.getByRole('status', { name: 'Loading data' }),
    ).toBeInTheDocument();
    await chooseDates(user, 'Thursday, January 15', 'Friday, January 16');
    expect(signal?.aborted).toBe(true);
    await screen.findByText('USD 54.00');
    await act(async () =>
      resolveOld(
        echo(
          'http://x/restaurants/7/dashboard/summary?start_date=2026-01-15&end_date=2026-01-15',
        ),
      ),
    );
    expect(screen.queryByText('USD 27.00')).not.toBeInTheDocument();
    expect(screen.getByText('USD 54.00')).toBeInTheDocument();
    await selectRestaurant(user, 'Harbor Cafe');
    await screen.findByText('NPR 54.00');
    expect(screen.queryByText('USD 54.00')).not.toBeInTheDocument();
    expect(summaryCalls(fetchMock).at(-1)).toContain('/restaurants/12/');
  });
  it('distinguishes an empty restaurant list from an unavailable backend', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json([])));
    mount();
    await screen.findByText('No restaurants yet');
    expect(
      screen.queryByRole('group', { name: 'Restaurant' }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
  it('shows a retryable error when the restaurant list cannot load', async () => {
    let fail = true;
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        fail
          ? Promise.reject(new TypeError('Failed to fetch'))
          : Promise.resolve(json(restaurants)),
      ),
    );
    mount();
    const alert = await screen.findByRole('alert');
    fail = false;
    await userEvent
      .setup()
      .click(within(alert).getByRole('button', { name: 'Try again' }));
    await screen.findByRole('group', { name: 'Restaurant' });
  });
});
