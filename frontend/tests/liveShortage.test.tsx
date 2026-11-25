import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import RestaurantProvider from '../src/app/RestaurantProvider';
import LiveShortagePage from '../src/features/inventory/LiveShortagePage';
import { json, restaurants } from './liveFixtures';
import { menus, preview } from './shortageFixtures';
function mount() {
  render(
    <MemoryRouter>
      <RestaurantProvider>
        <LiveShortagePage />
      </RestaurantProvider>
    </MemoryRouter>,
  );
}
function mockApi(
  handler: (url: string, options?: RequestInit) => Promise<Response> = () =>
    Promise.resolve(json(preview)),
) {
  const mock = vi.fn((url: string, options?: RequestInit) =>
    url.endsWith('/restaurants')
      ? Promise.resolve(json(restaurants))
      : url.includes('/menu-items')
        ? Promise.resolve(json(url.includes('/7/') ? menus : []))
        : handler(url, options),
  );
  vi.stubGlobal('fetch', mock);
  return mock;
}
const qtyName = (id: number) =>
  new RegExp(`^Whole quantity for .*\\(menu #${id}\\)$`);
const qty = (id: number) => screen.getByRole('textbox', { name: qtyName(id) });
const pickRestaurant = async (
  user: ReturnType<typeof userEvent.setup>,
  name: string,
) =>
  user.click(
    within(await screen.findByRole('group', { name: 'Restaurant' })).getByRole(
      'button',
      { name },
    ),
  );
async function addMenu(user: ReturnType<typeof userEvent.setup>, id: number) {
  await user.click(
    await screen.findByRole('button', { name: 'Add menu item' }),
  );
  const picker = screen.getByRole('dialog', { name: 'Choose a menu item' });
  await user.click(
    within(picker).getByRole('button', { name: new RegExp(`#${id}\\b`) }),
  );
}
async function setup() {
  mount();
  const user = userEvent.setup();
  await pickRestaurant(user, 'River Kitchen');
  await addMenu(user, 2);
  fireEvent.change(qty(2), { target: { value: '60' } });
  return user;
}
const planButton = () =>
  within(screen.getByRole('region', { name: 'Menu plan' })).getByRole(
    'button',
    {
      name: 'Preview shortages',
    },
  );
const submit = () => fireEvent.click(planButton());
const resultTable = () =>
  screen.findByRole('table', { name: 'Ingredients for this plan' });

describe('Live shortage plan', () => {
  it('requires submission and renders exact values, distinct stock statuses, units and saved local dates', async () => {
    const mock = mockApi();
    await setup();
    expect(mock.mock.calls.some(([url]) => url.includes('/preview'))).toBe(
      false,
    );
    expect(screen.getByText('No preview yet')).toBeInTheDocument();
    submit();
    const table = await resultTable();
    // Required quantity is shown exactly; the shortfall line repeats it with a minus.
    expect(within(table).getByText('9007199254740993.0001')).toBeVisible();
    expect(
      within(table).getByText('−9007199254740993.0001 grams'),
    ).toBeVisible();
    // Unknown stock is "Unknown" (stock cell + status), never zero.
    expect(within(table).getAllByText('Unknown')).toHaveLength(2);
    expect(within(table).getByText('0.00')).toBeVisible(); // saved stock of the short row
    expect(within(table).getByText('2.00')).toBeVisible();
    expect(within(table).getByText('10.00')).toBeVisible();
    expect(within(table).getByText('15.00')).toBeVisible();
    expect(within(table).getByText('Short')).toBeVisible();
    expect(within(table).getByText('Enough')).toBeVisible();
    expect(within(table).getByText(/no saved stock record/)).toBeVisible();
    expect(within(table).getAllByText(/Jan 14, 2026/)).toHaveLength(2);
    expect(screen.getByText('Rice side #2 × 60')).toBeVisible();
    expect(
      screen.getByRole('heading', {
        name: '1 ingredient runs short for this plan.',
      }),
    ).toBeInTheDocument();
    const request = mock.mock.calls.find(([url]) => url.includes('/preview'))!;
    expect(JSON.parse(request[1]!.body as string)).toEqual({
      items: preview.items,
    });
  });
  it('filters the result by status', async () => {
    mockApi();
    const user = await setup();
    submit();
    const table = await resultTable();
    await user.click(screen.getByRole('button', { name: /^Short/ }));
    expect(within(table).queryByText('Tomato')).not.toBeInTheDocument();
    expect(within(table).getByText('Short')).toBeVisible();
    await user.click(screen.getByRole('button', { name: /^All/ }));
    expect(within(table).getByText('Tomato')).toBeVisible();
  });
  it.each(['', '0', '-1', '1.5', '1e3', '2147483648'])(
    'rejects whole quantity %s without HTTP',
    async (value) => {
      const mock = mockApi();
      await setup();
      fireEvent.change(qty(2), { target: { value } });
      submit();
      expect(screen.getByRole('alert')).toHaveTextContent('whole quantities');
      expect(qty(2)).toHaveAttribute('aria-invalid', 'true');
      expect(mock.mock.calls.some(([url]) => url.includes('/preview'))).toBe(
        false,
      );
    },
  );
  it('keeps duplicate-named inactive choices distinct, steps quantities and removes items', async () => {
    mockApi();
    const user = await setup();
    await user.click(screen.getByRole('button', { name: 'Add menu item' }));
    const picker = screen.getByRole('dialog', { name: 'Choose a menu item' });
    expect(
      within(picker).queryByRole('button', { name: /#2\b/ }),
    ).not.toBeInTheDocument();
    await user.click(
      within(picker).getByRole('button', { name: /#4\b.*Inactive/ }),
    );
    const item4 = qty(4).closest('li')!;
    expect(item4).toHaveTextContent('Menu #4');
    expect(item4).toHaveTextContent('Inactive');
    await user.click(
      screen.getByRole('button', { name: 'Increase Rice side (menu #2)' }),
    );
    expect(qty(2)).toHaveValue('61');
    await user.click(
      screen.getByRole('button', { name: 'Decrease Rice side (menu #2)' }),
    );
    expect(qty(2)).toHaveValue('60');
    await user.click(
      screen.getByRole('button', {
        name: 'Remove Rice side (menu #2) from plan',
      }),
    );
    expect(
      screen.queryByRole('textbox', { name: qtyName(2) }),
    ).not.toBeInTheDocument();
  });
  it.each([404, 422, 500])(
    'retains input and retries after %s',
    async (status) => {
      let fail = true;
      mockApi(() =>
        Promise.resolve(
          fail ? json({ detail: 'Unavailable' }, status) : json(preview),
        ),
      );
      const user = await setup();
      submit();
      const alert = await screen.findByRole('alert');
      expect(screen.queryByRole('table')).not.toBeInTheDocument();
      expect(qty(2)).toHaveValue('60');
      fail = false;
      await user.click(
        within(alert).getByRole('button', { name: 'Try again' }),
      );
      expect(await resultTable()).toBeVisible();
    },
  );
  it('clears results on edits, menu refresh and restaurant switch', async () => {
    mockApi();
    const user = await setup();
    submit();
    await resultTable();
    fireEvent.change(qty(2), { target: { value: '61' } });
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(screen.getByText('Plan changed')).toBeInTheDocument();
    fireEvent.change(qty(2), { target: { value: '60' } });
    submit();
    await resultTable();
    await user.click(
      screen.getByRole('button', {
        name: 'Refresh restaurants and menu choices',
      }),
    );
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(qty(2)).toHaveValue('60');
    await pickRestaurant(user, 'Harbor Cafe');
    expect(await screen.findByText('No menu items yet')).toBeVisible();
    expect(
      screen.queryByRole('textbox', { name: qtyName(2) }),
    ).not.toBeInTheDocument();
  });
  it.each(['edit', 'restaurant'])(
    'cancels and ignores late results after %s',
    async (action) => {
      let finish!: (response: Response) => void;
      let signal: AbortSignal | null | undefined;
      mockApi((_url, options) => {
        signal = options?.signal;
        return new Promise((resolve) => {
          finish = resolve;
        });
      });
      const user = await setup();
      submit();
      if (action === 'edit')
        fireEvent.change(qty(2), { target: { value: '61' } });
      else await pickRestaurant(user, 'Harbor Cafe');
      expect(signal?.aborted).toBe(true);
      await act(async () => finish(json(preview)));
      expect(screen.queryByRole('table')).not.toBeInTheDocument();
    },
  );
  it('preserves the draft but rejects removed menu choices after refresh', async () => {
    let current = menus;
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          json(url.endsWith('/restaurants') ? restaurants : current),
        ),
      ),
    );
    const user = await setup();
    current = [];
    await user.click(
      screen.getByRole('button', {
        name: 'Refresh restaurants and menu choices',
      }),
    );
    await screen.findByText('No menu items yet');
    expect(screen.getByText('Menu item unavailable')).toBeVisible();
    expect(planButton()).toBeDisabled();
  });
});
