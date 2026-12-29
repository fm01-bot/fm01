"use client";

import { useState } from "react";
import type { components } from "@fm01/api";
import {
  AddButton,
  DataTable,
  Divider,
  Field,
  InlineNotice,
  MemberChip,
  NumberStepper,
  PageTitle,
  RolePill,
  Section,
  Select,
  TemplateTextArea,
  Toggle,
  ToggleRow,
  UnsavedChangesBar,
  useAction,
  useDirtyState,
  useUiCopy,
  XIcon,
  type UnsavedCopy,
} from "@/components/ui";
import type { MemberSummary } from "@/lib/members";
import { channelOptions } from "@/components/guild/HomePage";
import { isEqual } from "@/lib/equal";
import { saveLevelingPageAction } from "@/lib/guild-actions";
import { formatNumber } from "@/lib/guilds";
import type { Dictionary } from "@/lib/i18n";
import { levelProgressFromTotalXp } from "@/lib/leveling";

type S = components["schemas"];
type Kind = "channel" | "role";
type Override = { kind: Kind; id: string; ignored: boolean; multiplier: number };
const keyOf = (o: Override) => `${o.kind}:${o.id}`;
const levelForm = (c: S["LevelConfig"]) => ({
  enabled: c.enabled ?? true,
  min_xp: c.min_xp ?? 0,
  max_xp: c.max_xp ?? 0,
  cooldown: c.cooldown ?? 0,
  multiplier: c.multiplier ?? 1,
  stack_roles: c.stack_roles ?? false,
  message_mode: c.message_mode ?? ("current" as const),
  message_channel_id: c.message_channel_id ?? null,
  levelup_message: c.levelup_message || null,
});

type Props = {
  guildId: string;
  title: string;
  copy: Dictionary["pages"]["levels"];
  common: Dictionary["common"];
  unsaved: UnsavedCopy;
  invalid: string;
  config: S["LevelConfig"];
  rewards: S["LevelReward"][];
  overrides: S["LevelOverrides"];
  leaderboard: S["MemberLevel"][];
  channels: S["GuildChannel"][];
  roles: S["GuildRole"][];
  members: MemberSummary[];
};

function RemoveRow({ name, onClick }: { name: string; onClick: () => void }) {
  const ui = useUiCopy();
  return (
    <button
      type="button"
      aria-label={ui.remove.replace("{name}", name)}
      onClick={onClick}
      className="text-text-muted hover:text-text"
    >
      <XIcon className="size-3.5" />
    </button>
  );
}

export default function LevelingPage(props: Props) {
  const { guildId, title, copy, common, unsaved, invalid, config, rewards, overrides, leaderboard, channels, roles, members } = props;
  const save = useAction();

  // An override can't be deleted, only reset to the default, which is hidden unless it was saved from here.
  const [kept, setKept] = useState<ReadonlySet<string>>(new Set());
  const serverOverrides = [
    ...(overrides.channels ?? []).map((o) => ({ ...o, kind: "channel" as Kind })),
    ...(overrides.roles ?? []).map((o) => ({ ...o, kind: "role" as Kind })),
  ]
    .map(({ kind, id, ignored = false, multiplier = 1 }): Override => ({ kind, id, ignored, multiplier }))
    .filter((o) => o.ignored || o.multiplier !== 1 || kept.has(keyOf(o)));

  const { draft, setDraft, saved, isDirty, reset, markSaved } = useDirtyState(
    { config: levelForm(config), rewards, overrides: serverOverrides },
    (value) => ({
      config: value.config,
      rewards: new Set(value.rewards.map((r) => `${r.level}:${r.role_id}`)),
      overrides: Object.fromEntries(value.overrides.map((o) => [keyOf(o), o])),
    }),
  );
  const levels = draft.config;
  const set = <K extends keyof S["LevelConfig"]>(key: K, value: S["LevelConfig"][K]) =>
    setDraft((d) => ({ ...d, config: { ...d.config, [key]: value } }));
  const number = (key: "min_xp" | "max_xp" | "cooldown" | "multiplier") => (value: number | null) => value !== null && set(key, value);
  const setOverride = (row: Override, patch: Partial<Override>) =>
    setDraft((d) => ({ ...d, overrides: d.overrides.map((o) => (keyOf(o) === keyOf(row) ? { ...o, ...patch } : o)) }));

  const [level, setLevel] = useState<number | null>(null);
  const [rewardRole, setRewardRole] = useState<string | null>(null);
  const [target, setTarget] = useState<string | null>(null);
  const [multiplier, setMultiplier] = useState<number | null>(null);

  const roleById = new Map(roles.map((role) => [role.id, role]));
  const channelById = new Map(channels.map((channel) => [channel.id, channel]));
  const sortedRoles = roles.filter((role) => role.id !== guildId).sort((a, b) => b.position - a.position);
  const sortedChannels = channels.filter((channel) => channel.type !== "category").sort((a, b) => a.position - b.position);
  const roleOption = (role: S["GuildRole"]) => ({ label: role.name, content: <RolePill role={role} /> });
  const rewardOptions = sortedRoles.filter((role) => !role.managed).map((role) => ({ value: role.id, ...roleOption(role) }));
  const messageChannels = channelOptions(channels, ["text", "news", "voice"]);

  const listed = new Set(draft.overrides.map(keyOf));
  const targetOptions = [
    ...sortedChannels.map((channel) => ({ value: `channel:${channel.id}`, label: `# ${channel.name}` })),
    ...sortedRoles.map((role) => ({ value: `role:${role.id}`, ...roleOption(role) })),
  ].filter((option) => !listed.has(option.value));

  const targetName = (kind: Kind, id: string) =>
    kind === "role" ? (roleById.get(id)?.name ?? id) : `# ${channelById.get(id)?.name ?? id}`;

  function addOverride() {
    if (!target) return;
    const [kind, id] = target.split(":") as [Kind, string];
    setDraft((d) => ({ ...d, overrides: [...d.overrides, { kind, id, ignored: false, multiplier: multiplier ?? 1 }] }));
    setTarget(null);
    setMultiplier(null);
  }

  const hasReward = draft.rewards.some((r) => r.level === (level ?? 0) && r.role_id === rewardRole);

  function addReward() {
    if (!rewardRole || hasReward) return;
    const reward = { level: level ?? 0, role_id: rewardRole };
    setDraft((d) => ({ ...d, rewards: [...d.rewards, reward].sort((a, b) => a.level - b.level) }));
    setLevel(null);
    setRewardRole(null);
  }

  const rangeError = (levels.min_xp ?? 0) > (levels.max_xp ?? 0) ? invalid : null;

  function savePage() {
    if (rangeError) {
      save.setError(rangeError);
      return;
    }
    const sent = draft;
    const changed = Object.fromEntries(
      (Object.keys(sent.config) as (keyof S["LevelConfig"])[])
        .filter((key) => sent.config[key] !== saved.config[key])
        .map((key) => [key, sent.config[key]]),
    ) as S["LevelConfigUpdate"];
    const missingFrom = (list: S["LevelReward"][]) => (reward: S["LevelReward"]) =>
      !list.some((other) => other.level === reward.level && other.role_id === reward.role_id);
    const savedByKey = new Map(saved.overrides.map((o) => [keyOf(o), o]));
    const sentKeys = new Set(sent.overrides.map(keyOf));
    save.run(
      () =>
        saveLevelingPageAction(guildId, {
          ...(Object.keys(changed).length > 0 && { config: changed }),
          deletedRewards: saved.rewards.filter(missingFrom(sent.rewards)).map((r) => ({ level: r.level, roleId: r.role_id })),
          addedRewards: sent.rewards.filter(missingFrom(saved.rewards)),
          overrides: [
            ...sent.overrides.filter((o) => !isEqual(o, savedByKey.get(keyOf(o)))),
            ...saved.overrides.filter((o) => !sentKeys.has(keyOf(o))).map((o) => ({ ...o, ignored: false, multiplier: 1 })),
          ].map(({ kind, id, ignored, multiplier }) => ({ kind, targetId: id, patch: { ignored, multiplier } })),
        }),
      () => {
        setKept(sentKeys);
        markSaved(sent, sent);
      },
    );
  }

  return (
    <>
      <PageTitle>{title}</PageTitle>

      <Section
        id="leveling"
        title={copy.leveling}
        description={copy.levelingDescription}
        action={<Toggle aria-label={copy.leveling} checked={levels.enabled ?? true} onChange={(value) => set("enabled", value)} />}
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label={copy.minXp}>
            <NumberStepper value={levels.min_xp ?? 0} onChange={number("min_xp")} min={0} max={100_000} />
          </Field>
          <Field label={copy.maxXp}>
            <NumberStepper value={levels.max_xp ?? 0} onChange={number("max_xp")} min={0} max={100_000} />
          </Field>
          <Field label={copy.cooldown}>
            <NumberStepper value={levels.cooldown ?? 0} onChange={number("cooldown")} min={0} max={86_400} />
          </Field>
          <Field label={copy.multiplier}>
            <NumberStepper value={levels.multiplier ?? 1} onChange={number("multiplier")} min={0} max={100} step={0.1} precision={2} trimZeros />
          </Field>
        </div>
        {rangeError && <InlineNotice>{rangeError}</InlineNotice>}
      </Section>

      <Divider />

      <Section id="level-up" title={copy.levelUp} description={copy.levelUpDescription}>
        <Field label={copy.sendTo}>
          <Select
            options={(["disabled", "current", "channel"] as const).map((mode) => ({ value: mode, label: copy.modes[mode] }))}
            value={levels.message_mode ?? "current"}
            onChange={(value) => value && set("message_mode", value)}
          />
        </Field>
        {levels.message_mode === "channel" && (
          <Field label={common.channel}>
            <Select
              options={messageChannels}
              value={levels.message_channel_id ?? null}
              onChange={(value) => set("message_channel_id", value)}
              placeholder={common.selectChannel}
              clearable
              searchable
            />
          </Field>
        )}
        <Field label={common.message}>
          <TemplateTextArea
            value={levels.levelup_message ?? ""}
            onChange={(value) => set("levelup_message", value || null)}
            maxLength={2000}
            placeholder={copy.messagePlaceholder}
            placeholders={copy.placeholderDescriptions}
          />
        </Field>
      </Section>

      <Divider />

      <Section id="rewards" title={copy.rewards} description={copy.rewardsDescription}>
        <DataTable
          aria-label={copy.rewards}
          rows={draft.rewards}
          rowKey={(row) => `${row.level}-${row.role_id}`}
          empty={copy.noRewards}
          columns={[
            { key: "level", header: copy.level, className: "w-16", cell: (row) => row.level },
            {
              key: "role",
              header: common.role,
              cell: (row) => <RolePill role={roleById.get(row.role_id) ?? { name: row.role_id }} />,
            },
            {
              key: "delete",
              header: <span className="sr-only">{common.delete}</span>,
              className: "w-10 text-right",
              cell: (row) => (
                <RemoveRow
                  name={roleById.get(row.role_id)?.name ?? row.role_id}
                  onClick={() =>
                    setDraft((d) => ({ ...d, rewards: d.rewards.filter((r) => r.level !== row.level || r.role_id !== row.role_id) }))
                  }
                />
              ),
            },
          ]}
        />
        <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-3">
          <Field label={copy.level}>
            <NumberStepper value={level} onChange={setLevel} min={0} nullable placeholder="0" />
          </Field>
          <Field label={common.role}>
            <Select options={rewardOptions} value={rewardRole} onChange={setRewardRole} placeholder={common.selectRole} searchable />
          </Field>
          <AddButton disabled={!rewardRole || hasReward} onClick={addReward} />
        </div>
        <ToggleRow
          title={copy.stackRoles}
          subtitle={copy.stackRolesDescription}
          checked={levels.stack_roles ?? false}
          onChange={(value) => set("stack_roles", value)}
        />
      </Section>

      <Divider />

      <Section id="overrides" title={copy.overrides} description={copy.overridesDescription}>
        <DataTable
          aria-label={copy.overrides}
          rows={draft.overrides}
          rowKey={keyOf}
          empty={copy.noOverrides}
          columns={[
            {
              key: "target",
              header: copy.target,
              cell: (row) =>
                row.kind === "role" ? <RolePill role={roleById.get(row.id) ?? { name: row.id }} /> : targetName(row.kind, row.id),
            },
            {
              key: "ignored",
              header: copy.ignored,
              className: "w-20",
              cell: (row) => (
                <Toggle
                  aria-label={`${copy.ignored}: ${targetName(row.kind, row.id)}`}
                  checked={row.ignored}
                  onChange={(ignored) => setOverride(row, { ignored })}
                />
              ),
            },
            {
              key: "multiplier",
              header: copy.overrideMultiplier,
              className: "w-36",
              cell: (row) =>
                row.ignored ? (
                  common.none
                ) : (
                  <div className="w-32">
                    <NumberStepper
                      aria-label={`${copy.overrideMultiplier}: ${targetName(row.kind, row.id)}`}
                      value={row.multiplier}
                      onChange={(value) => value !== null && setOverride(row, { multiplier: value })}
                      min={0}
                      max={100}
                      step={0.1}
                      precision={2} trimZeros
                    />
                  </div>
                ),
            },
            {
              key: "delete",
              header: <span className="sr-only">{common.delete}</span>,
              className: "w-10 text-right",
              cell: (row) => (
                <RemoveRow
                  name={targetName(row.kind, row.id)}
                  onClick={() => setDraft((d) => ({ ...d, overrides: d.overrides.filter((o) => keyOf(o) !== keyOf(row)) }))}
                />
              ),
            },
          ]}
        />
        <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-3">
          <Field label={copy.target}>
            <Select options={targetOptions} value={target} onChange={setTarget} placeholder={common.select} searchable />
          </Field>
          <Field label={copy.overrideMultiplier}>
            <NumberStepper value={multiplier} onChange={setMultiplier} min={0} max={100} step={0.1} precision={2} trimZeros nullable placeholder="1.0" />
          </Field>
          <AddButton disabled={!target} onClick={addOverride} />
        </div>
      </Section>

      <Divider />

      <Section id="leaderboard" title={copy.leaderboard} description={copy.leaderboardDescription}>
        <DataTable
          aria-label={copy.leaderboard}
          rows={leaderboard.map((entry, index) => ({
            ...entry,
            rank: entry.rank ?? index + 1,
            progress: levelProgressFromTotalXp(entry.xp ?? 0),
          }))}
          rowKey={(entry) => entry.user_id}
          empty={copy.noMembers}
          columns={[
            { key: "rank", header: "#", className: "w-10", cell: (entry) => entry.rank },
            {
              key: "member",
              header: common.member,
              cell: (entry) => <MemberChip id={entry.user_id} member={members.find((member) => member.id === entry.user_id)} />,
            },
            { key: "level", header: copy.level, cell: (entry) => entry.progress.level },
            {
              key: "xp",
              header: copy.xp,
              cell: (entry) => `${formatNumber(entry.progress.currentXp)} / ${formatNumber(entry.progress.neededXp)}`,
            },
            { key: "total", header: copy.total, cell: (entry) => formatNumber(entry.xp ?? 0) },
          ]}
        />
      </Section>

      <UnsavedChangesBar
        dirty={isDirty}
        saving={save.pending}
        error={rangeError ?? save.error}
        copy={unsaved}
        onReset={() => {
          reset();
          save.setError(null);
        }}
        onSave={savePage}
      />
    </>
  );
}
