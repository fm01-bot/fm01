"use client";

import type { components } from "@fm01/api";
import {
  Card,
  Checkbox,
  Field,
  FolderIcon,
  MemberChip,
  MultiSelect,
  NumberStepper,
  RolePill,
  Section,
  Select,
  TagChip,
  TagInput,
  Toggle,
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
import type { FeatureUpdate } from "@/lib/api";
import type { MemberSummary } from "@/lib/dev-preview";
import { changed } from "@/lib/equal";
import type { AutoModOps } from "@/lib/guild-actions";
import type { Dictionary } from "@/lib/i18n";

type S = components["schemas"];
type Copy = Dictionary["pages"]["moderation"];

export type AutoModForm = {
  enabled: boolean;
  settings: AutoModSettings;
  actions: Record<AutoModFeature, AutoModAction>;
};

export const autoModForm = (config: S["AutoModConfig"]): AutoModForm => {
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

/** Lists compare as sets: their order means nothing. */
export const normalizeAutoMod = (form: AutoModForm) => ({
  enabled: form.enabled,
  rules: {
    ...form.settings.rules,
    phrase: { ...form.settings.rules.phrase, phrases: new Set(form.settings.rules.phrase.phrases) },
    link: { ...form.settings.rules.link, allowlist: new Set(form.settings.rules.link.allowlist) },
    invite: { ...form.settings.rules.invite, allowlist: new Set(form.settings.rules.invite.allowlist) },
  },
  bypasses: {
    channels: new Set(form.settings.bypasses.global.channels),
    categories: new Set(form.settings.bypasses.global.categories),
    roles: new Set(form.settings.bypasses.global.roles),
    users: new Set(form.settings.bypasses.global.users),
  },
  actions: form.actions,
});

export function autoModOps(saved: AutoModForm, next: AutoModForm): AutoModOps {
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

type Rules = AutoModSettings["rules"];
type SetRule = <F extends AutoModFeature>(feature: F, patch: Partial<Rules[F]>) => void;

/** One filter's own settings. */
function AutoModRuleInputs({ feature, rules, setRule, copy }: { feature: AutoModFeature; rules: Rules; setRule: SetRule; copy: Copy }) {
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

export function AutoMod({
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
            <AutoModRuleInputs feature={feature} rules={settings.rules} setRule={setRule} copy={copy} />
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
