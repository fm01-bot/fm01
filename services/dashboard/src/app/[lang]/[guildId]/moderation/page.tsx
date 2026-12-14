import { Suspense } from "react";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import ModerationPage from "@/components/guild/ModerationPage";
import { dashboardApi } from "@/lib/api";
import { getKnownMembers } from "@/lib/dev-preview";
import { formatRelativeExpiry } from "@/lib/guilds";
import { getDictionary, isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/moderation">) {
  return (
    <Suspense fallback={null}>
      <Content params={params} />
    </Suspense>
  );
}

async function Content({ params }: { params: PageProps<"/[lang]/[guildId]/moderation">["params"] }) {
  await connection();
  const { lang, guildId } = await params;
  if (!isLocale(lang)) notFound();
  const { token, user } = await requireSession();
  const [cases, retention, automod, ticketConfig, tickets, tempRoles, channels, roles, dictionary] = await Promise.all([
    dashboardApi.getCases(token, guildId, { which: "open", limit: 50 }),
    dashboardApi.getCaseRetention(token, guildId),
    dashboardApi.getAutoMod(token, guildId),
    dashboardApi.getTicketConfig(token, guildId),
    dashboardApi.getTickets(token, guildId, { limit: 25 }),
    dashboardApi.getTempRoles(token, guildId),
    dashboardApi.guildChannels(token, guildId),
    dashboardApi.guildRoles(token, guildId),
    getDictionary(lang),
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
      automod={automod}
      ticketConfig={ticketConfig}
      tickets={tickets}
      // Relative to now, so formatted here: the browser's clock would render something else.
      tempRoles={tempRoles.map((row) => ({ ...row, expires: formatRelativeExpiry(row.expires, lang) }))}
      channels={channels}
      roles={roles.filter((role) => role.id !== guildId)}
      members={getKnownMembers(guildId, user)}
      copy={dictionary.pages.moderation}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
    />
  );
}
