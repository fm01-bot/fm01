"use client";

import { useEffect, useRef, useState } from "react";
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
  PlusIcon,
  Section,
  Select,
  SubSection,
  TemplateTextArea,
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
import { getStarboardBlocksAction, saveConfigPageAction, unblockStarboardAction } from "@/lib/guild-actions";
import type { Dictionary } from "@/lib/i18n";
import type { TemplatePlaceholder } from "@/lib/template-autocomplete";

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
type StatsEntry = {
  key: string;
  channel_id: string | null;
  metric: S["StatsChannel"]["metric"];
  template: string;
};
type Draft = Settings & { serverStats: StatsEntry[]; starboards: S["Starboard"][] };

const METRICS = ["members", "humans", "bots", "online", "roles", "channels", "boosts"] as const;
const MAX_STATS_CHANNELS = 5;
const MAX_STARBOARDS = 5;
const BOARD_NAME = /^[a-z0-9_-]{1,32}$/;

const isHungarianLocale = (override: string | null, serverLocale: string | null) => {
  const effective = (override ?? serverLocale ?? "").toLowerCase();
  return effective === "hu" || effective.startsWith("hu-");
};

const toStatsEntry = (stat: S["StatsChannel"]): StatsEntry => ({
  key: stat.channel_id,
  channel_id: stat.channel_id,
  metric: stat.metric,
  template: stat.template,
});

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
};

const normalizeBoard = (board: S["Starboard"]): S["Starboard"] => ({
  ...board,
  max_age_days: board.max_age_days ?? null,
  channel_ids: board.channel_ids ?? [],
});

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

  const messageChannels = channelOptions(channels, ["text", "news"]);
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
        const next: Draft = data.serverStats
          ? { ...sent, serverStats: (data.serverStats.channels ?? []).map(toStatsEntry) }
          : sent;
        form.markSaved(next, sent);
      },
    );
  }

  const greetingPlaceholders: TemplatePlaceholder[] = [
    { token: "user", description: copy.placeholderDescriptions.user },
    { token: "user.mention", description: copy.placeholderDescriptions["user.mention"] },
    { token: "user.name", description: copy.placeholderDescriptions["user.name"] },
    { token: "server", description: copy.placeholderDescriptions.server },
    { token: "server.members", description: copy.placeholderDescriptions["server.members"] },
    { token: "channel.mention", description: copy.placeholderDescriptions["channel.mention"] },
  ];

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
          {key === "namedays" ? (
            <TextArea value={value.message} onChange={(message) => set(key, { ...value, message })} maxLength={maxLength} placeholder={placeholder} />
          ) : (
            <TemplateTextArea
              value={value.message}
              onChange={(message) => set(key, { ...value, message })}
              maxLength={maxLength}
              placeholder={placeholder}
              placeholders={greetingPlaceholders}
            />
          )}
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
          placeholder={common.select}
          clearable
        />
      </Section>

      <Divider />

      <Section id="greetings" title={copy.greetings} description={copy.greetingsDescription}>
        <SubSection title={copy.joinMessage} action={greetingToggle("join", copy.joinMessage)}>
          {greetingFields("join", 2000, copy.joinPlaceholder)}
        </SubSection>
        <SubSection title={copy.leaveMessage} action={greetingToggle("leave", copy.leaveMessage)}>
          {greetingFields("leave", 2000, copy.leavePlaceholder)}
        </SubSection>
      </Section>

      {showNamedays && (
        <>
          <Divider />

          <Section id="namedays" title={copy.namedays} description={copy.namedaysDescription} action={greetingToggle("namedays", copy.namedays)}>
            {greetingFields("namedays", 500, copy.namedayPlaceholder)}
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
        onDelete={(name) => {
          removedBoards.current.add(name);
          set("starboards", draft.starboards.filter((board) => board.name !== name));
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

function diffStarboards(saved: S["Starboard"][], draft: S["Starboard"][], removed: Set<string>) {
  const before = new Map(saved.map((board) => [board.name, board]));
  return {
    deleted: saved.filter((board) => removed.has(board.name) && !draft.some((other) => other.name === board.name)).map((board) => board.name),
    created: draft.filter((board) => !before.has(board.name)),
    updated: draft.flatMap((board) => {
      const old = before.get(board.name);
      if (!old || isEqual(board, old)) return [];
      const patch: S["StarboardUpdate"] = Object.fromEntries(
        Object.entries(board).filter(([key, value]) => !isEqual(value, old[key as keyof S["Starboard"]])),
      );
      return [{ name: board.name, patch }];
    }),
  };
}

function ServerStats({
  stats,
  onChange,
  channels,
  copy,
  common,
}: Omit<Props, "stats"> & { stats: StatsEntry[]; onChange: (stats: StatsEntry[]) => void }) {
  const ui = useUiCopy();
  const nextKey = useRef(0);
  const [picked, setPicked] = useState<S["StatsChannel"]["metric"] | null>(null);
  const [template, setTemplate] = useState("");

  const metric = picked ?? METRICS.find((item) => !stats.some((stat) => stat.metric === item)) ?? "members";
  const full = stats.length >= MAX_STATS_CHANNELS;
  const defaultTemplate = (m: S["StatsChannel"]["metric"]) => `${copy.metrics[m]}: {count}`;
  const channelLabel = (stat: StatsEntry) => {
    if (stat.channel_id) {
      const existing = channels.find((channel) => channel.id === stat.channel_id);
      if (existing) return existing.name;
    }
    return stat.template.replace("{count}", "…");
  };
  const trimmedTemplate = template.trim();
  const missingCount = trimmedTemplate.length > 0 && !trimmedTemplate.includes("{count}");
  const canAdd = !full && !missingCount;
  const unusedMetrics = METRICS.filter((item) => !stats.some((stat) => stat.metric === item));

  function appendStat(targetMetric: S["StatsChannel"]["metric"], targetTemplate: string) {
    if (full) return;
    nextKey.current += 1;
    onChange([
      ...stats,
      { key: `new:${nextKey.current}`, channel_id: null, metric: targetMetric, template: targetTemplate },
    ]);
  }

  function add() {
    if (!canAdd) return;
    appendStat(metric, trimmedTemplate || defaultTemplate(metric));
    setPicked(null);
    setTemplate("");
  }

  return (
    <Section id="server-stats" title={copy.serverStats} description={copy.serverStatsDescription}>
      {stats.length > 0 && (
        <DataTable
          aria-label={copy.serverStats}
          rows={stats}
          rowKey={(stat) => stat.key}
          columns={[
            {
              key: "channel",
              header: common.channel,
              cell: (stat) => (
                <span className="flex items-center gap-1.5">
                  <VolumeIcon className="size-3.5 text-text-muted" />
                  <span>{channelLabel(stat)}</span>
                  {!stat.channel_id && (
                    <span className="rounded bg-fill px-1.5 py-0.5 text-[0.6875rem] text-text-muted">{copy.newChannelBadge}</span>
                  )}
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
                  aria-label={ui.remove.replace("{name}", channelLabel(stat))}
                  onClick={() => onChange(stats.filter((other) => other.key !== stat.key))}
                  className="text-text-muted hover:text-text"
                >
                  <XIcon />
                </button>
              ),
            },
          ]}
        />
      )}
      {!full && unusedMetrics.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs font-semibold text-text-nav">{copy.quickAddMetric}</span>
          {unusedMetrics.map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => appendStat(item, defaultTemplate(item))}
              className="inline-flex h-7 items-center gap-1 rounded-md border border-field-border bg-field-fill px-2.5 text-xs text-text-nav transition-colors hover:border-primary/60 hover:bg-fill hover:text-text"
            >
              <PlusIcon className="size-3" />
              {copy.metrics[item]}
            </button>
          ))}
        </div>
      )}
      <div className="grid grid-cols-1 items-start gap-2.5 sm:grid-cols-[11rem_1fr]">
        <Field label={copy.metric}>
          <Select
            options={METRICS.map((item) => ({ value: item, label: copy.metrics[item] }))}
            value={metric}
            onChange={setPicked}
            disabled={full}
          />
        </Field>
        <Field label={copy.template} error={missingCount ? copy.templateCountError : undefined}>
          {/* The button sits in the input's row, so an error below doesn't move it. */}
          <div className="flex gap-2">
            <TextInput
              className="min-w-0 flex-1"
              value={template}
              onChange={setTemplate}
              onKeyDown={(event) => event.key === "Enter" && add()}
              maxLength={100}
              placeholder={defaultTemplate(metric)}
              disabled={full}
            />
            <AddButton onClick={add} disabled={!canAdd} />
          </div>
        </Field>
      </div>
      <p className="text-[0.6875rem] text-text-muted">{copy.metricsHint}</p>
    </Section>
  );
}

type StarboardsProps = Props & {
  savedNames: string[];
  onChange: (starboards: S["Starboard"][]) => void;
  onDelete: (name: string) => void;
};

function Starboards(props: StarboardsProps) {
  const { starboards, onChange, channels, emojis, copy, common } = props;
  // `undefined` opens the first board, `null` the form for a new one.
  const [selected, setSelected] = useState<string | null | undefined>(undefined);
  const board = selected === null ? null : (starboards.find((item) => item.name === selected) ?? starboards[0]);
  const channelLabel = (id: string) => `# ${channels.find((channel) => channel.id === id)?.name ?? id}`;
  const replace = (next: S["Starboard"]) => onChange(starboards.map((item) => (item.name === next.name ? next : item)));

  return (
    <Section id="starboards" title={copy.starboards} description={copy.starboardsDescription}>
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
              <Toggle aria-label={`${item.name}: ${common.on}`} checked={item.enabled} onChange={(enabled) => replace({ ...item, enabled })} />
            ),
          },
        ]}
      />
      {starboards.length < MAX_STARBOARDS && board !== null && (
        <Button variant="outline" size="sm" className="self-start" onClick={() => setSelected(null)}>
          {copy.newStarboard}
        </Button>
      )}
      {board === null ? (
        <NewStarboard
          {...props}
          onAdd={(added) => {
            onChange([...starboards, added]);
            setSelected(added.name);
          }}
          onCancel={() => setSelected(undefined)}
        />
      ) : (
        board && (
          <StarboardEditor
            key={board.name}
            {...props}
            board={board}
            onEdit={replace}
            onRemove={() => {
              props.onDelete(board.name);
              setSelected(undefined);
            }}
          />
        )
      )}
    </Section>
  );
}

const newBoard: S["Starboard"] = {
  name: "",
  channel_id: "",
  emoji: "⭐",
  threshold: 3,
  enabled: true,
  channel_mode: "blocklist",
  channel_ids: [],
  max_age_days: null,
};

/** A board being written, staged into the page's draft once it is complete. */
function NewStarboard({ onAdd, onCancel, ...props }: StarboardsProps & { onAdd: (board: S["Starboard"]) => void; onCancel: () => void }) {
  const { starboards, common } = props;
  const [value, setValue] = useState(newBoard);
  const valid =
    BOARD_NAME.test(value.name) &&
    !!value.channel_id &&
    starboards.length < MAX_STARBOARDS &&
    !starboards.some((item) => item.name === value.name);

  return (
    <Card>
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0 flex-1">
          <Field label={common.name} hint="a-z 0-9 _ - (1–32)">
            <TextInput value={value.name} onChange={(name) => setValue((current) => ({ ...current, name }))} maxLength={32} />
          </Field>
        </div>
        <Toggle aria-label={common.on} checked={value.enabled} onChange={(enabled) => setValue((current) => ({ ...current, enabled }))} />
      </div>
      <StarboardFields {...props} value={value} onEdit={setValue} />
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => onAdd(value)} disabled={!valid}>
          {common.add}
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          {common.cancel}
        </Button>
      </div>
    </Card>
  );
}

/** One board of the draft. */
function StarboardEditor({
  board,
  onEdit,
  onRemove,
  ...props
}: StarboardsProps & { board: S["Starboard"]; onEdit: (board: S["Starboard"]) => void; onRemove: () => void }) {
  const { guildId, savedNames, copy, common, genericError } = props;

  return (
    <Card>
      <div className="flex items-center justify-between gap-3">
        <h3 className="min-w-0 truncate text-sm font-semibold">{board.name}</h3>
        <Toggle aria-label={common.on} checked={board.enabled} onChange={(enabled) => onEdit({ ...board, enabled })} />
      </div>
      <StarboardFields {...props} value={board} onEdit={onEdit} />
      {savedNames.includes(board.name) && <BlockedMessages guildId={guildId} name={board.name} copy={copy} genericError={genericError} />}
      <Button variant="outline" className="self-start" onClick={onRemove}>
        {common.delete}
      </Button>
    </Card>
  );
}

function StarboardFields({
  value,
  onEdit,
  channels,
  emojis,
  copy,
  common,
}: Props & { value: S["Starboard"]; onEdit: (board: S["Starboard"]) => void }) {
  const edit = (changes: Partial<S["Starboard"]>) => onEdit({ ...value, ...changes });
  const filterOptions: SelectOption<string>[] = channelOptions(channels, ["text", "news", "forum"]);

  return (
    <>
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
        value={value.channel_ids ?? []}
        onChange={(channel_ids) => edit({ channel_ids })}
        placeholder={common.addChannel}
        max={100}
      />
    </>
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
