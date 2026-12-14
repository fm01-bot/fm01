"use client";

import { useEffect, useState } from "react";
import type { components } from "@fm01/api";
import { channelOptions, languageOptions } from "@/components/guild/HomePage";
import {
  AddButton,
  Button,
  Card,
  DataTable,
  Divider,
  EmojiGlyph,
  EmojiPicker,
  Field,
  InlineNotice,
  MultiSelect,
  NumberStepper,
  PageTitle,
  Section,
  Select,
  SubSection,
  TextArea,
  TextInput,
  Toggle,
  ToggleRow,
  UnsavedChangesBar,
  useAction,
  useDirtyState,
  useUiCopy,
  VolumeIcon,
  XIcon,
  type SelectOption,
} from "@/components/ui";
import { isEqual } from "@/lib/equal";
import {
  createStarboardAction,
  deleteStarboardAction,
  getStarboardBlocksAction,
  saveConfigSettingsAction,
  saveServerStatsAction,
  unblockStarboardAction,
  updateStarboardAction,
} from "@/lib/guild-actions";
import type { Dictionary } from "@/lib/i18n";

type S = components["schemas"];
type Copy = Dictionary["pages"]["config"];
type Common = Dictionary["common"];

type Greeting = { enabled: boolean; channel_id: string | null; message: string };
type Settings = {
  prefix: { prefix: string; mention: boolean };
  locale: string | null;
  join: Greeting;
  leave: Greeting;
  namedays: Greeting;
  suggestions: { channel_id: string | null; threads: boolean };
};

const METRICS = ["members", "humans", "bots", "online", "roles", "channels", "boosts"] as const;
const MAX_STATS_CHANNELS = 5;
const MAX_STARBOARDS = 5;
const BOARD_NAME = /^[a-z0-9_-]{1,32}$/;

type Props = {
  guildId: string;
  settings: Settings;
  stats: S["StatsChannel"][];
  starboards: S["Starboard"][];
  channels: S["GuildChannel"][];
  emojis: S["GuildEmoji"][];
  title: string;
  copy: Copy;
  common: Common;
  unsaved: Dictionary["unsaved"];
  genericError: string;
};

export default function ConfigurationPage(props: Props) {
  const { guildId, settings, channels, title, copy, common, unsaved, genericError } = props;
  const form = useDirtyState(settings);
  const { draft, saved } = form;
  const action = useAction(genericError);

  function set<K extends keyof Settings>(key: K, value: Settings[K]) {
    form.setDraft((current) => ({ ...current, [key]: value }));
  }

  const messageChannels = channelOptions(channels, ["text", "news"]);
  // An empty box clears the stored message.
  const greeting = (value: Greeting) => ({ ...value, message: value.message || null });

  function save() {
    const sent = draft;
    const changed = <K extends keyof Settings>(key: K) => !isEqual(sent[key], saved[key]);
    action.run(
      () =>
        saveConfigSettingsAction(guildId, {
          ...(changed("prefix") && { prefix: sent.prefix }),
          ...(changed("locale") && { locale: sent.locale }),
          ...(changed("join") && { join: greeting(sent.join) }),
          ...(changed("leave") && { leave: greeting(sent.leave) }),
          ...(changed("namedays") && { namedays: greeting(sent.namedays) }),
          ...(changed("suggestions") && { suggestions: sent.suggestions }),
        }),
      () => form.markSaved(sent, sent),
    );
  }

  function greetingFields(key: "join" | "leave" | "namedays", maxLength: number, placeholder: string) {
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
          <TextArea value={value.message} onChange={(message) => set(key, { ...value, message })} maxLength={maxLength} placeholder={placeholder} />
        </Field>
      </>
    );
  }

  const greetingToggle = (key: "join" | "leave" | "namedays", label: string) => (
    <Toggle aria-label={label} checked={draft[key].enabled} onChange={(enabled) => set(key, { ...draft[key], enabled })} />
  );

  return (
    <>
      <PageTitle>{title}</PageTitle>

      <Section title={copy.prefix} description={copy.prefixDescription}>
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

      <Section title={copy.language} description={copy.languageDescription}>
        <Select
          aria-label={copy.language}
          options={languageOptions}
          value={draft.locale}
          onChange={(locale) => set("locale", locale)}
          placeholder={common.select}
          clearable
        />
      </Section>

      <Divider />

      <Section title={copy.greetings} description={copy.greetingsDescription}>
        <SubSection title={copy.joinMessage} action={greetingToggle("join", copy.joinMessage)}>
          {greetingFields("join", 2000, copy.joinPlaceholder)}
        </SubSection>
        <SubSection title={copy.leaveMessage} action={greetingToggle("leave", copy.leaveMessage)}>
          {greetingFields("leave", 2000, copy.leavePlaceholder)}
        </SubSection>
      </Section>

      <Divider />

      <Section title={copy.namedays} description={copy.namedaysDescription} action={greetingToggle("namedays", copy.namedays)}>
        {greetingFields("namedays", 500, copy.namedayPlaceholder)}
      </Section>

      <Divider />

      <ServerStats {...props} />

      <Divider />

      <Section title={copy.suggestions} description={copy.suggestionsDescription}>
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

      <Starboards {...props} />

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

/** Saved as soon as a counter is added or removed, apart from the page's form. */
function ServerStats({ guildId, stats, channels, copy, common, genericError }: Props) {
  const ui = useUiCopy();
  const action = useAction(genericError);
  const [channelId, setChannelId] = useState<string | null>(null);
  const [picked, setPicked] = useState<S["StatsChannel"]["metric"] | null>(null);
  const [template, setTemplate] = useState("");

  const metric = picked ?? METRICS.find((item) => !stats.some((stat) => stat.metric === item)) ?? "members";
  const full = stats.length >= MAX_STATS_CHANNELS;
  const channelName = (id: string) => channels.find((channel) => channel.id === id)?.name ?? id;
  const voiceOptions = channels
    .filter((channel) => channel.type === "voice" && !stats.some((stat) => stat.channel_id === channel.id))
    .sort((a, b) => a.position - b.position)
    .map((channel) => ({ value: channel.id, label: channel.name }));

  function add() {
    if (!channelId) return;
    action.run(
      () => saveServerStatsAction(guildId, [...stats, { channel_id: channelId, metric, template }]),
      () => {
        setChannelId(null);
        setPicked(null);
        setTemplate("");
      },
    );
  }

  return (
    <Section title={copy.serverStats} description={copy.serverStatsDescription}>
      {stats.length > 0 && (
        <DataTable
          aria-label={copy.serverStats}
          rows={stats}
          rowKey={(stat) => stat.channel_id}
          columns={[
            {
              key: "channel",
              header: common.channel,
              cell: (stat) => (
                <span className="flex items-center gap-1.5">
                  <VolumeIcon className="size-3.5 text-text-muted" />
                  {channelName(stat.channel_id)}
                </span>
              ),
            },
            { key: "metric", header: copy.metric, cell: (stat) => copy.metrics[stat.metric] },
            { key: "template", header: copy.template, cell: (stat) => stat.template },
            {
              key: "remove",
              header: <span className="sr-only">{common.delete}</span>,
              className: "w-10 text-right",
              cell: (stat) => (
                <button
                  type="button"
                  aria-label={ui.remove.replace("{name}", channelName(stat.channel_id))}
                  disabled={action.pending}
                  onClick={() => action.run(() => saveServerStatsAction(guildId, stats.filter((other) => other !== stat)))}
                  className="text-text-muted hover:text-text disabled:opacity-40"
                >
                  <XIcon />
                </button>
              ),
            },
          ]}
        />
      )}
      <div className="grid grid-cols-1 items-end gap-2 sm:grid-cols-[1.25fr_0.95fr_1.45fr_auto]">
        <Field label={common.channel}>
          <Select options={voiceOptions} value={channelId} onChange={setChannelId} placeholder={common.selectChannel} disabled={full} />
        </Field>
        <Field label={copy.metric}>
          <Select
            options={METRICS.map((item) => ({ value: item, label: copy.metrics[item] }))}
            value={metric}
            onChange={setPicked}
            disabled={full}
          />
        </Field>
        <Field label={copy.template}>
          <TextInput value={template} onChange={setTemplate} maxLength={100} placeholder={`${copy.metrics[metric]}: {count}`} disabled={full} />
        </Field>
        <AddButton onClick={add} disabled={full || action.pending || !channelId || !template.trim()} />
      </div>
      {action.error && <InlineNotice>{action.error}</InlineNotice>}
      <p className="text-[11px] text-text-muted">{copy.metricsHint}</p>
    </Section>
  );
}

function Starboards(props: Props) {
  const { guildId, starboards, channels, emojis, copy, common, genericError } = props;
  const toggle = useAction(genericError);
  // `undefined` opens the first board, `null` the form for a new one.
  const [selected, setSelected] = useState<string | null | undefined>(undefined);
  const board = selected === null ? null : (starboards.find((item) => item.name === selected) ?? starboards[0]);
  const channelLabel = (id: string) => `# ${channels.find((channel) => channel.id === id)?.name ?? id}`;

  return (
    <Section title={copy.starboards} description={copy.starboardsDescription}>
      <DataTable
        aria-label={copy.starboards}
        rows={starboards}
        rowKey={(item) => item.name}
        selectedKey={board?.name}
        onRowClick={(item) => setSelected(item.name)}
        empty={copy.noStarboards}
        columns={[
          { key: "name", header: common.name, cell: (item) => item.name },
          { key: "channel", header: common.channel, cell: (item) => channelLabel(item.channel_id) },
          { key: "emoji", header: common.emoji, cell: (item) => <EmojiGlyph emoji={item.emoji} emojis={emojis} /> },
          { key: "minimum", header: copy.minimum, cell: (item) => item.threshold },
          {
            key: "age",
            header: copy.maxAge,
            className: "whitespace-nowrap",
            cell: (item) => (item.max_age_days ? copy.days.replace("{count}", String(item.max_age_days)) : common.none),
          },
          {
            key: "on",
            header: common.on,
            cell: (item) => (
              <Toggle
                aria-label={`${item.name}: ${common.on}`}
                checked={item.enabled}
                disabled={toggle.pending}
                onChange={(enabled) => toggle.run(() => updateStarboardAction(guildId, item.name, { enabled }))}
              />
            ),
          },
        ]}
      />
      {toggle.error && <InlineNotice>{toggle.error}</InlineNotice>}
      {starboards.length < MAX_STARBOARDS && board !== null && (
        <Button variant="outline" size="sm" className="self-start" onClick={() => setSelected(null)}>
          {copy.newStarboard}
        </Button>
      )}
      {board !== undefined && (
        <StarboardEditor key={board?.name ?? ""} {...props} board={board} onSelect={setSelected} />
      )}
    </Section>
  );
}

const newBoard = {
  name: "",
  channel_id: "",
  emoji: "⭐",
  threshold: 3,
  enabled: true,
  channel_mode: "blocklist",
  channel_ids: [],
  max_age_days: null,
} satisfies S["Starboard"];

/** One board, or a new one when `board` is `null`. Only the fields touched are sent. */
function StarboardEditor({
  guildId,
  board,
  onSelect,
  channels,
  emojis,
  copy,
  common,
  genericError,
}: Props & { board: S["Starboard"] | null; onSelect: (name: string | undefined) => void }) {
  const action = useAction(genericError);
  const [edits, setEdits] = useState<S["StarboardUpdate"]>({});
  const value = { ...(board ?? newBoard), ...edits } as S["Starboard"];
  const edit = (changes: S["StarboardUpdate"]) => setEdits((current) => ({ ...current, ...changes }));
  const valid = BOARD_NAME.test(value.name) && !!value.channel_id;

  const filterOptions: SelectOption<string>[] = channelOptions(channels, ["text", "news", "forum"]);

  function save() {
    if (!board) {
      action.run(
        () => createStarboardAction(guildId, value),
        () => onSelect(value.name),
      );
    } else if (Object.keys(edits).length > 0) {
      action.run(
        () => updateStarboardAction(guildId, board.name, edits),
        () => setEdits((current) => (current === edits ? {} : current)),
      );
    }
  }

  return (
    <Card>
      <div className="flex items-center justify-between gap-3">
        {board ? (
          <h3 className="min-w-0 truncate text-sm font-semibold">{board.name}</h3>
        ) : (
          <div className="min-w-0 flex-1">
            <Field label={common.name} hint="a-z 0-9 _ - (1–32)">
              <TextInput value={value.name} onChange={(name) => edit({ name })} maxLength={32} />
            </Field>
          </div>
        )}
        <Toggle aria-label={common.on} checked={value.enabled} onChange={(enabled) => edit({ enabled })} />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Field label={common.channel}>
          <Select
            options={channelOptions(channels, ["text"])}
            value={value.channel_id || null}
            onChange={(channel_id) => channel_id && edit({ channel_id })}
            placeholder={common.selectChannel}
          />
        </Field>
        <Field label={common.emoji}>
          <EmojiPicker value={value.emoji} onChange={(emoji) => emoji && edit({ emoji })} emojis={emojis} placeholder={common.pickEmoji} />
        </Field>
        <Field label={copy.threshold}>
          <NumberStepper value={value.threshold} onChange={(threshold) => threshold !== null && edit({ threshold })} min={1} max={100} />
        </Field>
        <Field label={copy.maxAgeDays}>
          <NumberStepper
            value={value.max_age_days ?? null}
            onChange={(max_age_days) => edit({ max_age_days })}
            min={1}
            max={3650}
            nullable
            placeholder={copy.anyAge}
          />
        </Field>
      </div>
      <Field label={copy.channels}>
        <Select
          options={[
            { value: "blocklist" as const, label: copy.blocklist },
            { value: "allowlist" as const, label: copy.allowlist },
          ]}
          value={value.channel_mode}
          onChange={(channel_mode) => channel_mode && edit({ channel_mode })}
        />
      </Field>
      <MultiSelect
        aria-label={copy.channels}
        options={filterOptions}
        value={value.channel_ids}
        onChange={(channel_ids) => edit({ channel_ids })}
        placeholder={common.addChannel}
        max={100}
      />
      {board && <BlockedMessages guildId={guildId} name={board.name} copy={copy} genericError={genericError} />}
      <div className="flex flex-wrap gap-2">
        <Button onClick={save} disabled={action.pending || (!board && !valid)}>
          {common.save}
        </Button>
        {board ? (
          <Button
            variant="outline"
            disabled={action.pending}
            onClick={() =>
              action.run(
                () => deleteStarboardAction(guildId, board.name),
                () => onSelect(undefined),
              )
            }
          >
            {common.delete}
          </Button>
        ) : (
          <Button variant="ghost" disabled={action.pending} onClick={() => onSelect(undefined)}>
            {common.cancel}
          </Button>
        )}
      </div>
      {action.error && <InlineNotice>{action.error}</InlineNotice>}
    </Card>
  );
}

/** Messages whose starboard post was removed, which the board won't post again until allowed. */
function BlockedMessages({ guildId, name, copy, genericError }: { guildId: string; name: string; copy: Copy; genericError: string }) {
  const action = useAction(genericError);
  const [blocks, setBlocks] = useState<S["StarboardBlock"][]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    getStarboardBlocksAction(guildId, name).then(
      (result) => (result.ok ? setBlocks(result.data) : setLoadError(result.error)),
      () => setLoadError(genericError),
    );
  }, [guildId, name, genericError]);

  const error = loadError ?? action.error;
  if (!blocks.length && !error) return null;
  return (
    <details>
      <summary className="cursor-pointer text-xs font-semibold text-text-nav">
        {copy.blocked} ({blocks.length})
      </summary>
      <ul className="mt-2 flex flex-col gap-1.5">
        {blocks.map(({ message_id }) => (
          <li key={message_id} className="flex items-center justify-between gap-3 text-xs">
            <code className="truncate select-text">{message_id}</code>
            <Button
              variant="ghost"
              size="sm"
              disabled={action.pending}
              onClick={() =>
                action.run(
                  () => unblockStarboardAction(guildId, name, message_id),
                  () => setBlocks((current) => current.filter((block) => block.message_id !== message_id)),
                )
              }
            >
              {copy.unblock}
            </Button>
          </li>
        ))}
      </ul>
      {error && <InlineNotice>{error}</InlineNotice>}
    </details>
  );
}
