import { readOwnLowStock } from '../auth/protectedRead';
import { z } from 'zod';
import { request } from '../../services/apiClient';
import {
  AccountError,
  readAccountResource,
  type CurrentUser,
} from '../auth/currentUserApi';
import { restaurantSchema } from '../connection/api';
import {
  summaryPeriodSchema,
  type SummaryPeriod,
} from '../dashboard/summaryApi';
const id = restaurantSchema.shape.id;
const quantity = z.string().regex(/^\d+\.\d{4}$/);
const saved = z.string().regex(/^\d{1,8}\.\d{4}$/);
const signed = z.string().regex(/^-?\d+\.\d{4}$/);
const timestamp = z.iso.datetime({ offset: true });
const unit = z
  .string()
  .max(50)
  .refine((value) => value.trim().length > 0);
const count = z.number().int().nonnegative().max(Number.MAX_SAFE_INTEGER);
const scaled = (value: string) =>
  /^-?\d+\.\d{4}$/.test(value) ? BigInt(value.replace('.', '')) : 0n;
const facts = {
  ingredient_id: id,
  name: z.string().max(150),
  unit,
  is_active: z.boolean(),
};
const summary = z
  .object({
    status: z.enum([
      'unknown_stock',
      'uninitialized',
      'reconciled',
      'discrepancy',
    ]),
    quantity_on_hand: saved.nullable(),
    stock_updated_at: timestamp.nullable(),
    ledger_quantity: signed.nullable(),
    difference: signed.nullable(),
    movement_count: count,
    opening_operation_id: id.nullable(),
  })
  .strict()
  .refine((row) => {
    const hasStock = row.quantity_on_hand !== null;
    const initialized = row.movement_count > 0;
    return (
      hasStock === (row.stock_updated_at !== null) &&
      [row.ledger_quantity, row.difference, row.opening_operation_id].every(
        (value) => (value !== null) === initialized,
      ) &&
      (row.status === 'unknown_stock'
        ? !hasStock && !initialized
        : row.status === 'uninitialized'
          ? hasStock && !initialized
          : hasStock &&
            initialized &&
            (row.difference === '0.0000') === (row.status === 'reconciled') &&
            scaled(row.quantity_on_hand!) - scaled(row.ledger_quantity!) ===
              scaled(row.difference!))
    );
  });
export const lowStockSchema = z
  .object({
    restaurant_id: id,
    calculation_basis: z.literal('saved_stock_and_configured_thresholds'),
    ingredients: z
      .array(
        z
          .object({
            ...facts,
            quantity_on_hand: saved.nullable(),
            stock_updated_at: timestamp.nullable(),
            threshold_quantity: saved.nullable(),
            threshold_unit: unit.nullable(),
            status: z.enum([
              'inactive',
              'unknown_stock',
              'unconfigured',
              'low_stock',
              'above_threshold',
            ]),
          })
          .strict()
          .refine(
            (row) =>
              (row.quantity_on_hand === null) ===
                (row.stock_updated_at === null) &&
              (row.threshold_quantity === null) ===
                (row.threshold_unit === null) &&
              (row.threshold_unit === null ||
                row.threshold_unit === row.unit) &&
              row.status ===
                (!row.is_active
                  ? 'inactive'
                  : row.quantity_on_hand === null
                    ? 'unknown_stock'
                    : row.threshold_quantity === null
                      ? 'unconfigured'
                      : scaled(row.quantity_on_hand) <=
                          scaled(row.threshold_quantity)
                        ? 'low_stock'
                        : 'above_threshold'),
          ),
      )
      .refine((rows) =>
        rows.every(
          (row, index) =>
            index === 0 || row.ingredient_id > rows[index - 1].ingredient_id,
        ),
      ),
  })
  .strict();
export const historySchema = z
  .object({
    restaurant_id: id,
    ...facts,
    reconciliation: summary,
    movements: z.array(
      z
        .object({
          movement_id: id,
          operation_id: id,
          kind: z.enum([
            'opening',
            'receipt',
            'adjustment',
            'waste',
            'order_consumption',
            'reversal',
          ]),
          quantity_delta: z.string().regex(/^-?\d{1,8}\.\d{4}$/),
          unit,
          is_opening: z.boolean(),
          operation_recorded_at: timestamp,
          reason: z.string().min(1).max(500),
          order_id: id.nullable(),
          reverses_operation_id: id.nullable(),
        })
        .strict(),
    ),
    limit: z.number().int().min(1).max(100),
    next_before_movement_id: id.nullable(),
  })
  .strict()
  .refine(
    (row) =>
      row.movements.length <= row.limit &&
      row.movements.length <= row.reconciliation.movement_count &&
      row.movements.every(
        (movement, index) =>
          movement.unit === row.unit &&
          movement.is_opening === (movement.kind === 'opening') &&
          (movement.kind === 'opening' ||
            scaled(movement.quantity_delta) !== 0n) &&
          (movement.kind !== 'opening' ||
            scaled(movement.quantity_delta) >= 0n) &&
          (!['waste', 'order_consumption'].includes(movement.kind) ||
            scaled(movement.quantity_delta) < 0n) &&
          (movement.kind !== 'receipt' ||
            scaled(movement.quantity_delta) > 0n) &&
          (movement.kind === 'reversal') ===
            (movement.reverses_operation_id !== null) &&
          (movement.kind === 'order_consumption'
            ? movement.order_id !== null
            : movement.kind === 'reversal' || movement.order_id === null) &&
          movement.reason.trim().length > 0 &&
          (index === 0 ||
            movement.movement_id < row.movements[index - 1].movement_id),
      ) &&
      (row.next_before_movement_id === null ||
        (row.movements.length === row.limit &&
          row.next_before_movement_id === row.movements.at(-1)?.movement_id &&
          row.reconciliation.movement_count > row.movements.length)),
  );
export const wasteSchema = z
  .object({
    restaurant_id: id,
    ...facts,
    timezone: restaurantSchema.shape.timezone,
    start_date: summaryPeriodSchema.shape.start_date,
    end_date: summaryPeriodSchema.shape.end_date,
    calculation_basis: z.literal('recorded_gross_waste_before_corrections'),
    gross_recorded_waste_quantity: quantity.nullable(),
    qualifying_waste_operation_count: count,
    reversed_qualifying_waste_count: count,
    coverage: z.enum(['ledger_unavailable', 'recorded_entries_only']),
    opening_recorded_at: timestamp.nullable(),
    reconciliation: summary,
  })
  .strict()
  .refine((row) => {
    const initialized = ['reconciled', 'discrepancy'].includes(
      row.reconciliation.status,
    );
    return (
      initialized === (row.coverage === 'recorded_entries_only') &&
      initialized === (row.gross_recorded_waste_quantity !== null) &&
      initialized === (row.opening_recorded_at !== null) &&
      row.reversed_qualifying_waste_count <=
        row.qualifying_waste_operation_count &&
      row.qualifying_waste_operation_count <=
        row.reconciliation.movement_count &&
      (initialized || row.qualifying_waste_operation_count === 0) &&
      (row.gross_recorded_waste_quantity === null ||
        (scaled(row.gross_recorded_waste_quantity) === 0n) ===
          (row.qualifying_waste_operation_count === 0))
    );
  });
export function getLowStock(restaurantId: number, signal?: AbortSignal) {
  const scope = id.parse(restaurantId);
  if (import.meta.env.VITE_AUTHENTICATED_LOW_STOCK === 'true')
    return getSignedInLowStock(scope, signal);
  return request(
    `/restaurants/${scope}/inventory/low-stock`,
    lowStockSchema.refine((row) => row.restaurant_id === scope),
    { signal },
  );
}
export function getSignedInLowStock(
  restaurantId: number,
  signal?: AbortSignal,
) {
  const scope = id.parse(restaurantId);
  return readOwnLowStock(
    scope,
    lowStockSchema.refine((row) => row.restaurant_id === scope),
    signal,
  );
}
export async function getAccountLowStock(
  account: CurrentUser,
  accessToken: string,
  signal?: AbortSignal,
) {
  if (account.user.role !== 'owner' && account.user.role !== 'manager')
    throw new AccountError(
      'denied',
      'Stock assessment requires owner or manager access.',
    );
  const scope = id.parse(account.restaurant.id);
  return readAccountResource(
    `/restaurants/${scope}/inventory/low-stock`,
    lowStockSchema.refine((row) => row.restaurant_id === scope),
    accessToken,
    signal,
  );
}
export function getHistory(
  account: CurrentUser,
  accessToken: string,
  ingredientId: number,
  before: number | null,
  signal?: AbortSignal,
) {
  if (account.user.role === 'staff')
    throw new AccountError(
      'denied',
      'Movement history requires owner or manager access.',
    );
  const scope = id.parse(account.restaurant.id),
    ingredient = id.parse(ingredientId);
  const query = new URLSearchParams({ limit: '50' });
  if (before !== null)
    query.set('before_movement_id', String(id.parse(before)));
  return readAccountResource(
    `/restaurants/${scope}/ingredients/${ingredient}/inventory/history?${query}`,
    historySchema.refine(
      (row) =>
        row.restaurant_id === scope &&
        row.ingredient_id === ingredient &&
        row.limit === 50 &&
        (before === null ||
          row.movements.every((item) => item.movement_id < before)),
    ),
    accessToken,
    signal,
  );
}
export function getWaste(
  restaurantId: number,
  ingredientId: number,
  period: SummaryPeriod,
  signal?: AbortSignal,
) {
  const scope = id.parse(restaurantId),
    ingredient = id.parse(ingredientId),
    dates = summaryPeriodSchema.parse(period);
  return request(
    `/restaurants/${scope}/ingredients/${ingredient}/inventory/waste?${new URLSearchParams(dates)}`,
    wasteSchema.refine(
      (row) =>
        row.restaurant_id === scope &&
        row.ingredient_id === ingredient &&
        row.start_date === dates.start_date &&
        row.end_date === dates.end_date,
    ),
    { signal },
  );
}
