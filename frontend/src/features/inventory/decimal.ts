/**
 * Exact arithmetic on the backend's four-place decimal strings ("123.4500").
 * Quantities can exceed Number.MAX_SAFE_INTEGER, so derived figures (coverage %, per-day
 * usage, ordering) use BigInt on the scaled value instead of floating point.
 */
const FOUR_PLACES = /^\d+\.\d{4}$/;

/** "12.3400" -> 123400n (value × 10^4). Throws on any other shape. */
export function scaled(value: string): bigint {
  if (!FOUR_PLACES.test(value))
    throw new Error(`Not a four-place decimal: ${value}`);
  return BigInt(value.replace('.', ''));
}

/** Compare two four-place decimals (for sorting). */
export function compareDecimal(a: string, b: string): number {
  const x = scaled(a);
  const y = scaled(b);
  return x === y ? 0 : x < y ? -1 : 1;
}

/** floor(part / whole × 100), capped at 100; 100 when nothing is required. */
export function coveragePercent(part: string, whole: string): number {
  const w = scaled(whole);
  if (w === 0n) return 100;
  const pct = (scaled(part) * 100n) / w;
  return pct > 100n ? 100 : Number(pct);
}

/** value / days rounded half-up to two places ("400.0000", 7 -> "57.14"). */
export function perDay(value: string, days: number): string {
  if (!Number.isInteger(days) || days < 1) throw new Error('days must be >= 1');
  const hundredths =
    (scaled(value) * 100n + 5000n * BigInt(days)) / (10000n * BigInt(days));
  const whole = hundredths / 100n;
  const frac = (hundredths % 100n).toString().padStart(2, '0');
  return `${whole}.${frac}`;
}
