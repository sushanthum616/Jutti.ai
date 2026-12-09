import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import RestaurantProvider from '../src/app/RestaurantProvider';
import ConnectionPage from '../src/features/connection/ConnectionPage';
import { InventoryDetailSheet } from '../src/features/inventory/InventoryDetailSheet';
import {
  WasteQuickSheet,
  type WasteSubmitOutcome,
} from '../src/features/inventory/WasteQuickSheet';
import type { InvRow } from '../src/features/inventory/inventoryRows';
import { OrderDetailSheet } from '../src/features/orders/OrderDetailSheet';
import type { OrderRow } from '../src/features/orders/orderModel';
import { NotificationBell } from '../src/jutti/app';
import {
  applyConnectionUpdate,
  connectionSnapshotSchema,
  deriveInventoryFacets,
  effectivePersonalState,
  formatMinorMoney,
  inboxItemSchema,
  normalizeWasteQuantityPreview,
  prepareWasteSubmit,
  reconciliationFrontendState,
  resolveInboxActionRoute,
  shouldAcceptConnectionUpdate,
  type ConnectionSnapshot,
  type InboxItem,
} from '../src/types/phaseAContracts';

describe('Phase A money & connection contracts', () => {
  it('formats minor-unit money cleanly across 0, 2, and 3 decimal currencies', () => {
    expect(formatMinorMoney({ currency: 'USD', minor_units: 1250 })).toBe(
      'USD 12.50',
    );
    expect(formatMinorMoney({ currency: 'USD', minor_units: 5 })).toBe(
      'USD 0.05',
    );
    expect(formatMinorMoney({ currency: 'JPY', minor_units: 1200 })).toBe(
      'JPY 1200',
    );
    expect(formatMinorMoney({ currency: 'KWD', minor_units: 1250 })).toBe(
      'KWD 1.250',
    );
  });

  it('fences connection updates by generation and state_version and rejects secrets', () => {
    const base: ConnectionSnapshot = {
      restaurant_id: 7,
      connection_id: 12,
      provider: 'square',
      environment: 'sandbox',
      generation: 2,
      state_version: 4,
      state: 'SYNCING',
      capabilities: {
        locations: 'supported',
        catalog: 'supported',
        menu_items: 'supported',
        modifiers: 'supported',
        orders: 'supported',
        order_lines: 'supported',
        transaction_status: 'unverified',
        refunds_voids: 'unverified',
        inventory: 'unsupported',
        incremental_sync: 'supported',
        webhooks: 'unsupported',
      },
    };
    const olderVersion = {
      ...base,
      state_version: 3,
      state: 'CONNECTED' as const,
    };
    const olderGeneration = { ...base, generation: 1, state_version: 99 };
    const newerVersion = {
      ...base,
      state_version: 5,
      state: 'CONNECTED' as const,
    };

    expect(shouldAcceptConnectionUpdate(base, olderVersion)).toBe(false);
    expect(shouldAcceptConnectionUpdate(base, olderGeneration)).toBe(false);
    expect(applyConnectionUpdate(base, olderVersion)).toEqual(base);
    expect(applyConnectionUpdate(base, newerVersion)).toEqual(newerVersion);

    expect(
      connectionSnapshotSchema.safeParse({
        ...base,
        access_token: 'secret-should-fail',
      }).success,
    ).toBe(false);
  });
});

describe('Phase A inventory facets, units & waste command contracts', () => {
  it('keeps UNKNOWN_STOCK distinct from zero and THRESHOLD_UNCONFIGURED distinct from LOW_STOCK', () => {
    expect(
      deriveInventoryFacets({
        isActive: true,
        hasBalance: false,
        quantity: null,
        threshold: 5,
      }),
    ).toEqual(['UNKNOWN_STOCK']);

    expect(
      deriveInventoryFacets({
        isActive: true,
        hasBalance: true,
        quantity: 0,
        threshold: null,
      }),
    ).toEqual(['THRESHOLD_UNCONFIGURED']);

    expect(
      deriveInventoryFacets({
        isActive: true,
        hasBalance: true,
        quantity: 4,
        threshold: 4,
        hasCategory: false,
        needsConversion: true,
      }),
    ).toEqual(['MISSING_CATEGORY', 'MISSING_CONVERSION', 'LOW_STOCK']);
  });

  it('normalizes quantities with 4-decimal HALF_UP precision and blocks invalid conversions', () => {
    const lbToKg = normalizeWasteQuantityPreview({
      restaurantId: 1,
      ingredientId: 10,
      quantityText: '1',
      enteredUnit: 'lb',
      baseUnit: 'kg',
    });
    expect(lbToKg).toEqual({
      ok: true,
      normalizedQuantity: '0.4536',
      baseUnit: 'kg',
    });

    const missingPkg = normalizeWasteQuantityPreview({
      restaurantId: 1,
      ingredientId: 10,
      quantityText: '2',
      enteredUnit: 'box',
      baseUnit: 'kg',
    });
    expect(missingPkg.ok).toBe(false);

    const withPkg = normalizeWasteQuantityPreview({
      restaurantId: 1,
      ingredientId: 10,
      quantityText: '2',
      enteredUnit: 'box',
      baseUnit: 'kg',
      packageConversion: {
        conversion_id: 'conv-1',
        version: 1,
        restaurant_id: 1,
        ingredient_id: 10,
        package_unit: 'box',
        content_quantity: '2.5',
        content_unit: 'kg',
      },
    });
    expect(withPkg).toEqual({
      ok: true,
      normalizedQuantity: '5.0000',
      baseUnit: 'kg',
    });
  });

  it('reuses the exact commandId UUID when retrying from UNCERTAIN', () => {
    const payload = {
      restaurantId: 1,
      ingredientId: 10,
      quantityText: '1.5',
      enteredUnit: 'kg' as const,
      baseUnit: 'kg' as const,
      reason: 'spoilage' as const,
      occurredAtIso: '2026-12-09T10:00:00.000Z',
      note: 'walk-in',
    };
    const first = prepareWasteSubmit(
      {
        state: 'IDLE',
        commandId: null,
        payload: null,
        normalizedQuantity: null,
        receiptRef: null,
        message: null,
      },
      payload,
      '1.5000',
    );
    expect(first.commandId).toMatch(/^[0-9a-f-]{36}$/);
    const uncertain = { ...first, state: 'UNCERTAIN' as const };
    const retried = prepareWasteSubmit(uncertain, payload, '1.5000');
    expect(retried.commandId).toBe(first.commandId);
    expect(retried.payload).toEqual(payload);
  });
});

describe('Phase A operational inbox & NotificationBell', () => {
  const sampleInbox: InboxItem[] = [
    {
      restaurant_id: 7,
      incident_id: '11111111-1111-4111-8111-111111111111',
      kind: 'LOW_STOCK',
      resource_id: 42,
      condition_state: 'OPEN',
      personal_state: 'UNREAD',
      action: 'UPDATE_INVENTORY',
      title: 'Mozzarella low',
      body: 'Saved stock is below minimum.',
      condition: 'unknown_stock',
    },
    {
      restaurant_id: 7,
      incident_id: '22222222-2222-4222-8222-222222222222',
      kind: 'SALE_NEEDS_REVIEW',
      resource_id: 99,
      condition_state: 'RESOLVED',
      personal_state: 'ACKNOWLEDGED',
      action: 'REVIEW_SALE',
      title: 'Order #99 reviewed',
      body: 'Matched payment.',
      resolution_reason: 'recovered',
    },
  ];

  it('validates inbox items, resolves safe internal routes, and expires snooze', () => {
    expect(inboxItemSchema.safeParse(sampleInbox[0]).success).toBe(true);
    expect(
      inboxItemSchema.safeParse({
        ...sampleInbox[0],
        action: 'REVIEW_SALE',
      }).success,
    ).toBe(false);
    expect(resolveInboxActionRoute('REVIEW_SALE', 99)).toBe(
      '/orders/live?order=99',
    );
    expect(resolveInboxActionRoute('REVIEW_CONNECTION', 3)).toBe(
      '/connection?connection=3',
    );
    expect(
      effectivePersonalState(
        'SNOOZED',
        '2026-12-08T10:00:00Z',
        Date.parse('2026-12-09T10:00:00Z'),
      ),
    ).toBe('READ');
  });

  it('shows distinct error, empty, and condition/personal inbox states', async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    const { rerender } = render(
      <MemoryRouter>
        <NotificationBell
          inboxError="Inbox service unavailable"
          onInboxRetry={onRetry}
        />
      </MemoryRouter>,
    );
    await user.click(screen.getByRole('button', { name: 'Notifications' }));
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Inbox service unavailable');
    await user.click(within(alert).getByRole('button', { name: 'Try again' }));
    expect(onRetry).toHaveBeenCalledTimes(1);

    const onAck = vi.fn();
    rerender(
      <MemoryRouter>
        <NotificationBell inboxItems={sampleInbox} onAcknowledge={onAck} />
      </MemoryRouter>,
    );
    expect(screen.getByText('Mozzarella low')).toBeInTheDocument();
    expect(
      screen.getByText(/Open · stock unknown · Unread/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        'Current stock is unknown; condition remains open until measured.',
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Resolved · stock recovered · Acknowledged/),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Acknowledge' }));
    expect(onAck).toHaveBeenCalledWith(sampleInbox[0].incident_id);
  });
});

describe('Phase A UI integration in Connections, Inventory, and Orders', () => {
  it('inspects Square and Toast capability contracts without enabling live connections', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <RestaurantProvider>
          <ConnectionPage />
        </RestaurantProvider>
      </MemoryRouter>,
    );
    const capsButtons = screen.getAllByRole('button', {
      name: 'Capabilities',
    });
    expect(capsButtons).toHaveLength(2);
    await user.click(capsButtons[0]);
    const dialog = screen.getByRole('dialog', {
      name: 'Square contract & capabilities',
    });
    expect(dialog).toHaveTextContent('Not connected');
    expect(dialog).toHaveTextContent('POS item stock');
    expect(dialog).toHaveTextContent('Unsupported');
    expect(dialog).toHaveTextContent('Unverified');
    await user.click(
      within(dialog).getAllByRole('button', { name: 'Close' })[0],
    );
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('displays non-exclusive Phase A inventory facets and preserves command UUID across waste retries', async () => {
    const user = userEvent.setup();
    const row: InvRow = {
      id: 14,
      name: 'Basmati Rice',
      missing: false,
      sub: 'kg',
      qty: null,
      unit: 'kg',
      status: { label: 'Active', tone: 'good' },
      inactive: false,
      updated: null,
      facets: ['UNKNOWN_STOCK', 'THRESHOLD_UNCONFIGURED', 'MISSING_CATEGORY'],
      restaurantId: 7,
      demo: null,
      search: 'Basmati Rice 14',
    };
    render(
      <MemoryRouter>
        <InventoryDetailSheet
          row={row}
          restaurantName="Harbor Cafe"
          onClose={vi.fn()}
        />
      </MemoryRouter>,
    );
    expect(screen.getByText('Unknown stock')).toBeInTheDocument();
    expect(screen.getByText('Threshold not set')).toBeInTheDocument();
    expect(screen.getByText('Missing category')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Record waste' }));
    expect(
      screen.getByRole('dialog', { name: 'Record waste · Basmati Rice' }),
    ).toBeInTheDocument();

    const commands: string[] = [];
    const submitter = vi
      .fn<(commandId: string) => Promise<WasteSubmitOutcome>>()
      .mockImplementationOnce(async (id) => {
        commands.push(id);
        return {
          kind: 'UNCERTAIN',
          message: 'Timed out waiting for receipt.',
        };
      })
      .mockImplementationOnce(async (id) => {
        commands.push(id);
        return {
          kind: 'DUPLICATE_REPLAY',
          receiptRef: 'OP-701',
          normalizedQuantity: '0.4536',
        };
      });

    render(
      <WasteQuickSheet
        row={row}
        restaurantName="Harbor Cafe"
        onSubmitWaste={submitter}
        onClose={vi.fn()}
      />,
    );
    const dialogs = screen.getAllByRole('dialog', {
      name: 'Record waste · Basmati Rice',
    });
    const activeDialog = dialogs[1];
    await user.type(within(activeDialog).getByPlaceholderText('e.g. 2.5'), '1');
    await user.selectOptions(
      within(activeDialog).getByLabelText('Entered unit'),
      'lb',
    );
    expect(activeDialog).toHaveTextContent('0.4536 kg');
    await user.click(
      within(activeDialog).getByRole('button', { name: 'Record waste' }),
    );
    expect(
      await within(activeDialog).findByText(/UNCERTAIN/),
    ).toBeInTheDocument();
    await user.click(
      within(activeDialog).getByRole('button', { name: 'Retry same command' }),
    );
    expect(
      await within(activeDialog).findByText(/DUPLICATE_REPLAY/),
    ).toBeInTheDocument();
    expect(commands).toHaveLength(2);
    expect(commands[0]).toBe(commands[1]);
  });

  it('displays financial reconciliation independently from inventory effect in OrderDetailSheet', () => {
    expect(reconciliationFrontendState('PENDING')).toBe('PENDING');
    expect(reconciliationFrontendState('MISSING')).toBe('NEEDS_REVIEW');
    expect(reconciliationFrontendState('VOIDED')).toBe('RESOLVED');

    const order: OrderRow = {
      key: '55',
      code: '#55',
      status: 'cancelled',
      placedAt: '2026-12-08T18:00:00Z',
      completedAt: null,
      recordedBy: 2,
      channel: null,
      lines: null,
      total: null,
      reconciliation: {
        reconciliationState: 'VOIDED',
        financialState: 'VOIDED',
        inventoryEffect: 'NOT_APPLICABLE',
        inventoryReasonCode: 'voided_before_prep',
        reviewedByLabel: 'Maya',
        reviewedAt: '2026-12-08T18:10:00Z',
        businessRecordReference: 'POS-VOID-55',
        reasonCode: 'customer_cancelled',
      },
    };
    render(
      <OrderDetailSheet
        order={order}
        restaurantName="Harbor Cafe"
        timezone="UTC"
        currency="USD"
        itemsTitle="Items"
        onClose={vi.fn()}
      >
        <p>No lines</p>
      </OrderDetailSheet>,
    );
    const region = screen.getByLabelText('Reconciliation and inventory effect');
    expect(region).toHaveTextContent('Financial review resolved');
    expect(region).toHaveTextContent('Voided (not a stock return)');
    expect(region).toHaveTextContent('Not applicable (voided_before_prep)');
    expect(region).toHaveTextContent('POS-VOID-55');
  });
});
