import { Suspense } from "react";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import RolesPage from "@/components/guild/RolesPage";
import { RolesSkeleton } from "@/components/guild/Skeletons";
import { dashboardApi, resolveMembers } from "@/lib/api";
import { getGuildLocale } from "@/lib/guild-locale";
import { formatRelativeExpiry } from "@/lib/guilds";
import { getDictionary, isLocale } from "@/lib/i18n";
import { effectiveBotLocale } from "@/lib/locales";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/roles">) {
  return (
    <Suspense fallback={<RolesSkeleton />}>
      <Content params={params} />
    </Suspense>
  );
}

async function Content({ params }: { params: Promise<{ lang: string; guildId: string }> }) {
  await connection();
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const { token, user } = await requireSession();
  const [guildLocale, autorole, autonick, panels, tempRoles, channels, roles, emojis] = await Promise.all([
    getGuildLocale(token, guildId),
    dashboardApi.getAutorole(token, guildId),
    dashboardApi.getAutonick(token, guildId),
    dashboardApi.getReactionRoles(token, guildId),
    dashboardApi.getTempRoles(token, guildId),
    dashboardApi.guildChannels(token, guildId),
    dashboardApi.guildRoles(token, guildId),
    dashboardApi.guildEmojis(token, guildId),
  ]);
  const displayLang = effectiveBotLocale(guildLocale);
  const [dictionary, members] = await Promise.all([
    getDictionary(displayLang),
    resolveMembers(token, guildId, user, tempRoles.map((row) => row.user_id)),
  ]);
  return (
    <RolesPage
      // A client state per server: another server's drafts must not carry over.
      key={guildId}
      guildId={guildId}
      title={dictionary.guild.nav[5]}
      copy={dictionary.pages.roles}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
      errors={dictionary.errors}
      autorole={{ role_ids: autorole.role_ids ?? [], bot_role_ids: autorole.bot_role_ids ?? [] }}
      rules={autonick.rules ?? []}
      panels={panels}
      // Relative to now, so formatted here: the browser's clock would render something else.
      tempRoles={tempRoles.map((row) => ({ ...row, expires: formatRelativeExpiry(row.expires, displayLang) }))}
      members={members}
      channels={channels}
      roles={roles}
      emojis={emojis}
    />
  );
}
