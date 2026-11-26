import { describe, expect, it } from 'vitest';
import { forecastPlanFor } from '../src/features/inventory/forecastPlan';
import type { Takeaway } from '../src/features/forecast/forecastModel';
import type { MenuItem } from '../src/features/inventory/shortageApi';

const R1 = 'Takeaway R1 (replayed 2015-2019 history)';
const row = (key: string, date: string, model: number, restaurant = 'r1') => ({
  restaurant_key: restaurant,
  menu_item_key: key,
  date,
  weekday: 'Sunday',
  horizon: 1,
  baseline_prediction: 1,
  model_prediction: model,
});
const item = (key: string, name: string, restaurant = 'r1') => ({
  restaurant_key: restaurant,
  menu_item_key: key,
  name,
  validation_days: 1,
});
// Only the fields forecastPlanFor reads; invented values.
const data = {
  items: [
    item('naan', 'Naan'),
    item('rice', 'Pilau Rice'),
    item('dal', 'Tarka Dal'),
    item('other', 'Naan', 'r2'),
  ],
  forward: {
    origin_date: '2026-12-05',
    source_origin_date: '2019-08-03',
    dates_shifted: true,
    restaurants: [
      { restaurant_key: 'r1', name: R1 },
      { restaurant_key: 'r2', name: 'Takeaway R2' },
    ],
    rows: [
      row('naan', '2026-12-06', 2.2),
      row('naan', '2026-12-12', 3.1),
      row('rice', '2026-12-06', 0.4),
      row('rice', '2026-12-12', 9),
      row('dal', '2026-12-06', 1),
      row('other', '2026-12-06', 50, 'r2'),
    ],
  },
} as unknown as Takeaway;
const menu = (id: number, name: string) =>
  ({
    id,
    name,
    restaurant_id: 1,
    category: 'takeaway',
    price: '1.00',
    is_active: true,
  }) as MenuItem;
const menus = [menu(7, 'Naan'), menu(8, 'Pilau Rice')];

describe('forecastPlanFor', () => {
  it('sums each dish through the last forecast day and rounds up to whole portions', () => {
    const result = forecastPlanFor(data, R1, menus);
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.plan.draft).toEqual([
      { menuId: 7, quantity: '6' }, // 2.2 + 3.1 = 5.3 -> 6
      { menuId: 8, quantity: '10' }, // 0.4 + 9 = 9.4 -> 10
    ]);
    expect(result.plan).toMatchObject({
      origin: '2026-12-05',
      first: '2026-12-06',
      last: '2026-12-12',
      missing: ['Tarka Dal'], // not on this saved menu
    });
  });

  it('can stop at an earlier day and never mixes in another restaurant', () => {
    const result = forecastPlanFor(data, R1, menus, '2026-12-06');
    expect(result.ok && result.plan.draft).toEqual([
      { menuId: 7, quantity: '3' },
      { menuId: 8, quantity: '1' },
    ]);
  });

  it('explains instead of guessing when there is no forecast to use', () => {
    expect(forecastPlanFor(data, 'Some other restaurant', menus)).toMatchObject(
      {
        ok: false,
        reason: expect.stringContaining('no forecast'),
      },
    );
    expect(
      forecastPlanFor({ ...data, forward: undefined }, R1, menus),
    ).toMatchObject({
      ok: false,
    });
    expect(forecastPlanFor(data, R1, [menu(9, 'Chips')])).toMatchObject({
      ok: false,
      reason: expect.stringContaining('match'),
    });
  });
});
