import { z } from 'zod';
import { ApiError, request } from '../../services/apiClient';
import { restaurantSchema } from '../connection/api';

const id = restaurantSchema.shape.id;
export const savedOrderSchema = z
  .object({
    id,
    restaurant_id: id,
    status: z.enum(['open', 'completed', 'cancelled']),
    created_at: z.iso.datetime(),
    completed_at: z.iso.datetime().nullable(),
    recorded_by_user_id: id.nullable(),
  })
  .strict();
export const savedOrderItemSchema = z
  .object({
    id,
    restaurant_id: id,
    order_id: id,
    menu_item_id: id,
    quantity: id,
    // Captured unit price, never a current-menu price or a computed line total.
    sale_price: z.string().regex(/^\d{1,8}\.\d{2}$/),
  })
  .strict();
export type SavedOrder = z.infer<typeof savedOrderSchema>;
export type SavedOrderItem = z.infer<typeof savedOrderItemSchema>;

async function readOrders<T>(
  path: string,
  schema: z.ZodType<T>,
  signal?: AbortSignal,
): Promise<T> {
  try {
    return await request(path, schema, { method: 'GET', signal });
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 404 && error.detail === 'Restaurant not found.') {
        throw new ApiError(
          'This restaurant no longer exists. Refresh the restaurant list and choose another.',
          error.status,
          error.detail,
        );
      }
      if (error.status === 404 && error.detail === 'Order not found.') {
        throw new ApiError(
          'This order is unavailable in the selected restaurant. Refresh the orders and choose another.',
          error.status,
          error.detail,
        );
      }
      if (error.status === 422) {
        throw new ApiError(
          'The order request was rejected. Refresh the selected restaurant and order before trying again.',
          error.status,
          error.detail,
        );
      }
    }
    throw error;
  }
}

export function getRestaurantOrders(
  restaurantId: number,
  signal?: AbortSignal,
): Promise<SavedOrder[]> {
  const scope = id.parse(restaurantId);
  return readOrders(
    `/restaurants/${scope}/orders`,
    savedOrderSchema
      .array()
      .refine(
        (rows) =>
          rows.every((row) => row.restaurant_id === scope) &&
          new Set(rows.map((row) => row.id)).size === rows.length,
        'Orders must have distinct IDs and match the selected restaurant.',
      ),
    signal,
  );
}

export function getOrderItems(
  restaurantId: number,
  orderId: number,
  signal?: AbortSignal,
): Promise<SavedOrderItem[]> {
  const scope = id.parse(restaurantId);
  const parent = id.parse(orderId);
  return readOrders(
    `/restaurants/${scope}/orders/${parent}/items`,
    savedOrderItemSchema
      .array()
      .refine(
        (rows) =>
          rows.every(
            (row) => row.restaurant_id === scope && row.order_id === parent,
          ) && new Set(rows.map((row) => row.id)).size === rows.length,
        'Order lines must have distinct IDs and match the selected restaurant and order.',
      ),
    signal,
  );
}
