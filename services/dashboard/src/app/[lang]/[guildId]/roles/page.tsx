import { Suspense } from "react";
import { notFound } from "next/navigation";
import RolesPage from "@/components/guild/RolesPage";
import { RolesSkeleton } from "@/components/guild/Skeletons";
import { dashboardApi } from "@/lib/api";
import { getGuildDictionary } from "@/lib/guild-locale";
import { isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/roles">) {
  return (
    <Suspense fallback={<RolesSkeleton />}>
      <Content params={params} />
    </Suspense>
  );
}

async function Content({ params }: { params: Promise<{ lang: string; guildId: string }> }) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const { token } = await requireSession();
  const [dictionary, autorole, autonick, panels, channels, roles, emojis] = await Promise.all([
    getGuildDictionary(token, guildId),
    dashboardApi.getAutorole(token, guildId),
    dashboardApi.getAutonick(token, guildId),
    dashboardApi.getReactionRoles(token, guildId),
    dashboardApi.guildChannels(token, guildId),
    dashboardApi.guildRoles(token, guildId),
    dashboardApi.guildEmojis(token, guildId),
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
      channels={channels}
      roles={roles}
      emojis={emojis}
    />
  );
}
