import { Suspense } from "react";
import { notFound } from "next/navigation";
import LoggingPage from "@/components/guild/LoggingPage";
import { LoggingSkeleton } from "@/components/guild/Skeletons";
import { dashboardApi } from "@/lib/api";
import { getGuildDictionary } from "@/lib/guild-locale";
import { isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/logging">) {
  return (
    <Suspense fallback={<LoggingSkeleton />}>
      <Content params={params} />
    </Suspense>
  );
}

async function Content({ params }: { params: PageProps<"/[lang]/[guildId]/logging">["params"] }) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const { token } = await requireSession();
  const [config, channels, dictionary] = await Promise.all([
    dashboardApi.getLogConfig(token, guildId),
    dashboardApi.guildChannels(token, guildId),
    getGuildDictionary(token, guildId),
  ]);

  return (
    <LoggingPage
      // A client state per server: another server's drafts must not carry over.
      key={guildId}
      guildId={guildId}
      title={dictionary.guild.nav[3]}
      config={config}
      channels={channels}
      copy={dictionary.pages.logging}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
      removeLabel={dictionary.ui.remove}
    />
  );
}
