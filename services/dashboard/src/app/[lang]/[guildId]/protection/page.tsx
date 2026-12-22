import { Suspense } from "react";
import { notFound } from "next/navigation";
import ProtectionPage from "@/components/guild/ProtectionPage";
import { ProtectionSkeleton } from "@/components/guild/Skeletons";
import { dashboardApi, resolveMembers } from "@/lib/api";
import { parseAutoModSettings } from "@/lib/automod";
import { getDictionary, isLocale } from "@/lib/i18n";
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
  const [dictionary, defense, bearTrap, automod, escalation, channels, roles] = await Promise.all([
    getDictionary(lang),
    dashboardApi.getDefense(session.token, guildId),
    dashboardApi.getBearTrap(session.token, guildId),
    dashboardApi.getAutoMod(session.token, guildId),
    dashboardApi.getCaseEscalation(session.token, guildId),
    dashboardApi.guildChannels(session.token, guildId),
    dashboardApi.guildRoles(session.token, guildId),
  ]);
  const members = await resolveMembers(session.token, guildId, session.user, [
    ...(defense.whitelist?.user_ids ?? []),
    ...parseAutoModSettings(automod.settings).bypasses.global.users,
  ]);
  return (
    <ProtectionPage
      // A client state per server: another server's drafts must not carry over.
      key={guildId}
      guildId={guildId}
      title={dictionary.guild.nav[7]}
      copy={dictionary.pages.protection}
      caseTypes={dictionary.pages.moderation.types}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
      genericError={dictionary.errors.generic}
      defense={defense}
      bearTrap={bearTrap}
      automod={automod}
      escalation={escalation}
      channels={channels}
      roles={roles}
      members={members}
    />
  );
}
