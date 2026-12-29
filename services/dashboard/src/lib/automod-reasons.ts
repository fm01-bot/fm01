import "server-only";
import type { AutoModFeature } from "@/lib/automod";
import type { Locale } from "@/lib/locales";

type AutoModReasonsModule = { default?: { automod?: { reasons?: Partial<Record<AutoModFeature, unknown>> } } };

/** Default AutoMod case reasons from the bot's response localization files, with per-feature fallback to English. */
export async function getAutoModDefaultReasons(locale: Locale): Promise<Record<AutoModFeature, string>> {
  const enResponses: AutoModReasonsModule = await import("@shared/localization/responses/en.l10n.json");
  const localized: AutoModReasonsModule | null =
    locale === "en" ? null : await import(`@shared/localization/responses/${locale}.l10n.json`);
  const enReasons = enResponses.default?.automod?.reasons ?? {};
  const localizedReasons = localized?.default?.automod?.reasons ?? {};
  const pick = (feature: AutoModFeature) => {
    const candidate = localizedReasons[feature];
    if (typeof candidate === "string" && candidate.trim() !== "") return candidate;
    const fallback = enReasons[feature];
    return typeof fallback === "string" ? fallback : "";
  };
  return {
    phrase: pick("phrase"),
    link: pick("link"),
    invite: pick("invite"),
    spam: pick("spam"),
    mention: pick("mention"),
    lines: pick("lines"),
  };
}
