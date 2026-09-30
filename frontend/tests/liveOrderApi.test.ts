import { describe, expect, it, vi } from 'vitest';
import {
  getOrderItems,
  getRestaurantOrders,
  savedOrderSchema,
  savedOrderItemSchema,
} from '../src/features/orders/liveApi';
import { json } from './liveFixtures';
const order = {
  id: 11,
  restaurant_id: 7,
  status: 'completed',
  created_at: '2026-01-15T23:30:00.123456Z',
  completed_at: '2026-01-16T00:30:00.654321Z',
  recorded_by_user_id: null,
};
const item = {
  id: 21,
  restaurant_id: 7,
  order_id: 11,
  menu_item_id: 2,
  quantity: 2,
  sale_price: '11.50',
};
function respond(body: unknown, status = 200) {
  const mock = vi.fn().mockResolvedValue(json(body, status));
  vi.stubGlobal('fetch', mock);
  return mock;
}

describe('Saved orders', () => {
  it('preserves all statuses, nullable fields and microsecond timestamps without inventing lifecycle rules', async () => {
    const rows = [
      order,
      {
        ...order,
        id: 12,
        status: 'open',
        completed_at: null,
        recorded_by_user_id: 2147483647,
      },
      { ...order, id: 13, status: 'cancelled' },
      { ...order, id: 14, status: 'completed', completed_at: null },
      {
        ...order,
        id: 15,
        status: 'open',
        completed_at: '2025-01-01T00:00:00Z',
      },
    ];
    respond(rows);
    expect(await getRestaurantOrders(7)).toEqual(rows);
  });
  it.each([
    { id: 0 },
    { id: '11' },
    { restaurant_id: 12 },
    { status: 'Preparing' },
    { status: 'Completed' },
    { created_at: null },
    { created_at: '2026-01-01' },
    { created_at: '2026-01-01T10:00:00' },
    { completed_at: '2026-02-30T00:00:00Z' },
    { recorded_by_user_id: 0 },
    { recorded_by_user_id: '2' },
    { recorded_by_user_id: true },
    { total: '27.00' },
    { channel: 'Dine-in' },
  ])('rejects invalid or demo-only order fields %j', async (patch) => {
    respond([{ ...order, ...patch }]);
    await expect(getRestaurantOrders(7)).rejects.toThrow('data format');
  });
  it('requires all fields even if nullable', () => {
    for (const key of Object.keys(order)) {
      const row = { ...order } as Record<string, unknown>;
      delete row[key];
      expect(savedOrderSchema.safeParse(row).success).toBe(false);
    }
  });
  it('rejects duplicate order IDs', async () => {
    respond([order, order]);
    await expect(getRestaurantOrders(7)).rejects.toThrow('data format');
  });
});

describe('Saved order items', () => {
  it('keeps repeated menu items as distinct lines and preserves captured zero/max prices', async () => {
    const rows = [
      item,
      { ...item, id: 22, sale_price: '0.00' },
      { ...item, id: 23, sale_price: '99999999.99', quantity: 2147483647 },
    ];
    respond(rows);
    expect(await getOrderItems(7, 11)).toEqual(rows);
  });
  it.each([
    { id: 0 },
    { restaurant_id: 8 },
    { order_id: 12 },
    { menu_item_id: 0 },
    { quantity: 0 },
    { quantity: -1 },
    { quantity: 1.5 },
    { quantity: 2147483648 },
    { quantity: true },
    { quantity: '2' },
    { sale_price: 11.5 },
    { sale_price: '-1.00' },
    { sale_price: '1.001' },
    { sale_price: '1.0' },
    { sale_price: '100000000.00' },
    { sale_price: 'NaN' },
    { sale_price: 'Infinity' },
    { sale_price: '1e2' },
    { sale_price: null },
    { name: 'Rice side' },
    { total: '23.00' },
  ])('rejects invalid or unscoped line %j', async (patch) => {
    respond([{ ...item, ...patch }]);
    await expect(getOrderItems(7, 11)).rejects.toThrow('data format');
  });
  it('requires all fields and rejects duplicate line IDs', async () => {
    for (const key of Object.keys(item)) {
      const row = { ...item } as Record<string, unknown>;
      delete row[key];
      expect(savedOrderItemSchema.safeParse(row).success).toBe(false);
    }
    respond([item, item]);
    await expect(getOrderItems(7, 11)).rejects.toThrow('data format');
  });
  it('rejects the entire list rather than dropping an inconsistent line', async () => {
    respond([item, { ...item, id: 22, restaurant_id: 12 }]);
    await expect(getOrderItems(7, 11)).rejects.toThrow('data format');
  });
});

for (const [name, call, success, path] of [
  [
    'orders',
    (signal?: AbortSignal) => getRestaurantOrders(7, signal),
    [order],
    '/restaurants/7/orders',
  ],
  [
    'items',
    (signal?: AbortSignal) => getOrderItems(7, 11, signal),
    [item],
    '/restaurants/7/orders/11/items',
  ],
] as const) {
  describe(`${name} HTTP boundary`, () => {
    it('sends one real scoped GET with no body or invented query', async () => {
      const mock = respond(success);
      expect(await call()).toEqual(success);
      expect(mock).toHaveBeenCalledTimes(1);
      const [url, options] = mock.mock.calls[0];
      expect(url).toBe(`http://localhost:8000/api/v1${path}`);
      expect(options).toMatchObject({ method: 'GET', credentials: 'omit' });
      expect(options.body).toBeUndefined();
    });
    it('accepts an existing empty collection', async () => {
      respond([]);
      expect(await call()).toEqual([]);
    });
    it.each([null, {}, { items: [] }])(
      'rejects invalid collection %j',
      async (body) => {
        respond(body);
        await expect(call()).rejects.toThrow('data format');
      },
    );
    it.each([
      [404, 'Restaurant not found.', 'restaurant no longer exists'],
      [404, 'Order not found.', 'unavailable in the selected restaurant'],
      [404, 'Not Found', 'resource or endpoint'],
      [422, [{ msg: 'Invalid ID' }], 'request was rejected'],
      [500, 'private database failure', '500'],
    ])(
      'preserves safe error guidance for %s',
      async (status, detail, message) => {
        respond({ detail }, status as number);
        await expect(call()).rejects.toMatchObject({
          status,
          detail,
          message: expect.stringContaining(message as string),
        });
      },
    );
    it('rejects malformed JSON/network failures and permits explicit retry', async () => {
      vi.stubGlobal(
        'fetch',
        vi
          .fn()
          .mockResolvedValueOnce(new Response('<html>Unavailable</html>'))
          .mockRejectedValueOnce(new Error('private network detail'))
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
it.each([0, -1, 1.5, 2147483648, NaN])(
  'rejects invalid path ID %s before any request',
  (id) => {
    const mock = respond([]);
    expect(() => getRestaurantOrders(id)).toThrow();
    expect(() => getOrderItems(id, 11)).toThrow();
    expect(() => getOrderItems(7, id)).toThrow();
    expect(mock).not.toHaveBeenCalled();
  },
);
