"use client";

import { useEffect, useState } from "react";
import type { components } from "@fm01/api";
import { channelOptions } from "@/components/guild/HomePage";
import {
  Button,
  Card,
  DataTable,
  EmojiGlyph,
  EmojiPicker,
  Field,
  Limit,
  InlineNotice,
  MultiSelect,
  NumberStepper,
  Section,
  Select,
  TextInput,
  Toggle,
  useAction,
  type SelectOption,
} from "@/components/ui";
import { getStarboardBlocksAction, unblockStarboardAction } from "@/lib/guild-actions";
import type { Dictionary } from "@/lib/i18n";
import { nameTaken, rename, type Renamable } from "@/lib/rename";
import { ITEM_NAME, RenameField } from "@/components/guild/RenameField";

type S = components["schemas"];
type Copy = Dictionary["pages"]["config"];
type Common = Dictionary["common"];

// The API's limits (`shared/schemas/api`).
const MAX_STARBOARDS = 5;
const NAME_HINT = "a-z 0-9 _ - (1–32)";
type Board = Renamable<S["Starboard"]>;

type FieldsProps = {
  channels: S["GuildChannel"][];
  emojis: S["GuildEmoji"][];
  copy: Copy;
  common: Common;
};

type StarboardsProps = FieldsProps & {
  guildId: string;
  genericError: string;
  nameTakenError: string;
  starboards: Board[];
  savedNames: string[];
  onChange: (starboards: Board[]) => void;
  onDelete: (board: Board) => void;
};

export function Starboards(props: StarboardsProps) {
  const { starboards, onChange, channels, emojis, copy, common } = props;
  // `undefined` opens the first board, `null` the form for a new one.
  const [selected, setSelected] = useState<string | null | undefined>(undefined);
  const board = selected === null ? null : (starboards.find((item) => item.name === selected) ?? starboards[0]);
  const channelLabel = (id: string) => `# ${channels.find((channel) => channel.id === id)?.name ?? id}`;
  const replace = (next: Board) => onChange(starboards.map((item) => (item.name === next.name ? next : item)));

  return (
    <Section id="starboards" title={<>{copy.starboards}<Limit count={starboards.length} max={MAX_STARBOARDS} /></>} description={copy.starboardsDescription}>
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
          { key: "emoji", header: common.emoji, cell: (item) => (item.emoji ? <EmojiGlyph emoji={item.emoji} emojis={emojis} /> : copy.anyEmoji) },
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
            key={board.savedName ?? board.name}
            {...props}
            board={board}
            onEdit={replace}
            onRename={(name) => {
              const next = rename(starboards, board, name, props.savedNames);
              if (!next) return false;
              onChange(next);
              setSelected(name);
              return true;
            }}
            onRemove={() => {
              props.onDelete(board);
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
    ITEM_NAME.test(value.name) &&
    !!value.channel_id &&
    starboards.length < MAX_STARBOARDS &&
    !nameTaken(value.name, starboards);

  return (
    <Card>
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0 flex-1">
          <Field label={common.name} hint={NAME_HINT}>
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
  onRename,
  onRemove,
  ...props
}: StarboardsProps & {
  board: Board;
  onEdit: (board: Board) => void;
  onRename: (name: string) => boolean;
  onRemove: () => void;
}) {
  const { guildId, savedNames, copy, common, genericError } = props;
  const savedName = board.savedName ?? board.name;

  return (
    <Card>
      <div className="flex items-center justify-between gap-3">
        <h3 className="min-w-0 truncate text-sm font-semibold">{board.name}</h3>
        <Toggle aria-label={common.on} checked={board.enabled} onChange={(enabled) => onEdit({ ...board, enabled })} />
      </div>
      <RenameField
        key={board.name}
        label={common.name}
        name={board.name}
        invalid={NAME_HINT}
        taken={props.nameTakenError}
        onRename={onRename}
      />
      <StarboardFields {...props} value={board} onEdit={(next) => onEdit({ ...board, ...next })} />
      {savedNames.includes(savedName) && <BlockedMessages guildId={guildId} name={savedName} copy={copy} genericError={genericError} />}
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
}: FieldsProps & { value: S["Starboard"]; onEdit: (board: S["Starboard"]) => void }) {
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
          <EmojiPicker
            value={value.emoji ?? null}
            onChange={(emoji) => edit({ emoji })}
            emojis={emojis}
            clearable
            placeholder={copy.anyEmoji}
          />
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
