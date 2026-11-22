/** Product descriptions only. These never grant access or discover server support. */
export type NavigationModes = {
  isDemo: boolean;
  isAgentDemo: boolean;
  reportsAccountMode: boolean;
};

export type DestinationKey =
  | 'account'
  | 'reports'
  | 'overview'
  | 'orders'
  | 'inventory'
  | 'finance'
  | 'menu'
  | 'forecast'
  | 'assistant'
  | 'salesPreview'
  | 'ordersPreview'
  | 'inventoryPreview'
  | 'usagePreview'
  | 'shortagePreview'
  | 'connection';

export type Destination = {
  key: DestinationKey;
  to: string;
  label: string;
  description: string;
  group: 'account' | 'examples' | 'history' | 'previews';
};

export const integrationNotice =
  'Requires a compatible development backend. Not served by the authenticated read pilot.';

const accountDestination: Destination = {
  key: 'account',
  to: '/account',
  label: 'My restaurant',
  description: 'Sign in to verify your restaurant membership.',
  group: 'account',
};

function preview(key: DestinationKey, to: string, label: string): Destination {
  return { key, to, label, description: integrationNotice, group: 'previews' };
}

function dataDestinations(isDemo: boolean) {
  const entries = [
    ['overview', '/dashboard/demo', 'Overview'],
    ['orders', '/orders', 'Orders'],
    ['inventory', '/inventory', 'Inventory'],
    ['finance', '/finance', 'Finance'],
    ['menu', '/menu', 'Menu'],
  ] as const;
  return Object.fromEntries(
    entries.map(([key, to, name]) => [
      key,
      {
        key,
        to,
        label: `${name} ${isDemo ? 'demo' : 'preview'}`,
        description: isDemo
          ? 'Illustrative sample data, separate from your restaurant account.'
          : integrationNotice,
        group: isDemo ? 'examples' : 'previews',
      },
    ]),
  ) as Record<(typeof entries)[number][0], Destination>;
}

function assistantDestination(isAgentDemo: boolean): Destination {
  return {
    key: 'assistant',
    to: '/assistant',
    label: isAgentDemo ? 'Assistant demo' : 'Assistant preview',
    description: isAgentDemo
      ? 'Scripted responses and page-local decisions; no live restaurant actions.'
      : 'Requires the separate agent service. Uses its server-configured restaurant, not your signed-in restaurant membership.',
    group: isAgentDemo ? 'examples' : 'previews',
  };
}

export function integrationDestinations() {
  return {
    salesPreview: preview('salesPreview', '/dashboard/live', 'Sales preview'),
    ordersPreview: preview(
      'ordersPreview',
      '/orders/live',
      'Saved orders preview',
    ),
    inventoryPreview: preview(
      'inventoryPreview',
      '/inventory/live',
      'Saved inventory preview',
    ),
    usagePreview: preview(
      'usagePreview',
      '/inventory/consumption',
      'Usage preview',
    ),
    shortagePreview: preview(
      'shortagePreview',
      '/inventory/shortages',
      'Shortage preview',
    ),
    connection: preview('connection', '/connection', 'Connection diagnostics'),
  };
}

/** Callers supply the app's existing, independently interpreted mode facts. */
export function resolveDestinations(
  modes: NavigationModes,
): Record<DestinationKey, Destination> {
  return {
    account: accountDestination,
    reports: modes.reportsAccountMode
      ? {
          key: 'reports',
          to: '/inventory/reports',
          label: 'Inventory reports',
          description:
            'Sign in as an owner or manager to read your restaurant stock and ingredient history.',
          group: 'account',
        }
      : preview('reports', '/inventory/reports', 'Inventory reports preview'),
    ...dataDestinations(modes.isDemo),
    forecast: {
      key: 'forecast',
      to: '/forecast',
      label: 'Historical model results',
      description:
        'Requires the approved local takeaway export. Historical results, not a current forecast.',
      group: 'history',
    },
    assistant: assistantDestination(modes.isAgentDemo),
    ...integrationDestinations(),
  };
}

export type WorkspaceLinks = {
  account: Destination;
  overview: Destination;
  orders: Destination;
  inventory: Destination;
  assistant: Destination;
};

/** The legacy dashboard keeps legacy targets even while sample mode is enabled. */
export function resolveWorkspaceLinks(
  modes: Pick<NavigationModes, 'isDemo' | 'isAgentDemo'>,
  context: 'workspace' | 'integration',
): WorkspaceLinks {
  const data = dataDestinations(modes.isDemo);
  const legacy = integrationDestinations();
  return {
    account: accountDestination,
    overview: context === 'integration' ? legacy.salesPreview : data.overview,
    orders: context === 'integration' ? legacy.ordersPreview : data.orders,
    inventory:
      context === 'integration' ? legacy.inventoryPreview : data.inventory,
    assistant: assistantDestination(modes.isAgentDemo),
  };
}
