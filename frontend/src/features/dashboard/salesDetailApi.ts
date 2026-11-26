import { z } from 'zod';
import { restaurantSchema } from '../connection/api';
import { request } from '../../services/apiClient';
import { summaryPeriodSchema, type SummaryPeriod } from './summaryApi';

/*
 * Daily and per-item sales for the development-data demo (docs/demo-daily-sales-contract.md,
 * docs/demo-item-sales-contract.md). Those routes exist only in the backend's legacy
 * development app, so the dashboard reads them only when this explicit demo setting is
 * on. Off by default: the signed-in / real-restaurant setup never calls them.
 */
export function demoSalesDetailEnabled(): boolean {
  return import.meta.env.VITE_DEMO_SALES_DETAIL === 'true';
}

const money = z.string().regex(/^\d+\.\d{2}$/);
const count = z.number().int().nonnegative().max(Number.MAX_SAFE_INTEGER);
const isoDate = z.iso.date();

const scope = {
  restaurant_id: restaurantSchema.shape.id,
  currency: restaurantSchema.shape.currency,
  timezone: restaurantSchema.shape.timezone,
  start_date: isoDate,
  end_date: isoDate,
};

export const dailySalesSchema = z
  .object({
    ...scope,
    days: z.array(
      z
        .object({
          date: isoDate,
          completed_order_count: count,
          sales_revenue: money,
        })
        .strict(),
    ),
  })
  .strict();
export type DailySales = z.infer<typeof dailySalesSchema>;

export const itemSalesSchema = z
  .object({
    ...scope,
    limit: z.number().int().min(1).max(500),
    completed_order_count: count,
    sales_revenue: money,
    items_sold: count,
    items: z.array(
      z
        .object({
          menu_item_id: restaurantSchema.shape.id,
          name: z.string().max(150),
          units_sold: count,
          order_count: count,
          sales_revenue: money,
        })
        .strict(),
    ),
  })
  .strict();
export type ItemSales = z.infer<typeof itemSalesSchema>;

function matches(id: number, dates: SummaryPeriod) {
  return (r: { restaurant_id: number; start_date: string; end_date: string }) =>
    r.restaurant_id === id &&
    r.start_date === dates.start_date &&
    r.end_date === dates.end_date;
}

/** Every day of the range, in order; null when the demo setting is off. */
export async function getDailySales(
  restaurantId: number,
  period: SummaryPeriod,
  signal?: AbortSignal,
): Promise<DailySales | null> {
  if (!demoSalesDetailEnabled()) return null;
  const id = restaurantSchema.shape.id.parse(restaurantId);
  const dates = summaryPeriodSchema.parse(period);
  return request(
    `/restaurants/${id}/sales/daily?${new URLSearchParams(dates)}`,
    dailySalesSchema.refine(
      matches(id, dates),
      'The returned restaurant or dates do not match the request.',
    ),
    { signal },
  );
}

/** Best sellers for the range; null when the demo setting is off. */
export async function getItemSales(
  restaurantId: number,
  period: SummaryPeriod,
  limit: number,
  signal?: AbortSignal,
): Promise<ItemSales | null> {
  if (!demoSalesDetailEnabled()) return null;
  const id = restaurantSchema.shape.id.parse(restaurantId);
  const dates = summaryPeriodSchema.parse(period);
  const query = new URLSearchParams({ ...dates, limit: String(limit) });
  return request(
    `/restaurants/${id}/sales/items?${query}`,
    itemSalesSchema.refine(
      matches(id, dates),
      'The returned restaurant or dates do not match the request.',
    ),
    { signal },
  );
}
