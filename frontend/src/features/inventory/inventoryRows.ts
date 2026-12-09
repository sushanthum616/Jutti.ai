import type { InventoryItem } from '../../types/contracts';
import {
  deriveInventoryFacets,
  type InventoryFrontendState,
} from '../../types/phaseAContracts';
import { inventoryQuantity, shortDate } from '../../utils/format';
import type { LiveInventoryRow } from './liveApi';

/**
 * One row shape for the shared Inventory view, built from either source:
 *  - demo  (api.ts → sample fixtures): thresholds, usage, waste, projected shortage.
 *  - live  (liveApi.ts → ingredients + balances): name, unit, active flag, exact balance.
 * Live rows never get thresholds or risk: the backend doesn't provide them.
 */
export type Tone = 'good' | 'bad' | 'warn' | 'info';

export interface DemoFacts {
  category: string;
  minimum: number;
  capacityPct: number;
  usage: number;
  waste: number;
  required: number;
  shortage: number;
  supplier: string;
  low: boolean;
  critical: boolean;
  quantity: number;
  capacity: number;
}

export interface InvRow {
  id: number;
  /** Display name ("Name not recorded" / "Missing ingredient details" handled here). */
  name: string;
  /** Balance without an ingredient record (an orphan): shown as a data problem. */
  missing: boolean;
  /** Second line after "#id · " (category in demo, unit in live). */
  sub: string;
  /** Exact quantity text, or null when no balance is saved (not zero). */
  qty: string | null;
  /** Unit as recorded ('' when unknown). */
  unit: string;
  status: { label: string; tone: Tone };
  /** Extra "Inactive" chip next to the status (demo never sets it). */
  inactive: boolean;
  /** Formatted "updated" stamp, or null. */
  updated: string | null;
  /** Non-exclusive Phase A setup/stock facets. */
  facets?: ReadonlyArray<InventoryFrontendState>;
  /** Restaurant scope ID when backed by live inventory. */
  restaurantId?: number;
  demo: DemoFacts | null;
  /** Text the search box matches (name + id). */
  search: string;
}

const DEMO_TONE: Record<InventoryItem['status'], Tone> = {
  Healthy: 'good',
  'Low stock': 'warn',
  Critical: 'bad',
};

export function demoRows(items: InventoryItem[]): InvRow[] {
  return items.map((i) => ({
    id: i.id,
    name: i.ingredient_name,
    missing: false,
    sub: i.category,
    qty: String(i.quantity),
    unit: i.unit,
    status: { label: i.status, tone: DEMO_TONE[i.status] },
    inactive: false,
    updated: shortDate(i.updated_at),
    search: `${i.ingredient_name} ${i.id}`,
    demo: {
      category: i.category,
      minimum: i.minimum,
      capacityPct: i.capacity
        ? Math.min(100, Math.round((i.quantity / i.capacity) * 100))
        : 0,
      usage: i.usage,
      waste: i.waste,
      required: i.required,
      shortage: i.shortage,
      supplier: i.supplier,
      low: i.low_stock,
      critical: i.status === 'Critical',
      quantity: i.quantity,
      capacity: i.capacity,
    },
  }));
}

/** "Jan 14, 2026 · 4:30 PM" in the restaurant's timezone. */
export function stampFormatter(timeZone: string) {
  const date = new Intl.DateTimeFormat('en-US', {
    timeZone,
    dateStyle: 'medium',
  });
  const time = new Intl.DateTimeFormat('en-US', {
    timeZone,
    timeStyle: 'short',
  });
  return (iso: string) => {
    const d = new Date(iso);
    return `${date.format(d)} · ${time.format(d)}`;
  };
}

export function liveRows(
  rows: LiveInventoryRow[],
  timeZone: string,
  restaurantId?: number,
): InvRow[] {
  const stamp = stampFormatter(timeZone);
  return rows.map(({ ingredientId, ingredient, balance }) => {
    const unit = ingredient?.unit.trim() ? ingredient.unit : '';
    const isActive = ingredient ? ingredient.is_active : true;
    const quantity = balance ? Number(balance.quantity_on_hand) : null;
    return {
      id: ingredientId,
      name: ingredient
        ? ingredient.name.trim()
          ? ingredient.name
          : 'Name not recorded'
        : 'Missing ingredient details',
      missing: !ingredient,
      sub: unit || 'Unit unavailable',
      qty: balance ? inventoryQuantity(balance.quantity_on_hand) : null,
      unit,
      status: ingredient
        ? ingredient.is_active
          ? { label: 'Active', tone: 'good' }
          : { label: 'Inactive', tone: 'info' }
        : { label: 'Unknown', tone: 'warn' },
      inactive: ingredient ? !ingredient.is_active : false,
      updated: balance ? stamp(balance.updated_at) : null,
      facets: deriveInventoryFacets({
        isActive,
        hasBalance: !!balance,
        quantity:
          quantity !== null && Number.isFinite(quantity) ? quantity : null,
        threshold: null,
      }),
      restaurantId,
      demo: null,
      search: `${ingredient?.name ?? ''} ${ingredientId}`,
    };
  });
}

export function matches(row: InvRow, query: string): boolean {
  return row.search.toLowerCase().includes(query.toLowerCase().trim());
}

/** Number text as the design prints it: integers plain, otherwise one decimal. */
export const n = (v: number) =>
  Number.isInteger(v) ? String(v) : v.toFixed(1);
