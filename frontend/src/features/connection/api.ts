import { z } from 'zod';
import { ApiError, request } from '../../services/apiClient';
const id = z.number().int().positive().max(2147483647);
export const restaurantSchema = z.object({
  id,
  name: z.string(),
  currency: z.string().regex(/^[A-Z]{3}$/),
  timezone: z.string().refine((value) => {
    try {
      new Intl.DateTimeFormat('en-US', { timeZone: value });
      return true;
    } catch {
      return false;
    }
  }, 'Unrecognized restaurant timezone'),
  created_at: z.iso.datetime({ offset: true }),
});
export const balanceSchema = z.object({
  id,
  restaurant_id: id,
  ingredient_id: id,
  quantity_on_hand: z.string().regex(/^\d{1,8}\.\d{4}$/),
  updated_at: z.iso.datetime({ offset: true }),
});
export const ingredientSchema = z.object({
  id,
  restaurant_id: id,
  name: z.string().max(150),
  unit: z.string().max(50),
  unit_cost: z.string().regex(/^\d{1,8}\.\d{4}$/),
  is_active: z.boolean(),
});
export type Restaurant = z.infer<typeof restaurantSchema>;
export type Ingredient = z.infer<typeof ingredientSchema>;
export type Balance = z.infer<typeof balanceSchema>;

async function scopedRead<T>(
  path: string,
  schema: z.ZodType<T>,
  signal?: AbortSignal,
): Promise<T> {
  try {
    return await request(path, schema, { signal });
  } catch (error) {
    if (
      error instanceof ApiError &&
      error.status === 404 &&
      error.detail === 'Restaurant not found.'
    ) {
      throw new ApiError(
        'This restaurant no longer exists. Refresh the restaurant list and choose another.',
        404,
        error.detail,
      );
    }
    throw error;
  }
}
export const getRestaurants = (signal?: AbortSignal) =>
  request(
    '/restaurants',
    restaurantSchema
      .array()
      .refine((rows) => new Set(rows.map((r) => r.id)).size === rows.length),
    { signal },
  );
export const getBalances = (restaurantId: number, signal?: AbortSignal) =>
  scopedRead(
    `/restaurants/${id.parse(restaurantId)}/inventory`,
    balanceSchema
      .array()
      .refine(
        (rows) =>
          rows.every((r) => r.restaurant_id === restaurantId) &&
          new Set(rows.map((r) => r.id)).size === rows.length &&
          new Set(rows.map((r) => r.ingredient_id)).size === rows.length,
      ),
    signal,
  );
export const getIngredients = (restaurantId: number, signal?: AbortSignal) =>
  scopedRead(
    `/restaurants/${id.parse(restaurantId)}/ingredients`,
    ingredientSchema
      .array()
      .refine(
        (rows) =>
          rows.every((r) => r.restaurant_id === restaurantId) &&
          new Set(rows.map((r) => r.id)).size === rows.length,
      ),
    signal,
  );
