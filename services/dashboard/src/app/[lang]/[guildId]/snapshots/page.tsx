import { Suspense } from "react";
import { notFound } from "next/navigation";
import { SnapshotsSkeleton } from "@/components/guild/Skeletons";
import SnapshotsPage from "@/components/guild/SnapshotsPage";
import { dashboardApi, resolveMembers } from "@/lib/api";
import { resolveGuildLocale } from "@/lib/guild-locale";
import { formatShortDate } from "@/lib/guilds";
import { getDictionary, isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/snapshots">) {
  return (
    <Suspense fallback={<SnapshotsSkeleton />}>
      <Snapshots params={params} />
    </Suspense>
  );
}

async function Snapshots({ params }: { params: Promise<{ lang: string; guildId: string }> }) {
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const session = await requireSession();

  const [displayLang, snapshots] = await Promise.all([
    resolveGuildLocale(session.token, guildId),
    dashboardApi.getSnapshots(session.token, guildId),
  ]);
  const [dictionary, members] = await Promise.all([
    getDictionary(displayLang),
    resolveMembers(
      session.token,
      guildId,
      session.user,
      snapshots.map((s) => s.author_id),
    ),
  ]);

  return (
    <SnapshotsPage
      guildId={guildId}
      title={dictionary.guild.nav[9]}
      copy={dictionary.pages.snapshots}
      common={dictionary.common}
      snapshots={snapshots.map((s) => ({ code: s.code, name: s.name, authorId: s.author_id, created: formatShortDate(s.date, displayLang) }))}
      members={members}
    />
  );
}
