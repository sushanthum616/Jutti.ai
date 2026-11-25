import { inventoryQuantity } from '../../utils/format';
import { compareDecimal, perDay } from './decimal';
import type { IngredientConsumption } from './consumptionApi';

/** Inclusive day count of an ISO period (UTC only counts days; dates are never shifted). */
export function periodDays(start: string, end: string): number {
  return (
    (Date.parse(`${end}T00:00:00Z`) - Date.parse(`${start}T00:00:00Z`)) /
      86400000 +
    1
  );
}

export interface UsageRow {
  id: number;
  name: string;
  unit: string;
  qty: string;
  raw: string;
  perDay: string;
  rank: number;
}

/** Rows ranked by unit, then quantity (exact) descending: quantities only compare within a unit. */
export function usageRows(data: IngredientConsumption): UsageRow[] {
  const days = periodDays(data.start_date, data.end_date);
  return data.ingredients
    .slice()
    .sort(
      (a, b) =>
        a.unit.localeCompare(b.unit) ||
        compareDecimal(b.estimated_quantity, a.estimated_quantity),
    )
    .map((r, i) => ({
      id: r.ingredient_id,
      name: r.name.trim() ? r.name : 'Name not recorded',
      unit: r.unit,
      qty: inventoryQuantity(r.estimated_quantity),
      raw: r.estimated_quantity,
      perDay: perDay(r.estimated_quantity, days),
      rank: i + 1,
    }));
}
