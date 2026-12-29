export const locales = ["en", "hu"] as const;
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = "en";
export const LOCALE_COOKIE = "locale";

export function isLocale(value: unknown): value is Locale {
  return (locales as readonly unknown[]).includes(value);
}

/** The languages the bot answers in: one per file in shared/localization/responses/. */
export const BOT_LANGUAGES = [
  { code: "en", flag: "🇬🇧", nativeName: "English", name: { en: "English", hu: "Angol" } },
  { code: "hu", flag: "🇭🇺", nativeName: "Magyar", name: { en: "Hungarian", hu: "Magyar" } },
] as const;

export function effectiveBotLocale({
  locale,
  server_locale,
}: {
  locale?: string | null;
  server_locale?: string | null;
}): Locale {
  const language = locale ?? server_locale?.split("-")[0]?.toLowerCase();
  return BOT_LANGUAGES.find(({ code }) => code === language)?.code ?? "en";
}

export function serverDefaultLanguage(serverLocale: string | null | undefined, template: string): string {
  const code = effectiveBotLocale({ server_locale: serverLocale });
  const language = BOT_LANGUAGES.find((item) => item.code === code) ?? BOT_LANGUAGES[0];
  return template.replace("{language}", language.nativeName);
}

/** `texts` with English where a translation is missing. */
export function withFallback<T extends object>(english: T, texts: object): T {
  const translated = texts as Record<string, unknown>;
  return Object.fromEntries(
    Object.entries(english).map(([key, text]) => [
      key,
      typeof text === "object" && text !== null && !Array.isArray(text)
        ? withFallback(text, (translated[key] ?? {}) as object)
        : (translated[key] ?? text),
    ]),
  ) as T;
}
