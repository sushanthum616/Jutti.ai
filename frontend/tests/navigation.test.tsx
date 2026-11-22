import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Shell from '../src/app/Shell';
import { RestaurantContext } from '../src/app/restaurantContext';
import { resolveWorkspaceLinks } from '../src/app/destinations';
import { WorkspaceBanner } from '../src/components/WorkspaceBanner';
import LiveDashboardPage from '../src/features/dashboard/LiveDashboardPage';

const modes = vi.hoisted(() => ({ isDemo: true, isAgentDemo: true }));
vi.mock('../src/services/apiClient', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../src/services/apiClient')>()),
  get isDemo() {
    return modes.isDemo;
  },
  get isAgentDemo() {
    return modes.isAgentDemo;
  },
}));

const modeCases = [
  { isDemo: true, isAgentDemo: true },
  { isDemo: true, isAgentDemo: false },
  { isDemo: false, isAgentDemo: true },
  { isDemo: false, isAgentDemo: false },
];
const shellCases = modeCases.flatMap((mode) =>
  [true, false].map((reportsAccountMode) => ({ ...mode, reportsAccountMode })),
);
const adapters = [
  ['Overview', '/dashboard/demo'],
  ['Orders', '/orders'],
  ['Inventory', '/inventory'],
  ['Finance', '/finance'],
  ['Menu', '/menu'],
] as const;
const legacyPreviews = [
  ['Sales preview', '/dashboard/live'],
  ['Saved orders preview', '/orders/live'],
  ['Saved inventory preview', '/inventory/live'],
  ['Usage preview', '/inventory/consumption'],
  ['Shortage preview', '/inventory/shortages'],
  ['Connection diagnostics', '/connection'],
] as const;

function CurrentPath() {
  return <h1>Current route: {useLocation().pathname}</h1>;
}
function mountShell(reportsAccountMode: boolean, path = '/account') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <RestaurantContext.Provider
        value={{ restaurant: null, selectRestaurant: vi.fn() }}
      >
        <Routes>
          <Route element={<Shell reportsAccountMode={reportsAccountMode} />}>
            <Route path="*" element={<CurrentPath />} />
          </Route>
        </Routes>
      </RestaurantContext.Provider>
    </MemoryRouter>,
  );
}
function linkAt(navigation: HTMLElement, path: string) {
  const link = navigation.querySelector<HTMLAnchorElement>(`a[href="${path}"]`);
  expect(link, `navigation link to ${path}`).not.toBeNull();
  return link!;
}

beforeEach(() => {
  modes.isDemo = true;
  modes.isAgentDemo = true;
  vi.stubGlobal('fetch', vi.fn());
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

describe('Shared workspace navigation', () => {
  it.each(shellCases)(
    'keeps account, sample, historical and preview destinations distinct for %j',
    async ({ isDemo, isAgentDemo, reportsAccountMode }) => {
      Object.assign(modes, { isDemo, isAgentDemo });
      const user = userEvent.setup();
      mountShell(reportsAccountMode);
      const navigation = screen.getByRole('navigation', {
        name: 'Main navigation',
      });
      const previewSummary = within(navigation).getByText(
        'Integration previews',
      );
      const previews = previewSummary.closest('details');
      expect(previews).not.toBeNull();
      expect(previews).not.toHaveAttribute('open');
      expect(
        within(navigation).getByRole('link', { name: 'My restaurant' }),
      ).toHaveAttribute('href', '/account');
      expect(
        within(navigation).getByRole('link', {
          name: 'Historical model results',
        }),
      ).toHaveAttribute('href', '/forecast');

      for (const [name, path] of adapters) {
        const link = linkAt(navigation, path);
        expect(link).toHaveTextContent(
          `${name} ${isDemo ? 'demo' : 'preview'}`,
        );
        expect(Boolean(link.closest('details'))).toBe(!isDemo);
        if (isDemo) expect(link).toBeVisible();
        else expect(link).not.toBeVisible();
      }
      const assistant = linkAt(navigation, '/assistant');
      expect(assistant).toHaveTextContent(
        `Assistant ${isAgentDemo ? 'demo' : 'preview'}`,
      );
      expect(Boolean(assistant.closest('details'))).toBe(!isAgentDemo);
      if (isAgentDemo) expect(assistant).toBeVisible();
      else expect(assistant).not.toBeVisible();

      const reports = linkAt(navigation, '/inventory/reports');
      expect(reports).toHaveTextContent(
        reportsAccountMode ? 'Inventory reports' : 'Inventory reports preview',
      );
      expect(Boolean(reports.closest('details'))).toBe(!reportsAccountMode);
      if (reportsAccountMode) expect(reports).toBeVisible();
      else expect(reports).not.toBeVisible();
      for (const [label, path] of legacyPreviews) {
        const link = linkAt(navigation, path);
        expect(link).toHaveTextContent(label);
        expect(link.closest('details')).toBe(previews);
        expect(link).not.toBeVisible();
      }
      expect(navigation).not.toHaveTextContent(
        /Live operations|Live dashboard|Live orders|Live inventory/i,
      );

      await user.click(previewSummary);
      expect(previews).toHaveAttribute('open');
      expect(previews).toHaveTextContent(/compatible development backend/i);
      expect(previews).toHaveTextContent(
        /not served by the authenticated read pilot/i,
      );
      for (const [label, path] of legacyPreviews) {
        expect(
          within(navigation).getByRole('link', { name: label }),
        ).toHaveAttribute('href', path);
      }

      await user.click(
        screen.getByRole('button', { name: 'Search workspace' }),
      );
      const palette = screen.getByRole('dialog', { name: 'Find your way' });
      const labels = [
        'My restaurant',
        reportsAccountMode ? 'Inventory reports' : 'Inventory reports preview',
        ...adapters.map(([name]) => `${name} ${isDemo ? 'demo' : 'preview'}`),
        `Assistant ${isAgentDemo ? 'demo' : 'preview'}`,
        'Historical model results',
        ...legacyPreviews.map(([label]) => label),
      ];
      for (const label of labels) {
        expect(
          within(palette).getByRole('button', {
            name: label,
          }),
        ).toBeVisible();
      }
      const historical = within(palette).getByRole('button', {
        name: /^Historical model results\b/,
      });
      expect(historical).toHaveAttribute(
        'title',
        expect.stringMatching(/approved local takeaway export/i),
      );
      expect(historical).toHaveAttribute(
        'title',
        expect.stringMatching(/not a current forecast/i),
      );
      const assistantResult = within(palette).getByRole('button', {
        name: /^Assistant (demo|preview)\b/,
      });
      expect(assistantResult).toHaveAttribute(
        'title',
        expect.stringMatching(
          isAgentDemo ? /scripted responses/i : /server-configured restaurant/i,
        ),
      );
      if (!isAgentDemo)
        expect(assistantResult).toHaveAttribute(
          'title',
          expect.stringMatching(/not your signed-in restaurant membership/i),
        );
      const ordersPreview = within(palette).getByRole('button', {
        name: /^Saved orders preview\b/,
      });
      expect(ordersPreview).toHaveAttribute(
        'title',
        expect.stringMatching(/compatible development backend/i),
      );
      await user.type(
        within(palette).getByRole('textbox', { name: 'Search pages' }),
        'Saved orders',
      );
      expect(
        within(palette).queryByRole('button', { name: /^My restaurant\b/ }),
      ).not.toBeInTheDocument();
      await user.click(ordersPreview);
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(
        screen.getByRole('heading', { name: 'Current route: /orders/live' }),
      ).toBeVisible();
      expect(fetch).not.toHaveBeenCalled();
    },
  );
});

describe('Workspace banner destinations', () => {
  it.each(
    modeCases.flatMap((mode) =>
      (['workspace', 'integration'] as const).map((context) => ({
        ...mode,
        context,
      })),
    ),
  )(
    'renders mode-correct links for %j',
    async ({ isDemo, isAgentDemo, context }) => {
      const links = resolveWorkspaceLinks({ isDemo, isAgentDemo }, context);
      const integration = context === 'integration';
      const ordersLabel = integration
        ? 'Saved orders preview'
        : `Orders ${isDemo ? 'demo' : 'preview'}`;
      const inventoryLabel = integration
        ? 'Saved inventory preview'
        : `Inventory ${isDemo ? 'demo' : 'preview'}`;
      const ordersPath = integration ? '/orders/live' : '/orders';
      const user = userEvent.setup();
      render(
        <MemoryRouter>
          <WorkspaceBanner
            title="Restaurant workspace"
            description="Choose a workspace destination."
            eyebrow="Explore"
            links={links}
          />
          <CurrentPath />
        </MemoryRouter>,
      );
      const orders = screen.getAllByRole('link', {
        name: new RegExp(`^${ordersLabel}`),
      });
      expect(orders).toHaveLength(2);
      for (const link of orders) {
        expect(link).toHaveAttribute('href', ordersPath);
        expect(link).toBeVisible();
      }
      expect(
        screen.getByRole('link', {
          name: new RegExp(`^${inventoryLabel}`),
        }),
      ).toHaveAttribute('href', integration ? '/inventory/live' : '/inventory');
      expect(
        screen.getByRole('link', {
          name: new RegExp(`^Assistant ${isAgentDemo ? 'demo' : 'preview'}`),
        }),
      ).toHaveAttribute('href', '/assistant');
      expect(links.overview.to).toBe(
        integration ? '/dashboard/live' : '/dashboard/demo',
      );
      expect(links.overview.label).toBe(
        integration
          ? 'Sales preview'
          : `Overview ${isDemo ? 'demo' : 'preview'}`,
      );
      await user.click(orders[0]);
      expect(
        screen.getByRole('heading', { name: `Current route: ${ordersPath}` }),
      ).toBeVisible();
      expect(fetch).not.toHaveBeenCalled();
    },
  );
});

describe('active assistant source', () => {
  it.each(modeCases)(
    'keeps assistant context independent of data mode: %j',
    async (mode) => {
      modes.isDemo = mode.isDemo;
      modes.isAgentDemo = mode.isAgentDemo;
      mountShell(true, '/assistant');
      expect(
        screen.getByText(
          mode.isAgentDemo
            ? 'Assistant demo · Scripted examples'
            : 'Assistant integration preview · Server-configured restaurant',
          { exact: true },
        ),
      ).toBeVisible();
      expect(
        screen.getByText(
          mode.isAgentDemo
            ? 'Scripted examples · No live actions'
            : 'Agent service · No demo fallback',
          { exact: true },
        ),
      ).toBeVisible();
      expect(
        screen.queryByText('API workspace · Integration preview', {
          exact: true,
        }),
      ).not.toBeInTheDocument();
      await userEvent
        .setup()
        .click(screen.getByRole('button', { name: 'Open navigation' }));
      const drawer = screen.getByRole('dialog', { name: 'Navigation' });
      expect(drawer.querySelector('.profile small')).toHaveTextContent(
        mode.isAgentDemo ? 'Demo workspace' : 'Agent workspace',
      );
      expect(fetch).not.toHaveBeenCalled();
    },
  );
});

describe('legacy dashboard entrypoints', () => {
  it.each([true, false])(
    'keeps preview tools separate from the overview source (demo %s)',
    async (isDemo) => {
      modes.isDemo = isDemo;
      vi.stubGlobal(
        'fetch',
        vi.fn().mockResolvedValue(
          new Response(JSON.stringify([]), {
            headers: { 'Content-Type': 'application/json' },
          }),
        ),
      );
      render(
        <MemoryRouter>
          <RestaurantContext.Provider
            value={{ restaurant: null, selectRestaurant: vi.fn() }}
          >
            <LiveDashboardPage />
          </RestaurantContext.Provider>
        </MemoryRouter>,
      );
      await screen.findByText('No restaurants yet');
      expect(
        screen.getByRole('link', {
          name: isDemo ? 'Overview demo' : 'Overview preview',
        }),
      ).toHaveAttribute('href', '/dashboard/demo');
      const tools = screen.getByRole('region', {
        name: 'Continue with inventory.',
      });
      expect(
        within(tools).getByRole('link', { name: /Saved inventory preview/ }),
      ).toHaveAttribute('href', '/inventory/live');
      expect(
        within(tools).getByRole('link', { name: /Usage preview/ }),
      ).toHaveAttribute('href', '/inventory/consumption');
      expect(
        within(tools).getByRole('link', { name: /Shortage preview/ }),
      ).toHaveAttribute('href', '/inventory/shortages');
      expect(
        screen.queryByText('Open the demo overview', { exact: true }),
      ).not.toBeInTheDocument();
    },
  );
});
