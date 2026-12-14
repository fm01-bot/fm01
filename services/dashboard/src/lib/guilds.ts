/** Servers the bot is in first, then by name. */
export function sortGuilds<T extends { name: string; is_in_server: boolean }>(guilds: readonly T[], locale: string): T[] {
  return [...guilds].sort(
    (a, b) => Number(b.is_in_server) - Number(a.is_in_server) || a.name.localeCompare(b.name, locale),
  );
}

/** A Discord role colour as CSS. `0` means the role has none, shown in Discord's default grey. */
export function roleColorHex(color: number | undefined): string {
  return color ? `#${color.toString(16).padStart(6, "0")}` : "#99aab5";
}

export function formatNumber(value: number): string {
  return value.toLocaleString("en-US");
}

// UTC, so the server and the browser render the same day.
export function formatShortDate(iso: string, locale = "en"): string {
  return new Date(iso).toLocaleDateString(locale, { month: "short", day: "numeric", timeZone: "UTC" });
}

/** "in 3 days", "in 2 hours". Depends on the current time, so format it on the server and pass the string down. */
export function formatRelativeExpiry(iso: string, locale = "en", now = Date.now()): string {
  const seconds = (new Date(iso).getTime() - now) / 1000;
  const [unit, size] =
    Math.abs(seconds) >= 86_400
      ? (["day", 86_400] as const)
      : Math.abs(seconds) >= 3600
        ? (["hour", 3600] as const)
        : (["minute", 60] as const);
  return new Intl.RelativeTimeFormat(locale, { numeric: "always" }).format(Math.round(seconds / size), unit);
}

const MAX_SNOWFLAKE = (BigInt(1) << BigInt(64)) - BigInt(1);

/** Matches `shared/schemas/api/snowflake.py`: unsigned 64-bit integer in decimal. */
export function isSnowflake(value: string): boolean {
  return /^\d{1,20}$/.test(value) && BigInt(value) <= MAX_SNOWFLAKE;
}
