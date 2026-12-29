import { Suspense } from "react";
import { notFound } from "next/navigation";
import LevelingPage from "@/components/guild/LevelingPage";
import { LevelingSkeleton } from "@/components/guild/Skeletons";
import { dashboardApi, resolveMembers } from "@/lib/api";
import { getGuildDictionary } from "@/lib/guild-locale";
import { isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/levels">) {
  return (
    <Suspense fallback={<LevelingSkeleton />}>
      <Leveling params={params} />
    </Suspense>
  );
}

async function Leveling({ params }: { params: Promise<{ lang: string; guildId: string }> }) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const session = await requireSession();

  const [dictionary, config, rewards, overrides, leaderboard, channels, roles] = await Promise.all([
    getGuildDictionary(session.token, guildId),
    dashboardApi.getLevelConfig(session.token, guildId),
    dashboardApi.getLevelRewards(session.token, guildId),
    dashboardApi.getLevelOverrides(session.token, guildId),
    dashboardApi.getLevelLeaderboard(session.token, guildId, { limit: 25 }),
    dashboardApi.guildChannels(session.token, guildId),
    dashboardApi.guildRoles(session.token, guildId),
  ]);

  const members = await resolveMembers(
    session.token,
    guildId,
    session.user,
    leaderboard.entries.map((entry) => entry.user_id),
  );

  return (
    <LevelingPage
      guildId={guildId}
      title={dictionary.guild.nav[8]}
      copy={dictionary.pages.levels}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
      invalid={dictionary.errors.invalid_request}
      config={config}
      rewards={rewards}
      overrides={overrides}
      leaderboard={leaderboard.entries}
      channels={channels}
      roles={roles}
      members={members}
    />
  );
}
