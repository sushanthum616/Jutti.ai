import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import RestaurantProvider from '../src/app/RestaurantProvider';
import LiveOrdersPage from '../src/features/orders/LiveOrdersPage';
import { restaurants, json } from './liveFixtures';
const orders = [1, 2].map((id) => ({
  id,
  restaurant_id: 7,
  status: id === 1 ? 'completed' : 'open',
  created_at: '2026-01-15T00:30:00Z',
  completed_at: null,
  recorded_by_user_id: null,
}));
const items = [11, 12].map((id) => ({
  id,
  restaurant_id: 7,
  order_id: 1,
  menu_item_id: 3,
  quantity: 2,
  sale_price: '99999999.99',
}));
function response(url: string) {
  if (url.endsWith('/restaurants')) return json(restaurants);
  if (url.endsWith('/7/orders')) return json(orders);
  if (url.endsWith('/1/items')) return json(items);
  return json([]);
}
function mount() {
  render(
    <MemoryRouter>
      <RestaurantProvider>
        <LiveOrdersPage />
      </RestaurantProvider>
    </MemoryRouter>,
  );
}
const pick = async (user: ReturnType<typeof userEvent.setup>, name: string) =>
  user.click(
    within(await screen.findByRole('group', { name: 'Restaurant' })).getByRole(
      'button',
      { name },
    ),
  );
const table = () => screen.getByRole('table', { name: 'Saved orders' });
async function select() {
  const user = userEvent.setup();
  await pick(user, 'River Kitchen');
  await screen.findByRole('button', { name: 'View order #1' });
  return user;
}
describe('Live orders', () => {
  it('waits for selection, preserves repeated lines and exact prices, and clears details on refresh', async () => {
    const fetcher = vi.fn((url: string) => Promise.resolve(response(url)));
    vi.stubGlobal('fetch', fetcher);
    mount();
    await screen.findByRole('group', { name: 'Restaurant' });
    expect(screen.getByText('Choose a restaurant')).toBeVisible();
    expect(fetcher).toHaveBeenCalledTimes(1);
    const user = await select();
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(within(table()).getAllByText(/Jan 14/)).toHaveLength(2);
    await user.click(screen.getByRole('button', { name: 'View order #1' }));
    expect(await screen.findAllByText('USD 99999999.99')).toHaveLength(2);
    expect(
      within(screen.getByRole('table', { name: 'Order items' })).getAllByText(
        'Item #3',
      ),
    ).toHaveLength(2);
    await user.click(screen.getByRole('button', { name: 'Refresh orders' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    await screen.findByRole('button', { name: 'View order #1' });
    expect(fetcher).toHaveBeenCalledTimes(4);
  });
  it('ignores late item responses after order and restaurant changes', async () => {
    let resolve!: (value: Response) => void;
    let signal: AbortSignal | null | undefined;
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, options: RequestInit) => {
        if (url.endsWith('/1/items')) {
          signal = options.signal;
          return new Promise<Response>((r) => {
            resolve = r;
          });
        }
        return Promise.resolve(response(url));
      }),
    );
    mount();
    const user = await select();
    await user.click(screen.getByRole('button', { name: 'View order #1' }));
    await user.click(screen.getByRole('button', { name: 'View order #2' }));
    await screen.findByText('No saved items');
    expect(signal?.aborted).toBe(true);
    await act(async () => resolve(json(items)));
    expect(screen.queryByText('USD 99999999.99')).not.toBeInTheDocument();
    await pick(user, 'Harbor Cafe');
    await screen.findByText('No saved orders yet');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
  it('shows item failures separately from empty success and retries', async () => {
    let fail = true;
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          fail && url.endsWith('/1/items')
            ? json({ detail: 'Order not found.' }, 404)
            : response(url),
        ),
      ),
    );
    mount();
    const user = await select();
    await user.click(screen.getByRole('button', { name: 'View order #1' }));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('order is unavailable');
    expect(screen.queryByText('No saved items')).not.toBeInTheDocument();
    fail = false;
    await user.click(within(alert).getByRole('button', { name: 'Try again' }));
    await screen.findAllByText('USD 99999999.99');
  });
  it('removes orders when the remembered restaurant disappears', async () => {
    let removed = false;
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          removed && url.endsWith('/restaurants') ? json([]) : response(url),
        ),
      ),
    );
    mount();
    const user = await select();
    removed = true;
    await user.click(
      screen.getByRole('button', { name: 'Refresh restaurants' }),
    );
    await screen.findByText('No restaurants yet');
    expect(
      screen.queryByRole('button', { name: 'View order #1' }),
    ).not.toBeInTheDocument();
  });
  it.each(['restaurant', 'orders'])(
    'distinguishes %s list failure from empty success and retries',
    async (stage) => {
      let fail = true;
      vi.stubGlobal(
        'fetch',
        vi.fn((url: string) =>
          Promise.resolve(
            fail &&
              url.endsWith(
                stage === 'restaurant' ? '/restaurants' : '/7/orders',
              )
              ? json({ detail: 'Unavailable' }, 500)
              : response(url),
          ),
        ),
      );
      mount();
      const user = userEvent.setup();
      if (stage === 'orders') await pick(user, 'River Kitchen');
      const alert = await screen.findByRole('alert');
      expect(screen.queryByText('No saved orders yet')).not.toBeInTheDocument();
      expect(screen.queryByText('No restaurants yet')).not.toBeInTheDocument();
      fail = false;
      await user.click(
        within(alert).getByRole('button', { name: 'Try again' }),
      );
      if (stage === 'restaurant') await pick(user, 'River Kitchen');
      expect(
        await screen.findByRole('button', { name: 'View order #1' }),
      ).toBeVisible();
    },
  );
  it.each(['restaurant', 'refresh'])(
    'cancels pending item reads on %s changes',
    async (change) => {
      let finish!: (value: Response) => void;
      let signal: AbortSignal | null | undefined;
      vi.stubGlobal(
        'fetch',
        vi.fn((url: string, options: RequestInit) => {
          if (url.endsWith('/1/items')) {
            signal = options.signal;
            return new Promise<Response>((resolve) => {
              finish = resolve;
            });
          }
          return Promise.resolve(response(url));
        }),
      );
      mount();
      const user = await select();
      await user.click(screen.getByRole('button', { name: 'View order #1' }));
      expect(
        screen.getByRole('status', { name: 'Loading saved lines…' }),
      ).toBeVisible();
      if (change === 'restaurant') await pick(user, 'Harbor Cafe');
      else
        await user.click(
          screen.getByRole('button', { name: 'Refresh orders' }),
        );
      expect(signal?.aborted).toBe(true);
      await act(async () => finish(json(items)));
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(screen.queryByText('USD 99999999.99')).not.toBeInTheDocument();
    },
  );
  it('ignores a late orders list after switching restaurants', async () => {
    let finish!: (value: Response) => void;
    let signal: AbortSignal | null | undefined;
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, options: RequestInit) => {
        if (url.endsWith('/7/orders')) {
          signal = options.signal;
          return new Promise<Response>((resolve) => {
            finish = resolve;
          });
        }
        return Promise.resolve(response(url));
      }),
    );
    mount();
    const user = userEvent.setup();
    await pick(user, 'River Kitchen');
    expect(
      screen.getByRole('status', {
        name: 'Reading saved orders from your POS…',
      }),
    ).toBeVisible();
    await pick(user, 'Harbor Cafe');
    expect(signal?.aborted).toBe(true);
    await screen.findByText('No saved orders yet');
    await act(async () => finish(json(orders)));
    expect(
      screen.queryByRole('button', { name: 'View order #1' }),
    ).not.toBeInTheDocument();
  });
  it('renders cancelled status, saved recorder IDs and zero captured price without invented totals', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith('/7/orders')
            ? json([
                {
                  ...orders[0],
                  status: 'cancelled',
                  recorded_by_user_id: 9,
                  completed_at: '2026-01-15T01:00:00Z',
                },
              ])
            : url.endsWith('/1/items')
              ? json([{ ...items[0], sale_price: '0.00' }])
              : response(url),
        ),
      ),
    );
    mount();
    const user = await select();
    expect(within(table()).getByText('Cancelled')).toBeVisible();
    expect(within(table()).getByText('by User #9')).toBeVisible();
    expect(within(table()).getByText(/Jan 14/)).toBeVisible();
    expect(within(table()).getByText('Done 5:00 PM')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'View order #1' }));
    expect(await screen.findByText('USD 0.00')).toBeVisible();
    const dialog = screen.getByRole('dialog');
    expect(dialog).toHaveTextContent('Jan 14, 2026');
    expect(dialog).toHaveTextContent('Jan 14, 2026, 5:00:00 PM');
    expect(dialog).not.toHaveTextContent('Order total');
    expect(
      screen.queryByRole('columnheader', { name: 'Total' }),
    ).not.toBeInTheDocument();
  });
});
