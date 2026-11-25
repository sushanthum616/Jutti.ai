import { act, render, screen, within, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import RestaurantProvider from '../src/app/RestaurantProvider';
import LiveInventoryPage from '../src/features/inventory/LiveInventoryPage';
import ConnectionPage from '../src/features/connection/ConnectionPage';
import { apiResponse, balances, ingredients, json } from './liveFixtures';

function mount(path = '/inventory/live') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <RestaurantProvider>
        <Routes>
          <Route path="/inventory/live" element={<LiveInventoryPage />} />
          <Route path="/connection" element={<ConnectionPage />} />
        </Routes>
      </RestaurantProvider>
    </MemoryRouter>,
  );
}
/** The header's restaurant segmented control (aria-pressed buttons). */
const restaurantGroup = () =>
  screen.findByRole('group', { name: 'Restaurant' });
async function pick(name: string) {
  const user = userEvent.setup();
  await user.click(
    within(await restaurantGroup()).getByRole('button', { name }),
  );
  return user;
}
const selectRiver = () => pick('River Kitchen');
const table = () => screen.findByRole('table', { name: 'Ingredients' });
const rowWith = (text: string) =>
  screen.getAllByRole('row').find((r) => r.textContent?.includes(text))!;

describe('Live saved inventory', () => {
  it('waits for selection, displays exact named balances, inactive/unknown rows and searches without inventing risk', async () => {
    const fetchMock = vi.fn((url: string) => Promise.resolve(apiResponse(url)));
    vi.stubGlobal('fetch', fetchMock);
    mount();
    expect(
      screen.getByRole('status', { name: 'Loading data' }),
    ).toBeInTheDocument();
    await restaurantGroup();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(
      screen.getByRole('heading', { name: 'Choose a restaurant' }),
    ).toBeInTheDocument();
    const user = await selectRiver();
    await within(await table()).findByText('99999999.9999');
    const rice = rowWith('#3 ·');
    expect(rice).toHaveTextContent('grams');
    expect(rice).toHaveTextContent('Jan 14, 2026'); // Date is rendered in Los Angeles, not UTC.
    const inactive = rowWith('#5 ·');
    expect(inactive).toHaveTextContent('Inactive');
    expect(inactive).toHaveTextContent('0.00');
    expect(inactive).toHaveTextContent('bags');
    const tomato = rowWith('Tomato');
    expect(tomato).toHaveTextContent('Not recorded');
    expect(tomato).not.toHaveTextContent('0.00');
    const orphan = rowWith('#99 ·');
    expect(orphan).toHaveTextContent('Missing ingredient details');
    expect(orphan).toHaveTextContent('Unknown');
    expect(screen.getByRole('alert')).toHaveTextContent(
      'no matching ingredient details',
    );
    expect(within(await table()).getByText('2.50')).toBeInTheDocument();
    expect(screen.queryByText('Mozzarella')).not.toBeInTheDocument();
    // Live data has no thresholds: no low-stock filter or reorder suggestions.
    expect(
      screen.queryByRole('button', { name: 'Needs attention' }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull();
    const search = screen.getByRole('searchbox', {
      name: 'Search name or ingredient ID',
    });
    await user.type(search, '99');
    expect(screen.queryByText('99999999.9999')).not.toBeInTheDocument();
    expect(within(await table()).getByText('2.50')).toBeInTheDocument();
    await user.clear(search);
    await user.type(search, 'not-present');
    expect(screen.getByText('No matching ingredients')).toBeInTheDocument();
  });
  it('opens an ingredient sheet with the exact balance and no invented thresholds', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) => Promise.resolve(apiResponse(url))),
    );
    mount();
    const user = await selectRiver();
    await within(await table()).findByText('99999999.9999');
    await user.click(screen.getByRole('button', { name: 'View Tomato' }));
    const dialog = screen.getByRole('dialog', { name: 'Tomato' });
    expect(dialog).toHaveTextContent('Not recorded');
    expect(dialog).not.toHaveTextContent('Minimum');
    await user.click(
      within(dialog).getAllByRole('button', { name: 'Close' })[0],
    );
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
  it.each(['server', 'network', 'shape', 'missing'] as const)(
    'shows %s failures, then retries without a demo fallback',
    async (failure) => {
      let fail = true;
      vi.stubGlobal(
        'fetch',
        vi.fn((url: string) => {
          if (fail && url.endsWith('/ingredients')) {
            if (failure === 'network')
              return Promise.reject(new TypeError('Failed to fetch'));
            return Promise.resolve(
              failure === 'server'
                ? json({}, 500)
                : failure === 'missing'
                  ? json({ detail: 'Restaurant not found.' }, 404)
                  : json([{ ...ingredients[0], unit_cost: 0.003 }]),
            );
          }
          return Promise.resolve(apiResponse(url));
        }),
      );
      mount();
      const user = await selectRiver();
      const error = await screen.findByRole('alert');
      expect(error).toHaveTextContent(
        failure === 'missing'
          ? 'restaurant no longer exists'
          : failure === 'server'
            ? '500'
            : failure === 'network'
              ? 'Unable to connect'
              : 'data format',
      );
      expect(
        screen.queryByText('No inventory records yet'),
      ).not.toBeInTheDocument();
      expect(screen.queryByText('99999999.9999')).not.toBeInTheDocument();
      fail = false;
      await user.click(
        within(error).getByRole('button', { name: 'Try again' }),
      );
      await within(await table()).findByText('99999999.9999');
    },
  );
  it('clears old results immediately and ignores late responses after switching restaurants', async () => {
    let resolveOld!: (response: Response) => void;
    let ingredientSignal: AbortSignal | undefined;
    const fetchMock = vi.fn((url: string, options: RequestInit) => {
      if (url.endsWith('/7/ingredients')) {
        ingredientSignal = options.signal as AbortSignal;
        return new Promise<Response>((resolve) => {
          resolveOld = resolve;
        });
      }
      return Promise.resolve(apiResponse(url));
    });
    vi.stubGlobal('fetch', fetchMock);
    mount();
    const user = await selectRiver();
    expect(
      screen.getByRole('status', { name: 'Loading data' }),
    ).toBeInTheDocument();
    await user.click(
      within(await restaurantGroup()).getByRole('button', {
        name: 'Harbor Cafe',
      }),
    );
    await screen.findByText('No inventory records yet');
    expect(ingredientSignal?.aborted).toBe(true);
    await act(async () => resolveOld(json(ingredients)));
    expect(screen.queryByText('99999999.9999')).not.toBeInTheDocument();
    expect(screen.getByText('No inventory records yet')).toBeInTheDocument();
  });
  it('clears shown balances when switching and invalidates a removed restaurant on list refresh', async () => {
    let removed = false;
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          removed && url.endsWith('/restaurants') ? json([]) : apiResponse(url),
        ),
      ),
    );
    mount();
    const user = await selectRiver();
    await within(await table()).findByText('99999999.9999');
    await user.click(
      within(await restaurantGroup()).getByRole('button', {
        name: 'Harbor Cafe',
      }),
    );
    expect(screen.queryByText('99999999.9999')).not.toBeInTheDocument();
    await screen.findByText('No inventory records yet');
    removed = true;
    await user.click(
      screen.getByRole('button', { name: 'Refresh restaurants and balances' }),
    );
    await screen.findByText('No restaurants yet');
    expect(
      screen.queryByRole('heading', { name: 'Your inventory' }),
    ).not.toBeInTheDocument();
  });
  it('re-reads balances from the header refresh', async () => {
    let quantity = '99999999.9999';
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith('/7/inventory')
            ? json([{ ...balances[0], quantity_on_hand: quantity }])
            : apiResponse(url),
        ),
      ),
    );
    mount();
    const user = await selectRiver();
    await within(await table()).findByText('99999999.9999');
    quantity = '12.5000';
    await user.click(
      screen.getByRole('button', { name: 'Refresh restaurants and balances' }),
    );
    await within(await table()).findByText('12.50');
  });
  it('keeps restaurant selection when navigating from the connection screen', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) => Promise.resolve(apiResponse(url))),
    );
    mount('/connection');
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Test connection' }));
    await user.click(
      await screen.findByRole('button', { name: /River Kitchen/ }),
    );
    expect(
      (await screen.findAllByText(balances[0].quantity_on_hand)).length,
    ).toBeGreaterThan(0);
    await user.click(screen.getByRole('link', { name: 'Open live inventory' }));
    await waitFor(() =>
      expect(
        within(screen.getByRole('group', { name: 'Restaurant' })).getByRole(
          'button',
          { name: 'River Kitchen' },
        ),
      ).toHaveAttribute('aria-pressed', 'true'),
    );
    await within(await table()).findByText('99999999.9999');
    expect(within(await table()).getByText('Tomato')).toBeInTheDocument();
  });
});
