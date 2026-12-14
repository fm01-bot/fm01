import { Suspense } from "react";
import { notFound } from "next/navigation";
import SocialsPage from "@/components/guild/SocialsPage";
import { dashboardApi } from "@/lib/api";
import { getDictionary, isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/socials">) {
  return (
    <Suspense fallback={null}>
      <Content params={params} />
    </Suspense>
  );
}

async function Content({ params }: { params: Promise<{ lang: string; guildId: string }> }) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const { token } = await requireSession();
  const [dictionary, alerts, channels] = await Promise.all([
    getDictionary(lang),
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
