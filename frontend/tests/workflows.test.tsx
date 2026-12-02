import { render, screen, within, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import InventoryPage from '../src/features/inventory/InventoryPage';
import OrdersPage from '../src/features/orders/OrdersPage';
import MenuPage from '../src/features/menu/MenuPage';
import AssistantPage from '../src/features/assistant/AssistantPage';
import ConnectionPage from '../src/features/connection/ConnectionPage';
import RestaurantProvider from '../src/app/RestaurantProvider';
const mount = (page: React.ReactNode, path = '/') =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <RestaurantProvider>{page}</RestaurantProvider>
    </MemoryRouter>,
  );
describe('Core manager workflows', () => {
  it('filters inventory, handles empty search, and opens ingredient details', async () => {
    const user = userEvent.setup();
    mount(<InventoryPage />);
    expect(
      screen.getByRole('status', { name: 'Loading data' }),
    ).toBeInTheDocument();
    const table = await screen.findByRole('table', { name: 'Ingredients' });
    await within(table).findByText('Mozzarella');
    const attention = screen.getByRole('button', { name: 'Needs attention' });
    await user.click(attention);
    expect(attention).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByText('Beef patties')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'View Mozzarella' }));
    const dialog = screen.getByRole('dialog', { name: 'Mozzarella' });
    expect(within(dialog).getByText('Valley Dairy Co.')).toBeInTheDocument();
    await user.click(
      within(dialog).getAllByRole('button', { name: 'Close' })[0],
    );
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    await user.type(
      screen.getByRole('searchbox', { name: 'Search name or ingredient ID' }),
      'no-such-ingredient',
    );
    expect(screen.getByText('No matching ingredients')).toBeInTheDocument();
  });
  it('paginates and filters orders with an inspectable receipt', async () => {
    const user = userEvent.setup();
    mount(<OrdersPage />);
    await screen.findByText('RP-1048');
    await user.click(screen.getByRole('button', { name: 'Next' }));
    expect(screen.queryByText('RP-1048')).not.toBeInTheDocument();
    await user.click(
      within(screen.getByRole('group', { name: 'Status' })).getByRole(
        'button',
        { name: 'Cancelled' },
      ),
    );
    expect(screen.getByText('RP-1036')).toBeInTheDocument();
    await user.click(
      screen.getByRole('button', { name: 'View order RP-1036' }),
    );
    expect(screen.getByRole('dialog')).toHaveTextContent('Order total');
  });
  it('opens deep-linked menu details and filters categories', async () => {
    const user = userEvent.setup();
    mount(<MenuPage />, '/menu?item=1');
    const dialog = await screen.findByRole('dialog', {
      name: 'Margherita Pizza',
    });
    expect(dialog).toHaveTextContent('Recipe ingredients');
    expect(within(dialog).getByText('Mozzarella')).toBeInTheDocument();
    expect(within(dialog).getByText('100 g')).toBeInTheDocument();
    await user.click(
      within(dialog).getAllByRole('button', { name: 'Close' })[0],
    );
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Salads' }));
    const table = screen.getByRole('table', { name: 'Dishes' });
    expect(within(table).getByText('Caesar Salad')).toBeInTheDocument();
    expect(
      within(table).queryByText('Margherita Pizza'),
    ).not.toBeInTheDocument();
    await user.type(
      screen.getByRole('searchbox', { name: 'Search menu' }),
      'no-such-dish',
    );
    expect(screen.getByText('No dishes found')).toBeInTheDocument();
  });
  it('requires a confirmation before recording an assistant approval', async () => {
    const user = userEvent.setup();
    mount(<AssistantPage />);
    await user.click(
      screen.getByRole('button', {
        name: 'Which ingredients are running low?',
      }),
    );
    await screen.findByText('Review mozzarella replenishment');
    expect(screen.getByText('pending', { exact: true })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Approve' }));
    expect(screen.getByRole('dialog')).toHaveTextContent(
      'will not place an order',
    );
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(screen.getByText('pending', { exact: true })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Approve' }));
    await user.click(screen.getByRole('button', { name: 'Confirm decision' }));
    await screen.findByText('approved', { exact: true });
    expect(
      screen.queryByRole('button', { name: 'Approve' }),
    ).not.toBeInTheDocument();
  });
  it('modifies a proposal with a manager note', async () => {
    const user = userEvent.setup();
    mount(<AssistantPage />);
    await user.click(
      screen.getByRole('button', {
        name: 'Which ingredients are running low?',
      }),
    );
    await screen.findByText('Review mozzarella replenishment');
    await user.click(screen.getByRole('button', { name: 'Modify' }));
    await user.clear(screen.getByRole('spinbutton'));
    await user.type(screen.getByRole('spinbutton'), '12');
    await user.type(
      screen.getByRole('textbox', { name: /Manager note/ }),
      'Extra weekend buffer',
    );
    await user.click(screen.getByRole('button', { name: 'Confirm decision' }));
    const status = await screen.findByText('modified', { exact: true });
    // The decided quantity on the recommendation card (the evidence list also
    // shows a highlighted "12 kg" in "12 kg minimum").
    const card = status.closest('.jt-ask-rec') as HTMLElement;
    expect(
      within(card).getByText('12 kg', { exact: true }),
    ).toBeInTheDocument();
  });
  it('loads saved backend balances only after explicitly connecting and selecting a restaurant', async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockImplementation((url: string) =>
      Promise.resolve(
        new Response(
          JSON.stringify(
            url.endsWith('/inventory')
              ? [
                  {
                    id: 4,
                    restaurant_id: 7,
                    ingredient_id: 9,
                    quantity_on_hand: '10000.0000',
                    updated_at: '2026-09-22T14:30:00Z',
                  },
                ]
              : [
                  {
                    id: 7,
                    name: 'Actual restaurant',
                    currency: 'USD',
                    timezone: 'UTC',
                    created_at: '2026-09-22T14:30:00Z',
                  },
                ],
          ),
          { status: 200 },
        ),
      ),
    );
    vi.stubGlobal('fetch', fetchMock);
    mount(<ConnectionPage />);
    expect(fetchMock).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Test connection' }));
    await user.click(
      await screen.findByRole('button', { name: /Actual restaurant/ }),
    );
    const balances = await screen.findByRole('table', {
      name: 'Saved inventory balances',
    });
    expect(within(balances).getByText('10000.00')).toBeInTheDocument();
    expect(fetchMock.mock.calls[1][0]).toContain('/restaurants/7/inventory');
  });
  it('shows an API error, retries, then displays the real empty state', async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(new Response('{}', { status: 500 }))
        .mockResolvedValue(new Response('[]', { status: 200 })),
    );
    mount(<ConnectionPage />);
    await user.click(screen.getByRole('button', { name: 'Test connection' }));
    await screen.findByRole('alert');
    expect(screen.queryByText('No restaurants yet')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    await waitFor(() =>
      expect(screen.getByText('No restaurants yet')).toBeInTheDocument(),
    );
  });
});
