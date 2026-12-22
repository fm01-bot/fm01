/** Structural equality for drafts: primitives, arrays, plain objects and sets. An `undefined` key counts as absent. */
export function isEqual(a: unknown, b: unknown): boolean {
  if (Object.is(a, b)) return true;
  if (typeof a !== "object" || typeof b !== "object" || a === null || b === null) return false;
  if (a instanceof Set || b instanceof Set) {
    return a instanceof Set && b instanceof Set && a.size === b.size && [...a].every((item) => b.has(item));
  }
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  if (Array.isArray(a) && a.length !== (b as unknown[]).length) return false;
  const left = a as Record<string, unknown>;
  const right = b as Record<string, unknown>;
  return [...new Set([...Object.keys(left), ...Object.keys(right)])].every((key) => isEqual(left[key], right[key]));
}

/** Only the keys of `next` that differ from `saved`, or `null` if none does. */
export function changed<T extends object>(saved: T, next: T, keys = Object.keys(next) as (keyof T)[]): Partial<T> | null {
  const diff = keys.filter((key) => !isEqual(saved[key], next[key]));
  return diff.length ? (Object.fromEntries(diff.map((key) => [key, next[key]])) as Partial<T>) : null;
}
