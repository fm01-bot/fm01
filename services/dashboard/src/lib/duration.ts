export const UNIT_SECONDS = { minutes: 60, hours: 3_600, days: 86_400, weeks: 604_800 };
export type DurationUnit = keyof typeof UNIT_SECONDS;

/** The shortest duration the API accepts. */
const MIN_SECONDS = 60;

/** How many of a unit a duration is, to two decimals: 12 hours is `0.5` days. */
export const toAmount = (seconds: number, unit: DurationUnit) => Number((seconds / UNIT_SECONDS[unit]).toFixed(2));
/** The API stores whole seconds. */
export const toSeconds = (amount: number, unit: DurationUnit) => Math.round(amount * UNIT_SECONDS[unit]);

/** The two-decimal amounts of a unit that stay within the API's limits. */
export function amountRange(unit: DurationUnit, maxSeconds: number) {
  return {
    min: Math.ceil((MIN_SECONDS * 100) / UNIT_SECONDS[unit]) / 100,
    max: Math.floor((maxSeconds * 100) / UNIT_SECONDS[unit]) / 100,
  };
}

/** Keeps the preferred unit while it shows the duration exactly, else the largest unit that divides it. */
export function pickUnit(seconds: number | null, units: readonly DurationUnit[], preferred: DurationUnit): DurationUnit {
  if (seconds === null || toSeconds(toAmount(seconds, preferred), preferred) === seconds) return preferred;
  return units.findLast((unit) => seconds % UNIT_SECONDS[unit] === 0) ?? "minutes";
}
