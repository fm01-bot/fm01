import { Suspense } from "react";
import { notFound } from "next/navigation";
import EconomyPage from "@/components/guild/EconomyPage";
import { dashboardApi } from "@/lib/api";
import { getKnownMembers } from "@/lib/dev-preview";
import { getDictionary, isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/economy">) {
  return (
    <Suspense fallback={null}>
      <Economy params={params} />
    </Suspense>
  );
}

async function Economy({ params }: { params: Promise<{ lang: string; guildId: string }> }) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const session = await requireSession();

  const [dictionary, items, leaderboard, roles] = await Promise.all([
    getDictionary(lang),
    dashboardApi.getShopItems(session.token, guildId),
    dashboardApi.getEconomyLeaderboard(session.token, guildId, 20),
    dashboardApi.guildRoles(session.token, guildId),
  ]);
  const userId = leaderboard[0]?.user_id ?? session.user.id;
  const balance = await dashboardApi.getBalance(session.token, guildId, userId);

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
      members={getKnownMembers(guildId, session.user)}
      initialAccount={{ userId, balance }}
    />
  );
}
