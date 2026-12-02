import { Suspense, type ReactNode } from "react";
import { redirect } from "next/navigation";
import GuildShell from "@/components/guild/GuildShell";
import { ApiError, dashboardApi } from "@/lib/api";
import { getDictionary, isLocale, type Locale } from "@/lib/i18n";
import { getSession } from "@/lib/session";

/**
 * Every page under a server. Only servers the bot is in are open: the owner goes back to the server list for any other
 * ID, or one they don't manage. The sidebar is shared by all of them.
 */
export default function GuildLayout({ children, params }: { children: ReactNode; params: Promise<{ lang: string; guildId: string }> }) {
  return (
    <Suspense fallback={null}>
      <GuildContent params={params}>{children}</GuildContent>
    </Suspense>
  );
}

async function GuildContent({ children, params }: { children: ReactNode; params: Promise<{ lang: string; guildId: string }> }) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) redirect("/");

  const session = await getSession();
  if (!session) redirect("/auth/signin?error=session_expired");

  const guilds = await dashboardApi.guilds(session.token).catch((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) redirect("/auth/signin?error=session_expired");
    throw error;
  });
  const guild = guilds.find((item) => item.id === guildId);
  if (!guild || !guild.is_in_server) redirect("/");

  const dictionary = await getDictionary(lang as Locale);

  return (
    <GuildShell
      guild={{ id: guild.id, name: guild.name, icon: guild.icon }}
      copy={dictionary.guild}
      homeHref="/"
      docsHref="https://docs.fm01.bot"
    >
      {children}
    </GuildShell>
  );
}
