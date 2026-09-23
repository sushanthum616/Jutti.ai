import { describe, it, expect, vi } from 'vitest';
import fixtures from '../src/services/fixtures.json';
import {
  dashboardSchema,
  financeSchema,
  forecastSchema,
  inventorySchema,
  menuSchema,
  orderSchema,
  decisionSchema,
} from '../src/types/contracts';
import { request } from '../src/services/apiClient';
import {
  balanceSchema,
  getBalances,
  getRestaurants,
} from '../src/features/connection/api';
import { askAssistant, decide } from '../src/features/assistant/api';
import { z } from 'zod';
describe('Frontend contracts and fixture consistency', () => {
  it('validates every fixture through the production boundary schemas', () => {
    Object.values(fixtures.dashboards).forEach((d) =>
      expect(dashboardSchema.safeParse(d).success).toBe(true),
    );
    Object.values(fixtures.finances).forEach((d) =>
      expect(financeSchema.safeParse(d).success).toBe(true),
    );
    expect(forecastSchema.safeParse(fixtures.forecast).success).toBe(true);
    expect(inventorySchema.array().safeParse(fixtures.inventory).success).toBe(
      true,
    );
    expect(menuSchema.array().safeParse(fixtures.menu).success).toBe(true);
    expect(orderSchema.array().safeParse(fixtures.orders).success).toBe(true);
  });
  it('reconciles fixture revenue and profit to the trend and statement', () => {
    for (const period of ['7d', '30d'] as const) {
      const d = fixtures.dashboards[period];
      const f = fixtures.finances[period];
      expect(d.trend.reduce((sum, t) => sum + t.revenue, 0)).toBe(
        Number(f.revenue),
      );
      expect(d.trend.reduce((sum, t) => sum + t.profit, 0)).toBe(
        Number(f.operating_profit),
      );
      expect(
        Number(f.revenue) - Number(f.food_cost) - Number(f.operating_expenses),
      ).toBe(Number(f.operating_profit));
      expect(f.expenses.reduce((sum, e) => sum + Number(e.amount), 0)).toBe(
        Number(f.operating_expenses),
      );
    }
    expect(
      fixtures.forecast.series.reduce((sum, d) => sum + d.predicted, 0),
    ).toBe(fixtures.forecast.total_orders);
  });
  it('keeps current inventory balances as exact decimal strings', () => {
    const balance = {
      id: 1,
      restaurant_id: 7,
      ingredient_id: 3,
      quantity_on_hand: '99999999.9999',
      updated_at: '2026-09-22T14:30:00Z',
    };
    expect(balanceSchema.parse(balance).quantity_on_hand).toBe('99999999.9999');
    for (const value of [-1, '-1.0000', '1.2', '100000000.0000', 'NaN'])
      expect(
        balanceSchema.safeParse({ ...balance, quantity_on_hand: value })
          .success,
      ).toBe(false);
  });
  it('uses the actual restaurant and per-restaurant inventory routes without cookies', async () => {
    const fetchMock = vi
      .fn()
      .mockImplementation(() =>
        Promise.resolve(new Response('[]', { status: 200 })),
      );
    vi.stubGlobal('fetch', fetchMock);
    await getRestaurants();
    await getBalances(7);
    expect(fetchMock.mock.calls[0][0]).toBe(
      'http://localhost:8000/api/v1/restaurants',
    );
    expect(fetchMock.mock.calls[1][0]).toBe(
      'http://localhost:8000/api/v1/restaurants/7/inventory',
    );
    expect(fetchMock.mock.calls[0][1].credentials).toBe('omit');
  });
  it('does not replace server failures or invalid responses with demo data', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('{}', { status: 500 })),
    );
    await expect(request('/restaurants', z.array(z.string()))).rejects.toThrow(
      '500',
    );
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          new Response('{"unexpected":true}', { status: 200 }),
        ),
    );
    await expect(request('/restaurants', z.array(z.string()))).rejects.toThrow(
      'data format',
    );
  });
  it('reports network errors and validates manager decisions', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockRejectedValue(new TypeError('Failed to fetch')),
    );
    await expect(getRestaurants()).rejects.toThrow('Unable to connect');
    expect(
      decisionSchema.safeParse({ status: 'modified', quantity: 0, note: '' })
        .success,
    ).toBe(false);
    expect(
      decisionSchema.safeParse({ status: 'approved', note: '' }).success,
    ).toBe(true);
  });
  it('returns evidence-backed sample answers and an explicit unsupported answer', async () => {
    const result = await askAssistant('Are we prepared for Saturday?');
    expect(result.evidence).toHaveLength(2);
    expect(result.recommendation?.status).toBe('pending');
    const finance = await askAssistant('How is profit this week?');
    expect(finance.answer).toContain('$7,142');
    const unsupported = await askAssistant('Tell me the weather');
    expect(unsupported.evidence).toEqual([]);
    expect(unsupported.recommendation).toBeNull();
    expect(unsupported.answer).toContain('scripted demo');
    const decision = await decide(result.recommendation!.id, {
      status: 'modified',
      quantity: 12,
      note: 'Weekend buffer',
    });
    expect(decision.status).toBe('modified');
    expect(decision.suggested_quantity).toBe(12);
  });
});
