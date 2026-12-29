import { Suspense, type ReactNode } from "react";
import { redirect } from "next/navigation";
import HtmlLang from "@/components/HtmlLang";
import FirstSetup from "@/components/guild/FirstSetup";
import GuildShell from "@/components/guild/GuildShell";
import { GuildShellSkeleton } from "@/components/guild/Skeletons";
import { ApiError, dashboardApi } from "@/lib/api";
import { DOCS_URL } from "@/lib/config";
import { getGuildLocale } from "@/lib/guild-locale";
import { getDictionary, isLocale } from "@/lib/i18n";
import { effectiveBotLocale } from "@/lib/locales";
import { requireSession } from "@/lib/session";

/**
 * Every page under a server. Only servers the bot is in are open: the owner goes back to the server list for any other
 * ID, or one they don't manage. The sidebar is shared by all of them.
 */
export default function GuildLayout({ children, params }: { children: ReactNode; params: Promise<{ lang: string; guildId: string }> }) {
  return (
    <Suspense fallback={<GuildShellSkeleton />}>
      <GuildContent params={params}>{children}</GuildContent>
    </Suspense>
  );
}

async function GuildContent({ children, params }: { children: ReactNode; params: Promise<{ lang: string; guildId: string }> }) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) redirect("/");

  const session = await requireSession();

  const guilds = await dashboardApi.guilds(session.token).catch((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) redirect("/auth/signin?error=session_expired");
    throw error;
  });
  const guild = guilds.find((item) => item.id === guildId);
  if (!guild || !guild.is_in_server) redirect("/");

  const guildLocale = await getGuildLocale(session.token, guildId);
  const displayLang = effectiveBotLocale(guildLocale);
  const dictionary = await getDictionary(displayLang);
  const ui = { ...dictionary.ui, genericError: dictionary.errors.generic, retry: dictionary.signin.retry };

  // Takes the place of every page until someone finishes or skips it.
  if (guild.first_setup_pending) {
    const [prefix, retention, levels, channels, roles] = await Promise.all([
      dashboardApi.getPrefix(session.token, guildId),
      dashboardApi.getCaseRetention(session.token, guildId),
      dashboardApi.getLevelConfig(session.token, guildId),
      dashboardApi.guildChannels(session.token, guildId),
      dashboardApi.guildRoles(session.token, guildId),
    ]);
    return (
      <>
        <HtmlLang lang={displayLang} />
        <FirstSetup
          guildId={guildId}
          lang={displayLang}
          current={{ prefix, locale: guildLocale, retention, levels }}
          channels={channels}
          roles={roles}
          pages={dictionary.pages}
          common={dictionary.common}
          invalid={dictionary.errors.invalid_request}
          ui={ui}
        />
      </>
    );
  }

  return (
    <>
      <HtmlLang lang={displayLang} />
      <GuildShell
        guild={{ id: guild.id, name: guild.name, icon: guild.icon ?? null }}
        copy={dictionary.guild}
        ui={ui}
        homeHref="/"
        docsHref={DOCS_URL}
      >
        {children}
      </GuildShell>
    </>
  );
}
