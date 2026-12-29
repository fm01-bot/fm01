"use client";

import { useEffect, useState } from "react";
import type { components } from "@fm01/api";
import {
  CheckIcon,
  Divider,
  EmojiGlyph,
  Field,
  Limit,
  MultiSelect,
  PageTitle,
  RolePill,
  Section,
  Select,
  TextInput,
  ToggleRow,
  UnsavedChangesBar,
  useAction,
  useDirtyState,
  XIcon,
  type SelectOption,
} from "@/components/ui";
import { isEqual } from "@/lib/equal";
import { saveQuickSettingsAction } from "@/lib/guild-actions";
import type { Dictionary } from "@/lib/i18n";
import { BOT_LANGUAGES, serverDefaultLanguage } from "@/lib/locales";
import {
  readDismissedChecks,
  SETUP_CHECKS,
  syncSetupWarningHidden,
  writeDismissedChecks,
  type SetupCheck,
} from "@/lib/setup-dismissal";

type S = components["schemas"];

export function channelOptions(channels: S["GuildChannel"][], types: string[]): SelectOption<string>[] {
  return channels
    .filter((channel) => types.includes(channel.type))
    .sort((a, b) => a.position - b.position)
    .map((channel) => ({ value: channel.id, label: `${channel.type === "voice" ? "🔊" : "#"} ${channel.name}` }));
}

export const languageOptions: SelectOption<string>[] = BOT_LANGUAGES.map((language) => ({
  value: language.code,
  label: language.nativeName,
  content: (
    <>
      <EmojiGlyph emoji={language.flag} /> {language.nativeName}
    </>
  ),
}));

/** The setup items hidden in this browser, per server. Empty until mounted, so the server render matches. */
function useDismissedChecks(guildId: string, setup: S["GuildSetupStatus"]) {
  const [dismissed, setDismissed] = useState<SetupCheck[]>([]);

  useEffect(() => {
    const stored = readDismissedChecks(guildId);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- localStorage only exists after mount
    setDismissed(stored);
    syncSetupWarningHidden(guildId, setup, stored);
  }, [guildId, setup]);

  function update(next: SetupCheck[]) {
    setDismissed(next);
    writeDismissedChecks(guildId, next);
    syncSetupWarningHidden(guildId, setup, next);
  }

  return [dismissed, update] as const;
}

type Settings = {
  prefix: string;
  locale: string | null;
  logChannelId: string | null;
  roleIds: string[];
  automodEnabled: boolean;
  whitelistEnabled: boolean;
};

type Props = {
  guildId: string;
  settings: Settings;
  serverLocale: string | null;
  setup: S["GuildSetupStatus"];
  channels: S["GuildChannel"][];
  roles: S["GuildRole"][];
  title: string;
  sections: Dictionary["guild"]["sections"];
  copy: Dictionary["pages"]["home"];
  common: Dictionary["common"];
  unsaved: Dictionary["unsaved"];
  genericError: string;
};

export default function HomePage({ guildId, settings, serverLocale, setup, channels, roles, title, sections, copy, common, unsaved, genericError }: Props) {
  const form = useDirtyState(settings, (value) => ({ ...value, roleIds: new Set(value.roleIds) }));
  const { draft, saved } = form;
  const action = useAction(genericError);
  const set = (changes: Partial<Settings>) => form.setDraft((current) => ({ ...current, ...changes }));
  const [dismissed, dismiss] = useDismissedChecks(guildId, setup);

  const roleOptions = roles
    .filter((role) => role.id !== guildId && !role.managed)
    .sort((a, b) => b.position - a.position)
    .map((role) => ({ value: role.id, label: role.name, content: <RolePill role={role} /> }));

  function save() {
    const sent = draft;
    const changed: Partial<Settings> = Object.fromEntries(
      Object.entries(sent).filter(([key, value]) => !isEqual(value, saved[key as keyof Settings])),
    );
    action.run(
      () => saveQuickSettingsAction(guildId, changed),
      () => form.markSaved(sent, sent),
    );
  }

  return (
    <>
      <PageTitle>{title}</PageTitle>

      <Section id="quick-settings" title={sections.quickSettings} description={copy.quickSettingsDescription}>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label={copy.prefix}>
            <TextInput value={draft.prefix} onChange={(prefix) => set({ prefix })} maxLength={10} />
          </Field>
          <Field label={copy.language}>
            <Select
              options={languageOptions}
              value={draft.locale}
              onChange={(locale) => set({ locale })}
              placeholder={serverDefaultLanguage(serverLocale, common.serverDefaultLanguage)}
              clearable
            />
          </Field>
        </div>
        <Field label={copy.loggingChannel}>
          <Select
            options={channelOptions(channels, ["text", "news", "voice"])}
            value={draft.logChannelId}
            onChange={(logChannelId) => set({ logChannelId })}
            placeholder={common.selectChannel}
            clearable
          />
        </Field>
        <Field label={<>{copy.rolesOnJoin}<Limit count={draft.roleIds.length} max={10} /></>}>
          <MultiSelect
            options={roleOptions}
            value={draft.roleIds}
            onChange={(roleIds) => set({ roleIds })}
            placeholder={common.addRole}
            renderChip={(id, onRemove) => <RolePill role={roles.find((role) => role.id === id) ?? { name: id }} onRemove={onRemove} />}
            mobileChipsAbove
            max={10}
          />
        </Field>
        <ToggleRow
          title={copy.automod}
          subtitle={copy.automodDescription}
          checked={draft.automodEnabled}
          onChange={(automodEnabled) => set({ automodEnabled })}
        />
        <ToggleRow
          title={copy.whitelist}
          subtitle={copy.whitelistDescription}
          checked={draft.whitelistEnabled}
          onChange={(whitelistEnabled) => set({ whitelistEnabled })}
        />
      </Section>

      <Divider />

      <Section id="server-setup" title={sections.serverSetup} description={copy.serverSetupDescription}>
        <ul className="flex flex-col gap-0.5 text-sm">
          {SETUP_CHECKS.filter((check) => !dismissed.includes(check)).map((check) => {
            const met = setup[check];
            const Icon = met ? CheckIcon : XIcon;
            return (
              <li key={check} className="flex flex-col">
                <button
                  type="button"
                  title={copy.dismissItem}
                  onClick={() => dismiss([...dismissed, check])}
                  className={`-mx-2 flex items-start gap-2 rounded-md px-2 py-1 text-left transition-colors hover:bg-fill/70 ${met ? "text-text" : "text-text-muted"}`}
                >
                  <Icon className="mt-0.5 size-4" />
                  <span>
                    {copy.setup[check]}
                    <span className="sr-only">
                      : {met ? copy.met : copy.unmet}, {copy.dismissItem}
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
        {dismissed.length > 0 && (
          <button type="button" onClick={() => dismiss([])} className="self-start text-xs text-text-muted hover:text-text hover:underline">
            {copy.restoreDismissed.replace("{count}", String(dismissed.length))}
          </button>
        )}
      </Section>

      <UnsavedChangesBar
        dirty={form.isDirty}
        saving={action.pending}
        error={action.error}
        copy={unsaved}
        onReset={() => {
          form.reset();
          action.clearError();
        }}
        onSave={save}
      />
    </>
  );
}
