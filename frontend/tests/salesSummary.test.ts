import { describe, expect, it, vi } from 'vitest';
import {
  getSalesSummary,
  salesSummarySchema,
  summaryPeriodSchema,
} from '../src/features/dashboard/summaryApi';
import { json } from './liveFixtures';

export const summary = {
  restaurant_id: 7,
  currency: 'USD',
  timezone: 'America/Los_Angeles',
  start_date: '2026-01-15',
  end_date: '2026-01-15',
  completed_order_count: 1,
  sales_revenue: '27.00',
};
const period = { start_date: summary.start_date, end_date: summary.end_date };
describe('Scoped sales summary boundary', () => {
  it('requests exactly the selected ID and two unchanged calendar dates', async () => {
    const fetchMock = vi.fn().mockResolvedValue(json(summary));
    vi.stubGlobal('fetch', fetchMock);
    expect(await getSalesSummary(7, period)).toEqual(summary);
    expect(fetchMock.mock.calls[0][0]).toBe(
      'http://localhost:8000/api/v1/restaurants/7/dashboard/summary?start_date=2026-01-15&end_date=2026-01-15',
    );
    expect(fetchMock.mock.calls[0][1].credentials).toBe('omit');
  });
  it.each(['9007199254740993.01', '999999999999999999999999999999.99', '0.00'])(
    'preserves exact revenue %s',
    (sales_revenue) => {
      expect(
        salesSummarySchema.parse({ ...summary, sales_revenue }).sales_revenue,
      ).toBe(sales_revenue);
    },
  );
  it.each([27, '-1.00', '27.0', '27.000', '1e3', null])(
    'rejects invalid revenue %s',
    (sales_revenue) => {
      expect(
        salesSummarySchema.safeParse({ ...summary, sales_revenue }).success,
      ).toBe(false);
    },
  );
  it('requires all fields and rejects invalid count/currency/timezone', () => {
    for (const key of Object.keys(summary)) {
      const missing: Record<string, unknown> = { ...summary };
      delete missing[key];
      expect(salesSummarySchema.safeParse(missing).success).toBe(false);
    }
    for (const patch of [
      { completed_order_count: -1 },
      { completed_order_count: 1.5 },
      { completed_order_count: '1' },
      { completed_order_count: Number.MAX_SAFE_INTEGER + 1 },
      { currency: 'usd' },
      { timezone: 'Invalid/Zone' },
    ]) {
      expect(
        salesSummarySchema.safeParse({ ...summary, ...patch }).success,
      ).toBe(false);
    }
  });
  it.each([
    ['2026-02-30', '2026-03-01'],
    ['2026-1-01', '2026-01-02'],
    ['0000-01-01', '0000-01-02'],
    ['2026-01-16', '2026-01-15'],
    ['2024-01-01', '2025-01-01'],
    ['2026-01-15T00:00:00Z', '2026-01-16'],
  ])(
    'rejects invalid or oversized period %s to %s before fetching',
    async (start_date, end_date) => {
      const fetchMock = vi.fn();
      vi.stubGlobal('fetch', fetchMock);
      await expect(
        getSalesSummary(7, { start_date, end_date }),
      ).rejects.toThrow();
      expect(fetchMock).not.toHaveBeenCalled();
    },
  );
  it.each([
    ['2024-01-01', '2024-12-31'],
    ['2026-03-08', '2026-03-08'],
    ['2026-11-01', '2026-11-01'],
    ['0001-01-01', '0001-01-01'],
  ])(
    'accepts inclusive calendar dates %s to %s without timezone shifts',
    (start_date, end_date) => {
      expect(summaryPeriodSchema.parse({ start_date, end_date })).toEqual({
        start_date,
        end_date,
      });
    },
  );
  it('rejects a wrong returned restaurant or reporting period', async () => {
    for (const patch of [
      { restaurant_id: 12 },
      { start_date: '2026-01-14' },
      { end_date: '2026-01-16' },
    ]) {
      vi.stubGlobal(
        'fetch',
        vi.fn().mockResolvedValue(json({ ...summary, ...patch })),
      );
      await expect(getSalesSummary(7, period)).rejects.toThrow('data format');
    }
  });
  it.each([
    [404, 'Restaurant not found.', 'restaurant no longer exists'],
    [404, 'Not Found', 'resource or endpoint'],
    [
      422,
      [{ loc: ['query', 'end_date'], msg: 'Invalid date' }],
      'inputs have been kept',
    ],
    [500, 'Unable to load dashboard summary.', '500'],
  ])(
    'preserves status and safe guidance for %s',
    async (status, detail, message) => {
      vi.stubGlobal(
        'fetch',
        vi.fn().mockResolvedValue(json({ detail }, status)),
      );
      await expect(getSalesSummary(7, period)).rejects.toMatchObject({
        status,
        message: expect.stringContaining(message),
      });
    },
  );
});
