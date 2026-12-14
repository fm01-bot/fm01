"use client";

import { useState, useTransition } from "react";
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
  TextArea,
  Toggle,
  ToggleRow,
  UnsavedChangesBar,
  useDirtyState,
  useUiCopy,
  XIcon,
  type UnsavedCopy,
} from "@/components/ui";
import type { MemberSummary } from "@/lib/dev-preview";
import { addLevelRewardAction, deleteLevelRewardAction, saveLevelConfigAction, setLevelOverrideAction, type ActionResult } from "@/lib/guild-actions";
import { formatNumber } from "@/lib/guilds";
import type { Dictionary } from "@/lib/i18n";
import { levelProgressFromTotalXp } from "@/lib/leveling";

type S = components["schemas"];
type Kind = "channel" | "role";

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

function useAction() {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  function run<T>(action: () => Promise<ActionResult<T>>, onSuccess?: (data: T) => void) {
    start(async () => {
      const result = await action();
      setError(result.ok ? null : result.error);
      if (result.ok) onSuccess?.(result.data);
    });
  }
  return { pending, error, setError, run };
}

function RemoveRow({ name, disabled, onClick }: { name: string; disabled: boolean; onClick: () => void }) {
  const ui = useUiCopy();
  return (
    <button
      type="button"
      aria-label={ui.remove.replace("{name}", name)}
      disabled={disabled}
      onClick={onClick}
      className="text-text-muted hover:text-text disabled:opacity-50"
    >
      <XIcon className="size-3.5" />
    </button>
  );
}

export default function LevelingPage(props: Props) {
  const { guildId, title, copy, common, unsaved, invalid, config, rewards, overrides, leaderboard, channels, roles, members } = props;
  const save = useAction();
  const reward = useAction();
  const override = useAction();

  const { draft, setDraft, saved, isDirty, reset, markSaved } = useDirtyState(config);
  const set = <K extends keyof S["LevelConfig"]>(key: K, value: S["LevelConfig"][K]) => setDraft((d) => ({ ...d, [key]: value }));
  const number = (key: "min_xp" | "max_xp" | "cooldown" | "multiplier") => (value: number | null) => value !== null && set(key, value);

  const [level, setLevel] = useState<number | null>(null);
  const [rewardRole, setRewardRole] = useState<string | null>(null);
  const [target, setTarget] = useState<string | null>(null);
  const [multiplier, setMultiplier] = useState<number | null>(null);
  // An override can't be deleted, only reset to the default, which is hidden unless it was touched here.
  const [kept, setKept] = useState<ReadonlySet<string>>(new Set());

  const roleById = new Map(roles.map((role) => [role.id, role]));
  const channelById = new Map(channels.map((channel) => [channel.id, channel]));
  const sortedRoles = roles.filter((role) => role.id !== guildId).sort((a, b) => b.position - a.position);
  const sortedChannels = channels.filter((channel) => channel.type !== "category").sort((a, b) => a.position - b.position);
  const roleOption = (role: S["GuildRole"]) => ({ label: role.name, content: <RolePill role={role} /> });
  const rewardOptions = sortedRoles.filter((role) => !role.managed).map((role) => ({ value: role.id, ...roleOption(role) }));
  const textChannelOptions = sortedChannels
    .filter((channel) => channel.type === "text" || channel.type === "news")
    .map((channel) => ({ value: channel.id, label: `# ${channel.name}` }));

  const rows = [
    ...(overrides.channels ?? []).map((o) => ({ ...o, kind: "channel" as Kind, key: `channel:${o.id}` })),
    ...(overrides.roles ?? []).map((o) => ({ ...o, kind: "role" as Kind, key: `role:${o.id}` })),
  ].filter((o) => o.ignored || o.multiplier !== 1 || kept.has(o.key));
  const listed = new Set(rows.map((row) => row.key));
  const targetOptions = [
    ...sortedChannels.map((channel) => ({ value: `channel:${channel.id}`, label: `# ${channel.name}` })),
    ...sortedRoles.map((role) => ({ value: `role:${role.id}`, ...roleOption(role) })),
  ].filter((option) => !listed.has(option.value));

  const targetName = (kind: Kind, id: string) =>
    kind === "role" ? (roleById.get(id)?.name ?? id) : `# ${channelById.get(id)?.name ?? id}`;
  const keep = (key: string, on: boolean) =>
    setKept((current) => {
      const next = new Set(current);
      if (on) next.add(key);
      else next.delete(key);
      return next;
    });
  function setOverride(kind: Kind, id: string, patch: S["LevelOverrideUpdate"], onSuccess?: () => void) {
    override.run(() => setLevelOverrideAction(guildId, kind, id, patch), onSuccess);
  }

  function addOverride() {
    if (!target) return;
    const [kind, id] = target.split(":") as [Kind, string];
    setOverride(kind, id, { ignored: false, multiplier: multiplier ?? 1 }, () => {
      keep(target, true);
      setTarget(null);
      setMultiplier(null);
    });
  }

  function addReward() {
    if (!rewardRole) return;
    reward.run(
      () => addLevelRewardAction(guildId, { level: level ?? 0, role_id: rewardRole }),
      () => {
        setLevel(null);
        setRewardRole(null);
      },
    );
  }

  const rangeError = (draft.min_xp ?? 0) > (draft.max_xp ?? 0) ? invalid : null;

  function saveConfig() {
    if (rangeError) return;
    const changed = Object.fromEntries(
      (Object.keys(draft) as (keyof S["LevelConfig"])[]).filter((key) => draft[key] !== saved[key]).map((key) => [key, draft[key]]),
    ) as S["LevelConfigUpdate"];
    save.run(
      () => saveLevelConfigAction(guildId, changed),
      (next) => markSaved(next, draft),
    );
  }

  return (
    <>
      <PageTitle>{title}</PageTitle>

      <Section
        title={copy.leveling}
        description={copy.levelingDescription}
        action={<Toggle aria-label={copy.leveling} checked={draft.enabled ?? true} onChange={(value) => set("enabled", value)} />}
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label={copy.minXp}>
            <NumberStepper value={draft.min_xp ?? 0} onChange={number("min_xp")} min={0} max={100_000} />
          </Field>
          <Field label={copy.maxXp}>
            <NumberStepper value={draft.max_xp ?? 0} onChange={number("max_xp")} min={0} max={100_000} />
          </Field>
          <Field label={copy.cooldown}>
            <NumberStepper value={draft.cooldown ?? 0} onChange={number("cooldown")} min={0} max={86_400} />
          </Field>
          <Field label={copy.multiplier}>
            <NumberStepper value={draft.multiplier ?? 1} onChange={number("multiplier")} min={0} max={100} step={0.1} precision={1} />
          </Field>
        </div>
        {rangeError && <InlineNotice>{rangeError}</InlineNotice>}
        <ToggleRow
          title={copy.stackRoles}
          subtitle={copy.stackRolesDescription}
          checked={draft.stack_roles ?? false}
          onChange={(value) => set("stack_roles", value)}
        />
      </Section>

      <Divider />

      <Section title={copy.levelUp} description={copy.levelUpDescription}>
        <Field label={copy.sendTo} hint={copy.sendToHint}>
          <Select
            options={(["disabled", "current", "channel"] as const).map((mode) => ({ value: mode, label: copy.modes[mode] }))}
            value={draft.message_mode ?? "current"}
            onChange={(value) => value && set("message_mode", value)}
          />
        </Field>
        {draft.message_mode === "channel" && (
          <Field label={common.channel}>
            <Select
              options={textChannelOptions}
              value={draft.message_channel_id ?? null}
              onChange={(value) => set("message_channel_id", value)}
              placeholder={common.selectChannel}
              clearable
              searchable
            />
          </Field>
        )}
        <Field label={common.message}>
          <TextArea
            value={draft.levelup_message ?? ""}
            onChange={(value) => set("levelup_message", value || null)}
            maxLength={2000}
            placeholder={copy.messagePlaceholder}
          />
        </Field>
      </Section>

      <Divider />

      <Section title={copy.rewards} description={copy.rewardsDescription}>
        <DataTable
          aria-label={copy.rewards}
          rows={rewards}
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
                  disabled={reward.pending}
                  onClick={() => reward.run(() => deleteLevelRewardAction(guildId, row.level, row.role_id))}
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
          <AddButton disabled={reward.pending || !rewardRole} onClick={addReward} />
        </div>
        {reward.error && <InlineNotice>{reward.error}</InlineNotice>}
      </Section>

      <Divider />

      <Section title={copy.overrides} description={copy.overridesDescription}>
        <DataTable
          aria-label={copy.overrides}
          rows={rows}
          rowKey={(row) => row.key}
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
                  checked={row.ignored ?? false}
                  disabled={override.pending}
                  onChange={(ignored) => {
                    keep(row.key, true);
                    setOverride(row.kind, row.id, { ignored });
                  }}
                />
              ),
            },
            {
              key: "multiplier",
              header: copy.overrideMultiplier,
              className: "w-20",
              cell: (row) => (row.ignored ? common.none : `${(row.multiplier ?? 1).toFixed(1)}×`),
            },
            {
              key: "delete",
              header: <span className="sr-only">{common.delete}</span>,
              className: "w-10 text-right",
              cell: (row) => (
                <RemoveRow
                  name={targetName(row.kind, row.id)}
                  disabled={override.pending}
                  onClick={() => setOverride(row.kind, row.id, { ignored: false, multiplier: 1 }, () => keep(row.key, false))}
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
            <NumberStepper value={multiplier} onChange={setMultiplier} min={0} max={100} step={0.1} precision={1} nullable placeholder="1.0" />
          </Field>
          <AddButton disabled={override.pending || !target} onClick={addOverride} />
        </div>
        {override.error && <InlineNotice>{override.error}</InlineNotice>}
      </Section>

      <Divider />

      <Section title={copy.leaderboard} description={copy.leaderboardDescription}>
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
        onSave={saveConfig}
      />
    </>
  );
}
