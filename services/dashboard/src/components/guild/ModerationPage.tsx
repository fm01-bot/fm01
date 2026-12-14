"use client";

import { useRef, useState, useTransition } from "react";
import type { components } from "@fm01/api";
import {
  Button,
  Card,
  Checkbox,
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
  TagChip,
  TagInput,
  TextInput,
  Toggle,
  ToggleRow,
  UnsavedChangesBar,
  useDirtyState,
  useField,
  type UnsavedCopy,
} from "@/components/ui";
import {
  AUTOMOD_FEATURES,
  caseFlags,
  caseFromFlags,
  effectiveAction,
  MUTE_DURATION_OPTIONS,
  parseAutoModSettings,
  type AutoModAction,
  type AutoModFeature,
  type AutoModSettings,
} from "@/lib/automod";
import type { CaseQuery, FeatureUpdate } from "@/lib/api";
import type { MemberSummary } from "@/lib/dev-preview";
import { isEqual } from "@/lib/equal";
import {
  fetchCasesAction,
  saveAutoModAction,
  saveCaseRetentionAction,
  saveTicketConfigAction,
  updateCaseReasonAction,
} from "@/lib/guild-actions";
import { formatShortDate } from "@/lib/guilds";
import { format, type Dictionary } from "@/lib/i18n";

type S = components["schemas"];
type Copy = Dictionary["pages"]["moderation"];
type Common = Dictionary["common"];
type Members = Map<string, MemberSummary>;

type Props = {
  guildId: string;
  lang: string;
  title: string;
  cases: S["CaseRecord"][];
  retention: "keep" | "delete";
  automod: S["AutoModConfig"];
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
  const { copy, common, roles, tickets, tempRoles } = props;
  const members: Members = new Map(props.members.map((member) => [member.id, member]));
  const role = (id: string) => roles.find((r) => r.id === id) ?? { name: id };
  const memberChip = (id: string) => <MemberChip id={id} member={members.get(id)} />;

  return (
    <>
      <PageTitle>{props.title}</PageTitle>
      <Cases {...props} byId={members} />
      <Divider />
      <Retention {...props} />
      <Divider />
      <AutoMod {...props} byId={members} />
      <Divider />
      <Tickets {...props}>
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
      <Section title={copy.tempRoles} description={copy.tempRolesDescription}>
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
    </>
  );
}

// Cases

const CASE_TYPES = ["warn", "mute", "kick", "ban", "softban"] as const;
const FILTERS = ["open", "active", "expired", "all"] as const;

/** Case IDs are message IDs, too long for a table column. */
const shortId = (id: string) => (id.length > 8 ? `…${id.slice(-5)}` : id);

function Cases({ guildId, lang, cases, copy, common, byId }: Props & { byId: Members }) {
  const [filter, setFilter] = useState<CaseQuery>({ which: "open", limit: 50 });
  // `null` shows the server's rows, which refresh after every save.
  const [result, setResult] = useState<{ filter: CaseQuery; rows: S["CaseRecord"][] } | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [, startTransition] = useTransition();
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
      if (response.ok) setResult({ filter: next, rows: response.data });
      else {
        // The filters must keep describing the rows below them.
        setFilter(result?.filter ?? { which: "open", limit: 50 });
        setError(response.error);
      }
    });
  }

  return (
    <Section title={copy.cases} description={copy.casesDescription}>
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
            options={memberIds.map((id) => ({ value: id, label: name(id) }))}
            value={filter.user_id ? [filter.user_id] : []}
            onChange={([userId]) => apply({ user_id: userId })}
            renderChip={(id, onRemove) => <MemberChip id={id} member={byId.get(id)} onRemove={onRemove} />}
            placeholder={filter.user_id ? undefined : copy.anyMember}
          />
        </Field>
      </div>
      {error && <InlineNotice>{error}</InlineNotice>}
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
      {current && (
        <CaseDetail
          key={current.case_id}
          guildId={guildId}
          item={current}
          title={format(copy.caseTitle, { id: current.case_id, type: typeName(current.type) })}
          subtitle={format(copy.moderatedBy, {
            member: name(current.user_id),
            moderator: name(current.moderator_id),
            date: formatShortDate(current.created, lang),
          })}
          copy={copy}
          onSaved={(saved) =>
            setResult(
              (old) => old && { ...old, rows: old.rows.map((row) => (row.case_id === saved.case_id ? saved : row)) },
            )
          }
        />
      )}
    </Section>
  );
}

function CaseDetail({
  guildId,
  item,
  title,
  subtitle,
  copy,
  onSaved,
}: {
  guildId: string;
  item: S["CaseRecord"];
  title: string;
  subtitle: string;
  copy: Copy;
  onSaved: (saved: S["CaseRecord"]) => void;
}) {
  const [reason, setReason] = useState(item.reason ?? "");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function save() {
    setError(null);
    startTransition(async () => {
      const response = await updateCaseReasonAction(guildId, item.case_id, reason.trim());
      if (response.ok) onSaved(response.data);
      else setError(response.error);
    });
  }

  return (
    <Card>
      <div>
        <h3 className="text-sm font-semibold break-words">{title}</h3>
        <p className="text-[11px] text-text-muted">{subtitle}</p>
      </div>
      <Field label={copy.reason}>
        <TextInput value={reason} onChange={setReason} />
      </Field>
      <div>
        <Button onClick={save} disabled={pending || reason.trim() === (item.reason ?? "")}>
          {copy.saveReason}
        </Button>
      </div>
      {error && <InlineNotice>{error}</InlineNotice>}
    </Card>
  );
}

// Case retention

function Retention({ guildId, retention, copy }: Props) {
  const [value, setValue] = useState(retention);
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function save(next: "keep" | "delete") {
    const previous = value;
    setValue(next);
    setError(null);
    startTransition(async () => {
      const response = await saveCaseRetentionAction(guildId, next);
      if (response.ok) return;
      setValue(previous);
      setError(response.error);
    });
  }

  return (
    <Section title={copy.retention} description={copy.retentionDescription}>
      <Select
        aria-label={copy.retention}
        disabled={pending}
        options={[
          { value: "keep" as const, label: copy.keep },
          { value: "delete" as const, label: copy.remove },
        ]}
        value={value}
        onChange={(next) => next && next !== value && save(next)}
      />
      {error && <InlineNotice>{error}</InlineNotice>}
    </Section>
  );
}

// AutoMod

type AutoModForm = { enabled: boolean; settings: AutoModSettings };

const autoModForm = (config: S["AutoModConfig"]): AutoModForm => ({
  enabled: config.enabled ?? false,
  settings: parseAutoModSettings(config.settings),
});

/** Only the keys of `next` that differ from `saved`, or `null` if none does. */
function changed<T extends object>(saved: T, next: T, keys = Object.keys(next) as (keyof T)[]): Partial<T> | null {
  const diff = keys.filter((key) => !isEqual(saved[key], next[key]));
  return diff.length ? (Object.fromEntries(diff.map((key) => [key, next[key]])) as Partial<T>) : null;
}

function autoModOps(saved: AutoModForm, next: AutoModForm): Parameters<typeof saveAutoModAction>[1] {
  const features: Partial<Record<AutoModFeature, FeatureUpdate>> = {};
  const actions: Partial<S["AutoModActionsPatch"]>[] = [];
  for (const feature of AUTOMOD_FEATURES) {
    const rule = changed<object>(saved.settings.rules[feature], next.settings.rules[feature]);
    if (rule) features[feature] = rule as FeatureUpdate;
    const action = changed(effectiveAction(saved.settings, feature), effectiveAction(next.settings, feature));
    if (action) actions.push({ scope: feature, ...action });
  }
  const bypasses = changed(saved.settings.bypasses.global, next.settings.bypasses.global);
  return {
    enabled: saved.enabled === next.enabled ? undefined : next.enabled,
    features,
    actions,
    bypasses: bypasses ? [{ scope: "global", ...bypasses }] : [],
  };
}

const BYPASS_CHANNEL_TYPES = ["text", "news", "voice", "category"];

function AutoMod({ guildId, automod, channels, roles, copy, common, unsaved, byId }: Props & { byId: Members }) {
  const form = useDirtyState(autoModForm(automod));
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const { settings } = form.draft;
  const { global } = settings.bypasses;

  function update(recipe: (settings: AutoModSettings) => AutoModSettings) {
    form.setDraft((draft) => ({ ...draft, settings: recipe(draft.settings) }));
  }
  function setRule<F extends AutoModFeature>(feature: F, patch: Partial<AutoModSettings["rules"][F]>) {
    update((s) => ({ ...s, rules: { ...s.rules, [feature]: { ...s.rules[feature], ...patch } } }));
  }
  function setAction(feature: AutoModFeature, patch: Partial<AutoModAction>) {
    update((s) => ({
      ...s,
      actions: {
        ...s.actions,
        features: { ...s.actions.features, [feature]: { ...s.actions.features[feature], ...patch } },
      },
    }));
  }
  function setBypass(patch: Partial<typeof global>) {
    update((s) => ({ ...s, bypasses: { ...s.bypasses, global: { ...s.bypasses.global, ...patch } } }));
  }

  function save() {
    const sent = form.draft;
    setError(null);
    startTransition(async () => {
      const response = await saveAutoModAction(guildId, autoModOps(form.saved, sent));
      if (response.ok) form.markSaved(autoModForm(response.data), sent);
      else setError(response.error);
    });
  }

  function inputs(feature: AutoModFeature) {
    const { rules } = settings;
    switch (feature) {
      case "phrase":
        return (
          <TagInput
            aria-label={copy.features.phrase}
            value={rules.phrase.phrases}
            onChange={(phrases) => setRule("phrase", { phrases })}
            placeholder={copy.addPhrase}
            max={500}
          />
        );
      case "link":
      case "invite":
        return (
          <Field label={feature === "link" ? copy.allowedDomains : copy.allowedServers}>
            <TagInput
              value={rules[feature].allowlist}
              onChange={(allowlist) => setRule(feature, { allowlist })}
              placeholder={feature === "link" ? copy.addDomain : copy.addServer}
              max={500}
            />
          </Field>
        );
      case "spam":
        return (
          <div className="grid grid-cols-2 gap-2.5">
            <Field label={copy.maxMessages}>
              <NumberStepper
                min={2}
                max={100}
                value={rules.spam.max_messages}
                onChange={(n) => n !== null && setRule("spam", { max_messages: n })}
              />
            </Field>
            <Field label={copy.within}>
              <NumberStepper
                min={1}
                max={300}
                value={rules.spam.window_seconds}
                onChange={(n) => n !== null && setRule("spam", { window_seconds: n })}
              />
            </Field>
          </div>
        );
      case "mention":
      case "lines":
        return (
          <Field label={feature === "mention" ? copy.maxMentions : copy.maxLines}>
            <NumberStepper
              min={1}
              max={feature === "mention" ? 100 : 200}
              value={rules[feature].limit}
              onChange={(n) => n !== null && setRule(feature, { limit: n })}
            />
          </Field>
        );
    }
  }

  const categories = new Set(channels.filter((c) => c.type === "category").map((c) => c.id));
  const channelLabel = (id: string) => {
    const channel = channels.find((c) => c.id === id);
    if (!categories.has(id)) return <>{`# ${channel?.name ?? id}`}</>;
    return (
      <span className="inline-flex items-center gap-1.5">
        <FolderIcon className="size-3.5" />
        {channel?.name}
      </span>
    );
  };

  return (
    <Section
      title={copy.automod}
      description={copy.automodDescription}
      action={
        <Toggle
          aria-label={copy.automod}
          checked={form.draft.enabled}
          onChange={(enabled) => form.setDraft((draft) => ({ ...draft, enabled }))}
        />
      }
    >
      {AUTOMOD_FEATURES.map((feature) => {
        const action = effectiveAction(settings, feature);
        const { createCase, mute } = caseFlags(action.case);
        const durations: string[] = [...MUTE_DURATION_OPTIONS];
        if (!durations.includes(action.mute_duration)) durations.push(action.mute_duration);
        return (
          <Card key={feature}>
            <div className="flex items-center justify-between gap-3">
              <h3 className="text-sm font-semibold">{copy.features[feature]}</h3>
              <Toggle
                aria-label={copy.features[feature]}
                checked={settings.rules[feature].enabled}
                onChange={(enabled) => setRule(feature, { enabled })}
              />
            </div>
            {inputs(feature)}
            <div className="flex flex-wrap gap-x-4 gap-y-2">
              <Checkbox checked={action.delete} onChange={(value) => setAction(feature, { delete: value })}>
                {copy.deleteMessage}
              </Checkbox>
              <Checkbox checked={action.notify} onChange={(value) => setAction(feature, { notify: value })}>
                {copy.notifyMember}
              </Checkbox>
              <Checkbox
                checked={createCase}
                onChange={(value) => setAction(feature, { case: caseFromFlags(value, value && mute, effectiveAction(form.saved.settings, feature).case) })}
              >
                {copy.createCase}
              </Checkbox>
              <Checkbox
                checked={mute}
                onChange={(value) => setAction(feature, { case: caseFromFlags(createCase || value, value, effectiveAction(form.saved.settings, feature).case) })}
              >
                {copy.mute}
              </Checkbox>
            </div>
            {mute && (
              <Field label={copy.muteFor}>
                <Select
                  options={durations.map((d) => ({ value: d, label: (copy.durations as Record<string, string>)[d] ?? d }))}
                  value={action.mute_duration}
                  onChange={(value) => value && setAction(feature, { mute_duration: value })}
                />
              </Field>
            )}
          </Card>
        );
      })}

      <Card>
        <div>
          <h3 className="text-sm font-semibold">{copy.bypass}</h3>
          <p className="text-xs text-text-secondary">{copy.bypassDescription}</p>
        </div>
        <Field label={copy.channelsAndCategories}>
          <MultiSelect
            options={channels
              .filter((c) => BYPASS_CHANNEL_TYPES.includes(c.type))
              .map((c) => ({ value: c.id, label: c.name, content: channelLabel(c.id) }))}
            value={[...global.channels, ...global.categories]}
            onChange={(ids) => {
              // An ID whose channel is gone stays in the list it came from.
              const isCategory = (id: string) => categories.has(id) || global.categories.includes(id);
              setBypass({ channels: ids.filter((id) => !isCategory(id)), categories: ids.filter(isCategory) });
            }}
            renderChip={(id, onRemove) => (
              <TagChip name={channels.find((c) => c.id === id)?.name ?? id} onRemove={onRemove}>
                {channelLabel(id)}
              </TagChip>
            )}
            placeholder={common.addChannel}
          />
        </Field>
        <Field label={common.roles}>
          <MultiSelect
            options={roles.map((r) => ({ value: r.id, label: r.name, content: <RolePill role={r} /> }))}
            value={global.roles}
            onChange={(ids) => setBypass({ roles: ids })}
            renderChip={(id, onRemove) => <RolePill role={roles.find((r) => r.id === id) ?? { name: id }} onRemove={onRemove} />}
            placeholder={common.addRole}
          />
        </Field>
        <Field label={common.members}>
          <MultiSelect
            allowCustomInput
            options={[...byId.values()].map((m) => ({ value: m.id, label: m.username }))}
            value={global.users}
            onChange={(users) => setBypass({ users })}
            renderChip={(id, onRemove) => <MemberChip id={id} member={byId.get(id)} onRemove={onRemove} />}
            placeholder={common.addMember}
          />
        </Field>
      </Card>
      <div>
        <Button onClick={save} disabled={pending}>
          {pending ? unsaved.saving : copy.saveAutomod}
        </Button>
      </div>
      {error && <InlineNotice>{error}</InlineNotice>}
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

function Tickets({ guildId, ticketConfig, channels, roles, copy, common, unsaved, children }: Props & { children: React.ReactNode }) {
  const form = useDirtyState(ticketForm(ticketConfig));
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const { draft } = form;
  const change = (patch: Partial<typeof draft>) => form.setDraft((old) => ({ ...old, ...patch }));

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

  function save() {
    const sent = draft;
    setError(null);
    startTransition(async () => {
      // The API would turn tickets on for a new configuration that doesn't say.
      const response = await saveTicketConfigAction(guildId, { ...changed(form.saved, sent), enabled: sent.enabled });
      if (response.ok) form.markSaved(ticketForm(response.data), sent);
      else setError(response.error);
    });
  }

  return (
    <Section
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
      <UnsavedChangesBar
        dirty={form.isDirty}
        saving={pending}
        error={error}
        copy={unsaved}
        onReset={() => {
          form.reset();
          setError(null);
        }}
        onSave={save}
      />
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
    <div className={`flex h-[38px] items-center gap-1.5 px-3 ${fieldBox}`}>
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
