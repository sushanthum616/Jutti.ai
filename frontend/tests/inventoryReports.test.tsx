import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import RestaurantProvider from '../src/app/RestaurantProvider';
import LiveReportsPage from '../src/features/inventory/LiveReportsPage';
import {
  getHistory,
  getLowStock,
  getWaste,
  lowStockSchema,
  historySchema,
  wasteSchema,
} from '../src/features/inventory/reportApi';
import { restaurants, json } from './liveFixtures';
import { assessment, history, waste } from './reportFixtures';
const manager = {
  user: { id: 4, role: 'manager' as const, name: 'Test manager' },
  restaurant: { id: 7, name: 'Kitchen', currency: 'USD', timezone: 'UTC' },
};
const period = { start_date: '2026-01-14', end_date: '2026-01-15' };
function reply(url: string) {
  if (url.endsWith('/restaurants')) return json(restaurants);
  if (url.includes('/waste?')) {
    // Echo the requested dates so the strict contract check still applies.
    const query = new URL(url, 'http://test').searchParams;
    if (url.includes('/7/'))
      return json({
        ...waste,
        start_date: query.get('start_date'),
        end_date: query.get('end_date'),
      });
  }
  if (url.includes('/12/'))
    return json({ ...assessment, restaurant_id: 12, ingredients: [] });
  if (url.includes('/low-stock')) return json(assessment);
  if (url.includes('/history?')) return json(history);
  if (url.includes('/waste?')) return json(waste);
  throw Error('Unexpected request');
}
const pick = async (user: ReturnType<typeof userEvent.setup>, name: string) =>
  user.click(
    within(await screen.findByRole('group', { name: 'Restaurant' })).getByRole(
      'button',
      { name },
    ),
  );
function mount() {
  render(
    <MemoryRouter>
      <RestaurantProvider>
        <LiveReportsPage access={{ mode: 'checkpoint' }} />
      </RestaurantProvider>
    </MemoryRouter>,
  );
}
describe('Inventory reporting contracts', () => {
  it('preserves exact strings and requests scoped read routes', async () => {
    const fetcher = vi.fn((url: string) => Promise.resolve(reply(url)));
    vi.stubGlobal('fetch', fetcher);
    expect(await getLowStock(7)).toEqual(assessment);
    expect(
      await getHistory(manager, 'synthetic.access.token', 3, null),
    ).toEqual(history);
    expect(await getWaste(7, 3, period)).toEqual(waste);
    expect(fetcher.mock.calls.map((call) => call[0])).toEqual(
      expect.arrayContaining([
        expect.stringContaining('/7/ingredients/3/inventory/history?limit=50'),
        expect.stringContaining(
          '/7/ingredients/3/inventory/waste?start_date=2026-01-14&end_date=2026-01-15',
        ),
      ]),
    );
  });
  it.each(['scope', 'duplicate', 'unit', 'numeric', 'missing'])(
    'rejects malformed assessment: %s',
    async (failure) => {
      const bad = structuredClone(assessment);
      if (failure === 'scope') bad.restaurant_id = 12;
      if (failure === 'duplicate') bad.ingredients.push(bad.ingredients[0]);
      if (failure === 'unit') bad.ingredients[0].threshold_unit = 'bags';
      if (failure === 'numeric')
        Object.assign(bad.ingredients[0], { quantity_on_hand: 9.5 });
      if (failure === 'missing') bad.ingredients[0].stock_updated_at = null;
      vi.stubGlobal(
        'fetch',
        vi.fn(() => Promise.resolve(json(bad))),
      );
      await expect(getLowStock(7)).rejects.toThrow('data format');
    },
  );
  it('rejects wrong dates, wrong ingredient, unsafe counts and stale history cursors', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(json({ ...waste, end_date: '2026-01-16' }))),
    );
    await expect(getWaste(7, 3, period)).rejects.toThrow('data format');
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(json({ ...history, ingredient_id: 8 }))),
    );
    await expect(
      getHistory(manager, 'synthetic.access.token', 3, null),
    ).rejects.toThrow('verify the stock report');
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve(
          json({
            ...history,
            reconciliation: {
              ...history.reconciliation,
              movement_count: Number.MAX_SAFE_INTEGER + 1,
            },
          }),
        ),
      ),
    );
    await expect(
      getHistory(manager, 'synthetic.access.token', 3, null),
    ).rejects.toThrow('verify the stock report');
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(json(history))),
    );
    await expect(
      getHistory(manager, 'synthetic.access.token', 3, 2),
    ).rejects.toThrow('verify the stock report');
  });
  it('validates query input before network calls', async () => {
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    expect(() =>
      getHistory(manager, 'synthetic.access.token', 0, null),
    ).toThrow();
    expect(() =>
      getWaste(7, 3, { ...period, end_date: '2025-01-01' }),
    ).toThrow();
    expect(fetcher).not.toHaveBeenCalled();
  });
});
describe('Inventory reports screen', () => {
  it('loads selected details on demand, distinguishes missing stock, and submits explicit local dates', async () => {
    const fetcher = vi.fn((url: string) => Promise.resolve(reply(url)));
    vi.stubGlobal('fetch', fetcher);
    mount();
    const user = userEvent.setup();
    expect(await screen.findByText('Choose a restaurant')).toBeInTheDocument();
    await pick(user, 'River Kitchen');
    await screen.findByRole('cell', { name: 'Low stock' });
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(
      within(
        screen.getByRole('region', { name: 'Stock assessment' }),
      ).getAllByText('Not recorded'),
    ).toHaveLength(2);
    await user.click(
      screen.getByRole('button', { name: /^Inspect ingredient #3\b/ }),
    );
    await screen.findByText(/Movement history needs a signed-in owner/);
    expect(fetcher.mock.calls.some(([url]) => url.includes('/history?'))).toBe(
      false,
    );
    await user.click(screen.getByRole('tab', { name: 'Recorded waste' }));
    expect(
      screen.getByText('Choose dates, then load the report.'),
    ).toBeInTheDocument();
    expect(fetcher.mock.calls.some(([url]) => url.includes('/waste?'))).toBe(
      false,
    );
    await user.click(screen.getByRole('button', { name: 'Load waste report' }));
    await screen.findByText('0.50 grams');
    const wasteCall = fetcher.mock.calls.find(([url]) =>
      url.includes('/waste?'),
    );
    expect(wasteCall?.[0]).toMatch(
      /\/7\/ingredients\/3\/inventory\/waste\?start_date=\d{4}-\d{2}-\d{2}&end_date=\d{4}-\d{2}-\d{2}$/,
    );
    // Changing the dates drops the old result until the report is loaded again.
    const dates = within(screen.getByRole('tabpanel'))
      .getAllByRole('button')
      .find((b) => b.getAttribute('aria-haspopup') === 'dialog');
    await user.click(dates!);
    await user.click(screen.getByRole('button', { name: 'Yesterday' }));
    await user.click(screen.getByRole('button', { name: 'Use these dates' }));
    expect(screen.queryByText('0.50 grams')).not.toBeInTheDocument();
    await pick(user, 'Harbor Cafe');
    await screen.findByText('No ingredients recorded');
    expect(screen.queryByText('Damaged packaging')).not.toBeInTheDocument();
  });
  it('shows an assessment failure and retries without treating it as empty', async () => {
    let fail = true;
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          fail && url.includes('low-stock') ? json({}, 500) : reply(url),
        ),
      ),
    );
    mount();
    const user = userEvent.setup();
    await pick(user, 'River Kitchen');
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('500');
    expect(
      screen.queryByText('No ingredients recorded'),
    ).not.toBeInTheDocument();
    fail = false;
    await user.click(within(alert).getByRole('button', { name: 'Try again' }));
    await screen.findByRole('cell', { name: 'Low stock' });
  });
});

describe('Report semantic consistency', () => {
  it('rejects status/quantity contradictions and impossible reconciliation arithmetic', () => {
    const bad = structuredClone(assessment);
    bad.ingredients[0].status = 'above_threshold';
    expect(lowStockSchema.safeParse(bad).success).toBe(false);
    expect(
      historySchema.safeParse({
        ...history,
        reconciliation: {
          ...history.reconciliation,
          ledger_quantity: '8.0000',
        },
      }).success,
    ).toBe(false);
    expect(
      wasteSchema.safeParse({ ...waste, qualifying_waste_operation_count: 0 })
        .success,
    ).toBe(false);
  });
  it('validates descending paged snapshots without requiring the opening on each page', async () => {
    const page = {
      ...history,
      reconciliation: { ...history.reconciliation, movement_count: 52 },
      movements: Array.from({ length: 50 }, (_, i) => ({
        ...history.movements[0],
        movement_id: 52 - i,
        operation_id: 52 - i,
      })),
      next_before_movement_id: 3,
    };
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(json(page))
      .mockResolvedValueOnce(json(history));
    vi.stubGlobal('fetch', fetcher);
    expect(
      (await getHistory(manager, 'synthetic.access.token', 3, null))
        .next_before_movement_id,
    ).toBe(3);
    expect(
      (await getHistory(manager, 'synthetic.access.token', 3, 3)).movements,
    ).toHaveLength(2);
    expect(fetcher.mock.calls[1][0]).toContain('before_movement_id=3');
  });
  it('accepts historical reversal order references without exposing a write capability', () => {
    const row = {
      ...history,
      movements: [
        {
          ...history.movements[0],
          kind: 'reversal',
          quantity_delta: '0.5000',
          order_id: 5,
          reverses_operation_id: 1,
        },
      ],
    };
    expect(historySchema.safeParse(row).success).toBe(true);
  });
});
