import { describe, expect, it, vi } from 'vitest';
import {
  getMenuItems,
  previewShortages,
  shortagePlanSchema,
  shortagePreviewSchema,
} from '../src/features/inventory/shortageApi';
import { json } from './liveFixtures';
const plan = {
  items: [
    { menu_item_id: 2, quantity: 60 },
    { menu_item_id: 1, quantity: 1 },
  ],
};
const ingredient = {
  ingredient_id: 3,
  name: 'Rice',
  unit: 'grams',
  required_quantity: '6150.0000',
  quantity_on_hand: '5000.0000',
  shortage_quantity: '1150.0000',
  stock_updated_at: '2026-01-15T18:00:00Z',
  status: 'shortage',
};
const report = {
  restaurant_id: 7,
  calculation_basis: 'current_recipes_and_saved_stock',
  ...plan,
  ingredients: [ingredient],
};
const menu = {
  id: 2,
  restaurant_id: 7,
  name: ' Rice ',
  category: '',
  price: '4.00',
  is_active: false,
};
function respond(body: unknown, status = 200) {
  const mock = vi.fn().mockResolvedValue(json(body, status));
  vi.stubGlobal('fetch', mock);
  return mock;
}

describe('Scoped menu choices', () => {
  it('loads inactive and duplicate-named choices with exact text/prices', async () => {
    const rows = [
      menu,
      { ...menu, id: 3, is_active: true, price: '99999999.99' },
    ];
    const mock = respond(rows);
    expect(await getMenuItems(7)).toEqual(rows);
    expect(mock).toHaveBeenCalledWith(
      'http://localhost:8000/api/v1/restaurants/7/menu-items',
      expect.objectContaining({ method: 'GET', credentials: 'omit' }),
    );
    expect(mock.mock.calls[0][1].body).toBeUndefined();
  });
  it('accepts an empty menu', async () => {
    respond([]);
    expect(await getMenuItems(7)).toEqual([]);
  });
  it.each([
    { restaurant_id: 8 },
    { price: 4 },
    { price: '1.001' },
    { price: '100000000.00' },
    { price: '-1.00' },
    { is_active: 'false' },
    { id: 0 },
    { name: 'x'.repeat(151) },
    { category: 'x'.repeat(101) },
    { extra: true },
    { category: undefined },
  ])('rejects invalid or unscoped menu %j', async (patch) => {
    respond([{ ...menu, ...patch }]);
    await expect(getMenuItems(7)).rejects.toThrow('data format');
  });
  it('rejects duplicate menu IDs', async () => {
    respond([menu, menu]);
    await expect(getMenuItems(7)).rejects.toThrow('data format');
  });
});

describe('Shortage preview boundary', () => {
  it('sends exactly one scoped POST containing only the explicit ordered plan', async () => {
    const mock = respond(report);
    expect(await previewShortages(7, plan)).toEqual(report);
    expect(mock).toHaveBeenCalledTimes(1);
    const [url, options] = mock.mock.calls[0];
    expect(url).toBe(
      'http://localhost:8000/api/v1/restaurants/7/inventory/shortages/preview',
    );
    expect(options).toMatchObject({
      method: 'POST',
      credentials: 'omit',
      headers: { 'Content-Type': 'application/json' },
    });
    expect(JSON.parse(options.body)).toEqual(plan);
  });
  it('accepts 100 items and maximum integer values', () => {
    const items = Array.from({ length: 100 }, (_, i) => ({
      menu_item_id: i + 1,
      quantity: 2147483647,
    }));
    items[99].menu_item_id = 2147483647;
    expect(shortagePlanSchema.parse({ items })).toEqual({ items });
  });
  it.each([0, -1, 1.5, 2147483648, NaN])(
    'rejects restaurant %s before either request',
    async (id) => {
      const mock = respond(report);
      await expect(getMenuItems(id)).rejects.toThrow();
      await expect(previewShortages(id, plan)).rejects.toThrow();
      expect(mock).not.toHaveBeenCalled();
    },
  );
  it.each([
    { items: [] },
    {
      items: Array.from({ length: 101 }, (_, i) => ({
        menu_item_id: i + 1,
        quantity: 1,
      })),
    },
    { items: [plan.items[0], plan.items[0]] },
    { ...plan, start_date: '2026-01-15' },
    ...[0, -1, 1.5, 2147483648, '2', true, null, undefined].map((quantity) => ({
      items: [{ menu_item_id: 2, quantity }],
    })),
    ...[0, -1, 1.5, 2147483648, '2', true].map((menu_item_id) => ({
      items: [{ menu_item_id, quantity: 1 }],
    })),
    { items: [{ ...plan.items[0], price: '4.00' }] },
  ])('rejects invalid plan %j before HTTP', async (value) => {
    const mock = respond(report);
    await expect(previewShortages(7, value as typeof plan)).rejects.toThrow();
    expect(mock).not.toHaveBeenCalled();
  });
  it('preserves sufficient, zero and unknown stock as distinct rows', async () => {
    const rows = [
      {
        ...ingredient,
        quantity_on_hand: '6150.0000',
        shortage_quantity: '0.0000',
        status: 'sufficient',
      },
      {
        ...ingredient,
        ingredient_id: 4,
        quantity_on_hand: '0.0000',
        shortage_quantity: '6150.0000',
      },
      {
        ...ingredient,
        ingredient_id: 5,
        quantity_on_hand: null,
        shortage_quantity: null,
        stock_updated_at: null,
        status: 'unknown_stock',
      },
    ];
    respond({ ...report, ingredients: rows });
    expect((await previewShortages(7, plan)).ingredients).toEqual(rows);
  });
  it('preserves huge aggregates, blank names and saved whitespace', async () => {
    const row = {
      ...ingredient,
      name: '',
      unit: ' grams ',
      required_quantity: '9007199254740993.0001',
      quantity_on_hand: '0.0000',
      shortage_quantity: '9007199254740993.0001',
    };
    respond({ ...report, ingredients: [row] });
    expect((await previewShortages(7, plan)).ingredients).toEqual([row]);
  });
  it.each([
    { restaurant_id: 8 },
    { calculation_basis: 'forecast' },
    { items: [...plan.items].reverse() },
    { items: [plan.items[0]] },
    { items: [{ ...plan.items[0], quantity: 61 }, plan.items[1]] },
    { ingredients: [] },
    { ingredients: [ingredient, ingredient] },
    { extra: true },
  ])('rejects mismatched context %j', async (patch) => {
    respond({ ...report, ...patch });
    await expect(previewShortages(7, plan)).rejects.toThrow('data format');
  });
  it.each([
    { status: 'sufficient' },
    { status: 'unknown_stock' },
    { status: 'available' },
    { quantity_on_hand: null },
    { shortage_quantity: null },
    { stock_updated_at: null },
    { quantity_on_hand: '100000000.0000' },
    { quantity_on_hand: '6150.0000' },
    { shortage_quantity: '0.0000' },
    { shortage_quantity: '6150.0001' },
    { required_quantity: '0.0000' },
    { required_quantity: 'NaN' },
    { required_quantity: '1e9' },
    { required_quantity: '1.00001' },
    { required_quantity: '-1.0000' },
    { required_quantity: 6150 },
    { shortage_quantity: 'Infinity' },
    { quantity_on_hand: 'not-a-number' },
    { stock_updated_at: '2026-01-15T18:00:00' },
    { stock_updated_at: '2026-02-30T18:00:00Z' },
    { unit: ' ' },
    { unit: 'x'.repeat(51) },
    { name: 'x'.repeat(151) },
    { ingredient_id: 0 },
    { extra: true },
  ])('rejects invalid ingredient state %j', async (patch) => {
    respond({ ...report, ingredients: [{ ...ingredient, ...patch }] });
    await expect(previewShortages(7, plan)).rejects.toThrow('data format');
  });
  it('compares quantities beyond floating-point precision exactly', () => {
    expect(
      shortagePreviewSchema.safeParse({
        ...report,
        ingredients: [
          {
            ...ingredient,
            required_quantity: '9007199254740993.0000',
            shortage_quantity: '9007199254740993.0001',
            quantity_on_hand: '0.0000',
          },
        ],
      }).success,
    ).toBe(false);
  });
  it('requires every field including explicit nulls for unknown stock', () => {
    for (const key of Object.keys(report)) {
      const value = { ...report } as Record<string, unknown>;
      delete value[key];
      expect(shortagePreviewSchema.safeParse(value).success).toBe(false);
    }
    for (const key of Object.keys(ingredient)) {
      const row = {
        ...ingredient,
        status: 'unknown_stock',
        quantity_on_hand: null,
        shortage_quantity: null,
        stock_updated_at: null,
      } as Record<string, unknown>;
      delete row[key];
      expect(
        shortagePreviewSchema.safeParse({ ...report, ingredients: [row] })
          .success,
      ).toBe(false);
    }
  });
});

for (const [name, call, success] of [
  ['menus', (signal?: AbortSignal) => getMenuItems(7, signal), [menu]],
  [
    'preview',
    (signal?: AbortSignal) => previewShortages(7, plan, signal),
    report,
  ],
] as const) {
  describe(`${name} failures`, () => {
    it.each([
      [404, 'Restaurant not found.', 'restaurant no longer exists'],
      [404, 'Not Found', 'resource or endpoint'],
      [500, 'private SQL exception', '500'],
    ])('retains safe guidance for %s', async (status, detail, message) => {
      respond({ detail }, status as number);
      await expect(call()).rejects.toMatchObject({
        status,
        detail,
        message: expect.stringContaining(message as string),
      });
    });
    it('rejects invalid JSON and network errors, then allows fresh retry', async () => {
      vi.stubGlobal(
        'fetch',
        vi
          .fn()
          .mockResolvedValueOnce(new Response('<html>bad</html>'))
          .mockRejectedValueOnce(new Error('private failure'))
          .mockResolvedValueOnce(json(success)),
      );
      await expect(call()).rejects.toThrow('not valid JSON');
      await expect(call()).rejects.toThrow('Unable to connect');
      expect(await call()).toEqual(success);
    });
    it.each(['caller', 'timeout'])('honors %s cancellation', async (cause) => {
      vi.useFakeTimers();
      try {
        let forwarded: AbortSignal | undefined;
        vi.stubGlobal(
          'fetch',
          vi.fn(
            (_url, options: RequestInit) =>
              new Promise((_resolve, reject) => {
                forwarded = options.signal as AbortSignal;
                forwarded.addEventListener(
                  'abort',
                  () => reject(new DOMException('Aborted', 'AbortError')),
                  { once: true },
                );
              }),
          ),
        );
        const controller = new AbortController();
        const assertion = expect(call(controller.signal)).rejects.toThrow(
          'cancelled or timed out',
        );
        if (cause === 'caller') controller.abort();
        else await vi.advanceTimersByTimeAsync(15000);
        await assertion;
        expect(forwarded?.aborted).toBe(true);
      } finally {
        vi.useRealTimers();
      }
    });
  });
}
it.each([
  [
    404,
    'One or more planned menu items were not found in this restaurant.',
    'Refresh the menu choices',
  ],
  [422, [{ msg: 'invalid' }], 'positive whole quantities'],
])(
  'gives preview correction guidance for %s',
  async (status, detail, message) => {
    respond({ detail }, status as number);
    await expect(previewShortages(7, plan)).rejects.toMatchObject({
      status,
      message: expect.stringContaining(message as string),
    });
  },
);
