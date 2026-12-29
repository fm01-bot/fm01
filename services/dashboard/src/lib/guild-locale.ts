import "server-only";
import { cache } from "react";
import { dashboardApi } from "@/lib/api";
import { getDictionary, type Dictionary } from "@/lib/i18n";
import { effectiveBotLocale, type Locale } from "@/lib/locales";

export const getGuildLocale = cache((token: string, guildId: string) => dashboardApi.getLocale(token, guildId));

export async function resolveGuildLocale(token: string, guildId: string): Promise<Locale> {
  return effectiveBotLocale(await getGuildLocale(token, guildId));
}

export async function getGuildDictionary(token: string, guildId: string): Promise<Dictionary> {
  return getDictionary(await resolveGuildLocale(token, guildId));
}
