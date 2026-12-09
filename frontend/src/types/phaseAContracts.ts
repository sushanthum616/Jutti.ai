import { z } from 'zod';

/**
 * Frontend Phase A state contracts mirroring `backend/app/contracts/` and
 * `docs/architecture/frontend-state-contracts.md`.
 *
 * Pure definitions and state helpers only: constructing these states does not
 * establish a live POS connection, authorize restaurant access, or mutate stock.
 */

/* ------------------------------------------------------------------ Money */

export const CURRENCY_EXPONENTS = {
  USD: 2,
  CAD: 2,
  EUR: 2,
  GBP: 2,
  AUD: 2,
  NZD: 2,
  NPR: 2,
  INR: 2,
  JPY: 0,
  KRW: 0,
  KWD: 3,
  BHD: 3,
  OMR: 3,
} as const;

export type SupportedCurrency = keyof typeof CURRENCY_EXPONENTS;

export const supportedCurrencySchema = z.enum([
  'USD',
  'CAD',
  'EUR',
  'GBP',
  'AUD',
  'NZD',
  'NPR',
  'INR',
  'JPY',
  'KRW',
  'KWD',
  'BHD',
  'OMR',
]);

export const minorMoneySchema = z.object({
  currency: supportedCurrencySchema,
  minor_units: z.number().int().nonnegative().max(Number.MAX_SAFE_INTEGER),
});

export type MinorMoney = z.infer<typeof minorMoneySchema>;

/** Format non-negative integer minor units using exact decimal digits (no float math). */
export function formatMinorMoney(money: MinorMoney): string {
  const exp = CURRENCY_EXPONENTS[money.currency];
  const raw = String(money.minor_units);
  if (exp === 0) return `${money.currency} ${raw}`;
  const padded = raw.padStart(exp + 1, '0');
  const whole = padded.slice(0, -exp);
  const frac = padded.slice(-exp);
  return `${money.currency} ${whole}.${frac}`;
}

/* --------------------------------------------------------- POS Connection */

export const providerSchema = z.enum([
  'square',
  'toast',
  'clover',
  'lightspeed',
  'simulator',
]);
export type Provider = z.infer<typeof providerSchema>;

export const environmentSchema = z.enum(['sandbox', 'production', 'simulated']);
export type Environment = z.infer<typeof environmentSchema>;

export const capabilitySchema = z.enum([
  'locations',
  'catalog',
  'menu_items',
  'modifiers',
  'orders',
  'order_lines',
  'transaction_status',
  'refunds_voids',
  'inventory',
  'incremental_sync',
  'webhooks',
]);
export type Capability = z.infer<typeof capabilitySchema>;

export const ALL_CAPABILITIES: ReadonlyArray<Capability> =
  capabilitySchema.options;

export const supportSchema = z.enum(['supported', 'unsupported', 'unverified']);
export type Support = z.infer<typeof supportSchema>;

export const providerCapabilitiesSchema = z.object({
  locations: supportSchema,
  catalog: supportSchema,
  menu_items: supportSchema,
  modifiers: supportSchema,
  orders: supportSchema,
  order_lines: supportSchema,
  transaction_status: supportSchema,
  refunds_voids: supportSchema,
  inventory: supportSchema,
  incremental_sync: supportSchema,
  webhooks: supportSchema,
});
export type ProviderCapabilities = z.infer<typeof providerCapabilitiesSchema>;

export const connectionStateSchema = z.enum([
  'DISCONNECTED',
  'CONNECTING',
  'CONNECTED',
  'SYNCING',
  'SYNC_FAILED',
  'RECONNECT_REQUIRED',
]);
export type ConnectionState = z.infer<typeof connectionStateSchema>;

export const connectionSnapshotSchema = z
  .object({
    restaurant_id: z.number().int().positive(),
    connection_id: z.number().int().positive(),
    provider: providerSchema,
    environment: environmentSchema,
    generation: z.number().int().positive(),
    state_version: z.number().int().positive(),
    state: connectionStateSchema,
    location_label: z.string().min(1).max(150).nullable().optional(),
    last_synced_at: z.string().nullable().optional(),
    covered_through: z.string().nullable().optional(),
    coverage_complete: z.boolean().optional(),
    error_code: z.string().min(1).max(192).nullable().optional(),
    capabilities: providerCapabilitiesSchema,
  })
  .strict();

export type ConnectionSnapshot = z.infer<typeof connectionSnapshotSchema>;

/**
 * Fence stale connection/sync progress using (generation, state_version).
 * Older generations or older state versions in the same generation must never
 * overwrite newer connection state in the browser.
 */
export function shouldAcceptConnectionUpdate(
  current: Pick<
    ConnectionSnapshot,
    'restaurant_id' | 'connection_id' | 'generation' | 'state_version'
  >,
  incoming: Pick<
    ConnectionSnapshot,
    'restaurant_id' | 'connection_id' | 'generation' | 'state_version'
  >,
): boolean {
  if (
    current.restaurant_id !== incoming.restaurant_id ||
    current.connection_id !== incoming.connection_id
  ) {
    return false;
  }
  if (incoming.generation !== current.generation) {
    return incoming.generation > current.generation;
  }
  return incoming.state_version >= current.state_version;
}

export function applyConnectionUpdate(
  current: ConnectionSnapshot,
  incoming: ConnectionSnapshot,
): ConnectionSnapshot {
  return shouldAcceptConnectionUpdate(current, incoming) ? incoming : current;
}

/* -------------------------------------------- Inventory & Units / Waste */

export const inventoryFrontendStateSchema = z.enum([
  'CONFIGURED',
  'MISSING_CATEGORY',
  'MISSING_CONVERSION',
  'LOW_STOCK',
  'UNKNOWN_STOCK',
  'THRESHOLD_UNCONFIGURED',
  'INACTIVE',
]);
export type InventoryFrontendState = z.infer<
  typeof inventoryFrontendStateSchema
>;

export const categoryKindSchema = z.enum(['food', 'beverage', 'supply']);
export type CategoryKind = z.infer<typeof categoryKindSchema>;

export const unitSchema = z.enum([
  'each',
  'count',
  'piece',
  'g',
  'kg',
  'oz',
  'lb',
  'ml',
  'l',
  'us_fl_oz',
  'us_gallon',
  'bottle',
  'can',
  'bag',
  'box',
  'case',
  'tray',
  'pack',
  'carton',
]);
export type Unit = z.infer<typeof unitSchema>;

export type Dimension = 'count' | 'mass' | 'volume' | 'package';

/** Exact rational scale factors (numerator / denominator) mirroring backend `units.py`. */
export const UNIT_METADATA: Record<
  Unit,
  {
    dimension: Dimension;
    num: bigint;
    den: bigint;
    label: string;
  }
> = {
  each: { dimension: 'count', num: 1n, den: 1n, label: 'each' },
  count: { dimension: 'count', num: 1n, den: 1n, label: 'count' },
  piece: { dimension: 'count', num: 1n, den: 1n, label: 'piece' },
  g: { dimension: 'mass', num: 1n, den: 1n, label: 'g' },
  kg: { dimension: 'mass', num: 1000n, den: 1n, label: 'kg' },
  oz: {
    dimension: 'mass',
    num: 28349523125n,
    den: 1000000000n,
    label: 'oz',
  },
  lb: { dimension: 'mass', num: 45359237n, den: 100000n, label: 'lb' },
  ml: { dimension: 'volume', num: 1n, den: 1n, label: 'ml' },
  l: { dimension: 'volume', num: 1000n, den: 1n, label: 'L' },
  us_fl_oz: {
    dimension: 'volume',
    num: 295735295625n,
    den: 10000000000n,
    label: 'fl oz',
  },
  us_gallon: {
    dimension: 'volume',
    num: 3785411784n,
    den: 1000000n,
    label: 'gal',
  },
  bottle: { dimension: 'package', num: 1n, den: 1n, label: 'bottle' },
  can: { dimension: 'package', num: 1n, den: 1n, label: 'can' },
  bag: { dimension: 'package', num: 1n, den: 1n, label: 'bag' },
  box: { dimension: 'package', num: 1n, den: 1n, label: 'box' },
  case: { dimension: 'package', num: 1n, den: 1n, label: 'case' },
  tray: { dimension: 'package', num: 1n, den: 1n, label: 'tray' },
  pack: { dimension: 'package', num: 1n, den: 1n, label: 'pack' },
  carton: { dimension: 'package', num: 1n, den: 1n, label: 'carton' },
};

export interface PackageConversionSummary {
  conversion_id: string;
  version: number;
  restaurant_id: number;
  ingredient_id: number;
  package_unit: Unit;
  content_quantity: string;
  content_unit: Unit;
}

export interface InventoryFacetInput {
  isActive: boolean;
  hasBalance: boolean;
  quantity: number | null;
  threshold: number | null;
  hasCategory?: boolean;
  needsConversion?: boolean;
}

/**
 * Compute non-exclusive Phase A inventory facets.
 * Unknown stock is never coerced to zero, and an unconfigured threshold is
 * never treated as a low-stock finding.
 */
export function deriveInventoryFacets(
  input: InventoryFacetInput,
): InventoryFrontendState[] {
  const facets: InventoryFrontendState[] = [];
  if (!input.isActive) facets.push('INACTIVE');
  if (input.hasCategory === false) facets.push('MISSING_CATEGORY');
  if (input.needsConversion) facets.push('MISSING_CONVERSION');

  const knownStock = input.hasBalance && input.quantity !== null;
  if (!knownStock) facets.push('UNKNOWN_STOCK');

  if (input.threshold === null) {
    facets.push('THRESHOLD_UNCONFIGURED');
  } else if (
    input.isActive &&
    knownStock &&
    input.quantity! <= input.threshold
  ) {
    facets.push('LOW_STOCK');
  }

  if (
    input.isActive &&
    input.hasCategory !== false &&
    !input.needsConversion &&
    knownStock &&
    input.threshold !== null
  ) {
    facets.push('CONFIGURED');
  }
  return facets;
}

export const wasteReasonSchema = z.enum([
  'spoilage',
  'expired',
  'prep_waste',
  'overproduction',
  'damaged',
  'customer_return',
  'quality_issue',
  'other',
]);
export type WasteReason = z.infer<typeof wasteReasonSchema>;

export const WASTE_REASON_LABELS: Record<WasteReason, string> = {
  spoilage: 'Spoilage',
  expired: 'Expired',
  prep_waste: 'Prep waste',
  overproduction: 'Overproduction',
  damaged: 'Damaged',
  customer_return: 'Customer return',
  quality_issue: 'Quality issue',
  other: 'Other',
};

export const wasteFrontendStateSchema = z.enum([
  'IDLE',
  'RECORDING',
  'SUCCEEDED',
  'INVALID_UNIT',
  'INSUFFICIENT_STOCK',
  'DUPLICATE_REPLAY',
  'UNCERTAIN',
  'UNAVAILABLE',
]);
export type WasteFrontendState = z.infer<typeof wasteFrontendStateSchema>;

const PLAIN_DECIMAL = /^(?:0|[1-9][0-9]{0,7})(?:\.[0-9]{1,12})?$/;

function parseDecimalToFraction(text: string): { num: bigint; den: bigint } {
  const [whole, frac = ''] = text.split('.');
  const den = 10n ** BigInt(frac.length);
  const num = BigInt(`${whole}${frac}`);
  return { num, den };
}

/**
 * Normalize entered quantity to canonical base_unit with 4-decimal HALF_UP
 * precision, mirroring `backend/app/contracts/units.py` without ambient floats.
 */
export function normalizeWasteQuantityPreview(params: {
  restaurantId: number;
  ingredientId: number;
  quantityText: string;
  enteredUnit: Unit;
  baseUnit: Unit;
  packageConversion?: PackageConversionSummary | null;
}):
  | { ok: true; normalizedQuantity: string; baseUnit: Unit }
  | { ok: false; reason: string } {
  const trimmed = params.quantityText.trim();
  if (!PLAIN_DECIMAL.test(trimmed)) {
    return {
      ok: false,
      reason: 'Enter a positive decimal quantity (up to 12 decimal places).',
    };
  }
  const enteredMeta = UNIT_METADATA[params.enteredUnit];
  const baseMeta = UNIT_METADATA[params.baseUnit];
  if (baseMeta.dimension === 'package') {
    return {
      ok: false,
      reason: 'Ingredient canonical unit cannot be a package unit.',
    };
  }

  const parsedQty = parseDecimalToFraction(trimmed);
  if (parsedQty.num <= 0n) {
    return { ok: false, reason: 'Quantity must be greater than zero.' };
  }

  let factorNum: bigint;
  let factorDen: bigint;

  if (enteredMeta.dimension === 'package') {
    const conv = params.packageConversion ?? null;
    if (!conv) {
      return {
        ok: false,
        reason: `No approved package conversion for ${params.enteredUnit} on this ingredient. Choose ${params.baseUnit} or a compatible unit.`,
      };
    }
    if (
      conv.restaurant_id !== params.restaurantId ||
      conv.ingredient_id !== params.ingredientId ||
      conv.package_unit !== params.enteredUnit
    ) {
      return {
        ok: false,
        reason: 'Package conversion does not match this ingredient or unit.',
      };
    }
    const contentMeta = UNIT_METADATA[conv.content_unit];
    if (
      contentMeta.dimension === 'package' ||
      contentMeta.dimension !== baseMeta.dimension
    ) {
      return {
        ok: false,
        reason: `Package content unit (${conv.content_unit}) does not match canonical unit (${params.baseUnit}).`,
      };
    }
    if (!PLAIN_DECIMAL.test(conv.content_quantity)) {
      return { ok: false, reason: 'Invalid package conversion quantity.' };
    }
    const contentQty = parseDecimalToFraction(conv.content_quantity);
    factorNum = contentQty.num * contentMeta.num * baseMeta.den;
    factorDen = contentQty.den * contentMeta.den * baseMeta.num;
  } else {
    if (enteredMeta.dimension !== baseMeta.dimension) {
      return {
        ok: false,
        reason: `Cannot convert ${params.enteredUnit} (${enteredMeta.dimension}) to ${params.baseUnit} (${baseMeta.dimension}) without an approved conversion.`,
      };
    }
    factorNum = enteredMeta.num * baseMeta.den;
    factorDen = enteredMeta.den * baseMeta.num;
  }

  const scaledNum = parsedQty.num * factorNum * 10000n;
  const totalDen = parsedQty.den * factorDen;
  const rounded = (2n * scaledNum + totalDen) / (2n * totalDen);

  if (rounded <= 0n) {
    return {
      ok: false,
      reason: 'Converted quantity rounds to zero at four decimal places.',
    };
  }
  if (rounded > 999999999999n) {
    return {
      ok: false,
      reason: 'Converted quantity exceeds maximum ledger range.',
    };
  }

  const whole = rounded / 10000n;
  const frac = (rounded % 10000n).toString().padStart(4, '0');
  return {
    ok: true,
    normalizedQuantity: `${whole.toString()}.${frac}`,
    baseUnit: params.baseUnit,
  };
}

export interface WasteCommandPayload {
  restaurantId: number;
  ingredientId: number;
  quantityText: string;
  enteredUnit: Unit;
  baseUnit: Unit;
  reason: WasteReason;
  occurredAtIso: string;
  note: string;
}

export interface WasteActionSession {
  state: WasteFrontendState;
  /** Canonical UUID preserved across retries when confirmation is lost. */
  commandId: string | null;
  payload: WasteCommandPayload | null;
  normalizedQuantity: string | null;
  receiptRef: string | null;
  message: string | null;
}

export const INITIAL_WASTE_SESSION: WasteActionSession = {
  state: 'IDLE',
  commandId: null,
  payload: null,
  normalizedQuantity: null,
  receiptRef: null,
  message: null,
};

export function createCommandUuid(): string {
  if (
    typeof crypto !== 'undefined' &&
    typeof crypto.randomUUID === 'function'
  ) {
    return crypto.randomUUID();
  }
  // RFC 4122 v4 fallback for environments without randomUUID
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (ch) => {
    const r = (Math.random() * 16) | 0;
    const v = ch === 'x' ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

/**
 * Start a waste command (mints a UUID) or retry an existing UNCERTAIN/UNAVAILABLE
 * command while preserving the exact command UUID and unchanged payload.
 */
export function prepareWasteSubmit(
  session: WasteActionSession,
  payload: WasteCommandPayload,
  normalizedQuantity: string,
): WasteActionSession {
  const canReuseCommand =
    (session.state === 'UNCERTAIN' || session.state === 'UNAVAILABLE') &&
    session.commandId !== null;
  return {
    state: 'RECORDING',
    commandId: canReuseCommand ? session.commandId : createCommandUuid(),
    payload: canReuseCommand && session.payload ? session.payload : payload,
    normalizedQuantity,
    receiptRef: null,
    message: null,
  };
}

/* ----------------------------------------- Operational Inbox & Notifications */

export const incidentStateSchema = z.enum(['OPEN', 'RESOLVED']);
export type IncidentState = z.infer<typeof incidentStateSchema>;

export const resolutionReasonSchema = z.enum([
  'recovered',
  'ingredient_inactive',
  'threshold_removed',
]);
export type ResolutionReason = z.infer<typeof resolutionReasonSchema>;

export const lowStockConditionSchema = z.enum([
  'low_stock',
  'above_threshold',
  'unknown_stock',
  'unconfigured',
  'inactive',
]);
export type LowStockCondition = z.infer<typeof lowStockConditionSchema>;

export const personalNotificationStateSchema = z.enum([
  'UNREAD',
  'READ',
  'ACKNOWLEDGED',
  'SNOOZED',
]);
export type PersonalNotificationState = z.infer<
  typeof personalNotificationStateSchema
>;

export const inboxKindSchema = z.enum([
  'LOW_STOCK',
  'SALE_NEEDS_REVIEW',
  'POS_CONNECTION_ISSUE',
  'POS_SYNC_FAILURE',
  'WASTE_FOLLOW_UP',
  'INVENTORY_SETUP_REQUIRED',
]);
export type InboxKind = z.infer<typeof inboxKindSchema>;

export const inboxActionSchema = z.enum([
  'VIEW_INVENTORY',
  'UPDATE_INVENTORY',
  'VIEW_HISTORY',
  'REVIEW_SALE',
  'REVIEW_CONNECTION',
  'RECORD_WASTE',
  'COMPLETE_SETUP',
]);
export type InboxAction = z.infer<typeof inboxActionSchema>;

const COMPATIBLE_INBOX_ACTIONS: Record<
  InboxKind,
  ReadonlyArray<InboxAction>
> = {
  LOW_STOCK: ['VIEW_INVENTORY', 'UPDATE_INVENTORY', 'VIEW_HISTORY'],
  SALE_NEEDS_REVIEW: ['REVIEW_SALE'],
  POS_CONNECTION_ISSUE: ['REVIEW_CONNECTION'],
  POS_SYNC_FAILURE: ['REVIEW_CONNECTION'],
  WASTE_FOLLOW_UP: ['VIEW_HISTORY', 'RECORD_WASTE'],
  INVENTORY_SETUP_REQUIRED: ['COMPLETE_SETUP'],
};

export function isCompatibleInboxAction(
  kind: InboxKind,
  action: InboxAction,
): boolean {
  return COMPATIBLE_INBOX_ACTIONS[kind].includes(action);
}

export const inboxItemSchema = z
  .object({
    restaurant_id: z.number().int().positive(),
    incident_id: z.string().uuid(),
    kind: inboxKindSchema,
    resource_id: z.number().int().positive(),
    condition_state: incidentStateSchema,
    personal_state: personalNotificationStateSchema,
    action: inboxActionSchema,
    title: z.string().min(1).max(150).optional(),
    body: z.string().min(1).max(500).optional(),
    snoozed_until: z.string().nullable().optional(),
    resolution_reason: resolutionReasonSchema.nullable().optional(),
    condition: lowStockConditionSchema.optional(),
  })
  .strict()
  .superRefine((item, ctx) => {
    if (!isCompatibleInboxAction(item.kind, item.action)) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: 'Inbox action does not match condition kind',
      });
    }
    if (item.personal_state === 'SNOOZED' && !item.snoozed_until) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: 'Snoozed notification requires snoozed_until expiry',
      });
    }
  });

export type InboxItem = z.infer<typeof inboxItemSchema>;

/**
 * Resolve finite InboxAction codes to known internal JUTTI.AI routes.
 * Never accept or render a provider-supplied or arbitrary URL.
 */
export function resolveInboxActionRoute(
  action: InboxAction,
  resourceId: number,
): string {
  const id = encodeURIComponent(String(resourceId));
  switch (action) {
    case 'VIEW_INVENTORY':
    case 'UPDATE_INVENTORY':
    case 'COMPLETE_SETUP':
    case 'RECORD_WASTE':
      return `/inventory/live?ingredient=${id}`;
    case 'VIEW_HISTORY':
      return `/inventory/reports?ingredient=${id}`;
    case 'REVIEW_SALE':
      return `/orders/live?order=${id}`;
    case 'REVIEW_CONNECTION':
      return `/connection?connection=${id}`;
  }
}

export function effectivePersonalState(
  personalState: PersonalNotificationState,
  snoozedUntil: string | null | undefined,
  nowMs = Date.now(),
): PersonalNotificationState {
  if (personalState !== 'SNOOZED' || !snoozedUntil) return personalState;
  const expiryMs = Date.parse(snoozedUntil);
  if (!Number.isFinite(expiryMs) || expiryMs <= nowMs) return 'READ';
  return 'SNOOZED';
}

/* ------------------------------------------- Sales & Reconciliation */

export const reconciliationStateSchema = z.enum([
  'PENDING',
  'MATCHED',
  'MISSING',
  'MANUALLY_RECORDED',
  'COMPLIMENTARY',
  'VOIDED',
  'REVIEWED',
]);
export type ReconciliationState = z.infer<typeof reconciliationStateSchema>;

export const reconciliationFrontendStateSchema = z.enum([
  'PENDING',
  'NEEDS_REVIEW',
  'RESOLVED',
]);
export type ReconciliationFrontendState = z.infer<
  typeof reconciliationFrontendStateSchema
>;

export function reconciliationFrontendState(
  state: ReconciliationState,
): ReconciliationFrontendState {
  if (state === 'PENDING') return 'PENDING';
  if (state === 'MISSING') return 'NEEDS_REVIEW';
  return 'RESOLVED';
}

export const financialStateSchema = z.enum([
  'ACTIVE',
  'PARTIALLY_REFUNDED',
  'REFUNDED',
  'VOIDED',
]);
export type FinancialState = z.infer<typeof financialStateSchema>;

export const inventoryEffectSchema = z.enum([
  'PENDING_SETUP',
  'APPLIED',
  'NEEDS_REVIEW',
  'NOT_APPLICABLE',
]);
export type InventoryEffect = z.infer<typeof inventoryEffectSchema>;

export interface OrderReconciliationSummary {
  reconciliationState: ReconciliationState;
  financialState?: FinancialState;
  inventoryEffect: InventoryEffect;
  inventoryOperationId?: number | null;
  inventoryReasonCode?: string | null;
  reviewedByLabel?: string | null;
  reviewedAt?: string | null;
  businessRecordReference?: string | null;
  reasonCode?: string | null;
}
