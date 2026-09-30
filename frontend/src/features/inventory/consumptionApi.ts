import { z } from 'zod';
import { ApiError, request } from '../../services/apiClient';
import { restaurantSchema } from '../connection/api';
import {
  summaryPeriodSchema,
  type SummaryPeriod,
} from '../dashboard/summaryApi';

export const consumptionIngredientSchema = z
  .object({
    ingredient_id: restaurantSchema.shape.id,
    name: z.string().max(150),
    unit: z
      .string()
      .max(50)
      .refine((value) => value.trim().length > 0, 'A saved unit is required.'),
    // Aggregates have no saved-balance size limit. Test positivity without
    // converting to floating point or altering the returned decimal string.
    estimated_quantity: z
      .string()
      .regex(/^\d+\.\d{4}$/)
      .refine((value) => /[1-9]/.test(value), 'Usage must be positive.'),
  })
  .strict();

export const ingredientConsumptionSchema = z
  .object({
    restaurant_id: restaurantSchema.shape.id,
    timezone: restaurantSchema.shape.timezone.max(64),
    start_date: summaryPeriodSchema.shape.start_date,
    end_date: summaryPeriodSchema.shape.end_date,
    calculation_basis: z.literal('current_recipes'),
    ingredients: consumptionIngredientSchema
      .array()
      .refine(
        (rows) =>
          new Set(rows.map((row) => row.ingredient_id)).size === rows.length,
        'Each ingredient must appear only once.',
      ),
  })
  .strict()
  .refine(
    ({ start_date, end_date }) =>
      summaryPeriodSchema.safeParse({ start_date, end_date }).success,
    'Invalid returned reporting period.',
  );

export type IngredientConsumption = z.infer<typeof ingredientConsumptionSchema>;

export async function getIngredientConsumption(
  restaurantId: number,
  period: SummaryPeriod,
  signal?: AbortSignal,
): Promise<IngredientConsumption> {
  const id = restaurantSchema.shape.id.parse(restaurantId);
  const dates = summaryPeriodSchema.parse(period);
  const query = new URLSearchParams(dates);
  try {
    return await request(
      `/restaurants/${id}/inventory/consumption?${query}`,
      ingredientConsumptionSchema.refine(
        (result) =>
          result.restaurant_id === id &&
          result.start_date === dates.start_date &&
          result.end_date === dates.end_date,
        'The returned restaurant or dates do not match the request.',
      ),
      { method: 'GET', signal },
    );
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 404 && error.detail === 'Restaurant not found.') {
        throw new ApiError(
          'This restaurant no longer exists. Refresh the restaurant list and choose another.',
          error.status,
          error.detail,
        );
      }
      if (error.status === 422) {
        throw new ApiError(
          'The usage request was rejected. Check the selected restaurant and both dates: use YYYY-MM-DD, start on or before end, and no more than 366 days.',
          error.status,
          error.detail,
        );
      }
    }
    throw error;
  }
}
