import {
  getBalances,
  getIngredients,
  type Balance,
  type Ingredient,
} from '../connection/api';

export type LiveInventoryRow = {
  ingredientId: number;
  ingredient: Ingredient | null;
  balance: Balance | null;
};

export async function getLiveInventory(
  restaurantId: number,
  signal?: AbortSignal,
): Promise<LiveInventoryRow[]> {
  // Both reads must succeed. An unavailable detail list is not an empty list.
  const [ingredients, balances] = await Promise.all([
    getIngredients(restaurantId, signal),
    getBalances(restaurantId, signal),
  ]);
  const balancesByIngredient = new Map(
    balances.map((b) => [b.ingredient_id, b]),
  );
  const ingredientIds = new Set(ingredients.map((i) => i.id));
  return [
    ...ingredients.map((ingredient) => ({
      ingredientId: ingredient.id,
      ingredient,
      balance: balancesByIngredient.get(ingredient.id) ?? null,
    })),
    // Preserve orphaned balances as visible data problems rather than dropping stock.
    ...balances
      .filter((b) => !ingredientIds.has(b.ingredient_id))
      .map((balance) => ({
        ingredientId: balance.ingredient_id,
        ingredient: null,
        balance,
      })),
  ].sort((a, b) => a.ingredientId - b.ingredientId);
}
