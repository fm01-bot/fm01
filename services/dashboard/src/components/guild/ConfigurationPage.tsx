"use client";

import { useRef } from "react";
import type { components } from "@fm01/api";
import { channelOptions, languageOptions } from "@/components/guild/HomePage";
import {
  Divider,
  Field,
  Limit,
  PageTitle,
  Section,
  Select,
  SubSection,
  TemplateTextArea,
  TextInput,
  Toggle,
  ToggleRow,
  UnsavedChangesBar,
  useAction,
  useDirtyState,
} from "@/components/ui";
import { isEqual } from "@/lib/equal";
import { saveConfigPageAction } from "@/lib/guild-actions";
import type { Dictionary } from "@/lib/i18n";
import { serverDefaultLanguage } from "@/lib/locales";
import { ServerStats, toStatsEntry, type StatsEntry } from "@/components/guild/ServerStats";
import type { Renamable } from "@/lib/rename";
import { diffStarboards, normalizeBoard } from "@/lib/starboards";
import { Starboards } from "@/components/guild/Starboards";

type S = components["schemas"];
type Copy = Dictionary["pages"]["config"];
type Common = Dictionary["common"];
type Greeting = { enabled: boolean; channel_id: string | null; message: string };

// The API's limits (`shared/schemas/api`).
const GREETING_LENGTH = { join: 2000, leave: 2000, namedays: 500 };

type Settings = {
  prefix: { prefix: string; mention: boolean };
  locale: string | null;
  join: Greeting;
  leave: Greeting;
  namedays: Greeting;
  suggestions: { channel_id: string | null; threads: boolean };
};

type Draft = Settings & { serverStats: StatsEntry[]; starboards: Renamable<S["Starboard"]>[] };

const isHungarianLocale = (override: string | null, serverLocale: string | null) => {
  const effective = (override ?? serverLocale ?? "").toLowerCase();
  return effective === "hu" || effective.startsWith("hu-");
};

type Props = {
  guildId: string;
  settings: Settings;
  serverLocale: string | null;
  stats: S["StatsChannel"][];
  starboards: S["Starboard"][];
  channels: S["GuildChannel"][];
  emojis: S["GuildEmoji"][];
  title: string;
  copy: Copy;
  common: Common;
  unsaved: Dictionary["unsaved"];
  genericError: string;
  nameTakenError: string;
};

const normalizeDraft = (draft: Draft) => ({
  ...draft,
  join: { ...draft.join, message: draft.join.message || null },
  leave: { ...draft.leave, message: draft.leave.message || null },
  namedays: { ...draft.namedays, message: draft.namedays.message || null },
  serverStats: draft.serverStats.map(({ channel_id, metric, template }) => ({ channel_id, metric, template })),
  starboards: Object.fromEntries(
    draft.starboards.map((board) => [board.name, { ...normalizeBoard(board), channel_ids: new Set(board.channel_ids ?? []) }]),
  ),
});

export default function ConfigurationPage(props: Props) {
  const { guildId, settings, serverLocale, stats, starboards, channels, title, copy, common, unsaved, genericError } = props;
  const form = useDirtyState<Draft>(
    { ...settings, serverStats: stats.map(toStatsEntry), starboards: starboards.map(normalizeBoard) },
    normalizeDraft,
  );
  const { draft, saved } = form;
  const action = useAction(genericError);
  const showNamedays = isHungarianLocale(draft.locale, serverLocale);

  // Boards deleted here. A board that appeared on the server while the form was dirty is not in the draft either,
  // and must survive the save.
  const removedBoards = useRef(new Set<string>());

  function set<K extends keyof Draft>(key: K, value: Draft[K]) {
    form.setDraft((current) => ({ ...current, [key]: value }));
  }

  function setLocale(locale: string | null) {
    form.setDraft((current) => ({
      ...current,
      locale,
      ...(!isHungarianLocale(locale, serverLocale) && !saved.namedays.enabled ? { namedays: saved.namedays } : {}),
    }));
  }

  const messageChannels = channelOptions(channels, ["text", "news", "voice"]);
  // An empty box clears the stored message.
  const greeting = (value: Greeting) => ({ ...value, message: value.message || null });

  function save() {
    const sent = draft;
    const changed = <K extends keyof Draft>(key: K) => !isEqual(sent[key], saved[key]);
    const statsChanged = !isEqual(
      sent.serverStats.map(({ channel_id, metric, template }) => ({ channel_id, metric, template })),
      saved.serverStats.map(({ channel_id, metric, template }) => ({ channel_id, metric, template })),
    );
    action.run(
      () =>
        saveConfigPageAction(guildId, {
          ...(changed("prefix") && { prefix: sent.prefix }),
          ...(changed("locale") && { locale: sent.locale }),
          ...(changed("join") && { join: greeting(sent.join) }),
          ...(changed("leave") && { leave: greeting(sent.leave) }),
          ...(changed("namedays") && (showNamedays || !sent.namedays.enabled) && { namedays: greeting(sent.namedays) }),
          ...(changed("suggestions") && { suggestions: sent.suggestions }),
          ...(statsChanged && {
            serverStats: sent.serverStats.map(({ channel_id, metric, template }) => ({
              ...(channel_id ? { channel_id } : {}),
              metric,
              template,
            })),
          }),
          ...(changed("starboards") && { starboards: diffStarboards(saved.starboards, sent.starboards, removedBoards.current) }),
        }),
      (data) => {
        removedBoards.current.clear();
        const next: Draft = { ...sent, starboards: sent.starboards.map(normalizeBoard) };
        if (data.serverStats) next.serverStats = (data.serverStats.channels ?? []).map(toStatsEntry);
        form.markSaved(next, sent);
      },
    );
  }

  function greetingFields(key: "join" | "leave" | "namedays", placeholder: string) {
    const value = draft[key];
    return (
      <>
        <Field label={common.channel}>
          <Select
            options={messageChannels}
            value={value.channel_id}
            onChange={(channel_id) => set(key, { ...value, channel_id })}
            placeholder={common.selectChannel}
          />
        </Field>
        <Field label={common.message}>
          <TemplateTextArea
            value={value.message}
            onChange={(message) => set(key, { ...value, message })}
            maxLength={GREETING_LENGTH[key]}
            placeholder={placeholder}
            placeholders={key === "namedays" ? copy.namedayPlaceholders : copy.placeholderDescriptions}
          />
        </Field>
      </>
    );
  }

  const greetingTitle = (key: "join" | "leave" | "namedays", label: string) => (
    <>
      {label}
      <Limit count={draft[key].message.length} max={GREETING_LENGTH[key]} />
    </>
  );
  const greetingToggle = (key: "join" | "leave" | "namedays", label: string) => (
    <Toggle aria-label={label} checked={draft[key].enabled} onChange={(enabled) => set(key, { ...draft[key], enabled })} />
  );

  return (
    <>
      <PageTitle>{title}</PageTitle>

      <Section id="prefix" title={copy.prefix} description={copy.prefixDescription}>
        <TextInput
          aria-label={copy.prefix}
          value={draft.prefix.prefix}
          onChange={(prefix) => set("prefix", { ...draft.prefix, prefix })}
          minLength={1}
          maxLength={10}
        />
        <ToggleRow
          title={copy.mention}
          subtitle={copy.mentionDescription}
          checked={draft.prefix.mention}
          onChange={(mention) => set("prefix", { ...draft.prefix, mention })}
        />
      </Section>

      <Divider />

      <Section id="language" title={copy.language} description={copy.languageDescription}>
        <Select
          aria-label={copy.language}
          options={languageOptions}
          value={draft.locale}
          onChange={setLocale}
          placeholder={serverDefaultLanguage(serverLocale, common.serverDefaultLanguage)}
          clearable
        />
      </Section>

      <Divider />

      <Section id="greetings" title={copy.greetings} description={copy.greetingsDescription}>
        <SubSection title={greetingTitle("join", copy.joinMessage)} action={greetingToggle("join", copy.joinMessage)}>
          {greetingFields("join", copy.joinPlaceholder)}
        </SubSection>
        <SubSection title={greetingTitle("leave", copy.leaveMessage)} action={greetingToggle("leave", copy.leaveMessage)}>
          {greetingFields("leave", copy.leavePlaceholder)}
        </SubSection>
      </Section>

      {showNamedays && (
        <>
          <Divider />

          <Section id="namedays" title={greetingTitle("namedays", copy.namedays)} description={copy.namedaysDescription} action={greetingToggle("namedays", copy.namedays)}>
            {greetingFields("namedays", copy.namedayPlaceholder)}
          </Section>
        </>
      )}

      <Divider />

      <ServerStats {...props} stats={draft.serverStats} onChange={(serverStats) => set("serverStats", serverStats)} />

      <Divider />

      <Section id="suggestions" title={copy.suggestions} description={copy.suggestionsDescription}>
        <Field label={common.channel}>
          <Select
            options={channelOptions(channels, ["text"])}
            value={draft.suggestions.channel_id}
            onChange={(channel_id) => set("suggestions", { ...draft.suggestions, channel_id })}
            placeholder={common.selectChannel}
            clearable
          />
        </Field>
        <ToggleRow
          title={copy.threads}
          checked={draft.suggestions.threads}
          onChange={(threads) => set("suggestions", { ...draft.suggestions, threads })}
        />
      </Section>

      <Divider />

      <Starboards
        {...props}
        starboards={draft.starboards}
        savedNames={saved.starboards.map((board) => board.name)}
        onChange={(next) => {
          for (const board of next) removedBoards.current.delete(board.name);
          set("starboards", next);
        }}
        onDelete={(removed) => {
          removedBoards.current.add(removed.savedName ?? removed.name);
          set("starboards", draft.starboards.filter((board) => board !== removed));
        }}
      />

      <UnsavedChangesBar
        dirty={form.isDirty}
        saving={action.pending}
        error={action.error}
        copy={unsaved}
        onReset={() => {
          removedBoards.current.clear();
          form.reset();
          action.clearError();
        }}
        onSave={save}
      />
    </>
  );
}
