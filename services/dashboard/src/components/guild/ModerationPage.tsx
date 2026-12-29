"use client";

import { useRef, useState, useTransition } from "react";
import type { components } from "@fm01/api";
import {
  Card,
  DataTable,
  Divider,
  Field,
  fieldBox,
  FolderIcon,
  InlineNotice,
  MemberChip,
  MultiSelect,
  NumberStepper,
  PageTitle,
  RolePill,
  Section,
  Select,
  TableSkeleton,
  TextInput,
  Toggle,
  ToggleRow,
  UnsavedChangesBar,
  useAction,
  useDirtyState,
  useField,
  type UnsavedCopy,
} from "@/components/ui";
import { AutoMod, autoModForm, autoModOps, normalizeAutoMod } from "@/components/guild/AutoMod";
import { CaseEscalation, normalizeEscalation } from "@/components/guild/CaseEscalation";
import { useMembers } from "@/components/guild/useMembers";
import type { CaseQuery } from "@/lib/api";
import type { AutoModFeature } from "@/lib/automod";
import type { MemberSummary } from "@/lib/dev-preview";
import { changed, isEqual } from "@/lib/equal";
import { fetchCasesAction, saveModerationPageAction } from "@/lib/guild-actions";
import { formatShortDate } from "@/lib/guilds";
import { format, type Dictionary } from "@/lib/i18n";

type S = components["schemas"];
type Copy = Dictionary["pages"]["moderation"];
type Common = Dictionary["common"];
type Members = Map<string, MemberSummary>;
type Retention = NonNullable<S["CaseRetention"]["retention"]>;
/** `null` shows the server's rows, which refresh after every save. */
type CaseResult = { filter: CaseQuery; rows: S["CaseRecord"][] } | null;

type Props = {
  guildId: string;
  lang: string;
  title: string;
  cases: S["CaseRecord"][];
  retention: Retention;
  automod: S["AutoModConfig"];
  defaultReasons: Record<AutoModFeature, string>;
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
        common={common}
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

// Cases

const CASE_TYPES = ["warn", "mute", "kick", "ban", "softban"] as const;
const FILTERS = ["open", "active", "expired", "all"] as const;

/** Case IDs are message IDs, too long for a table column. */
const shortId = (id: string) => (id.length > 8 ? `…${id.slice(-5)}` : id);

function Cases({
  guildId,
  lang,
  cases,
  copy,
  common,
  byId,
  onMembers,
  result,
  setResult,
  reasonEdits,
  onReason,
}: Props & {
  byId: Members;
  onMembers: (users: MemberSummary[]) => void;
  result: CaseResult;
  setResult: (result: CaseResult) => void;
  reasonEdits: Record<string, string>;
  onReason: (item: S["CaseRecord"], reason: string) => void;
}) {
  const [filter, setFilter] = useState<CaseQuery>({ which: "open", limit: 50 });
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filtering, startTransition] = useTransition();
  const latest = useRef(0);

  const rows = result?.rows ?? cases;
  const current = rows.find((row) => row.case_id === selected);
  const typeName = (type: number) => (CASE_TYPES[type - 1] ? copy.types[CASE_TYPES[type - 1]] : String(type));
  const name = (id: string) => byId.get(id)?.username ?? id;
  const memberIds = [...new Set([...byId.keys(), ...cases.map((c) => c.user_id), ...rows.map((c) => c.user_id)])];

  function apply(patch: Partial<CaseQuery>) {
    const next = { ...filter, ...patch };
    const request = ++latest.current;
    setFilter(next);
    setError(null);
    startTransition(async () => {
      const response = await fetchCasesAction(guildId, next);
      if (request !== latest.current) return;
      if (response.ok) {
        onMembers(response.data.users);
        setResult({ filter: next, rows: response.data.cases });
      } else {
        // The filters must keep describing the rows below them.
        setFilter(result?.filter ?? { which: "open", limit: 50 });
        setError(response.error);
      }
    });
  }

  return (
    <Section id="cases" title={copy.cases} description={copy.casesDescription}>
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
        <Field label={copy.show}>
          <Select
            options={FILTERS.map((which) => ({ value: which as string, label: copy.filters[which] }))}
            value={filter.which ?? "open"}
            onChange={(which) => apply({ which: (which ?? "open") as CaseQuery["which"] })}
          />
        </Field>
        <Field label={copy.type}>
          <Select
            options={[
              { value: 0, label: copy.allTypes },
              ...CASE_TYPES.map((type, i) => ({ value: i + 1, label: copy.types[type] })),
            ]}
            value={filter.type ?? 0}
            onChange={(type) => apply({ type: type || undefined })}
          />
        </Field>
        <Field label={common.member}>
          {/* A one-value MultiSelect, because it accepts a pasted ID. */}
          <MultiSelect
            max={1}
            allowCustomInput
            mobileChipsAbove={false}
            options={memberIds.map((id) => ({ value: id, label: name(id), content: <MemberChip id={id} member={byId.get(id)} /> }))}
            value={filter.user_id ? [filter.user_id] : []}
            onChange={([userId]) => apply({ user_id: userId })}
            renderChip={(id, onRemove) => <MemberChip id={id} member={byId.get(id)} onRemove={onRemove} />}
            placeholder={filter.user_id ? undefined : copy.anyMember}
          />
        </Field>
      </div>
      {error && <InlineNotice>{error}</InlineNotice>}
      {filtering ? (
        <TableSkeleton rows={4} cols={5} />
      ) : (
        <DataTable
          aria-label={copy.cases}
          rows={rows}
          rowKey={(row) => row.case_id}
          selectedKey={selected}
          onRowClick={(row) => setSelected(row.case_id)}
          empty={copy.noCases}
          columns={[
            { key: "id", header: "#", cell: (row) => <span title={row.case_id}>{shortId(row.case_id)}</span> },
            {
              key: "type",
              header: copy.type,
              cell: (row) => <span className={row.type === 4 ? "font-semibold text-primary" : ""}>{typeName(row.type)}</span>,
            },
            {
              key: "member",
              header: common.member,
              cell: (row) => <MemberChip id={row.user_id} member={byId.get(row.user_id)} />,
            },
            {
              key: "reason",
              header: copy.reason,
              cell: (row) => <span className="line-clamp-2 break-words">{row.reason || common.none}</span>,
            },
            { key: "date", header: copy.date, className: "whitespace-nowrap", cell: (row) => formatShortDate(row.created, lang) },
          ]}
        />
      )}
      {current && (
        <Card>
          <div>
            <h3 className="text-sm font-semibold break-words">
              {format(copy.caseTitle, { id: current.case_id, type: typeName(current.type) })}
            </h3>
            <p className="text-[0.6875rem] text-text-muted">
              {format(copy.moderatedBy, {
                member: name(current.user_id),
                moderator: name(current.moderator_id),
                date: formatShortDate(current.created, lang),
              })}
            </p>
          </div>
          <Field label={copy.reason}>
            <TextInput
              value={reasonEdits[current.case_id] ?? current.reason ?? ""}
              onChange={(reason) => onReason(current, reason)}
            />
          </Field>
        </Card>
      )}
    </Section>
  );
}

// Tickets

const ticketForm = (config: S["TicketConfig"]) => ({
  enabled: config.enabled ?? true,
  category_id: config.category_id ?? null,
  log_channel_id: config.log_channel_id ?? null,
  support_role_id: config.support_role_id ?? null,
  max_tickets: config.max_tickets ?? 1,
  dm_transcript: config.dm_transcript ?? true,
  topic_min_length: config.topic_min_length ?? 3,
  topic_max_length: config.topic_max_length ?? 100,
  description_min_length: config.description_min_length ?? 10,
  description_max_length: config.description_max_length ?? 1800,
});

function Tickets({
  draft,
  change,
  channels,
  roles,
  copy,
  common,
  children,
}: Props & {
  draft: ReturnType<typeof ticketForm>;
  change: (patch: Partial<ReturnType<typeof ticketForm>>) => void;
  children: React.ReactNode;
}) {
  // A saved ID that's gone still has to show, so it can be seen and cleared.
  const withSaved = <T extends { value: string; label: string }>(options: T[], id: string | null) =>
    id && !options.some((o) => o.value === id) ? [...options, { value: id, label: id }] : options;
  const categories = channels
    .filter((c) => c.type === "category")
    .map((c) => ({
      value: c.id,
      label: c.name,
      content: (
        <span className="inline-flex items-center gap-1.5">
          <FolderIcon className="size-3.5" />
          {c.name}
        </span>
      ),
    }));
  const textChannels = channels
    .filter((c) => c.type === "text" || c.type === "news")
    .map((c) => ({ value: c.id, label: `# ${c.name}` }));
  const roleOptions = roles.map((r) => ({ value: r.id, label: r.name, content: <RolePill role={r} /> }));

  return (
    <Section
      id="tickets"
      title={copy.tickets}
      description={copy.ticketsDescription}
      action={<Toggle aria-label={copy.tickets} checked={draft.enabled} onChange={(enabled) => change({ enabled })} />}
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Field label={copy.category}>
          <Select
            clearable
            options={withSaved(categories, draft.category_id)}
            value={draft.category_id}
            onChange={(category_id) => change({ category_id })}
          />
        </Field>
        <Field label={copy.logChannel}>
          <Select
            clearable
            options={withSaved(textChannels, draft.log_channel_id)}
            value={draft.log_channel_id}
            onChange={(log_channel_id) => change({ log_channel_id })}
            placeholder={common.selectChannel}
          />
        </Field>
        <Field label={copy.supportRole}>
          <Select
            clearable
            options={withSaved(roleOptions, draft.support_role_id)}
            value={draft.support_role_id}
            onChange={(support_role_id) => change({ support_role_id })}
            placeholder={common.selectRole}
          />
        </Field>
        <Field label={copy.maxOpen}>
          <NumberStepper min={0} value={draft.max_tickets} onChange={(n) => n !== null && change({ max_tickets: n })} />
        </Field>
        <Field label={copy.topicLength}>
          <LengthRange
            min={draft.topic_min_length}
            max={draft.topic_max_length}
            onMin={(topic_min_length) => change({ topic_min_length })}
            onMax={(topic_max_length) => change({ topic_max_length })}
            copy={copy}
          />
        </Field>
        <Field label={copy.descriptionLength}>
          <LengthRange
            min={draft.description_min_length}
            max={draft.description_max_length}
            onMin={(description_min_length) => change({ description_min_length })}
            onMax={(description_max_length) => change({ description_max_length })}
            copy={copy}
          />
        </Field>
      </div>
      <ToggleRow title={copy.transcript} checked={draft.dm_transcript} onChange={(dm_transcript) => change({ dm_transcript })} />
      {children}
    </Section>
  );
}

/** "5 – 100" in one box. The API rejects a minimum above the maximum. */
function LengthRange({
  min,
  max,
  onMin,
  onMax,
  copy,
}: {
  min: number;
  max: number;
  onMin: (value: number) => void;
  onMax: (value: number) => void;
  copy: Copy;
}) {
  const field = useField();
  return (
    <div className={`flex h-[2.375rem] items-center gap-1.5 px-3 ${fieldBox}`}>
      <LengthInput id={field?.id} label={copy.minLength} value={min} lowest={0} onChange={onMin} />
      <span className="text-text-muted">–</span>
      <LengthInput label={copy.maxLength} value={max} lowest={1} onChange={onMax} />
    </div>
  );
}

function LengthInput({
  id,
  label,
  value,
  lowest,
  onChange,
}: {
  id?: string;
  label: string;
  value: number;
  lowest: number;
  onChange: (value: number) => void;
}) {
  // What is being typed. `null` shows the value.
  const [text, setText] = useState<string | null>(null);
  const clamp = (n: number) => Math.min(4000, Math.max(lowest, n));
  const shown = text ?? String(value);
  return (
    <input
      id={id}
      aria-label={label}
      inputMode="numeric"
      value={shown}
      // As wide as the digits, so the dash stays next to them.
      style={{ width: `${Math.max(shown.length, 1) + 1}ch` }}
      onChange={(event) => {
        const digits = event.target.value.replace(/\D/g, "").slice(0, 4);
        setText(digits);
        if (digits && clamp(Number(digits)) === Number(digits)) onChange(Number(digits));
      }}
      onBlur={() => {
        if (text) onChange(clamp(Number(text)));
        setText(null);
      }}
      className="min-w-0 bg-transparent outline-none"
    />
  );
}
