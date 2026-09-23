export const restaurants = [
  {
    id: 7,
    name: 'River Kitchen',
    currency: 'USD',
    timezone: 'America/Los_Angeles',
    created_at: '2026-01-15T12:00:00Z',
  },
  {
    id: 12,
    name: 'Harbor Cafe',
    currency: 'NPR',
    timezone: 'Asia/Kathmandu',
    created_at: '2026-01-15T12:00:00Z',
  },
];
export const ingredients = [
  {
    id: 3,
    restaurant_id: 7,
    name: 'Rice',
    unit: 'grams',
    unit_cost: '0.0030',
    is_active: true,
  },
  {
    id: 5,
    restaurant_id: 7,
    name: 'Rice',
    unit: 'bags',
    unit_cost: '99999999.9999',
    is_active: false,
  },
  {
    id: 8,
    restaurant_id: 7,
    name: 'Tomato',
    unit: 'grams',
    unit_cost: '0.0040',
    is_active: true,
  },
];
export const balances = [
  {
    id: 21,
    restaurant_id: 7,
    ingredient_id: 3,
    quantity_on_hand: '99999999.9999',
    updated_at: '2026-01-15T00:30:00Z',
  },
  {
    id: 22,
    restaurant_id: 7,
    ingredient_id: 5,
    quantity_on_hand: '0.0000',
    updated_at: '2026-01-15T00:30:00Z',
  },
  {
    id: 23,
    restaurant_id: 7,
    ingredient_id: 99,
    quantity_on_hand: '2.5000',
    updated_at: '2026-01-15T00:30:00Z',
  },
];
export const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), { status });
export function apiResponse(url: string) {
  if (url.endsWith('/restaurants')) return json(restaurants);
  if (url.endsWith('/7/ingredients')) return json(ingredients);
  if (url.endsWith('/7/inventory')) return json(balances);
  if (url.endsWith('/12/ingredients') || url.endsWith('/12/inventory'))
    return json([]);
  throw new Error(`Unexpected API call: ${url}`);
}
