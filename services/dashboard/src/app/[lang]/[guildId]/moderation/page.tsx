import { Suspense } from "react";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import ModerationPage from "@/components/guild/ModerationPage";
import { ModerationSkeleton } from "@/components/guild/Skeletons";
import { dashboardApi, resolveMembers } from "@/lib/api";
import { parseAutoModSettings } from "@/lib/automod";
import { getBotTexts } from "@/lib/bot-texts";
import { getGuildLocale } from "@/lib/guild-locale";
import { formatRelativeExpiry } from "@/lib/guilds";
import { getDictionary, isLocale } from "@/lib/i18n";
import { effectiveBotLocale } from "@/lib/locales";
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
  const [cases, escalation, retention, automod, ticketConfig, tickets, tempRoles, channels, roles, guildLocale] =
    await Promise.all([
      dashboardApi.getCases(token, guildId, { which: "open", limit: 50 }),
      dashboardApi.getCaseEscalation(token, guildId),
      dashboardApi.getCaseRetention(token, guildId),
      dashboardApi.getAutoMod(token, guildId),
      dashboardApi.getTicketConfig(token, guildId),
      dashboardApi.getTickets(token, guildId, { limit: 25 }),
      dashboardApi.getTempRoles(token, guildId),
      dashboardApi.guildChannels(token, guildId),
      dashboardApi.guildRoles(token, guildId),
      getGuildLocale(token, guildId),
    ]);
  const displayLang = effectiveBotLocale(guildLocale);
  const [dictionary, botTexts] = await Promise.all([
    getDictionary(displayLang),
    getBotTexts(displayLang),
  ]);

  const { bypasses } = parseAutoModSettings(automod.settings);
  const members = await resolveMembers(token, guildId, user, [
    ...cases.flatMap((c) => [c.user_id, c.moderator_id]),
    ...tickets.map((t) => t.user_id),
    ...tempRoles.map((r) => r.user_id),
    ...[bypasses.global, ...Object.values(bypasses.features)].flatMap((lists) => lists.users),
  ]);

  return (
    <ModerationPage
      // A client state per server: another server's drafts must not carry over.
      key={guildId}
      guildId={guildId}
      lang={displayLang}
      title={dictionary.guild.nav[4]}
      cases={cases}
      retention={retention.retention ?? "keep"}
      automod={automod}
      defaultReasons={botTexts.automodReasons}
      panelDefaults={botTexts.ticketPanel}
      escalation={escalation}
      ticketConfig={ticketConfig}
      tickets={tickets}
      // Relative to now, so formatted here: the browser's clock would render something else.
      tempRoles={tempRoles.map((row) => ({ ...row, expires: formatRelativeExpiry(row.expires, displayLang) }))}
      channels={channels}
      roles={roles.filter((role) => role.id !== guildId)}
      members={members}
      copy={dictionary.pages.moderation}
      common={dictionary.common}
      unsaved={dictionary.unsaved}
    />
  );
}
