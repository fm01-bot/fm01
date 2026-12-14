export const locales = ["en", "hu"] as const;
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = "en";
export const LOCALE_COOKIE = "locale";

export function isLocale(value: unknown): value is Locale {
  return (locales as readonly unknown[]).includes(value);
}

/** The languages the bot answers in: one per file in shared/localization/responses/. */
export const BOT_LANGUAGES = [
  { code: "en", flag: "🇺🇸", nativeName: "English", name: { en: "English", hu: "Angol" } },
  { code: "hu", flag: "🇭🇺", nativeName: "Magyar", name: { en: "Hungarian", hu: "Magyar" } },
] as const;
