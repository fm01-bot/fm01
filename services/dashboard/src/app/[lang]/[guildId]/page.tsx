import { Suspense } from "react";
import { notFound } from "next/navigation";
import HomePage from "@/components/guild/HomePage";
import { HomeSkeleton } from "@/components/guild/Skeletons";
import { dashboardApi } from "@/lib/api";
import { getGuildLocale } from "@/lib/guild-locale";
import { getDictionary, isLocale } from "@/lib/i18n";
import { effectiveBotLocale } from "@/lib/locales";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]">) {
  return (
    <Suspense fallback={<HomeSkeleton />}>
      <HomeContent params={params} />
    </Suspense>
  );
}

async function HomeContent({ params }: Pick<PageProps<"/[lang]/[guildId]">, "params">) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const { token } = await requireSession();

  const [prefix, locale, log, autorole, automod, defense, setup, channels, roles] = await Promise.all([
    dashboardApi.getPrefix(token, guildId),
    getGuildLocale(token, guildId),
    dashboardApi.getLogConfig(token, guildId),
    dashboardApi.getAutorole(token, guildId),
    dashboardApi.getAutoMod(token, guildId),
    dashboardApi.getDefense(token, guildId),
    dashboardApi.guildSetup(token, guildId),
    dashboardApi.guildChannels(token, guildId),
    dashboardApi.guildRoles(token, guildId),
  ]);
  const displayLang = effectiveBotLocale(locale);
  const dictionary = await getDictionary(displayLang);

  return (
    <HomePage
      guildId={guildId}
      settings={{
        prefix: prefix.prefix,
        locale: locale.locale ?? null,
        logChannelId: log.channel_id ?? null,
        roleIds: autorole.role_ids ?? [],
        automodEnabled: automod.enabled,
        whitelistEnabled: defense.whitelist?.enabled ?? false,
      }}
      serverLocale={locale.server_locale ?? null}
      setup={setup}
      channels={channels}
      roles={roles}
      title={dictionary.guild.nav[0]}
      sections={dictionary.guild.sections}
      copy={dictionary.pages.home}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
      genericError={dictionary.errors.generic}
    />
  );
}
