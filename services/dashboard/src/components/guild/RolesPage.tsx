"use client";

import type { components } from "@fm01/api";
import { useState, useTransition } from "react";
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
  PageTitle,
  RolePill,
  Section,
  Select,
  TextArea,
  TextInput,
  Toggle,
  ToggleRow,
  UnsavedChangesBar,
  useDirtyState,
  useUiCopy,
  XIcon,
  type UnsavedCopy,
} from "@/components/ui";
import type { ReactionRolePanel } from "@/lib/api";
import type { Dictionary } from "@/lib/i18n";
import {
  createReactionRoleAction,
  deleteReactionRoleAction,
  saveAutonickAction,
  saveAutoroleAction,
  updateReactionRoleAction,
  type ActionResult,
} from "@/lib/guild-actions";

type S = components["schemas"];
type Copy = Dictionary["pages"]["roles"];
type Common = Dictionary["common"];
type Kind = ReactionRolePanel["kind"];
type Option = { role_id: string; emoji?: string | null; label?: string | null; description?: string | null };

// The API's limits (`shared/schemas/api`).
const MAX_AUTOROLES = 10;
const MAX_RULES = 25;
const MAX_PANELS = 10;
const MAX_OPTIONS: Record<Kind, number> = { reactions: 20, select: 25 };
const PANEL_NAME = /^[a-z0-9_-]{1,32}$/;

/** One server action at a time, with its error. */
function useAction() {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  function run<T>(action: () => Promise<ActionResult<T>>, onOk?: (data: T) => void) {
    setError(null);
    start(async () => {
      const result = await action();
      if (result.ok) onOk?.(result.data);
      else setError(result.error);
    });
  }
  return { pending, error, run, clearError: () => setError(null) };
}

/** A role by ID. One Discord no longer has shows as its ID. */
const findRole = (roles: S["GuildRole"][], id: string) => roles.find((role) => role.id === id) ?? { name: id };

const roleOptions = (roles: S["GuildRole"][]) =>
  roles.map((role) => ({ value: role.id, label: role.name, content: <RolePill role={role} /> }));

function RemoveButton({ name, onClick, disabled }: { name: string; onClick: () => void; disabled?: boolean }) {
  const ui = useUiCopy();
  return (
    <button
      type="button"
      aria-label={ui.remove.replace("{name}", name)}
      onClick={onClick}
      disabled={disabled}
      className="text-text-muted hover:text-text disabled:opacity-40"
    >
      <XIcon />
    </button>
  );
}

export default function RolesPage({
  guildId,
  title,
  copy,
  common,
  unsaved,
  emojiError,
  autorole,
  rules,
  panels,
  channels,
  roles,
  emojis,
}: {
  guildId: string;
  title: string;
  copy: Copy;
  common: Common;
  unsaved: UnsavedCopy;
  emojiError: string;
  autorole: S["AutoRoles"];
  rules: S["AutoNickRule"][];
  panels: ReactionRolePanel[];
  channels: S["GuildChannel"][];
  roles: S["GuildRole"][];
  emojis: S["GuildEmoji"][];
}) {
  // The guild ID is `@everyone`'s role ID.
  const named = roles.filter((role) => role.id !== guildId).sort((a, b) => b.position - a.position);
  const assignable = named.filter((role) => !role.managed);

  return (
    <>
      <PageTitle>{title}</PageTitle>
      <Autorole guildId={guildId} copy={copy} common={common} unsaved={unsaved} initial={autorole} roles={roles} assignable={assignable} />
      <Divider />
      <Autonick guildId={guildId} copy={copy} common={common} rules={rules} roles={roles} choices={named} />
      <Divider />
      <Panels
        guildId={guildId}
        copy={copy}
        common={common}
        emojiError={emojiError}
        panels={panels}
        channels={channels}
        roles={roles}
        assignable={assignable}
        emojis={emojis}
      />
    </>
  );
}

function Autorole({
  guildId,
  copy,
  common,
  unsaved,
  initial,
  roles,
  assignable,
}: {
  guildId: string;
  copy: Copy;
  common: Common;
  unsaved: UnsavedCopy;
  initial: S["AutoRoles"];
  roles: S["GuildRole"][];
  assignable: S["GuildRole"][];
}) {
  const form = useDirtyState(initial);
  const action = useAction();

  function save() {
    const sent = form.draft;
    action.run(
      () => saveAutoroleAction(guildId, sent),
      (saved) => form.markSaved(saved, sent),
    );
  }

  return (
    <Section title={copy.autorole} description={copy.autoroleDescription}>
      {(["role_ids", "bot_role_ids"] as const).map((key) => (
        <Field key={key} label={key === "role_ids" ? common.members : copy.bots}>
          <MultiSelect
            options={roleOptions(assignable)}
            value={form.draft[key]}
            onChange={(ids) => form.setDraft((draft) => ({ ...draft, [key]: ids }))}
            renderChip={(id, onRemove) => <RolePill role={findRole(roles, id)} onRemove={onRemove} />}
            placeholder={common.addRole}
            max={MAX_AUTOROLES}
            mobileChipsAbove
          />
        </Field>
      ))}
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
    </Section>
  );
}

function Autonick({
  guildId,
  copy,
  common,
  rules,
  roles,
  choices,
}: {
  guildId: string;
  copy: Copy;
  common: Common;
  rules: S["AutoNickRule"][];
  roles: S["GuildRole"][];
  choices: S["GuildRole"][];
}) {
  const action = useAction();
  const [roleId, setRoleId] = useState<string | null>(null);
  const [template, setTemplate] = useState("");

  function add() {
    if (!roleId) return;
    action.run(
      () => saveAutonickAction(guildId, [...rules, { role_id: roleId, template }]),
      () => {
        setRoleId(null);
        setTemplate("");
      },
    );
  }

  return (
    <Section title={copy.autonick} description={copy.autonickDescription}>
      <DataTable
        aria-label={copy.autonick}
        rows={rules}
        rowKey={(rule) => rule.role_id}
        empty={copy.noRules}
        columns={[
          { key: "role", header: common.role, cell: (rule) => <RolePill role={findRole(roles, rule.role_id)} /> },
          { key: "template", header: copy.nicknameTemplate, cell: (rule) => rule.template },
          {
            key: "remove",
            header: "",
            className: "w-10 text-right",
            cell: (rule) => (
              <RemoveButton
                name={findRole(roles, rule.role_id).name}
                disabled={action.pending}
                onClick={() =>
                  action.run(() =>
                    saveAutonickAction(
                      guildId,
                      rules.filter((other) => other.role_id !== rule.role_id),
                    ),
                  )
                }
              />
            ),
          },
        ]}
      />
      <div className="flex items-end gap-3">
        <div className="grid min-w-0 flex-1 gap-3 sm:grid-cols-2">
          <Field label={common.role}>
            <Select
              options={roleOptions(choices.filter((role) => !rules.some((rule) => rule.role_id === role.id)))}
              value={roleId}
              onChange={setRoleId}
              placeholder={common.selectRole}
              searchable
            />
          </Field>
          <Field label={copy.template}>
            <TextInput value={template} onChange={setTemplate} maxLength={64} placeholder={copy.templatePlaceholder} />
          </Field>
        </div>
        <AddButton onClick={add} disabled={action.pending || !roleId || !template.trim() || rules.length >= MAX_RULES} />
      </div>
      <p className="text-[11px] text-text-muted">{copy.placeholders}</p>
      {action.error && <InlineNotice>{action.error}</InlineNotice>}
    </Section>
  );
}

type PanelsProps = {
  guildId: string;
  copy: Copy;
  common: Common;
  emojiError: string;
  channels: S["GuildChannel"][];
  roles: S["GuildRole"][];
  assignable: S["GuildRole"][];
  emojis: S["GuildEmoji"][];
};

function Panels({ panels, ...props }: PanelsProps & { panels: ReactionRolePanel[] }) {
  const { guildId, copy, common, channels } = props;
  const action = useAction();
  // The panel in the editor: a stored one by name, or a new one (`null`).
  const [open, setOpen] = useState<{ name: string | null } | null>(null);
  const editing = open?.name == null ? undefined : panels.find((panel) => panel.name === open.name);

  const toggle = (panel: ReactionRolePanel, enabled: boolean) =>
    action.run(() => updateReactionRoleAction(guildId, panel.name, { ...panel, enabled }));
  const channelName = (id: string) => `# ${channels.find((channel) => channel.id === id)?.name ?? id}`;

  return (
    <Section title={copy.panels} description={copy.panelsDescription}>
      <DataTable
        aria-label={copy.panels}
        rows={panels}
        rowKey={(panel) => panel.name}
        selectedKey={open?.name}
        onRowClick={(panel) => setOpen({ name: panel.name })}
        empty={copy.noPanels}
        columns={[
          { key: "panel", header: copy.panel, cell: (panel) => panel.name },
          { key: "channel", header: common.channel, cell: (panel) => channelName(panel.channel_id) },
          { key: "kind", header: copy.kind, cell: (panel) => copy.kinds[panel.kind] },
          { key: "options", header: copy.options, cell: (panel) => panel.options.length },
          {
            key: "on",
            header: common.on,
            className: "w-14",
            cell: (panel) => (
              <Toggle
                aria-label={`${panel.name}: ${common.on}`}
                checked={panel.enabled}
                disabled={action.pending}
                onChange={(enabled) => toggle(panel, enabled)}
              />
            ),
          },
        ]}
      />
      {panels.length < MAX_PANELS && (
        <Button variant="outline" size="sm" className="self-start" onClick={() => setOpen({ name: null })}>
          {copy.newPanel}
        </Button>
      )}
      {action.error && <InlineNotice>{action.error}</InlineNotice>}
      {open && (open.name === null || editing) && (
        <PanelEditor
          key={open.name ?? ""}
          {...props}
          panel={editing}
          toggling={action.pending}
          onToggle={toggle}
          onClose={(name) => setOpen(name === null ? null : { name })}
        />
      )}
    </Section>
  );
}

function PanelEditor({
  guildId,
  copy,
  common,
  emojiError,
  channels,
  roles,
  assignable,
  emojis,
  panel,
  toggling,
  onToggle,
  onClose,
}: PanelsProps & {
  /** The stored panel, or none for a new one. */
  panel?: ReactionRolePanel;
  toggling: boolean;
  onToggle: (panel: ReactionRolePanel, enabled: boolean) => void;
  /** With a name, the editor stays on that panel. */
  onClose: (name: string | null) => void;
}) {
  const action = useAction();
  const [name, setName] = useState(panel?.name ?? "");
  const [channelId, setChannelId] = useState(panel?.channel_id ?? null);
  const [kind, setKind] = useState<Kind>(panel?.kind ?? "reactions");
  const [title, setTitle] = useState(panel?.title ?? "");
  const [description, setDescription] = useState(panel?.description ?? "");
  const [exclusive, setExclusive] = useState(panel?.exclusive ?? false);
  const [newEnabled, setNewEnabled] = useState(true);
  const [options, setOptions] = useState<Option[]>(panel?.options ?? []);
  const [added, setAdded] = useState<{ emoji: string | null; roleId: string | null; label: string; description: string }>({
    emoji: null,
    roleId: null,
    label: "",
    description: "",
  });
  const ui = useUiCopy();

  // A stored panel's switch writes right away, here and in the table, so it has one value.
  const enabled = panel ? panel.enabled : newEnabled;
  const emojiTaken = kind === "reactions" && options.some((option) => option.emoji === added.emoji);
  const canAdd =
    !!added.roleId && (kind === "select" || !!added.emoji) && !emojiTaken && options.length < MAX_OPTIONS[kind];
  const canSave = PANEL_NAME.test(name) && !!channelId && options.length > 0;

  function changeKind(next: Kind) {
    setKind(next);
    // Reaction options need an emoji each, all different.
    if (next === "reactions") {
      setOptions(
        options
          .filter((option, i) => option.emoji && options.findIndex((other) => other.emoji === option.emoji) === i)
          .slice(0, MAX_OPTIONS.reactions),
      );
    }
  }

  function addOption() {
    if (!added.roleId) return;
    setOptions([
      ...options,
      {
        role_id: added.roleId,
        emoji: added.emoji,
        label: added.label.trim() || null,
        description: added.description.trim() || null,
      },
    ]);
    setAdded({ emoji: null, roleId: null, label: "", description: "" });
  }

  function save() {
    if (!channelId) return;
    const base = {
      name,
      channel_id: channelId,
      enabled,
      exclusive,
      title: title.trim() || null,
      description: description.trim() || null,
    };
    const body: ReactionRolePanel =
      kind === "reactions"
        ? { ...base, kind, options: options.map((option) => ({ role_id: option.role_id, emoji: option.emoji ?? "" })) }
        : { ...base, kind, options };
    action.run(
      () => (panel ? updateReactionRoleAction(guildId, panel.name, body) : createReactionRoleAction(guildId, body)),
      () => onClose(body.name),
    );
  }

  return (
    <Card>
      <div className="flex items-center justify-between gap-3">
        <h3 className="truncate text-sm font-semibold">{panel?.name ?? copy.newPanel}</h3>
        <Toggle
          aria-label={common.on}
          checked={enabled}
          disabled={toggling || action.pending}
          onChange={(next) => (panel ? onToggle(panel, next) : setNewEnabled(next))}
        />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={common.name} hint={panel ? undefined : copy.nameHint}>
          <TextInput value={name} onChange={setName} maxLength={32} disabled={!!panel} />
        </Field>
        <Field label={common.channel}>
          <Select
            options={channels
              .filter((channel) => channel.type === "text")
              .map((channel) => ({ value: channel.id, label: `# ${channel.name}` }))}
            value={channelId}
            onChange={setChannelId}
            placeholder={common.selectChannel}
            searchable
          />
        </Field>
      </div>
      <Field label={copy.kind} hint={copy.kindHint}>
        <Select
          options={(["reactions", "select"] as const).map((value) => ({ value, label: copy.kindOptions[value] }))}
          value={kind}
          onChange={(value) => value && changeKind(value)}
          disabled={!!panel}
        />
      </Field>
      <Field label={copy.title}>
        <TextInput value={title} onChange={setTitle} maxLength={256} placeholder={copy.titlePlaceholder} />
      </Field>
      <Field label={copy.description}>
        <TextArea value={description} onChange={setDescription} maxLength={3000} placeholder={copy.descriptionPlaceholder} />
      </Field>
      <DataTable
        aria-label={copy.options}
        rows={options}
        rowKey={(option) => option.role_id}
        columns={[
          {
            key: "emoji",
            header: common.emoji,
            className: "w-14",
            cell: (option) => (option.emoji ? <EmojiGlyph emoji={option.emoji} emojis={emojis} /> : common.none),
          },
          { key: "role", header: common.role, cell: (option) => <RolePill role={findRole(roles, option.role_id)} /> },
          ...(kind === "select"
            ? [
                {
                  key: "label",
                  header: copy.label,
                  cell: (option: Option) => (
                    <>
                      <div>{option.label ?? common.none}</div>
                      {option.description && <div className="text-text-muted">{option.description}</div>}
                    </>
                  ),
                },
              ]
            : []),
          {
            key: "remove",
            header: "",
            className: "w-10 text-right",
            cell: (option) => (
              <RemoveButton
                name={findRole(roles, option.role_id).name}
                onClick={() => setOptions(options.filter((other) => other.role_id !== option.role_id))}
              />
            ),
          },
        ]}
      />
      <div className="flex items-end gap-3">
        <div className="grid min-w-0 flex-1 gap-3 sm:grid-cols-2">
          <Field label={common.emoji} error={emojiTaken && added.emoji ? emojiError : undefined}>
            <div className="flex items-center gap-2">
              <div className="min-w-0 flex-1">
                <EmojiPicker
                  value={added.emoji}
                  onChange={(emoji) => setAdded({ ...added, emoji })}
                  emojis={emojis}
                  placeholder={common.pickEmoji}
                />
              </div>
              {kind === "select" && added.emoji && (
                <button
                  type="button"
                  aria-label={ui.clear}
                  onClick={() => setAdded({ ...added, emoji: null })}
                  className="text-text-muted hover:text-text"
                >
                  <XIcon />
                </button>
              )}
            </div>
          </Field>
          <Field label={common.role}>
            <Select
              options={roleOptions(assignable.filter((role) => !options.some((option) => option.role_id === role.id)))}
              value={added.roleId}
              onChange={(roleId) => setAdded({ ...added, roleId })}
              placeholder={common.selectRole}
              searchable
            />
          </Field>
          {kind === "select" && (
            <>
              <Field label={copy.label}>
                <TextInput value={added.label} onChange={(label) => setAdded({ ...added, label })} maxLength={100} />
              </Field>
              <Field label={copy.description}>
                <TextInput
                  value={added.description}
                  onChange={(text) => setAdded({ ...added, description: text })}
                  maxLength={100}
                />
              </Field>
            </>
          )}
        </div>
        <AddButton onClick={addOption} disabled={!canAdd} />
      </div>
      <ToggleRow title={copy.onlyOne} subtitle={copy.onlyOneDescription} checked={exclusive} onChange={setExclusive} />
      <div className="flex gap-2">
        <Button onClick={save} disabled={!canSave || action.pending || toggling}>
          {copy.savePanel}
        </Button>
        {panel && (
          <Button
            variant="outline"
            disabled={action.pending || toggling}
            onClick={() =>
              action.run(
                () => deleteReactionRoleAction(guildId, panel.name),
                () => onClose(null),
              )
            }
          >
            {common.delete}
          </Button>
        )}
      </div>
      {action.error && <InlineNotice>{action.error}</InlineNotice>}
    </Card>
  );
}
