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
async function selectRiver() {
  const user = userEvent.setup();
  await user.selectOptions(
    await screen.findByRole('combobox', { name: 'Restaurant' }),
    '7',
  );
  return user;
}
describe('Live saved inventory', () => {
  it('waits for selection, displays exact named balances, inactive/unknown rows and searches without inventing risk', async () => {
    const fetchMock = vi.fn((url: string) => Promise.resolve(apiResponse(url)));
    vi.stubGlobal('fetch', fetchMock);
    mount();
    expect(
      screen.getByRole('status', { name: 'Loading data' }),
    ).toBeInTheDocument();
    await screen.findByRole('combobox');
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const user = await selectRiver();
    await screen.findByText('99999999.9999');
    const rice = screen
      .getAllByRole('row')
      .find((r) => r.textContent?.includes('Ingredient #3'))!;
    expect(rice).toHaveTextContent('grams');
    expect(rice).toHaveTextContent('Jan 14, 2026'); // Date is rendered in Los Angeles, not UTC.
    const inactive = screen
      .getAllByRole('row')
      .find((r) => r.textContent?.includes('Ingredient #5'))!;
    expect(inactive).toHaveTextContent('Inactive');
    expect(inactive).toHaveTextContent('0.0000');
    expect(inactive).toHaveTextContent('bags');
    const tomato = screen
      .getAllByRole('row')
      .find((r) => r.textContent?.includes('Tomato'))!;
    expect(tomato).toHaveTextContent('Not recorded');
    expect(tomato).not.toHaveTextContent('0.0000');
    expect(screen.getByRole('alert')).toHaveTextContent(
      'no matching ingredient details',
    );
    expect(screen.getByText('2.5000')).toBeInTheDocument();
    expect(screen.queryByText('Mozzarella')).not.toBeInTheDocument();
    await user.type(
      screen.getByRole('textbox', { name: 'Search live ingredients' }),
      '99',
    );
    expect(screen.queryByText('99999999.9999')).not.toBeInTheDocument();
    expect(screen.getByText('2.5000')).toBeInTheDocument();
    await user.clear(
      screen.getByRole('textbox', { name: 'Search live ingredients' }),
    );
    await user.type(
      screen.getByRole('textbox', { name: 'Search live ingredients' }),
      'not-present',
    );
    expect(screen.getByText('No matching ingredients')).toBeInTheDocument();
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
        screen.queryByText('No inventory records'),
      ).not.toBeInTheDocument();
      expect(screen.queryByText('99999999.9999')).not.toBeInTheDocument();
      fail = false;
      await user.click(
        within(error).getByRole('button', { name: 'Try again' }),
      );
      await screen.findByText('99999999.9999');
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
    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Restaurant' }),
      '12',
    );
    await screen.findByText('No inventory records');
    expect(ingredientSignal?.aborted).toBe(true);
    await act(async () => resolveOld(json(ingredients)));
    expect(screen.queryByText('99999999.9999')).not.toBeInTheDocument();
    expect(screen.getByText('No inventory records')).toBeInTheDocument();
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
    await screen.findByText('99999999.9999');
    await user.selectOptions(screen.getByRole('combobox'), '12');
    expect(screen.queryByText('99999999.9999')).not.toBeInTheDocument();
    await screen.findByText('No inventory records');
    removed = true;
    await user.click(
      screen.getByRole('button', { name: 'Refresh restaurants' }),
    );
    await screen.findByText('No restaurants yet');
    expect(
      screen.queryByText('Saved inventory', { exact: true }),
    ).not.toBeInTheDocument();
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
    await screen.findByText(balances[0].quantity_on_hand);
    await user.click(screen.getByRole('link', { name: 'Open live inventory' }));
    await waitFor(() =>
      expect(screen.getByRole('combobox', { name: 'Restaurant' })).toHaveValue(
        '7',
      ),
    );
    await screen.findByText('99999999.9999');
    expect(screen.getByText('Tomato')).toBeInTheDocument();
  });
});
