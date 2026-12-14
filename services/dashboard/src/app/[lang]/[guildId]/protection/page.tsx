import { Suspense } from "react";
import { notFound } from "next/navigation";
import ProtectionPage from "@/components/guild/ProtectionPage";
import { dashboardApi } from "@/lib/api";
import { getKnownMembers } from "@/lib/dev-preview";
import { getDictionary, isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/protection">) {
  return (
    <Suspense fallback={null}>
      <Content params={params} />
    </Suspense>
  );
}

async function Content({ params }: { params: Promise<{ lang: string; guildId: string }> }) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const session = await requireSession();
  const [dictionary, defense, bearTrap, channels, roles] = await Promise.all([
    getDictionary(lang),
    dashboardApi.getDefense(session.token, guildId),
    dashboardApi.getBearTrap(session.token, guildId),
    dashboardApi.guildChannels(session.token, guildId),
    dashboardApi.guildRoles(session.token, guildId),
  ]);
  return (
    <ProtectionPage
      guildId={guildId}
      title={dictionary.guild.nav[7]}
      copy={dictionary.pages.protection}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
      defense={defense}
      bearTrap={bearTrap}
      channels={channels}
      roles={roles}
      members={getKnownMembers(guildId, session.user)}
    />
  );
}
