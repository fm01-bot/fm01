"use client";

import { useState } from "react";
import type { components } from "@fm01/api";
import {
  Button,
  Card,
  Checkbox,
  Divider,
  Field,
  FolderIcon,
  MemberChip,
  MultiSelect,
  NumberStepper,
  PageTitle,
  RolePill,
  Section,
  Select,
  StatCard,
  TagChip,
  TagInput,
  TextInput,
  Toggle,
  UnsavedChangesBar,
  useAction,
  useDirtyState,
  useUiCopy,
  XIcon,
  type UnsavedCopy,
} from "@/components/ui";
import { useMembers } from "@/components/guild/useMembers";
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
import type { FeatureUpdate } from "@/lib/api";
import type { MemberSummary } from "@/lib/dev-preview";
import { isEqual } from "@/lib/equal";
import { saveProtectionPageAction } from "@/lib/guild-actions";
import { formatNumber } from "@/lib/guilds";
import type { Dictionary } from "@/lib/i18n";

type S = components["schemas"];
type Copy = Dictionary["pages"]["protection"];
type CaseTypeLabels = Dictionary["pages"]["moderation"]["types"];

type EscalationRule = {
  threshold: number;
  trigger_types: number[];
  window_seconds: number | null;
  action_type: number;
  action_duration_seconds: number | null;
  action_reason: string | null;
};

type EscalationDraft = { enabled: boolean; rules: EscalationRule[] };

const MAX_ESCALATION_RULES = 20;
const MAX_MUTE_SECONDS = 28 * 86_400;
const MAX_WINDOW_SECONDS = 365 * 86_400;

const normalizeRule = (rule: S["CaseEscalationRule"]): EscalationRule => ({
  threshold: rule.threshold,
  trigger_types: [...new Set(rule.trigger_types ?? [])].sort((a, b) => a - b),
  window_seconds: rule.window_seconds ?? null,
  action_type: rule.action_type,
  action_duration_seconds: rule.action_duration_seconds ?? null,
  action_reason: rule.action_reason?.trim() || null,
});

export default function ProtectionPage({
  guildId,
  title,
  copy,
  caseTypes,
  common,
  unsaved,
  genericError,
  defense,
  bearTrap,
  automod,
  escalation,
  channels,
  roles,
  members,
}: {
  guildId: string;
  title: string;
  copy: Copy;
  caseTypes: CaseTypeLabels;
  common: Dictionary["common"];
  unsaved: UnsavedCopy;
  genericError: string;
  defense: S["ServerDefenseConfig"];
  bearTrap: S["BearTrap"];
  automod: S["AutoModConfig"];
  escalation: S["CaseEscalationConfig"];
  channels: S["GuildChannel"][];
  roles: S["GuildRole"][];
  members: MemberSummary[];
}) {
  const form = useDirtyState(
    {
      defense: {
        verification: {
          enabled: false,
          mode: "code" as const,
          max_attempts: 3,
          channel_id: null,
          role_id: null,
          ...defense.verification,
        },
        antialt: { enabled: false, min_account_age_days: 7, ...defense.antialt },
        whitelist: { enabled: false, user_ids: [], ...defense.whitelist },
      },
      bearTrapChannelId: bearTrap.channel_id ?? null,
      automod: autoModForm(automod),
      escalation: {
        enabled: escalation.enabled ?? false,
        rules: (escalation.rules ?? []).map(normalizeRule),
      } satisfies EscalationDraft,
    },
    (draft) => ({
      bearTrapChannelId: draft.bearTrapChannelId,
      defense: {
        ...draft.defense,
        verification: {
          ...draft.defense.verification,
          channel_id: draft.defense.verification.channel_id ?? null,
          role_id: draft.defense.verification.role_id ?? null,
        },
        whitelist: { ...draft.defense.whitelist, user_ids: new Set(draft.defense.whitelist.user_ids) },
      },
      automod: {
        enabled: draft.automod.enabled,
        rules: {
          ...draft.automod.settings.rules,
          phrase: { ...draft.automod.settings.rules.phrase, phrases: new Set(draft.automod.settings.rules.phrase.phrases) },
          link: { ...draft.automod.settings.rules.link, allowlist: new Set(draft.automod.settings.rules.link.allowlist) },
          invite: { ...draft.automod.settings.rules.invite, allowlist: new Set(draft.automod.settings.rules.invite.allowlist) },
        },
        bypasses: {
          channels: new Set(draft.automod.settings.bypasses.global.channels),
          categories: new Set(draft.automod.settings.bypasses.global.categories),
          roles: new Set(draft.automod.settings.bypasses.global.roles),
          users: new Set(draft.automod.settings.bypasses.global.users),
        },
        actions: draft.automod.actions,
      },
      escalation: {
        enabled: draft.escalation.enabled,
        rules: draft.escalation.rules.map(normalizeRule),
      },
    }),
  );
  const { pending, error, clearError, run } = useAction(genericError);
  const resolved = useMembers(members);
  const { verification, antialt, whitelist } = form.draft.defense;

  type Sections = typeof form.draft.defense;
  function set<K extends keyof Sections>(section: K, patch: Partial<Sections[K]>) {
    form.setDraft((draft) => ({
      ...draft,
      defense: { ...draft.defense, [section]: { ...draft.defense[section], ...patch } },
    }));
  }

  function save() {
    const sent = form.draft;
    const { saved } = form;
    const normalizedEscalation = {
      enabled: sent.escalation.enabled,
      rules: sent.escalation.rules.map(normalizeRule),
    };
    const savedEscalation = {
      enabled: saved.escalation.enabled,
      rules: saved.escalation.rules.map(normalizeRule),
    };
    run(
      () =>
        saveProtectionPageAction(guildId, {
          ...(!isEqual(sent.defense, saved.defense) && { defense: sent.defense }),
          ...(sent.bearTrapChannelId !== saved.bearTrapChannelId && { bearTrapChannelId: sent.bearTrapChannelId }),
          ...(!isEqual(sent.automod, saved.automod) && { automod: autoModOps(saved.automod, sent.automod) }),
          ...(!isEqual(normalizedEscalation, savedEscalation) && { escalation: normalizedEscalation }),
        }),
      (data) => form.markSaved({ ...sent, automod: data.automod ? autoModForm(data.automod) : sent.automod }, sent),
    );
  }

  const textChannels = channels
    .filter((channel) => channel.type === "text")
    .map((channel) => ({ value: channel.id, label: `# ${channel.name}` }));
  // The guild ID is `@everyone`'s role ID.
  const assignable = roles
    .filter((role) => role.id !== guildId && !role.managed)
    .sort((a, b) => b.position - a.position)
    .map((role) => ({ value: role.id, label: role.name, content: <RolePill role={role} /> }));

  return (
    <>
      <PageTitle>{title}</PageTitle>
      <Section
        id="verification"
        title={copy.verification}
        description={copy.verificationDescription}
        action={
          <Toggle aria-label={copy.verification} checked={verification.enabled} onChange={(enabled) => set("verification", { enabled })} />
        }
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label={common.channel}>
            <Select
              options={textChannels}
              value={verification.channel_id ?? null}
              onChange={(channel_id) => set("verification", { channel_id })}
              placeholder={common.selectChannel}
              clearable
              searchable
            />
          </Field>
          <Field label={copy.verifiedRole}>
            <Select
              options={assignable}
              value={verification.role_id ?? null}
              onChange={(role_id) => set("verification", { role_id })}
              placeholder={common.selectRole}
              clearable
              searchable
            />
          </Field>
          <Field label={copy.type}>
            <Select
              options={(["code", "image", "audio"] as const).map((value) => ({ value, label: copy.modes[value] }))}
              value={verification.mode}
              onChange={(mode) => mode && set("verification", { mode })}
            />
          </Field>
          <Field label={copy.attempts}>
            <NumberStepper
              value={verification.max_attempts}
              onChange={(max_attempts) => max_attempts !== null && set("verification", { max_attempts })}
              min={1}
              max={10}
            />
          </Field>
        </div>
      </Section>
      <Divider />
      <Section
        id="anti-alt"
        title={copy.antiAlt}
        description={copy.antiAltDescription}
        action={<Toggle aria-label={copy.antiAlt} checked={antialt.enabled} onChange={(enabled) => set("antialt", { enabled })} />}
      >
        <Field label={copy.minAge}>
          <NumberStepper
            value={antialt.min_account_age_days}
            onChange={(days) => days !== null && set("antialt", { min_account_age_days: days })}
            min={1}
            max={3650}
          />
        </Field>
      </Section>
      <Divider />
      <Section
        id="whitelist"
        title={copy.whitelist}
        description={copy.whitelistDescription}
        action={<Toggle aria-label={copy.whitelist} checked={whitelist.enabled} onChange={(enabled) => set("whitelist", { enabled })} />}
      >
        <MultiSelect
          aria-label={copy.whitelist}
          options={[...resolved.byId.values()].map((member) => ({
            value: member.id,
            label: member.username,
            content: <MemberChip id={member.id} member={member} />,
          }))}
          value={whitelist.user_ids}
          onChange={(user_ids) => {
            set("whitelist", { user_ids });
            void resolved.resolve(user_ids);
          }}
          renderChip={(id, onRemove) => <MemberChip id={id} member={resolved.byId.get(id)} onRemove={onRemove} />}
          placeholder={common.addMember}
          allowCustomInput
          mobileChipsAbove
          max={1000}
        />
      </Section>
      <Divider />
      <AutoMod
        draft={form.draft.automod}
        saved={form.saved.automod}
        onChange={(recipe) => form.setDraft((draft) => ({ ...draft, automod: recipe(draft.automod) }))}
        channels={channels}
        roles={roles.filter((role) => role.id !== guildId)}
        copy={copy}
        common={common}
        byId={resolved.byId}
        onResolveUsers={resolved.resolve}
      />
      <Divider />
      <CaseEscalation
        draft={form.draft.escalation}
        onChange={(escalation) => form.setDraft((draft) => ({ ...draft, escalation }))}
        copy={copy}
        caseTypes={caseTypes}
      />
      <Divider />
      <Section id="bear-trap" title={copy.bearTrap} description={copy.bearTrapDescription}>
        <Field label={common.channel}>
          <Select
            options={textChannels}
            value={form.draft.bearTrapChannelId}
            onChange={(bearTrapChannelId) => form.setDraft((draft) => ({ ...draft, bearTrapChannelId }))}
            placeholder={common.selectChannel}
            clearable
            searchable
          />
        </Field>
        <StatCard label={copy.caught} value={formatNumber(bearTrap.kicks)} />
      </Section>
      <UnsavedChangesBar
        dirty={form.isDirty}
        saving={pending}
        error={error}
        copy={unsaved}
        onReset={() => {
          form.reset();
          clearError();
        }}
        onSave={save}
      />
    </>
  );
}

// AutoMod

type AutoModForm = {
  enabled: boolean;
  settings: AutoModSettings;
  actions: Record<AutoModFeature, AutoModAction>;
};

const autoModForm = (config: S["AutoModConfig"]): AutoModForm => {
  const settings = parseAutoModSettings(config.settings);
  return {
    enabled: config.enabled ?? false,
    settings,
    actions: Object.fromEntries(AUTOMOD_FEATURES.map((feature) => [feature, effectiveAction(settings, feature)])) as Record<
      AutoModFeature,
      AutoModAction
    >,
  };
};

/** Only the keys of `next` that differ from `saved`, or `null` if none does. */
function changed<T extends object>(saved: T, next: T, keys = Object.keys(next) as (keyof T)[]): Partial<T> | null {
  const diff = keys.filter((key) => !isEqual(saved[key], next[key]));
  return diff.length ? (Object.fromEntries(diff.map((key) => [key, next[key]])) as Partial<T>) : null;
}

function autoModOps(saved: AutoModForm, next: AutoModForm): NonNullable<Parameters<typeof saveProtectionPageAction>[1]["automod"]> {
  const features: Partial<Record<AutoModFeature, FeatureUpdate>> = {};
  const actions: Partial<S["AutoModActionsPatch"]>[] = [];
  for (const feature of AUTOMOD_FEATURES) {
    const rule = changed<object>(saved.settings.rules[feature], next.settings.rules[feature]);
    if (rule) features[feature] = rule as FeatureUpdate;
    const action = changed(saved.actions[feature], next.actions[feature]);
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

function AutoMod({
  draft,
  saved,
  onChange,
  channels,
  roles,
  copy,
  common,
  byId,
  onResolveUsers,
}: {
  draft: AutoModForm;
  saved: AutoModForm;
  onChange: (recipe: (draft: AutoModForm) => AutoModForm) => void;
  channels: S["GuildChannel"][];
  roles: S["GuildRole"][];
  copy: Copy;
  common: Dictionary["common"];
  byId: Map<string, MemberSummary>;
  onResolveUsers: (ids: string[]) => Promise<void>;
}) {
  const { settings } = draft;
  const { global } = settings.bypasses;

  function update(recipe: (settings: AutoModSettings) => AutoModSettings) {
    onChange((old) => ({ ...old, settings: recipe(old.settings) }));
  }
  function setRule<F extends AutoModFeature>(feature: F, patch: Partial<AutoModSettings["rules"][F]>) {
    update((s) => ({ ...s, rules: { ...s.rules, [feature]: { ...s.rules[feature], ...patch } } }));
  }
  function setAction(feature: AutoModFeature, patch: Partial<AutoModAction>) {
    onChange((old) => ({
      ...old,
      actions: { ...old.actions, [feature]: { ...old.actions[feature], ...patch } },
    }));
  }
  function setBypass(patch: Partial<typeof global>) {
    update((s) => ({ ...s, bypasses: { ...s.bypasses, global: { ...s.bypasses.global, ...patch } } }));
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
      id="automod"
      title={copy.automod}
      description={copy.automodDescription}
      action={
        <Toggle
          aria-label={copy.automod}
          checked={draft.enabled}
          onChange={(enabled) => onChange((old) => ({ ...old, enabled }))}
        />
      }
    >
      {AUTOMOD_FEATURES.map((feature) => {
        const action = draft.actions[feature];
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
                onChange={(value) => setAction(feature, { case: caseFromFlags(value, value && mute, saved.actions[feature].case) })}
              >
                {copy.createCase}
              </Checkbox>
              <Checkbox
                checked={mute}
                onChange={(value) => setAction(feature, { case: caseFromFlags(createCase || value, value, saved.actions[feature].case) })}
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
            options={[...byId.values()].map((m) => ({
              value: m.id,
              label: m.username,
              content: <MemberChip id={m.id} member={m} />,
            }))}
            value={global.users}
            onChange={(users) => {
              setBypass({ users });
              void onResolveUsers(users);
            }}
            renderChip={(id, onRemove) => <MemberChip id={id} member={byId.get(id)} onRemove={onRemove} />}
            placeholder={common.addMember}
          />
        </Field>
      </Card>
    </Section>
  );
}

// Case escalation

const CASE_TYPE_OPTIONS = [
  { value: 1, key: "warn" },
  { value: 2, key: "mute" },
  { value: 3, key: "kick" },
  { value: 4, key: "ban" },
  { value: 5, key: "softban" },
] as const;

type DurationUnit = keyof Copy["units"];

const UNIT_SECONDS: Record<DurationUnit, number> = {
  minutes: 60,
  hours: 3_600,
  days: 86_400,
  weeks: 604_800,
};

const WINDOW_UNITS: readonly DurationUnit[] = ["minutes", "hours", "days", "weeks"];
const MUTE_UNITS: readonly DurationUnit[] = ["minutes", "hours", "days"];

function pickUnit(seconds: number | null, units: readonly DurationUnit[], fallback: DurationUnit): DurationUnit {
  if (seconds === null) return fallback;
  for (let i = units.length - 1; i >= 0; i--) {
    if (seconds % UNIT_SECONDS[units[i]] === 0) return units[i];
  }
  return "minutes";
}

function DurationInput({
  seconds,
  onChange,
  units,
  maxSeconds,
  nullable,
  placeholder,
  defaultUnit,
  labels,
}: {
  seconds: number | null;
  onChange: (next: number | null) => void;
  units: readonly DurationUnit[];
  maxSeconds: number;
  nullable: boolean;
  placeholder?: string;
  defaultUnit: DurationUnit;
  labels: Copy["units"];
}) {
  const [unit, setUnit] = useState<DurationUnit>(() => pickUnit(seconds, units, defaultUnit));
  const preferred = units.includes(unit) ? unit : defaultUnit;
  const effectiveUnit =
    seconds !== null && seconds % UNIT_SECONDS[preferred] !== 0 ? pickUnit(seconds, units, defaultUnit) : preferred;
  const unitSec = UNIT_SECONDS[effectiveUnit];
  const maxAmount = Math.max(1, Math.floor(maxSeconds / unitSec));
  const amount = seconds === null ? null : Math.max(1, Math.round(seconds / unitSec));

  return (
    <div className="grid grid-cols-[1fr_7.5rem] gap-2">
      <NumberStepper
        min={1}
        max={maxAmount}
        nullable={nullable}
        placeholder={placeholder}
        value={amount}
        onChange={(next) => {
          if (next === null) onChange(nullable ? null : unitSec);
          else onChange(Math.min(maxSeconds, next * unitSec));
        }}
      />
      <Select
        options={units.map((u) => ({ value: u, label: labels[u] }))}
        value={effectiveUnit}
        onChange={(nextUnit) => {
          if (!nextUnit) return;
          setUnit(nextUnit);
          if (amount !== null) {
            const nextSec = UNIT_SECONDS[nextUnit];
            const clamped = Math.min(Math.floor(maxSeconds / nextSec), amount);
            onChange(Math.max(1, clamped) * nextSec);
          }
        }}
      />
    </div>
  );
}

const DEFAULT_ESCALATION_RULE: EscalationRule = {
  threshold: 3,
  trigger_types: [1],
  window_seconds: 86_400,
  action_type: 2,
  action_duration_seconds: 3_600,
  action_reason: null,
};

function CaseEscalation({
  draft,
  onChange,
  copy,
  caseTypes,
}: {
  draft: EscalationDraft;
  onChange: (next: EscalationDraft) => void;
  copy: Copy;
  caseTypes: CaseTypeLabels;
}) {
  const ui = useUiCopy();
  const typeOptions = CASE_TYPE_OPTIONS.map((item) => ({ value: item.value as number, label: caseTypes[item.key] }));

  function updateRule(index: number, patch: Partial<EscalationRule>) {
    onChange({
      ...draft,
      rules: draft.rules.map((rule, i) => (i === index ? { ...rule, ...patch } : rule)),
    });
  }

  function changeActionType(index: number, actionType: number) {
    const current = draft.rules[index];
    let duration = current.action_duration_seconds;
    if (actionType === 2) {
      duration = duration === null ? 3_600 : Math.min(MAX_MUTE_SECONDS, duration);
    } else if (actionType === 3 || actionType === 5) {
      duration = null;
    }
    updateRule(index, { action_type: actionType, action_duration_seconds: duration });
  }

  return (
    <Section
      id="case-escalation"
      title={copy.caseEscalation}
      description={copy.caseEscalationDescription}
      action={
        <Toggle
          aria-label={copy.caseEscalation}
          checked={draft.enabled}
          onChange={(enabled) => onChange({ ...draft, enabled })}
        />
      }
    >
      {draft.rules.length === 0 && <p className="text-sm text-text-muted">{copy.escalationNoRules}</p>}
      {draft.rules.map((rule, index) => {
        const title = copy.escalationRuleTitle.replace("{number}", String(index + 1));
        const hasDuration = rule.action_type === 1 || rule.action_type === 2 || rule.action_type === 4;
        const isMute = rule.action_type === 2;
        return (
          <Card key={index}>
            <div className="flex items-center justify-between gap-3">
              <h3 className="text-sm font-semibold">{title}</h3>
              <button
                type="button"
                aria-label={ui.remove.replace("{name}", title)}
                onClick={() => onChange({ ...draft, rules: draft.rules.filter((_, i) => i !== index) })}
                className="text-text-muted hover:text-text"
              >
                <XIcon />
              </button>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label={copy.escalationThreshold}>
                <NumberStepper
                  min={1}
                  max={100}
                  value={rule.threshold}
                  onChange={(n) => n !== null && updateRule(index, { threshold: n })}
                />
              </Field>
              <Field label={copy.escalationWindow}>
                <DurationInput
                  seconds={rule.window_seconds}
                  onChange={(window_seconds) => updateRule(index, { window_seconds })}
                  units={WINDOW_UNITS}
                  maxSeconds={MAX_WINDOW_SECONDS}
                  nullable
                  placeholder={copy.escalationAnyTime}
                  defaultUnit="hours"
                  labels={copy.units}
                />
              </Field>
            </div>
            <Field label={copy.escalationTriggerTypes}>
              <MultiSelect
                options={typeOptions}
                value={rule.trigger_types}
                onChange={(trigger_types) => updateRule(index, { trigger_types })}
                placeholder={copy.escalationAnyType}
              />
            </Field>
            <div className={`grid grid-cols-1 gap-3 ${hasDuration ? "sm:grid-cols-2" : ""}`}>
              <Field label={copy.escalationAction}>
                <Select
                  options={typeOptions}
                  value={rule.action_type}
                  onChange={(value) => value !== null && changeActionType(index, value)}
                />
              </Field>
              {hasDuration && (
                <Field label={copy.escalationDuration}>
                  <DurationInput
                    key={`${index}-${rule.action_type}`}
                    seconds={rule.action_duration_seconds}
                    onChange={(action_duration_seconds) => updateRule(index, { action_duration_seconds })}
                    units={isMute ? MUTE_UNITS : WINDOW_UNITS}
                    maxSeconds={isMute ? MAX_MUTE_SECONDS : MAX_WINDOW_SECONDS}
                    nullable={!isMute}
                    placeholder={rule.action_type === 4 ? copy.escalationPermanent : copy.escalationNoExpiry}
                    defaultUnit={isMute ? "hours" : "days"}
                    labels={copy.units}
                  />
                </Field>
              )}
            </div>
            <Field label={copy.escalationReason}>
              <TextInput
                value={rule.action_reason ?? ""}
                onChange={(value) => updateRule(index, { action_reason: value || null })}
                maxLength={500}
                placeholder={copy.escalationReasonPlaceholder}
              />
            </Field>
          </Card>
        );
      })}
      {draft.rules.length < MAX_ESCALATION_RULES && (
        <Button
          variant="outline"
          size="sm"
          className="self-start"
          onClick={() => onChange({ ...draft, rules: [...draft.rules, { ...DEFAULT_ESCALATION_RULE }] })}
        >
          {copy.escalationAddRule}
        </Button>
      )}
    </Section>
  );
}
