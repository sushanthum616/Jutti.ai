/** What the backend accepts: more than 0, under 100,000,000, at most 4 decimals. */
const GRAMS = /^\d{1,8}(\.\d{1,4})?$/;
const MAX_GRAMS = 100_000_000;

export function validGrams(text: string): boolean {
  const value = Number(text);
  return GRAMS.test(text.trim()) && value > 0 && value < MAX_GRAMS;
}
