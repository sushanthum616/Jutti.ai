import { z } from 'zod';
import { ApiError, request } from '../../services/apiClient';
import { balanceSchema, restaurantSchema } from '../connection/api';
import { consumptionIngredientSchema } from './consumptionApi';

const id = restaurantSchema.shape.id;
export const menuItemSchema = z
  .object({
    id,
    restaurant_id: id,
    name: z.string().max(150),
    category: z.string().max(100),
    price: z.string().regex(/^\d{1,8}\.\d{2}$/),
    is_active: z.boolean(),
  })
  .strict();
export type MenuItem = z.infer<typeof menuItemSchema>;

export const shortagePlanSchema = z
  .object({
    items: z
      .array(z.object({ menu_item_id: id, quantity: id }).strict())
      .min(1)
      .max(100)
      .refine(
        (items) =>
          new Set(items.map((item) => item.menu_item_id)).size === items.length,
        'Each menu item must appear only once.',
      ),
  })
  .strict();
export type ShortagePlan = z.infer<typeof shortagePlanSchema>;

const aggregate = z.string().regex(/^\d+\.\d{4}$/);
// Compare validated four-place strings exactly, without floating-point arithmetic.
const exact = (value: string) => BigInt(value.replace('.', ''));
export const shortageIngredientSchema = z
  .object({
    ingredient_id: id,
    name: consumptionIngredientSchema.shape.name,
    unit: consumptionIngredientSchema.shape.unit,
    required_quantity: consumptionIngredientSchema.shape.estimated_quantity,
    quantity_on_hand: balanceSchema.shape.quantity_on_hand.nullable(),
    shortage_quantity: aggregate.nullable(),
    stock_updated_at: z.iso.datetime().nullable(),
    status: z.enum(['sufficient', 'shortage', 'unknown_stock']),
  })
  .strict()
  .refine((row) => {
    const {
      quantity_on_hand: stock,
      shortage_quantity: shortage,
      stock_updated_at: timestamp,
    } = row;
    if (row.status === 'unknown_stock')
      return stock === null && shortage === null && timestamp === null;
    if (stock === null || shortage === null || timestamp === null) return false;
    // Guard refinements when a field has already failed its representation check.
    if (
      ![stock, shortage, row.required_quantity].every((value) =>
        /^\d+\.\d{4}$/.test(value),
      )
    )
      return false;
    const required = exact(row.required_quantity);
    if (exact(shortage) > required) return false;
    return row.status === 'sufficient'
      ? exact(stock) >= required && exact(shortage) === 0n
      : exact(stock) < required && exact(shortage) > 0n;
  }, 'Inconsistent stock status, quantities or missing fields.');

export const shortagePreviewSchema = z
  .object({
    restaurant_id: id,
    calculation_basis: z.literal('current_recipes_and_saved_stock'),
    items: shortagePlanSchema.shape.items,
    ingredients: shortageIngredientSchema
      .array()
      .min(1)
      .refine(
        (rows) =>
          new Set(rows.map((row) => row.ingredient_id)).size === rows.length,
        'Each ingredient must appear only once.',
      ),
  })
  .strict();
export type ShortagePreview = z.infer<typeof shortagePreviewSchema>;

function explain(error: unknown): never {
  if (error instanceof ApiError && error.status === 404) {
    if (error.detail === 'Restaurant not found.') {
      throw new ApiError(
        'This restaurant no longer exists. Refresh the restaurant list and choose another.',
        404,
        error.detail,
      );
    }
    if (
      error.detail ===
      'One or more planned menu items were not found in this restaurant.'
    ) {
      throw new ApiError(
        'Refresh the menu choices and correct the plan: one or more items are no longer available in this restaurant.',
        404,
        error.detail,
      );
    }
  }
  throw error;
}

export async function getMenuItems(
  restaurantId: number,
  signal?: AbortSignal,
): Promise<MenuItem[]> {
  const scope = id.parse(restaurantId);
  try {
    return await request(
      `/restaurants/${scope}/menu-items`,
      menuItemSchema
        .array()
        .refine(
          (rows) =>
            rows.every((row) => row.restaurant_id === scope) &&
            new Set(rows.map((row) => row.id)).size === rows.length,
        ),
      { method: 'GET', signal },
    );
  } catch (error) {
    return explain(error);
  }
}

export async function previewShortages(
  restaurantId: number,
  plan: ShortagePlan,
  signal?: AbortSignal,
): Promise<ShortagePreview> {
  const scope = id.parse(restaurantId);
  const submitted = shortagePlanSchema.parse(plan);
  try {
    return await request(
      `/restaurants/${scope}/inventory/shortages/preview`,
      shortagePreviewSchema.refine(
        (result) =>
          result.restaurant_id === scope &&
          result.items.length === submitted.items.length &&
          result.items.every(
            (item, index) =>
              item.menu_item_id === submitted.items[index].menu_item_id &&
              item.quantity === submitted.items[index].quantity,
          ),
        'The returned restaurant or plan does not match the request.',
      ),
      { method: 'POST', body: JSON.stringify(submitted), signal },
    );
  } catch (error) {
    if (error instanceof ApiError && error.status === 422) {
      throw new ApiError(
        'The plan was rejected. Choose 1–100 distinct menu items with positive whole quantities up to 2147483647.',
        422,
        error.detail,
      );
    }
    return explain(error);
  }
}
