import {
  ALL_CAPABILITIES,
  type Capability,
  type ConnectionSnapshot,
  type ConnectionState,
  type Provider,
  type ProviderCapabilities,
  type Support,
} from '../../types/phaseAContracts';

export interface ConnectionStateMeta {
  label: string;
  pillTone: 'good' | 'warn' | 'bad' | 'info';
  summary: string;
  primaryActionLabel: string | null;
}

/**
 * Manager-facing behavior for every Phase A `ConnectionState` defined in
 * `docs/architecture/frontend-state-contracts.md`.
 */
export const CONNECTION_STATE_META: Record<
  ConnectionState,
  ConnectionStateMeta
> = {
  DISCONNECTED: {
    label: 'Not connected',
    pillTone: 'warn',
    summary: 'Read-only access is not granted yet.',
    primaryActionLabel: 'Connect',
  },
  CONNECTING: {
    label: 'Connecting',
    pillTone: 'info',
    summary:
      'Waiting for provider confirmation. No data import has started yet.',
    primaryActionLabel: null,
  },
  CONNECTED: {
    label: 'Connected',
    pillTone: 'good',
    summary:
      'Approved location and capabilities are active. Ready for read-only sync.',
    primaryActionLabel: 'Sync now',
  },
  SYNCING: {
    label: 'Syncing',
    pillTone: 'info',
    summary:
      'Bounded sync in progress; previously saved figures remain visibly dated.',
    primaryActionLabel: null,
  },
  SYNC_FAILED: {
    label: 'Sync failed',
    pillTone: 'bad',
    summary: 'Latest sync did not complete. Saved figures were not replaced.',
    primaryActionLabel: 'Retry sync',
  },
  RECONNECT_REQUIRED: {
    label: 'Reconnect required',
    pillTone: 'bad',
    summary:
      'Provider authorization expired or was revoked. Start a fresh connection.',
    primaryActionLabel: 'Reconnect',
  },
};

export const CAPABILITY_LABELS: Record<Capability, string> = {
  locations: 'Locations',
  catalog: 'Catalog',
  menu_items: 'Menu items',
  modifiers: 'Modifiers',
  orders: 'Orders',
  order_lines: 'Order lines',
  transaction_status: 'Transaction status',
  refunds_voids: 'Refunds & voids',
  inventory: 'POS item stock',
  incremental_sync: 'Incremental sync',
  webhooks: 'Webhooks',
};

export const SUPPORT_LABELS: Record<
  Support,
  { label: string; tone: 'good' | 'warn' | 'info' }
> = {
  supported: { label: 'Supported', tone: 'good' },
  unsupported: { label: 'Unsupported', tone: 'info' },
  unverified: { label: 'Unverified', tone: 'warn' },
};

export interface DataSourceDescriptor {
  num: string;
  mono: string;
  name: string;
  provider: Provider | 'quickbooks';
  role: string;
  how: string;
  authSummary: string;
  boundaryNote: string;
  capabilities: ProviderCapabilities | null;
  snapshot: ConnectionSnapshot | null;
}

const UNVERIFIED_CAPABILITIES: ProviderCapabilities = {
  locations: 'unverified',
  catalog: 'unverified',
  menu_items: 'unverified',
  modifiers: 'unverified',
  orders: 'unverified',
  order_lines: 'unverified',
  transaction_status: 'unverified',
  refunds_voids: 'unverified',
  inventory: 'unsupported',
  incremental_sync: 'unverified',
  webhooks: 'unverified',
};

export const PHASE_A_DATA_SOURCES: ReadonlyArray<DataSourceDescriptor> = [
  {
    num: '01',
    mono: 'Sq',
    name: 'Square',
    provider: 'square',
    role: 'POS · sales, menu items and hourly sales',
    how: 'You’ll sign in on Square and approve read-only access',
    authSummary: 'Seller OAuth (read-only scopes) or Sandbox test token',
    boundaryNote:
      'Phase A contracts only: GraphQL field selection is candidate for Phase B; raw-ingredient stock and recipes are never inferred from POS menu availability.',
    capabilities: UNVERIFIED_CAPABILITIES,
    snapshot: null,
  },
  {
    num: '02',
    mono: 'QB',
    name: 'QuickBooks',
    provider: 'quickbooks',
    role: 'Accounting · invoices, payroll, food and operating costs',
    how: 'You’ll sign in on QuickBooks and approve read-only access',
    authSummary: 'Accounting OAuth (outside POS Phase A scope)',
    boundaryNote:
      'Accounting integration is not part of the POS Phase A connector contracts.',
    capabilities: null,
    snapshot: null,
  },
  {
    num: '03',
    mono: 'T',
    name: 'Toast',
    provider: 'toast',
    role: 'POS · sales and menu items',
    how: 'You’ll add the client ID and secret from Toast Web › Integrations › API access',
    authSummary: 'Client credentials + restaurant external-ID header',
    boundaryNote:
      'Phase A boundary: Toast order ingestion remains blocked pending upstream card-field exclusion review.',
    capabilities: {
      ...UNVERIFIED_CAPABILITIES,
      orders: 'unsupported',
      order_lines: 'unsupported',
      transaction_status: 'unsupported',
      refunds_voids: 'unsupported',
      webhooks: 'unsupported',
    },
    snapshot: null,
  },
];

export function summarizeCapabilities(caps: ProviderCapabilities): {
  supported: number;
  unsupported: number;
  unverified: number;
} {
  let supported = 0;
  let unsupported = 0;
  let unverified = 0;
  for (const key of ALL_CAPABILITIES) {
    const val = caps[key];
    if (val === 'supported') supported += 1;
    else if (val === 'unsupported') unsupported += 1;
    else unverified += 1;
  }
  return { supported, unsupported, unverified };
}
