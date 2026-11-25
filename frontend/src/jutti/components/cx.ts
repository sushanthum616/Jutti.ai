/** Joins truthy class names. Kept local so jutti/ has no dependency on legacy utils. */
export function cx(...names: Array<string | false | null | undefined>): string {
  return names.filter(Boolean).join(' ');
}
