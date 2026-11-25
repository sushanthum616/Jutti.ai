import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import LiveReportsPage from '../src/features/inventory/LiveReportsPage';
import App from '../src/app/App';
import Shell from '../src/app/Shell';
import { RestaurantContext } from '../src/app/restaurantContext';
import {
  getCurrentUser,
  type AccountSession,
} from '../src/features/auth/currentUserApi';
import { assessment, history } from './reportFixtures';
import { json } from './liveFixtures';

const token = 'synthetic.access.token';
const base = 'http://127.0.0.1:8000/api/v1';
const account = (role: 'owner' | 'manager' | 'staff' = 'manager', id = 7) => ({
  user: { id: 42, name: 'Test manager', role },
  restaurant: {
    id,
    name: id === 7 ? 'River Kitchen' : 'Harbor Cafe',
    currency: 'USD',
    timezone: 'America/Los_Angeles',
  },
});
const session = (accessToken = token): AccountSession => ({
  accessToken,
  expiresAt: Date.now() + 60_000,
});
function view(current: AccountSession | null) {
  return (
    <MemoryRouter>
      <LiveReportsPage access={{ mode: 'account', session: current }} />
    </MemoryRouter>
  );
}
function response(url: string) {
  if (url.endsWith('/auth/me')) return json(account());
  if (url.endsWith('/restaurants/7/inventory/low-stock'))
    return json(assessment);
  if (url.includes('/7/ingredients/3/inventory/history?')) return json(history);
  throw new Error('Unexpected test request');
}
beforeEach(() => {
  vi.stubEnv('VITE_API_BASE_URL', base);
  vi.stubGlobal(
    'matchMedia',
    vi.fn(() => ({
      matches: false,
      media: '',
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  );
});

describe('Account credential transport', () => {
  it.each([
    'not a URL',
    'http://backend.example/api/v1',
    'https://user:password@backend.example/api/v1',
    'https://backend.example/api/v1?redirect=elsewhere',
  ])('rejects unsafe account target %s before fetch', async (target) => {
    vi.stubEnv('VITE_API_BASE_URL', target);
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    await expect(getCurrentUser(token)).rejects.toMatchObject({
      kind: 'unavailable',
    });
    expect(fetcher).not.toHaveBeenCalled();
  });

  it('rejects a pre-aborted account lookup without fetching', async () => {
    const controller = new AbortController();
    controller.abort();
    const listener = vi.spyOn(controller.signal, 'addEventListener');
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    await expect(
      getCurrentUser(token, controller.signal),
    ).rejects.toMatchObject({ kind: 'cancelled' });
    expect(listener).not.toHaveBeenCalled();
    expect(fetcher).not.toHaveBeenCalled();
  });
});

describe('Account page', () => {
  it('renders the signed-out account page inside the JUTTI.AI app frame without account requests', async () => {
    window.history.replaceState({}, '', '/account');
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    render(<App />);
    expect(
      await screen.findByRole(
        'heading',
        { name: 'Sign in to see your account' },
        { timeout: 5000 },
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText('Please sign in to verify your restaurant membership.', {
        exact: false,
      }),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute(
      'href',
      '/login',
    );
    expect(
      screen.getByRole('navigation', { name: 'Main' }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Sign out' }),
    ).not.toBeInTheDocument();
    expect(fetcher).not.toHaveBeenCalled();
  });
});

describe('Account-scoped low-stock consumer', () => {
  it('wires account access through the normal application report route', async () => {
    window.history.replaceState({}, '', '/inventory/reports');
    const fetcher = vi.fn((url: string) => Promise.resolve(response(url)));
    vi.stubGlobal('fetch', fetcher);
    render(<App reportsAccess={{ mode: 'account', session: session() }} />);
    await screen.findByRole(
      'region',
      { name: 'Stock assessment' },
      { timeout: 5000 },
    );
    expect(screen.getByText('Account workspace')).toBeInTheDocument();
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
      base + '/auth/me',
      base + '/restaurants/7/inventory/low-stock',
    ]);
    expect(
      screen.queryByRole('combobox', { name: 'Restaurant' }),
    ).not.toBeInTheDocument();
  });

  it('labels account reports without borrowing a checkpoint restaurant selection', () => {
    render(
      <MemoryRouter initialEntries={['/inventory/reports']}>
        <RestaurantContext.Provider
          value={{
            restaurant: {
              ...account('manager', 12).restaurant,
              created_at: '2026-01-15T12:00:00Z',
            },
            selectRestaurant: vi.fn(),
          }}
        >
          <Shell reportsAccountMode />
        </RestaurantContext.Provider>
      </MemoryRouter>,
    );
    expect(screen.getByText('Account workspace')).toBeInTheDocument();
    expect(screen.queryByText('Harbor Cafe')).not.toBeInTheDocument();
  });

  it.each(['owner', 'manager'] as const)(
    'uses server membership and Bearer credentials for %s',
    async (role) => {
      const fetcher = vi.fn<
        (url: string, options?: RequestInit) => Promise<Response>
      >((url) =>
        Promise.resolve(
          url.endsWith('/auth/me') ? json(account(role)) : response(url),
        ),
      );
      vi.stubGlobal('fetch', fetcher);
      render(view(session()));
      await screen.findByRole('cell', { name: 'Low stock' });
      expect(screen.queryByRole('combobox')).not.toBeInTheDocument();
      expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
        base + '/auth/me',
        base + '/restaurants/7/inventory/low-stock',
      ]);
      for (const [, options] of fetcher.mock.calls) {
        expect(options).toMatchObject({
          method: 'GET',
          credentials: 'omit',
          cache: 'no-store',
          redirect: 'error',
          headers: { Authorization: 'Bearer ' + token },
        });
        expect(options?.body).toBeUndefined();
      }
      expect(
        screen.getByRole('cell', { name: 'Stock not recorded' }),
      ).toBeInTheDocument();
    },
  );

  it('defaults to signed out and makes no anonymous report request', () => {
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    render(
      <MemoryRouter>
        <LiveReportsPage />
      </MemoryRouter>,
    );
    expect(
      screen.getByRole('link', { name: 'Go to sign in' }),
    ).toBeInTheDocument();
    expect(fetcher).not.toHaveBeenCalled();
  });

  it('denies staff before fetching the report', async () => {
    const fetcher = vi.fn(() => Promise.resolve(json(account('staff'))));
    vi.stubGlobal('fetch', fetcher);
    render(view(session()));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      /owner or manager/i,
    );
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it.each([
    ['account', 401],
    ['account', 403],
    ['account', 503],
    ['report', 401],
    ['report', 403],
    ['report', 503],
    ['report', 500],
  ] as const)(
    'sanitizes %s HTTP %s without fallback',
    async (stage, status) => {
      const fetcher = vi.fn((url: string) =>
        Promise.resolve(
          stage === 'account' || !url.endsWith('/auth/me')
            ? json({ detail: 'private credential trace' }, status)
            : json(account()),
        ),
      );
      vi.stubGlobal('fetch', fetcher);
      render(view(session()));
      expect(await screen.findByRole('alert')).not.toHaveTextContent('private');
      expect(
        screen.queryByRole('region', { name: 'Stock assessment' }),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByText('No ingredients recorded'),
      ).not.toBeInTheDocument();
      expect(fetcher).toHaveBeenCalledTimes(stage === 'account' ? 1 : 2);
      expect(
        fetcher.mock.calls.every(
          ([url]) =>
            url.includes('/auth/me') || url.includes('/7/inventory/low-stock'),
        ),
      ).toBe(true);
    },
  );

  it('refreshes authoritative restaurant membership before loading another report', async () => {
    let selected = 7;
    const fetcher = vi.fn((url: string) =>
      Promise.resolve(
        url.endsWith('/auth/me')
          ? json(account('manager', selected))
          : json({
              ...assessment,
              restaurant_id: selected,
              ingredients: selected === 7 ? assessment.ingredients : [],
            }),
      ),
    );
    vi.stubGlobal('fetch', fetcher);
    render(view(session()));
    await screen.findByRole('cell', { name: 'Low stock' });
    selected = 12;
    await userEvent
      .setup()
      .click(screen.getByRole('button', { name: 'Refresh account' }));
    await screen.findByText('No ingredients recorded');
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
      base + '/auth/me',
      base + '/restaurants/7/inventory/low-stock',
      base + '/auth/me',
      base + '/restaurants/12/inventory/low-stock',
    ]);
    expect(
      screen.queryByText('Low stock', { exact: true }),
    ).not.toBeInTheDocument();
  });

  it.each(['staff', 'denied'] as const)(
    'clears selected history when refreshed account becomes %s',
    async (failure) => {
      let changed = false;
      const fetcher = vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith('/auth/me') && changed
            ? failure === 'staff'
              ? json(account('staff'))
              : json({ detail: 'private' }, 403)
            : response(url),
        ),
      );
      vi.stubGlobal('fetch', fetcher);
      render(view(session()));
      const user = userEvent.setup();
      await user.click(
        await screen.findByRole('button', { name: /^Inspect ingredient #3\b/ }),
      );
      await screen.findByText('Damaged packaging');
      changed = true;
      await user.click(screen.getByRole('button', { name: 'Refresh account' }));
      expect(screen.queryByText('Damaged packaging')).not.toBeInTheDocument();
      expect(
        screen.queryByText('Low stock', { exact: true }),
      ).not.toBeInTheDocument();
      expect(await screen.findByRole('alert')).not.toHaveTextContent('private');
      expect(
        fetcher.mock.calls.filter(([url]) =>
          url.endsWith('/inventory/low-stock'),
        ),
      ).toHaveLength(1);
    },
  );

  it('rejects a report for another restaurant', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith('/auth/me')
            ? json(account())
            : json({ ...assessment, restaurant_id: 12 }),
        ),
      ),
    );
    render(view(session()));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      /verify the stock report/i,
    );
    expect(
      screen.queryByText('Low stock', { exact: true }),
    ).not.toBeInTheDocument();
  });

  it('distinguishes a valid empty report from unavailable data', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith('/auth/me')
            ? json(account())
            : json({ ...assessment, ingredients: [] }),
        ),
      ),
    );
    render(view(session()));
    await screen.findByText('No ingredients recorded');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('rejects an expired session before network access', async () => {
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    render(view({ accessToken: token, expiresAt: Date.now() - 1 }));
    await screen.findByRole('link', { name: 'Go to sign in' });
    expect(fetcher).not.toHaveBeenCalled();
  });

  it('clears report and details when the owning session signs out', async () => {
    const fetcher = vi.fn<
      (url: string, options?: RequestInit) => Promise<Response>
    >((url) => Promise.resolve(response(url)));
    vi.stubGlobal('fetch', fetcher);
    const mounted = render(view(session()));
    const user = userEvent.setup();
    await user.click(
      await screen.findByRole('button', { name: /^Inspect ingredient #3\b/ }),
    );
    await screen.findByText('Damaged packaging');
    const historyCall = fetcher.mock.calls.find(([url]) =>
      url.includes('/history?'),
    );
    expect(historyCall?.[1]?.headers).toHaveProperty(
      'Authorization',
      'Bearer ' + token,
    );
    mounted.rerender(view(null));
    expect(screen.queryByText('Damaged packaging')).not.toBeInTheDocument();
    expect(
      screen.queryByText('Low stock', { exact: true }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole('link', { name: 'Go to sign in' }),
    ).toBeInTheDocument();
  });

  it('aborts pending report and ignores its late completion after sign-out', async () => {
    let resolve!: (value: Response) => void;
    let pendingSignal: AbortSignal | null | undefined;
    const fetcher = vi.fn((url: string, options?: RequestInit) => {
      if (url.endsWith('/auth/me')) return Promise.resolve(json(account()));
      pendingSignal = options?.signal;
      return new Promise<Response>((done) => {
        resolve = done;
      });
    });
    vi.stubGlobal('fetch', fetcher);
    const mounted = render(view(session()));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2));
    mounted.rerender(view(null));
    expect(pendingSignal?.aborted).toBe(true);
    await act(async () => {
      resolve(json(assessment));
    });
    expect(
      screen.queryByText('Low stock', { exact: true }),
    ).not.toBeInTheDocument();
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it('ignores an old identity lookup when the session changes', async () => {
    let oldResolve!: (value: Response) => void;
    let oldSignal: AbortSignal | null | undefined;
    const fetcher = vi.fn((url: string, options?: RequestInit) => {
      const bearer = (options?.headers as Record<string, string>)
        ?.Authorization;
      if (url.endsWith('/auth/me') && bearer === 'Bearer old.synthetic.token') {
        oldSignal = options?.signal;
        return new Promise<Response>((done) => {
          oldResolve = done;
        });
      }
      return Promise.resolve(
        url.endsWith('/auth/me')
          ? json(account('manager', 12))
          : json({ ...assessment, restaurant_id: 12, ingredients: [] }),
      );
    });
    vi.stubGlobal('fetch', fetcher);
    const mounted = render(view(session('old.synthetic.token')));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1));
    mounted.rerender(view(session('new.synthetic.token')));
    await screen.findByText('No ingredients recorded');
    expect(oldSignal?.aborted).toBe(true);
    await act(async () => {
      oldResolve(json(account()));
    });
    expect(fetcher.mock.calls.map(([url]) => url)).not.toContain(
      base + '/restaurants/7/inventory/low-stock',
    );
    expect(
      screen.queryByText('Low stock', { exact: true }),
    ).not.toBeInTheDocument();
  });

  it('aborts an old report when another account session replaces it', async () => {
    let oldResolve!: (value: Response) => void;
    let oldSignal: AbortSignal | null | undefined;
    const fetcher = vi.fn((url: string, options?: RequestInit) => {
      const old =
        (options?.headers as Record<string, string>)?.Authorization ===
        'Bearer old.synthetic.token';
      if (url.endsWith('/auth/me'))
        return Promise.resolve(json(account('manager', old ? 7 : 12)));
      if (old) {
        oldSignal = options?.signal;
        return new Promise<Response>((done) => {
          oldResolve = done;
        });
      }
      return Promise.resolve(
        json({ ...assessment, restaurant_id: 12, ingredients: [] }),
      );
    });
    vi.stubGlobal('fetch', fetcher);
    const mounted = render(view(session('old.synthetic.token')));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2));
    mounted.rerender(view(session('new.synthetic.token')));
    await screen.findByText('No ingredients recorded');
    expect(oldSignal?.aborted).toBe(true);
    await act(async () => {
      oldResolve(json(assessment));
    });
    expect(
      screen.queryByText('Low stock', { exact: true }),
    ).not.toBeInTheDocument();
  });

  it('reads each history page with the manager credential and drops pagination on sign-out', async () => {
    const urls: string[] = [];
    const fetcher = vi.fn(async (url: string, options?: RequestInit) => {
      if (!url.includes('/history?')) return response(url);
      urls.push(url);
      expect(options?.headers).toHaveProperty(
        'Authorization',
        'Bearer ' + token,
      );
      if (urls.length === 1)
        return json({
          ...history,
          reconciliation: { ...history.reconciliation, movement_count: 52 },
          movements: Array.from({ length: 50 }, (_, i) => ({
            ...history.movements[0],
            movement_id: 52 - i,
            operation_id: 52 - i,
          })),
          next_before_movement_id: 3,
        });
      return json(history);
    });
    vi.stubGlobal('fetch', fetcher);
    const mounted = render(view(session()));
    const user = userEvent.setup();
    await user.click(
      await screen.findByRole('button', { name: /^Inspect ingredient #3\b/ }),
    );
    const older = await screen.findByRole('button', {
      name: 'Older movements',
    });
    await waitFor(() => expect(older).toBeEnabled());
    await user.click(older);
    await screen.findByText('Damaged packaging');
    expect(urls).toEqual([
      base + '/restaurants/7/ingredients/3/inventory/history?limit=50',
      base +
        '/restaurants/7/ingredients/3/inventory/history?limit=50&before_movement_id=3',
    ]);
    mounted.rerender(view(null));
    expect(screen.queryByText('Damaged packaging')).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Older movements' }),
    ).not.toBeInTheDocument();
    expect(urls).toHaveLength(2);
  });

  it('aborts pending history when the account signs out', async () => {
    let resolve!: (value: Response) => void;
    let historySignal: AbortSignal | null | undefined;
    const fetcher = vi.fn((url: string, options?: RequestInit) => {
      if (url.includes('/history?')) {
        historySignal = options?.signal;
        return new Promise<Response>((done) => {
          resolve = done;
        });
      }
      return Promise.resolve(response(url));
    });
    vi.stubGlobal('fetch', fetcher);
    const mounted = render(view(session()));
    await userEvent
      .setup()
      .click(
        await screen.findByRole('button', { name: /^Inspect ingredient #3\b/ }),
      );
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(3));
    mounted.rerender(view(null));
    expect(historySignal?.aborted).toBe(true);
    await act(async () => {
      resolve(json(history));
    });
    expect(screen.queryByText('Damaged packaging')).not.toBeInTheDocument();
    expect(
      screen.queryByText('Low stock', { exact: true }),
    ).not.toBeInTheDocument();
  });

  it('keeps a future session after the maximum browser timer interval', async () => {
    vi.useFakeTimers();
    try {
      vi.stubGlobal(
        'fetch',
        vi.fn((url: string) => Promise.resolve(response(url))),
      );
      render(
        view({
          accessToken: token,
          expiresAt: Date.now() + 2_147_483_647 + 10_000,
        }),
      );
      await act(async () => {});
      expect(
        screen.getByRole('cell', { name: 'Low stock' }),
      ).toBeInTheDocument();
      await act(async () => {
        await vi.advanceTimersByTimeAsync(2_147_483_647);
      });
      expect(
        screen.getByRole('cell', { name: 'Low stock' }),
      ).toBeInTheDocument();
      await act(async () => {
        await vi.advanceTimersByTimeAsync(10_001);
      });
      expect(
        screen.queryByText('Low stock', { exact: true }),
      ).not.toBeInTheDocument();
      expect(
        screen.getByRole('link', { name: 'Go to sign in' }),
      ).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it('removes an already rendered report at session expiry', async () => {
    vi.useFakeTimers();
    try {
      vi.stubGlobal(
        'fetch',
        vi.fn((url: string) => Promise.resolve(response(url))),
      );
      render(view(session()));
      await act(async () => {});
      expect(
        screen.getByRole('cell', { name: 'Low stock' }),
      ).toBeInTheDocument();
      await act(async () => {
        await vi.advanceTimersByTimeAsync(60_001);
      });
      expect(
        screen.queryByText('Low stock', { exact: true }),
      ).not.toBeInTheDocument();
      expect(
        screen.getByRole('link', { name: 'Go to sign in' }),
      ).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});
