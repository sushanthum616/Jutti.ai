import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import RestaurantProvider from '../src/app/RestaurantProvider';
import LiveDashboardPage from '../src/features/dashboard/LiveDashboardPage';
import { apiResponse, json } from './liveFixtures';

// "Today" is Tuesday 2026-01-20, so the default range ("This week") is Jan 19 – 20.
const RANGE = { start_date: '2026-01-19', end_date: '2026-01-20' };
const scope = {
  restaurant_id: 7,
  currency: 'USD',
  timezone: 'America/Los_Angeles',
  ...RANGE,
};
const summary = { ...scope, completed_order_count: 3, sales_revenue: '100.00' };
const daily = {
  ...scope,
  days: [
    { date: '2026-01-19', completed_order_count: 1, sales_revenue: '40.00' },
    { date: '2026-01-20', completed_order_count: 2, sales_revenue: '60.00' },
  ],
};
const items = {
  ...scope,
  limit: 8,
  completed_order_count: 3,
  sales_revenue: '100.00',
  items_sold: 2,
  items: [
    {
      menu_item_id: 1,
      name: 'Naan',
      units_sold: 5,
      order_count: 3,
      sales_revenue: '75.00',
    },
    {
      menu_item_id: 2,
      name: 'Dal',
      units_sold: 1,
      order_count: 1,
      sales_revenue: '25.00',
    },
  ],
};

function backend({ dailyStatus = 200 } = {}) {
  return vi.fn((url: string) => {
    if (url.includes('/dashboard/summary?'))
      return Promise.resolve(json(summary));
    if (url.includes('/sales/daily?'))
      return Promise.resolve(
        dailyStatus === 200
          ? json(daily)
          : new Response(
              JSON.stringify({ detail: 'Unable to load daily sales.' }),
              {
                status: dailyStatus,
              },
            ),
      );
    if (url.includes('/sales/items?')) return Promise.resolve(json(items));
    return Promise.resolve(apiResponse(url));
  });
}

const calls = (fetchMock: ReturnType<typeof vi.fn>, part: string) =>
  fetchMock.mock.calls
    .map(([url]) => String(url))
    .filter((url) => url.includes(part));

async function mountAndChoose() {
  render(
    <MemoryRouter initialEntries={['/dashboard/live']}>
      <RestaurantProvider>
        <Routes>
          <Route path="/dashboard/live" element={<LiveDashboardPage />} />
        </Routes>
      </RestaurantProvider>
    </MemoryRouter>,
  );
  const user = userEvent.setup();
  const group = await screen.findByRole('group', { name: 'Restaurant' });
  await user.click(
    within(group).getByRole('button', { name: 'River Kitchen' }),
  );
  return user;
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date(2026, 0, 20, 12));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllEnvs();
});

describe('Live dashboard with the demo sales setting', () => {
  it('draws the daily chart and top dishes, labelled as demo data', async () => {
    vi.stubEnv('VITE_DEMO_SALES_DETAIL', 'true');
    const fetchMock = backend();
    vi.stubGlobal('fetch', fetchMock);
    const user = await mountAndChoose();

    const chart = await screen.findByRole('img', {
      name: 'Daily recorded sales revenue from 2026-01-19 to 2026-01-20, replayed demo data.',
    });
    expect(chart).toBeInTheDocument();
    expect(screen.getByText('Recorded · demo data')).toBeInTheDocument();
    expect(
      screen.queryByText('Daily sales aren’t available yet.'),
    ).not.toBeInTheDocument();
    expect(calls(fetchMock, '/sales/daily?').at(-1)).toContain(
      '/restaurants/7/sales/daily?start_date=2026-01-19&end_date=2026-01-20',
    );
    expect(calls(fetchMock, '/sales/items?').at(-1)).toContain(
      '/restaurants/7/sales/items?start_date=2026-01-19&end_date=2026-01-20&limit=8',
    );

    const table = screen.getByRole('region', { name: 'Top dishes' });
    expect(
      within(table).getByText(/demo data · share of recorded revenue/),
    ).toBeInTheDocument();
    const naan = within(table).getAllByText('Naan')[0].closest('tr')!;
    expect(within(naan).getByText('5 sold · USD 75.00')).toBeInTheDocument();
    expect(within(naan).getByText('75%')).toBeInTheDocument();

    await user.click(screen.getByRole('radio', { name: 'Orders' }));
    expect(
      screen.getByRole('img', {
        name: 'Daily recorded completed orders from 2026-01-19 to 2026-01-20, replayed demo data.',
      }),
    ).toBeInTheDocument();
  });

  it('keeps the totals and explains when daily sales fail', async () => {
    vi.stubEnv('VITE_DEMO_SALES_DETAIL', 'true');
    vi.stubGlobal('fetch', backend({ dailyStatus: 500 }));
    await mountAndChoose();

    expect(
      await screen.findByText('Daily sales couldn’t be loaded.'),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Try again' }),
    ).toBeInTheDocument();
    expect(screen.getByText('USD 100.00')).toBeInTheDocument();
  });

  it('never calls the demo routes when the setting is off', async () => {
    const fetchMock = backend();
    vi.stubGlobal('fetch', fetchMock);
    await mountAndChoose();

    expect(
      await screen.findByText('Daily sales aren’t available yet.'),
    ).toBeInTheDocument();
    expect(calls(fetchMock, '/sales/')).toEqual([]);
    expect(
      screen.queryByRole('region', { name: 'Top dishes' }),
    ).not.toBeInTheDocument();
  });
});
