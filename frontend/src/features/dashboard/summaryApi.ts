import { z } from 'zod';
import { restaurantSchema } from '../connection/api';
import { ApiError, request } from '../../services/apiClient';

const calendarDate = z.iso
  .date()
  .refine(
    (value) => !value.startsWith('0000-'),
    'Use a year from 0001 through 9999.',
  );
export const summaryPeriodSchema = z
  .object({
    start_date: calendarDate,
    end_date: calendarDate,
  })
  .strict()
  .refine(
    ({ start_date, end_date }) => end_date >= start_date,
    'End date must be on or after start date.',
  )
  .refine(({ start_date, end_date }) => {
    // UTC is used only to count calendar days, never to shift reporting dates.
    const days =
      (Date.parse(`${end_date}T00:00:00Z`) -
        Date.parse(`${start_date}T00:00:00Z`)) /
        86400000 +
      1;
    return days <= 366;
  }, 'Choose at most 366 days, including the start and end dates.');
export type SummaryPeriod = z.infer<typeof summaryPeriodSchema>;
export const salesSummarySchema = z
  .object({
    restaurant_id: restaurantSchema.shape.id,
    currency: restaurantSchema.shape.currency,
    timezone: restaurantSchema.shape.timezone,
    start_date: calendarDate,
    end_date: calendarDate,
    completed_order_count: z
      .number()
      .int()
      .nonnegative()
      .max(Number.MAX_SAFE_INTEGER),
    sales_revenue: z.string().regex(/^\d+\.\d{2}$/),
  })
  .strict()
  .refine(
    (value) =>
      summaryPeriodSchema.safeParse({
        start_date: value.start_date,
        end_date: value.end_date,
      }).success,
    'Invalid returned reporting period.',
  );

export async function getSalesSummary(
  restaurantId: number,
  period: SummaryPeriod,
  signal?: AbortSignal,
) {
  const id = restaurantSchema.shape.id.parse(restaurantId);
  const dates = summaryPeriodSchema.parse(period);
  const query = new URLSearchParams(dates);
  try {
    return await request(
      `/restaurants/${id}/dashboard/summary?${query}`,
      salesSummarySchema.refine(
        (result) =>
          result.restaurant_id === id &&
          result.start_date === dates.start_date &&
          result.end_date === dates.end_date,
        'The returned restaurant or dates do not match the request.',
      ),
      { signal },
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
          'The reporting request was rejected. Check both dates: use YYYY-MM-DD, start on or before end, and no more than 366 days. Your inputs have been kept for correction.',
          error.status,
          error.detail,
        );
      }
    }
    throw error;
  }
}
