import { Suspense } from "react";
import { notFound } from "next/navigation";
import ConfigurationPage from "@/components/guild/ConfigurationPage";
import { ConfigSkeleton } from "@/components/guild/Skeletons";
import { dashboardApi } from "@/lib/api";
import { getGuildLocale } from "@/lib/guild-locale";
import { getDictionary, isLocale } from "@/lib/i18n";
import { effectiveBotLocale } from "@/lib/locales";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/config">) {
  return (
    <Suspense fallback={<ConfigSkeleton />}>
      <ConfigurationContent params={params} />
    </Suspense>
  );
}

async function ConfigurationContent({ params }: Pick<PageProps<"/[lang]/[guildId]/config">, "params">) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const { token } = await requireSession();

  const [prefix, locale, join, leave, namedays, serverStats, suggestions, starboards, channels, emojis] = await Promise.all([
    dashboardApi.getPrefix(token, guildId),
    getGuildLocale(token, guildId),
    dashboardApi.getGreeting(token, guildId, "join"),
    dashboardApi.getGreeting(token, guildId, "leave"),
    dashboardApi.getNamedays(token, guildId),
    dashboardApi.getServerStats(token, guildId),
    dashboardApi.getSuggestionsConfig(token, guildId),
    dashboardApi.getStarboards(token, guildId),
    dashboardApi.guildChannels(token, guildId),
    dashboardApi.guildEmojis(token, guildId),
  ]);
  const displayLang = effectiveBotLocale(locale);
  const dictionary = await getDictionary(displayLang);

  const greeting = (config: typeof join) => ({
    enabled: config.enabled,
    channel_id: config.channel_id ?? null,
    message: config.message ?? "",
  });

  return (
    <ConfigurationPage
      guildId={guildId}
      settings={{
        prefix: { prefix: prefix.prefix, mention: prefix.mention },
        locale: locale.locale ?? null,
        join: greeting(join),
        leave: greeting(leave),
        namedays: greeting(namedays),
        suggestions: { channel_id: suggestions.channel_id ?? null, threads: suggestions.threads },
      }}
      serverLocale={locale.server_locale ?? null}
      stats={serverStats.channels ?? []}
      starboards={starboards}
      channels={channels}
      emojis={emojis}
      title={dictionary.guild.nav[1]}
      copy={dictionary.pages.config}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
      genericError={dictionary.errors.generic}
      nameTakenError={dictionary.errors.starboard_name_taken}
    />
  );
}
