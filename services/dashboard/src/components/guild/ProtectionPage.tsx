"use client";

import type { components } from "@fm01/api";
import { useState, useTransition } from "react";
import {
  Divider,
  Field,
  MemberChip,
  MultiSelect,
  NumberStepper,
  PageTitle,
  RolePill,
  Section,
  Select,
  StatCard,
  Toggle,
  UnsavedChangesBar,
  useDirtyState,
  type UnsavedCopy,
} from "@/components/ui";
import type { MemberSummary } from "@/lib/dev-preview";
import { isEqual } from "@/lib/equal";
import { saveProtectionAction } from "@/lib/guild-actions";
import { formatNumber } from "@/lib/guilds";
import type { Dictionary } from "@/lib/i18n";

type S = components["schemas"];

export default function ProtectionPage({
  guildId,
  title,
  copy,
  common,
  unsaved,
  defense,
  bearTrap,
  channels,
  roles,
  members,
}: {
  guildId: string;
  title: string;
  copy: Dictionary["pages"]["protection"];
  common: Dictionary["common"];
  unsaved: UnsavedCopy;
  defense: S["ServerDefenseConfig"];
  bearTrap: S["BearTrap"];
  channels: S["GuildChannel"][];
  roles: S["GuildRole"][];
  members: MemberSummary[];
}) {
  const form = useDirtyState({
    defense: {
      verification: { enabled: false, mode: "code" as const, max_attempts: 3, ...defense.verification },
      antialt: { enabled: false, min_account_age_days: 7, ...defense.antialt },
      whitelist: { enabled: false, user_ids: [], ...defense.whitelist },
    },
    bearTrapChannelId: bearTrap.channel_id ?? null,
  });
  const [saving, startSaving] = useTransition();
  const [error, setError] = useState<string | null>(null);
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
    setError(null);
    startSaving(async () => {
      const result = await saveProtectionAction(guildId, {
        ...(!isEqual(sent.defense, form.saved.defense) && { defense: sent.defense }),
        ...(sent.bearTrapChannelId !== form.saved.bearTrapChannelId && { bearTrapChannelId: sent.bearTrapChannelId }),
      });
      if (result.ok) form.markSaved(sent, sent);
      else setError(result.error);
    });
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
        title={copy.whitelist}
        description={copy.whitelistDescription}
        action={<Toggle aria-label={copy.whitelist} checked={whitelist.enabled} onChange={(enabled) => set("whitelist", { enabled })} />}
      >
        <MultiSelect
          aria-label={copy.whitelist}
          options={members.map((member) => ({ value: member.id, label: member.username }))}
          value={whitelist.user_ids}
          onChange={(user_ids) => set("whitelist", { user_ids })}
          renderChip={(id, onRemove) => <MemberChip id={id} member={members.find((member) => member.id === id)} onRemove={onRemove} />}
          placeholder={common.addMember}
          allowCustomInput
          mobileChipsAbove
          max={1000}
        />
      </Section>
      <Divider />
      <Section title={copy.bearTrap} description={copy.bearTrapDescription}>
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
        saving={saving}
        error={error}
        copy={unsaved}
        onReset={() => {
          form.reset();
          setError(null);
        }}
        onSave={save}
      />
    </>
  );
}
