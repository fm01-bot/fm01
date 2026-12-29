"use client";

import { useState } from "react";
import type { components } from "@fm01/api";
import {
  DataTable,
  Divider,
  MemberChip,
  PageTitle,
  RolePill,
  Section,
  Select,
  UnsavedChangesBar,
  useAction,
  useDirtyState,
  type UnsavedCopy,
} from "@/components/ui";
import { AutoMod, autoModForm, autoModOps, normalizeAutoMod } from "@/components/guild/AutoMod";
import { CaseEscalation, normalizeEscalation } from "@/components/guild/CaseEscalation";
import { useMembers } from "@/components/guild/useMembers";
import type { AutoModFeature } from "@/lib/automod";
import type { MemberSummary } from "@/lib/members";
import { changed, isEqual } from "@/lib/equal";
import { saveModerationPageAction } from "@/lib/guild-actions";
import { type Dictionary } from "@/lib/i18n";
import { Cases, type CaseResult, type Members } from "@/components/guild/Cases";
import { Tickets, ticketForm, type PanelDefaults } from "@/components/guild/Tickets";

type S = components["schemas"];
type Copy = Dictionary["pages"]["moderation"];
type Common = Dictionary["common"];
type Retention = NonNullable<S["CaseRetention"]["retention"]>;

type Props = {
  guildId: string;
  lang: string;
  title: string;
  cases: S["CaseRecord"][];
  retention: Retention;
  automod: S["AutoModConfig"];
  defaultReasons: Record<AutoModFeature, string>;
  panelDefaults: PanelDefaults;
  escalation: S["CaseEscalationConfig"];
  ticketConfig: S["TicketConfig"];
  tickets: S["Ticket"][];
  /** `expires` is already formatted. */
  tempRoles: S["TempRole"][];
  channels: S["GuildChannel"][];
  /** Without `@everyone`. */
  roles: S["GuildRole"][];
  members: MemberSummary[];
  copy: Copy;
  common: Common;
  unsaved: UnsavedCopy;
};

export default function ModerationPage(props: Props) {
  const { guildId, copy, common, roles, tickets, tempRoles } = props;
  const resolved = useMembers(props.members);
  const members: Members = resolved.byId;
  const role = (id: string) => roles.find((r) => r.id === id) ?? { name: id };
  const memberChip = (id: string) => <MemberChip id={id} member={members.get(id)} />;

  const [result, setResult] = useState<CaseResult>(null);
  const visibleCases = result?.rows ?? props.cases;
  const savedReason = (id: string) => visibleCases.find((row) => row.case_id === id)?.reason ?? "";

  const form = useDirtyState(
    {
      retention: props.retention,
      automod: autoModForm(props.automod),
      escalation: normalizeEscalation(props.escalation),
      tickets: ticketForm(props.ticketConfig),
      // Only the reasons edited away from their case's, so filtering the list loses none.
      reasonEdits: {} as Record<string, string>,
    },
    (draft) => ({
      ...draft,
      automod: normalizeAutoMod(draft.automod),
      escalation: normalizeEscalation(draft.escalation),
      reasonEdits: Object.fromEntries(
        Object.entries(draft.reasonEdits)
          .map(([id, text]) => [id, text.trim()] as const)
          .filter(([id, text]) => text !== savedReason(id).trim()),
      ),
    }),
  );
  const { pending, error, clearError, run } = useAction();

  function editReason(item: S["CaseRecord"], reason: string) {
    form.setDraft((draft) => {
      const reasonEdits = { ...draft.reasonEdits, [item.case_id]: reason };
      if (reason === (item.reason ?? "")) delete reasonEdits[item.case_id];
      return { ...draft, reasonEdits };
    });
  }

  function save() {
    const sent = form.draft;
    const { saved } = form;
    const reasons = new Map(Object.entries(sent.reasonEdits).map(([id, reason]) => [id, reason.trim()]));
    const escalation = normalizeEscalation(sent.escalation);
    run(
      () =>
        saveModerationPageAction(guildId, {
          ...(reasons.size > 0 && { caseReasons: [...reasons].map(([caseId, reason]) => ({ caseId, reason })) }),
          ...(sent.retention !== saved.retention && { retention: sent.retention }),
          // The API would turn tickets on for a new configuration that doesn't say.
          ...(!isEqual(sent.tickets, saved.tickets) && {
            tickets: { ...changed(saved.tickets, sent.tickets), enabled: sent.tickets.enabled },
          }),
          ...(!isEqual(escalation, normalizeEscalation(saved.escalation)) && { escalation }),
          ...(!isEqual(normalizeAutoMod(sent.automod), normalizeAutoMod(saved.automod)) && {
            automod: autoModOps(saved.automod, sent.automod),
          }),
        }),
      (data) => {
        setResult(
          (old) =>
            old && { ...old, rows: old.rows.map((row) => ({ ...row, reason: reasons.get(row.case_id) ?? row.reason })) },
        );
        form.markSaved(
          { ...sent, automod: data.automod ? autoModForm(data.automod) : sent.automod, reasonEdits: {} },
          sent,
        );
        // Edits made while saving keep the draft, so drop the reasons that are now saved.
        form.setDraft((draft) => ({
          ...draft,
          reasonEdits: Object.fromEntries(
            Object.entries(draft.reasonEdits).filter(([id, reason]) => reason !== sent.reasonEdits[id]),
          ),
        }));
      },
    );
  }

  return (
    <>
      <PageTitle>{props.title}</PageTitle>
      <Cases
        {...props}
        byId={members}
        onMembers={resolved.merge}
        result={result}
        setResult={setResult}
        reasonEdits={form.draft.reasonEdits}
        onReason={editReason}
      />
      <Divider />
      <CaseEscalation
        draft={form.draft.escalation}
        onChange={(escalation) => form.setDraft((draft) => ({ ...draft, escalation }))}
        copy={copy}
      />
      <Divider />
      <Section id="retention" title={copy.retention} description={copy.retentionDescription}>
        <Select
          aria-label={copy.retention}
          options={[
            { value: "keep" as const, label: copy.keep },
            { value: "delete" as const, label: copy.remove },
          ]}
          value={form.draft.retention}
          onChange={(retention) => retention && form.setDraft((draft) => ({ ...draft, retention }))}
        />
      </Section>
      <Divider />
      <AutoMod
        draft={form.draft.automod}
        saved={form.saved.automod}
        defaultReasons={props.defaultReasons}
        onChange={(recipe) => form.setDraft((draft) => ({ ...draft, automod: recipe(draft.automod) }))}
        channels={props.channels}
        roles={roles}
        copy={copy}
        byId={members}
        onResolveUsers={resolved.resolve}
      />
      <Divider />
      <Tickets
        {...props}
        draft={form.draft.tickets}
        change={(patch) => form.setDraft((draft) => ({ ...draft, tickets: { ...draft.tickets, ...patch } }))}
      >
        <DataTable
          aria-label={copy.tickets}
          rows={tickets}
          rowKey={(ticket) => ticket.id}
          empty={copy.noTickets}
          columns={[
            { key: "id", header: "#", cell: (ticket) => ticket.id },
            { key: "topic", header: copy.topic, cell: (ticket) => ticket.title },
            { key: "member", header: common.member, cell: (ticket) => memberChip(ticket.user_id) },
            {
              key: "status",
              header: copy.status,
              cell: (ticket) =>
                ticket.closed ? (
                  <span className="text-text-muted">{copy.closed}</span>
                ) : (
                  <span className="font-semibold text-primary">{copy.open}</span>
                ),
            },
          ]}
        />
      </Tickets>
      <Divider />
      <Section id="temp-roles" title={copy.tempRoles} description={copy.tempRolesDescription}>
        <DataTable
          aria-label={copy.tempRoles}
          rows={tempRoles}
          rowKey={(row) => row.id}
          empty={copy.noTempRoles}
          columns={[
            { key: "member", header: common.member, cell: (row) => memberChip(row.user_id) },
            { key: "role", header: common.role, cell: (row) => <RolePill role={role(row.role_id)} /> },
            { key: "expires", header: copy.expires, cell: (row) => row.expires },
          ]}
        />
      </Section>
      <UnsavedChangesBar
        dirty={form.isDirty}
        saving={pending}
        error={error}
        copy={props.unsaved}
        onReset={() => {
          form.reset();
          clearError();
        }}
        onSave={save}
      />
    </>
  );
}
