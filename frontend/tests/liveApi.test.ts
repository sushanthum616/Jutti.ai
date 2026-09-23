import { describe, it, expect, vi } from 'vitest';
import {
  getBalances,
  getIngredients,
  ingredientSchema,
} from '../src/features/connection/api';
import { getLiveInventory } from '../src/features/inventory/liveApi';
import { apiResponse, balances, ingredients, json } from './liveFixtures';

describe('Live inventory data boundary', () => {
  it('accepts exact costs, inactive ingredients and stored whitespace without transforming them', () => {
    expect(ingredientSchema.parse(ingredients[1])).toEqual(ingredients[1]);
    const blank = { ...ingredients[0], name: '  ', unit: '' };
    expect(ingredientSchema.parse(blank)).toEqual(blank);
  });
  it.each([1, '-0.0030', '0.003', '100000000.0000', 'NaN'])(
    'rejects invalid cost %s rather than rounding',
    (unit_cost) => {
      expect(
        ingredientSchema.safeParse({ ...ingredients[0], unit_cost }).success,
      ).toBe(false);
    },
  );
  it('joins by ID, preserves unknown references, zero and missing balances, and makes only scoped reads', async () => {
    const fetchMock = vi.fn((url: string) => Promise.resolve(apiResponse(url)));
    vi.stubGlobal('fetch', fetchMock);
    const rows = await getLiveInventory(7);
    expect(
      rows.map((r) => [
        r.ingredientId,
        r.ingredient?.unit,
        r.balance?.quantity_on_hand,
      ]),
    ).toEqual([
      [3, 'grams', '99999999.9999'],
      [5, 'bags', '0.0000'],
      [8, 'grams', undefined],
      [99, undefined, '2.5000'],
    ]);
    expect(fetchMock.mock.calls.map(([url]) => url).sort()).toEqual([
      'http://localhost:8000/api/v1/restaurants/7/ingredients',
      'http://localhost:8000/api/v1/restaurants/7/inventory',
    ]);
  });
  it('rejects cross-restaurant records and duplicate keys instead of combining them', async () => {
    for (const rows of [
      [{ ...ingredients[0], restaurant_id: 12 }],
      [ingredients[0], ingredients[0]],
    ]) {
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation(() => Promise.resolve(json(rows))),
      );
      await expect(getIngredients(7)).rejects.toThrow('data format');
    }
    for (const rows of [
      [{ ...balances[0], restaurant_id: 12 }],
      [balances[0], { ...balances[0], id: 200 }],
    ]) {
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation(() => Promise.resolve(json(rows))),
      );
      await expect(getBalances(7)).rejects.toThrow('data format');
    }
  });
  it.each([
    ['Restaurant not found.', 'This restaurant no longer exists'],
    ['Not Found', 'resource or endpoint was not found'],
  ])('distinguishes 404 detail: %s', async (detail, message) => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(() => Promise.resolve(json({ detail }, 404))),
    );
    await expect(getIngredients(7)).rejects.toMatchObject({
      status: 404,
      detail,
      message: expect.stringContaining(message),
    });
  });
  it('does not convert failed ingredient reads or malformed JSON into missing-detail rows', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith('/ingredients') ? json({}, 500) : json(balances),
        ),
      ),
    );
    await expect(getLiveInventory(7)).rejects.toThrow('500');
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockImplementation(() =>
          Promise.resolve(new Response('<html>bad response</html>')),
        ),
    );
    await expect(getIngredients(7)).rejects.toThrow('not valid JSON');
  });
});
