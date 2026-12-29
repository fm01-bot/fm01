import { Suspense } from "react";
import { notFound } from "next/navigation";
import EconomyPage from "@/components/guild/EconomyPage";
import { EconomySkeleton } from "@/components/guild/Skeletons";
import { dashboardApi, resolveMembers } from "@/lib/api";
import { getGuildDictionary } from "@/lib/guild-locale";
import { isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/economy">) {
  return (
    <Suspense fallback={<EconomySkeleton />}>
      <Economy params={params} />
    </Suspense>
  );
}

async function Economy({ params }: { params: Promise<{ lang: string; guildId: string }> }) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const session = await requireSession();

  const [dictionary, items, leaderboard, roles] = await Promise.all([
    getGuildDictionary(session.token, guildId),
    dashboardApi.getShopItems(session.token, guildId),
    dashboardApi.getEconomyLeaderboard(session.token, guildId, 20),
    dashboardApi.guildRoles(session.token, guildId),
  ]);
  const userId = leaderboard[0]?.user_id ?? session.user.id;
  const [balance, members] = await Promise.all([
    dashboardApi.getBalance(session.token, guildId, userId),
    resolveMembers(
      session.token,
      guildId,
      session.user,
      leaderboard.map((entry) => entry.user_id),
    ),
  ]);

  return (
    <EconomyPage
      guildId={guildId}
      title={dictionary.guild.nav[2]}
      copy={dictionary.pages.economy}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
      shopFull={dictionary.errors.shop_limit}
      shopTaken={dictionary.errors.shop_item_taken}
      items={items}
      leaderboard={leaderboard}
      roles={roles}
      members={members}
      initialAccount={{ userId, balance }}
    />
  );
}
