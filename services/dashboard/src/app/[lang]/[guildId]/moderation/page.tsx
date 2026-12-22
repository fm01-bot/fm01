import { Suspense } from "react";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import ModerationPage from "@/components/guild/ModerationPage";
import { ModerationSkeleton } from "@/components/guild/Skeletons";
import { dashboardApi, resolveMembers } from "@/lib/api";
import { formatRelativeExpiry } from "@/lib/guilds";
import { getDictionary, isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/moderation">) {
  return (
    <Suspense fallback={<ModerationSkeleton />}>
      <Content params={params} />
    </Suspense>
  );
}

async function Content({ params }: { params: PageProps<"/[lang]/[guildId]/moderation">["params"] }) {
  await connection();
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const { token, user } = await requireSession();
  const [cases, retention, ticketConfig, tickets, tempRoles, channels, roles, dictionary] = await Promise.all([
    dashboardApi.getCases(token, guildId, { which: "open", limit: 50 }),
    dashboardApi.getCaseRetention(token, guildId),
    dashboardApi.getTicketConfig(token, guildId),
    dashboardApi.getTickets(token, guildId, { limit: 25 }),
    dashboardApi.getTempRoles(token, guildId),
    dashboardApi.guildChannels(token, guildId),
    dashboardApi.guildRoles(token, guildId),
    getDictionary(lang),
  ]);

  const members = await resolveMembers(token, guildId, user, [
    ...cases.flatMap((c) => [c.user_id, c.moderator_id]),
    ...tickets.map((t) => t.user_id),
    ...tempRoles.map((r) => r.user_id),
  ]);

  return (
    <ModerationPage
      // A client state per server: another server's drafts must not carry over.
      key={guildId}
      guildId={guildId}
      lang={lang}
      title={dictionary.guild.nav[4]}
      cases={cases}
      retention={retention.retention ?? "keep"}
      ticketConfig={ticketConfig}
      tickets={tickets}
      // Relative to now, so formatted here: the browser's clock would render something else.
      tempRoles={tempRoles.map((row) => ({ ...row, expires: formatRelativeExpiry(row.expires, lang) }))}
      channels={channels}
      roles={roles.filter((role) => role.id !== guildId)}
      members={members}
      copy={dictionary.pages.moderation}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
    />
  );
}
