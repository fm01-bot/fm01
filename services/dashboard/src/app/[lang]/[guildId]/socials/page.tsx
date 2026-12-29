import { Suspense } from "react";
import { notFound } from "next/navigation";
import { SocialsSkeleton } from "@/components/guild/Skeletons";
import SocialsPage from "@/components/guild/SocialsPage";
import { dashboardApi } from "@/lib/api";
import { getGuildDictionary } from "@/lib/guild-locale";
import { isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/socials">) {
  return (
    <Suspense fallback={<SocialsSkeleton />}>
      <Content params={params} />
    </Suspense>
  );
}

async function Content({ params }: { params: Promise<{ lang: string; guildId: string }> }) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const { token } = await requireSession();
  const [dictionary, alerts, channels] = await Promise.all([
    getGuildDictionary(token, guildId),
    dashboardApi.getAlerts(token, guildId),
    dashboardApi.guildChannels(token, guildId),
  ]);
  return (
    <SocialsPage
      guildId={guildId}
      title={dictionary.guild.nav[6]}
      copy={dictionary.pages.socials}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
      alerts={alerts}
      channels={channels}
    />
  );
}
