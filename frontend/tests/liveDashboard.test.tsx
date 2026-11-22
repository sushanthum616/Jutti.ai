import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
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
async function selectAndLoad() {
  const user = userEvent.setup();
  await user.selectOptions(
    await screen.findByRole('combobox', { name: 'Restaurant' }),
    '7',
  );
  fireEvent.change(screen.getByLabelText('Start date'), {
    target: { value: '2026-01-15' },
  });
  fireEvent.change(screen.getByLabelText('End date'), {
    target: { value: '2026-01-15' },
  });
  await user.click(screen.getByRole('button', { name: 'Load summary' }));
  return user;
}
describe('Live dashboard reporting', () => {
  it('waits for explicit dates and renders only exact live metrics with returned context', async () => {
    const fetchMock = vi.fn((url: string) =>
      Promise.resolve(
        url.includes('/dashboard/summary?')
          ? json({
              ...summary,
              currency: 'NPR',
              sales_revenue: '9007199254740993.01',
            })
          : apiResponse(url),
      ),
    );
    vi.stubGlobal('fetch', fetchMock);
    mount();
    await screen.findByRole('combobox');
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const user = await selectAndLoad();
    await screen.findByText('NPR 9007199254740993.01');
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
    await user.click(
      screen.getByRole('link', {
        name: 'Saved inventory preview',
      }),
    );
    expect(await screen.findByRole('combobox')).toHaveValue('7');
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
              : json({
                  ...summary,
                  completed_order_count,
                  sales_revenue: '0.00',
                }),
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
  it('validates reversed and oversized dates before loading, without silently changing them', async () => {
    const fetchMock = vi.fn((url: string) => Promise.resolve(apiResponse(url)));
    vi.stubGlobal('fetch', fetchMock);
    mount();
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByRole('combobox'), '7');
    fireEvent.change(screen.getByLabelText('Start date'), {
      target: { value: '2026-02-01' },
    });
    fireEvent.change(screen.getByLabelText('End date'), {
      target: { value: '2026-01-01' },
    });
    await user.click(screen.getByRole('button', { name: 'Load summary' }));
    expect(screen.getByRole('alert')).toHaveTextContent('on or after');
    fireEvent.change(screen.getByLabelText('End date'), {
      target: { value: '2027-03-01' },
    });
    await user.click(screen.getByRole('button', { name: 'Load summary' }));
    expect(screen.getByRole('alert')).toHaveTextContent('366 days');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
  it.each(['500', '422', 'network', 'json', 'scope'])(
    'keeps inputs and retries a %s failure without zero/demo fallback',
    async (failure) => {
      let fail = true;
      vi.stubGlobal(
        'fetch',
        vi.fn((url: string) => {
          if (url.endsWith('/restaurants'))
            return Promise.resolve(json(restaurants));
          if (!fail) return Promise.resolve(json(summary));
          if (failure === 'network')
            return Promise.reject(new TypeError('Failed to fetch'));
          if (failure === 'json')
            return Promise.resolve(new Response('<html>failure</html>'));
          if (failure === 'scope')
            return Promise.resolve(json({ ...summary, restaurant_id: 12 }));
          return Promise.resolve(json({ detail: [] }, Number(failure)));
        }),
      );
      mount();
      const user = await selectAndLoad();
      const alert = await screen.findByRole('alert');
      expect(screen.getByLabelText('Start date')).toHaveValue('2026-01-15');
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
  it('aborts an old period and prevents its late totals appearing after a date edit', async () => {
    let resolveOld!: (response: Response) => void;
    let signal: AbortSignal | undefined;
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, options: RequestInit) => {
        if (url.endsWith('/restaurants'))
          return Promise.resolve(json(restaurants));
        if (url.includes('end_date=2026-01-15')) {
          signal = options.signal as AbortSignal;
          return new Promise<Response>((resolve) => {
            resolveOld = resolve;
          });
        }
        return Promise.resolve(
          json({ ...summary, end_date: '2026-01-16', sales_revenue: '54.00' }),
        );
      }),
    );
    mount();
    const user = await selectAndLoad();
    expect(
      screen.getByRole('status', { name: 'Loading data' }),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('End date'), {
      target: { value: '2026-01-16' },
    });
    expect(signal?.aborted).toBe(true);
    await user.click(screen.getByRole('button', { name: 'Load summary' }));
    await screen.findByText('USD 54.00');
    await act(async () => resolveOld(json(summary)));
    expect(screen.queryByText('USD 27.00')).not.toBeInTheDocument();
    expect(screen.getByText('USD 54.00')).toBeInTheDocument();
    await user.selectOptions(screen.getByRole('combobox'), '12');
    expect(screen.queryByText('USD 54.00')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Start date')).toHaveValue('');
  });
  it('distinguishes an empty restaurant list from an unavailable backend', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json([])));
    mount();
    await screen.findByText('No restaurants yet');
    expect(
      screen.queryByRole('button', { name: 'Load summary' }),
    ).not.toBeInTheDocument();
  });
});
