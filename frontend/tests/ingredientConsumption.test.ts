import { describe, expect, it, vi } from 'vitest';
import {
  getIngredientConsumption,
  ingredientConsumptionSchema,
} from '../src/features/inventory/consumptionApi';
import { json } from './liveFixtures';

const period = { start_date: '2026-01-15', end_date: '2026-01-15' };
const ingredient = {
  ingredient_id: 3,
  name: 'Rice',
  unit: 'grams',
  estimated_quantity: '400.0000',
};
const report = {
  restaurant_id: 7,
  timezone: 'America/Los_Angeles',
  ...period,
  calculation_basis: 'current_recipes',
  ingredients: [ingredient],
};
function respond(body: unknown, status = 200) {
  const mock = vi.fn().mockResolvedValue(json(body, status));
  vi.stubGlobal('fetch', mock);
  return mock;
}

describe('Ingredient consumption adapter', () => {
  it.each([
    ['2026-01-15', '2026-01-15'],
    ['2024-01-01', '2024-12-31'],
    ['2026-03-08', '2026-03-08'],
    ['2026-11-01', '2026-11-01'],
  ])(
    'sends one scoped GET with unchanged dates %s to %s',
    async (start_date, end_date) => {
      const dates = { start_date, end_date };
      const body = { ...report, ...dates };
      const mock = respond(body);
      expect(await getIngredientConsumption(7, dates)).toEqual(body);
      expect(mock).toHaveBeenCalledTimes(1);
      const [url, options] = mock.mock.calls[0];
      expect(url).toBe(
        `http://localhost:8000/api/v1/restaurants/7/inventory/consumption?start_date=${start_date}&end_date=${end_date}`,
      );
      expect(options).toMatchObject({ method: 'GET', credentials: 'omit' });
      expect(options.body).toBeUndefined();
    },
  );
  it.each([0, -1, 1.5, 2147483648, NaN])(
    'rejects invalid restaurant %s before HTTP',
    async (id) => {
      const mock = respond(report);
      await expect(getIngredientConsumption(id, period)).rejects.toThrow();
      expect(mock).not.toHaveBeenCalled();
    },
  );
  it.each([
    { start_date: '2026-02-30', end_date: '2026-03-01' },
    { start_date: '2026-01-16', end_date: '2026-01-15' },
    { start_date: '2024-01-01', end_date: '2025-01-01' },
    { start_date: '0000-01-01', end_date: '0000-01-01' },
    { start_date: '2026-1-15', end_date: '2026-01-15' },
    { ...period, status: 'completed' },
  ])('rejects invalid or extra query input %j before HTTP', async (dates) => {
    const mock = respond(report);
    await expect(getIngredientConsumption(7, dates)).rejects.toThrow();
    expect(mock).not.toHaveBeenCalled();
  });
  it('accepts empty usage with context intact', async () => {
    const body = { ...report, ingredients: [] };
    respond(body);
    expect(await getIngredientConsumption(7, period)).toEqual(body);
  });
  it.each([
    '0.0001',
    '9007199254740993.0001',
    '999999999999999999999999999999.9999',
  ])(
    'preserves quantity %s and saved text without combining same-named IDs',
    async (estimated_quantity) => {
      const body = {
        ...report,
        ingredients: [
          {
            ...ingredient,
            name: ' Rice ',
            unit: ' grams ',
            estimated_quantity,
          },
          {
            ...ingredient,
            ingredient_id: 4,
            name: ' Rice ',
            estimated_quantity: '1.0000',
          },
          {
            ...ingredient,
            ingredient_id: 5,
            name: '',
            estimated_quantity: '2.0000',
          },
        ],
      };
      respond(body);
      expect(await getIngredientConsumption(7, period)).toEqual(body);
    },
  );
  it.each([
    '0.0000',
    '000.0000',
    '-1.0000',
    '1.000',
    '1.00000',
    '1e4',
    ' 1.0000',
    '+1.0000',
    'Infinity',
    1,
    null,
  ])(
    'rejects invalid quantity %s without returning partial results',
    async (estimated_quantity) => {
      respond({
        ...report,
        ingredients: [
          ingredient,
          { ...ingredient, ingredient_id: 4, estimated_quantity },
        ],
      });
      await expect(getIngredientConsumption(7, period)).rejects.toThrow(
        'data format',
      );
    },
  );
  it('requires all fields and rejects null and unknown fields', () => {
    for (const key of Object.keys(report)) {
      const missing: Record<string, unknown> = { ...report };
      delete missing[key];
      expect(ingredientConsumptionSchema.safeParse(missing).success).toBe(
        false,
      );
      expect(
        ingredientConsumptionSchema.safeParse({ ...report, [key]: null })
          .success,
      ).toBe(false);
    }
    for (const key of Object.keys(ingredient)) {
      const missing: Record<string, unknown> = { ...ingredient };
      delete missing[key];
      expect(
        ingredientConsumptionSchema.safeParse({
          ...report,
          ingredients: [missing],
        }).success,
      ).toBe(false);
      expect(
        ingredientConsumptionSchema.safeParse({
          ...report,
          ingredients: [{ ...ingredient, [key]: null }],
        }).success,
      ).toBe(false);
    }
    expect(
      ingredientConsumptionSchema.safeParse({ ...report, currency: 'USD' })
        .success,
    ).toBe(false);
    expect(
      ingredientConsumptionSchema.safeParse({
        ...report,
        ingredients: [{ ...ingredient, stock: '1.0000' }],
      }).success,
    ).toBe(false);
  });
  it.each([
    { ingredient_id: 0 },
    { ingredient_id: 2147483648 },
    { ingredient_id: 1.5 },
    { ingredient_id: '3' },
    { name: 'x'.repeat(151) },
    { unit: '' },
    { unit: ' \t' },
    { unit: 'x'.repeat(51) },
  ])('rejects invalid ingredient metadata %j', async (patch) => {
    respond({ ...report, ingredients: [{ ...ingredient, ...patch }] });
    await expect(getIngredientConsumption(7, period)).rejects.toThrow(
      'data format',
    );
  });
  it.each([
    { restaurant_id: 12 },
    { restaurant_id: '7' },
    { start_date: '2026-01-14' },
    { end_date: '2026-01-16' },
    { start_date: '2026-02-30' },
    { timezone: 'Unknown/Place' },
    { timezone: '' },
    { calculation_basis: 'historical_recipes' },
    { ingredients: [ingredient, ingredient] },
  ])('rejects invalid or mismatched context %j', async (patch) => {
    respond({ ...report, ...patch });
    await expect(getIngredientConsumption(7, period)).rejects.toThrow(
      'data format',
    );
  });
  it.each([
    [404, 'Restaurant not found.', 'restaurant no longer exists'],
    [404, 'Not Found', 'resource or endpoint'],
    [
      422,
      [{ loc: ['query', 'end_date'], msg: 'Invalid date' }],
      'Check the selected restaurant',
    ],
    [500, 'Unable to load ingredient consumption.', '500'],
  ])(
    'preserves safe guidance and status for %s',
    async (status, detail, message) => {
      respond({ detail }, status);
      await expect(getIngredientConsumption(7, period)).rejects.toMatchObject({
        status,
        detail,
        message: expect.stringContaining(message),
      });
    },
  );
  it('rejects malformed JSON and network failures without empty fallback, then permits a fresh retry', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(new Response('<html>unavailable</html>'))
        .mockRejectedValueOnce(new TypeError('network failure'))
        .mockResolvedValueOnce(json(report)),
    );
    await expect(getIngredientConsumption(7, period)).rejects.toThrow(
      'not valid JSON',
    );
    await expect(getIngredientConsumption(7, period)).rejects.toThrow(
      'Unable to connect',
    );
    expect(await getIngredientConsumption(7, period)).toEqual(report);
  });
  it.each(['caller', 'timeout'])(
    'propagates %s cancellation through the shared client',
    async (cause) => {
      vi.useFakeTimers();
      try {
        let requestSignal: AbortSignal | undefined;
        vi.stubGlobal(
          'fetch',
          vi.fn(
            (_url: string, options: RequestInit) =>
              new Promise((_resolve, reject) => {
                requestSignal = options.signal as AbortSignal;
                requestSignal.addEventListener(
                  'abort',
                  () => reject(new DOMException('Aborted', 'AbortError')),
                  { once: true },
                );
              }),
          ),
        );
        const controller = new AbortController();
        const result = getIngredientConsumption(7, period, controller.signal);
        const assertion = expect(result).rejects.toThrow(
          'cancelled or timed out',
        );
        if (cause === 'caller') controller.abort();
        else await vi.advanceTimersByTimeAsync(15000);
        await assertion;
        expect(requestSignal?.aborted).toBe(true);
      } finally {
        vi.useRealTimers();
      }
    },
  );
});
