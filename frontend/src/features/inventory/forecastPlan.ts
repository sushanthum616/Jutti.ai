/**
 * Turns the exported v3 research forecast into a Shortages menu plan: each forecast
 * dish's predicted units from the first forecast day through `lastDay`, rounded up to
 * whole portions. The backend preview then applies current recipes and saved stock,
 * so shortages come from the same calculation as a hand-written plan.
 */
import type { Takeaway } from '../forecast/forecastModel';
import type { DraftItem } from './ShortagePlanPanel';
import type { MenuItem } from './shortageApi';

export type ForecastPlan = {
  draft: DraftItem[];
  /** Forecast made from sales up to this day. */
  origin: string;
  first: string;
  last: string;
  /** Forecast dishes this restaurant's saved menu doesn't have (left out of the plan). */
  missing: string[];
};

export type ForecastPlanResult =
  { ok: true; plan: ForecastPlan } | { ok: false; reason: string };

export function forecastPlanFor(
  data: Takeaway,
  restaurantName: string,
  menus: ReadonlyArray<MenuItem>,
  lastDay?: string,
): ForecastPlanResult {
  const fwd = data.forward;
  if (!fwd)
    return {
      ok: false,
      reason:
        'The exported model results have no next-week forecast. Export the v3 forecast first.',
    };
  const key = fwd.restaurants?.find(
    (r) => r.name === restaurantName.trim(),
  )?.restaurant_key;
  if (!key)
    return {
      ok: false,
      reason: `There’s no forecast for ${restaurantName}. Forecasts cover the replayed takeaway restaurants only.`,
    };
  const dates = [...new Set(fwd.rows.map((r) => r.date))].sort();
  const last = lastDay ?? dates[dates.length - 1];
  const totals = new Map<string, number>();
  for (const r of fwd.rows) {
    if (r.restaurant_key !== key || r.date > last) continue;
    totals.set(
      r.menu_item_key,
      (totals.get(r.menu_item_key) ?? 0) + r.model_prediction,
    );
  }
  const byName = new Map(menus.map((m) => [m.name, m.id]));
  const draft: DraftItem[] = [];
  const missing: string[] = [];
  for (const item of data.items) {
    const total = totals.get(item.menu_item_key);
    if (item.restaurant_key !== key || total === undefined) continue;
    const portions = Math.ceil(total);
    if (portions < 1) continue;
    const menuId = byName.get(item.name);
    if (menuId === undefined) missing.push(item.name);
    else draft.push({ menuId, quantity: String(portions) });
  }
  if (!draft.length)
    return {
      ok: false,
      reason: `None of the forecast dishes match ${restaurantName}’s saved menu.`,
    };
  return {
    ok: true,
    plan: { draft, origin: fwd.origin_date, first: dates[0], last, missing },
  };
}
