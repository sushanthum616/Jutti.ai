import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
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
function dates(start = '2026-01-15', end = start) {
  fireEvent.change(screen.getByLabelText('Start date'), {
    target: { value: start },
  });
  fireEvent.change(screen.getByLabelText('End date'), {
    target: { value: end },
  });
}
async function select() {
  const user = userEvent.setup();
  await user.selectOptions(
    await screen.findByRole('combobox', { name: 'Restaurant' }),
    '7',
  );
  return user;
}
function mockUsage(body: unknown = usage) {
  const mock = vi.fn((url: string) =>
    Promise.resolve(
      url.includes('/consumption?') ? json(body) : apiResponse(url),
    ),
  );
  vi.stubGlobal('fetch', mock);
  return mock;
}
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
    dates();
    expect(mock).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole('button', { name: 'Load usage' }));
    await screen.findByText('9007199254740993.0001');
    expect(screen.getAllByText('Rice')).toHaveLength(2);
    expect(screen.getByText('Name not recorded')).toBeInTheDocument();
    expect(screen.getByText('bags')).toBeInTheDocument();
    expect(screen.getByText('2.00')).toBeVisible();
    expect(screen.getByText('0.0001')).toBeVisible();
    expect(
      screen.getByText(/2026-01-15 through 2026-01-15, inclusive/),
    ).toHaveTextContent('America/Los_Angeles · Current recipes');
    expect(
      screen.getByRole('heading', {
        name: 'Estimated ingredient usage — current recipes',
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/does not deduct or change saved stock/),
    ).toBeInTheDocument();
    await user.click(
      screen.getByRole('link', { name: 'View saved inventory' }),
    );
    expect(await screen.findByRole('combobox')).toHaveValue('7');
    await screen.findByText('99999999.9999');
  });
  it('distinguishes a contextual empty report from fabricated zero rows', async () => {
    mockUsage({ ...usage, ingredients: [] });
    mount();
    const user = await select();
    dates();
    await user.click(screen.getByRole('button', { name: 'Load usage' }));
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
          if (!fail) return Promise.resolve(json(usage));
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
      dates();
      await user.click(screen.getByRole('button', { name: 'Load usage' }));
      const alert = await screen.findByRole('alert');
      expect(screen.getByLabelText('Start date')).toHaveValue('2026-01-15');
      expect(screen.getByLabelText('End date')).toHaveValue('2026-01-15');
      expect(
        screen.queryByText('No completed-order usage for this period.'),
      ).not.toBeInTheDocument();
      expect(screen.queryByRole('table')).not.toBeInTheDocument();
      fail = false;
      await user.click(
        within(alert).getByRole('button', { name: 'Try again' }),
      );
      await screen.findByText('400.00');
    },
  );
  it('validates date order and the 366-day limit before HTTP', async () => {
    const mock = mockUsage();
    mount();
    const user = await select();
    dates('2026-02-01', '2026-01-01');
    await user.click(screen.getByRole('button', { name: 'Load usage' }));
    expect(screen.getByRole('alert')).toHaveTextContent('on or after');
    dates('2024-01-01', '2025-01-01');
    await user.click(screen.getByRole('button', { name: 'Load usage' }));
    expect(screen.getByRole('alert')).toHaveTextContent('366');
    expect(mock).toHaveBeenCalledTimes(1);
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
      dates();
      await user.click(screen.getByRole('button', { name: 'Load usage' }));
      expect(
        screen.getByRole('status', { name: 'Loading data' }),
      ).toBeInTheDocument();
      if (change === 'date') dates('2026-01-16');
      else await user.selectOptions(screen.getByRole('combobox'), '12');
      expect(signal?.aborted).toBe(true);
      await act(async () => {
        finish(json(usage));
      });
      expect(screen.queryByText('400.00')).not.toBeInTheDocument();
      expect(screen.queryByRole('table')).not.toBeInTheDocument();
      if (change === 'restaurant')
        expect(screen.getByLabelText('Start date')).toHaveValue('');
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
            : json({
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
    dates();
    await user.click(screen.getByRole('button', { name: 'Load usage' }));
    await screen.findByText('400.00');
    quantity = '500.0000';
    await user.click(screen.getByRole('button', { name: 'Refresh usage' }));
    await screen.findByText('500.00');
    removed = true;
    await user.click(
      screen.getByRole('button', { name: 'Refresh restaurants' }),
    );
    await screen.findByText(/previous restaurant is no longer/);
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(screen.getByRole('combobox')).toHaveValue('');
  });
  it('shows an empty restaurant list without requesting usage', async () => {
    const mock = vi.fn().mockResolvedValue(json([]));
    vi.stubGlobal('fetch', mock);
    mount();
    await screen.findByText('No restaurants yet');
    expect(screen.queryByLabelText('Start date')).not.toBeInTheDocument();
    expect(mock).toHaveBeenCalledTimes(1);
  });
});
