import en from "@shared/localization/dashboard/en.json";
import { defaultLocale, isLocale, withFallback, type Locale } from "@/lib/locales";

export { isLocale, type Locale };
export type Dictionary = typeof en;

export async function getDictionary(locale: Locale): Promise<Dictionary> {
  return withFallback(en, (await import(`@shared/localization/dashboard/${locale}.json`)).default);
}

/** The first supported language of an `Accept-Language` header, highest quality first. */
export function negotiate(acceptLanguage: string | null): Locale {
  const ranked = (acceptLanguage ?? "")
    .split(",")
    .map((part) => {
      const [tag, ...params] = part.trim().split(";");
      const q = params.find((param) => param.trim().startsWith("q="));
      return { language: tag.split("-")[0].toLowerCase(), q: q ? Number(q.trim().slice(2)) : 1 };
    })
    .filter((entry) => entry.q > 0)
    .sort((a, b) => b.q - a.q);
  return ranked.map((entry) => entry.language).find(isLocale) ?? defaultLocale;
}

/** Fills `{name}` placeholders. Unknown ones stay as written. */
export function format(template: string, vars: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) => (key in vars ? String(vars[key]) : match));
}
