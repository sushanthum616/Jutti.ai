/**
 * Pure helpers for the Menu performance page: number formats, status styling, the
 * filter/sort rules (same as the old page plus the design's "group" filter) and the
 * scatter-chart geometry. No React here so it is easy to unit test.
 */
import type { MenuItem } from '../../types/contracts';

export type DishStatus = MenuItem['status'];
export type Group = 'All' | DishStatus;
export type SortKey = 'sold' | 'margin' | 'name';

export const ALL_DISHES = 'All dishes';

export const STATUS: Record<
  DishStatus,
  { tone: 'good' | 'info' | 'warn'; fill: string; hint: string }
> = {
  Star: {
    tone: 'good',
    fill: '#111114',
    hint: 'Sells well and earns well. Keep them visible.',
  },
  Popular: {
    tone: 'info',
    fill: '#FFFFFF',
    hint: 'Sells well, earns less. Check portion or price.',
  },
  Opportunity: {
    tone: 'warn',
    fill: '#F3C969',
    hint: 'Sells slowly. Rework, reposition or retire.',
  },
};

/** Margin below this is flagged red in the table (design rule). */
export const LOW_MARGIN = 62;

export const money = (v: number) => '$' + Math.round(v).toLocaleString('en-US');
export const money2 = (v: number) => '$' + v.toFixed(2);
export const int = (v: number) => Math.round(v).toLocaleString('en-US');
export const pct = (v: number) => v.toFixed(1) + '%';

/** Dish monogram: first letters of the first two words ("Harbor burger" -> "HB"). */
export const monogram = (name: string) =>
  name
    .split(' ')
    .filter((w) => /^[A-Za-z]/.test(w))
    .map((w) => w[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

/** A dish with its money fields as numbers (the API sends decimal strings). */
export interface Dish {
  id: number;
  name: string;
  category: string;
  price: number;
  food: number;
  contribution: number;
  margin: number;
  sold: number;
  revenue: number;
  status: DishStatus;
  ingredients: ReadonlyArray<string>;
}

export const toDish = (i: MenuItem): Dish => ({
  id: i.id,
  name: i.name,
  category: i.category,
  price: Number(i.price),
  food: Number(i.food_cost),
  contribution: Number(i.contribution),
  margin: i.margin,
  sold: i.sold,
  revenue: Number(i.revenue),
  status: i.status,
  ingredients: i.ingredients,
});

export interface Filters {
  category: string;
  group: Group;
  query: string;
  sort: SortKey;
}

export function filterDishes(dishes: ReadonlyArray<Dish>, f: Filters): Dish[] {
  const q = f.query.toLowerCase();
  return dishes
    .filter(
      (i) =>
        (f.category === ALL_DISHES || i.category === f.category) &&
        (f.group === 'All' || i.status === f.group) &&
        i.name.toLowerCase().includes(q),
    )
    .sort((a, b) =>
      f.sort === 'margin'
        ? b.margin - a.margin
        : f.sort === 'name'
          ? a.name.localeCompare(b.name)
          : b.sold - a.sold,
    );
}

export function menuTotals(dishes: ReadonlyArray<Dish>) {
  const sold = dishes.reduce((a, i) => a + i.sold, 0);
  const revenue = dishes.reduce((a, i) => a + i.revenue, 0);
  const contribution = dishes.reduce((a, i) => a + i.contribution * i.sold, 0);
  return {
    sold,
    revenue,
    avgContribution: sold ? contribution / sold : 0,
    avgMargin: revenue ? (contribution / revenue) * 100 : 0,
  };
}

/** Margin axis: the design's 54–84% window, widened in 5-point steps if data falls outside. */
export function marginAxis(dishes: ReadonlyArray<Dish>) {
  const margins = dishes.map((d) => d.margin);
  const lo = Math.min(54, Math.floor(Math.min(...margins) / 5) * 5);
  const hi = Math.max(84, Math.ceil(Math.max(...margins) / 5) * 5);
  return { lo, hi, mid: Math.round((lo + hi) / 2) };
}

/** Orders axis max: 10% headroom, rounded up to 10 (design). */
export const ordersMax = (dishes: ReadonlyArray<Dish>) =>
  Math.max(
    10,
    Math.ceil((Math.max(...dishes.map((d) => d.sold)) * 1.1) / 10) * 10,
  );
