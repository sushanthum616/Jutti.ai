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
async function setup() {
  mount();
  const user = userEvent.setup();
  await user.selectOptions(
    await screen.findByRole('combobox', { name: 'Restaurant' }),
    '7',
  );
  await user.selectOptions(
    await screen.findByRole('combobox', { name: 'Menu item' }),
    '2',
  );
  await user.click(screen.getByRole('button', { name: 'Add item' }));
  fireEvent.change(screen.getByLabelText('Whole quantity for menu 2'), {
    target: { value: '60' },
  });
  return user;
}
const submit = () =>
  fireEvent.click(screen.getByRole('button', { name: 'Preview shortages' }));
describe('Live shortage plan', () => {
  it('requires submission and renders exact values, distinct stock statuses, units and saved local dates', async () => {
    const mock = mockApi();
    await setup();
    expect(mock.mock.calls.some(([url]) => url.includes('/preview'))).toBe(
      false,
    );
    submit();
    const table = await screen.findByRole('table');
    expect(within(table).getAllByText('9007199254740993.0001')).toHaveLength(2);
    expect(within(table).getAllByText('Unknown')).toHaveLength(2);
    expect(within(table).getAllByText('0.00')).toHaveLength(2);
    expect(within(table).getByText('2.00')).toBeVisible();
    expect(within(table).getByText('10.00')).toBeVisible();
    expect(within(table).getByText('15.00')).toBeVisible();
    expect(within(table).getByText('Stock unknown')).toBeVisible();
    expect(within(table).getByText('Sufficient for this plan')).toBeVisible();
    expect(within(table).getByText('Shortage for this plan')).toBeVisible();
    expect(within(table).getByText('No saved record')).toBeVisible();
    expect(within(table).getAllByText(/Jan 14, 2026/)).toHaveLength(2);
    expect(screen.getByText(/Rice side \(#2\): 60 whole units/)).toBeVisible();
    const request = mock.mock.calls.find(([url]) => url.includes('/preview'))!;
    expect(JSON.parse(request[1]!.body as string)).toEqual({
      items: preview.items,
    });
  });
  it.each(['', '0', '-1', '1.5', '1e3', '2147483648'])(
    'rejects whole quantity %s without HTTP',
    async (value) => {
      const mock = mockApi();
      await setup();
      fireEvent.change(screen.getByLabelText('Whole quantity for menu 2'), {
        target: { value },
      });
      submit();
      expect(screen.getByRole('alert')).toHaveTextContent('whole quantities');
      expect(mock.mock.calls.some(([url]) => url.includes('/preview'))).toBe(
        false,
      );
    },
  );
  it('keeps duplicate-named inactive choices distinct and removes items', async () => {
    mockApi();
    const user = await setup();
    const select = screen.getByRole('combobox', { name: 'Menu item' });
    expect(
      within(select).queryByRole('option', { name: /#2/ }),
    ).not.toBeInTheDocument();
    await user.selectOptions(select, '4');
    await user.click(screen.getByRole('button', { name: 'Add item' }));
    expect(screen.getByText('Menu #4 · Inactive')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Remove menu 2' }));
    expect(
      screen.queryByLabelText('Whole quantity for menu 2'),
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
      await screen.findByRole('alert');
      expect(screen.queryByRole('table')).not.toBeInTheDocument();
      expect(screen.getByLabelText('Whole quantity for menu 2')).toHaveValue(
        '60',
      );
      fail = false;
      await user.click(screen.getByRole('button', { name: 'Try again' }));
      expect(await screen.findByRole('table')).toBeVisible();
    },
  );
  it('clears results on edits, menu refresh and restaurant switch', async () => {
    mockApi();
    const user = await setup();
    submit();
    await screen.findByRole('table');
    fireEvent.change(screen.getByLabelText('Whole quantity for menu 2'), {
      target: { value: '61' },
    });
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Whole quantity for menu 2'), {
      target: { value: '60' },
    });
    submit();
    await screen.findByRole('table');
    await user.click(
      screen.getByRole('button', { name: 'Refresh menu choices' }),
    );
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Whole quantity for menu 2')).toHaveValue(
      '60',
    );
    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Restaurant' }),
      '12',
    );
    expect(await screen.findByText('No menu items yet')).toBeVisible();
    expect(
      screen.queryByLabelText('Whole quantity for menu 2'),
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
        fireEvent.change(screen.getByLabelText('Whole quantity for menu 2'), {
          target: { value: '61' },
        });
      else
        await user.selectOptions(
          screen.getByRole('combobox', { name: 'Restaurant' }),
          '12',
        );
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
      screen.getByRole('button', { name: 'Refresh menu choices' }),
    );
    await screen.findByText('No menu items yet');
    expect(screen.getByText('Menu item unavailable')).toBeVisible();
    expect(
      screen.getByRole('button', { name: 'Preview shortages' }),
    ).toBeDisabled();
  });
});
