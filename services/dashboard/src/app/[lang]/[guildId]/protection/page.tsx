import { Suspense } from "react";
import { notFound } from "next/navigation";
import ProtectionPage from "@/components/guild/ProtectionPage";
import { ProtectionSkeleton } from "@/components/guild/Skeletons";
import { dashboardApi, resolveMembers } from "@/lib/api";
import { getGuildDictionary } from "@/lib/guild-locale";
import { isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/protection">) {
  return (
    <Suspense fallback={<ProtectionSkeleton />}>
      <Content params={params} />
    </Suspense>
  );
}

async function Content({ params }: { params: Promise<{ lang: string; guildId: string }> }) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const session = await requireSession();
  const [dictionary, defense, bearTrap, channels, roles] = await Promise.all([
    getGuildDictionary(session.token, guildId),
    dashboardApi.getDefense(session.token, guildId),
    dashboardApi.getBearTrap(session.token, guildId),
    dashboardApi.guildChannels(session.token, guildId),
    dashboardApi.guildRoles(session.token, guildId),
  ]);
  const members = await resolveMembers(session.token, guildId, session.user, defense.whitelist?.user_ids ?? []);
  return (
    <ProtectionPage
      // A client state per server: another server's drafts must not carry over.
      key={guildId}
      guildId={guildId}
      title={dictionary.guild.nav[7]}
      copy={dictionary.pages.protection}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
      genericError={dictionary.errors.generic}
      defense={defense}
      bearTrap={bearTrap}
      channels={channels}
      roles={roles}
      members={members}
    />
  );
}
