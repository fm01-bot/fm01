"use client";

import type { components } from "@fm01/api";
import { useState, type ReactNode } from "react";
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
  useAction,
  useDirtyState,
  useUiCopy,
  XIcon,
  type UnsavedCopy,
} from "@/components/ui";
import type { ReactionRolePanel } from "@/lib/api";
import type { Dictionary } from "@/lib/i18n";
import { isEqual } from "@/lib/equal";
import { saveRolesPageAction } from "@/lib/guild-actions";

type S = components["schemas"];
type Copy = Dictionary["pages"]["roles"];
type Common = Dictionary["common"];
type Errors = Dictionary["errors"];
type Kind = ReactionRolePanel["kind"];
type Option = { role_id: string; emoji?: string | null; label?: string | null; description?: string | null };

// The API's limits (`shared/schemas/api`).
const MAX_AUTOROLES = 10;
const MAX_RULES = 25;
const MAX_PANELS = 10;
const MAX_OPTIONS: Record<Kind, number> = { reactions: 20, select: 25 };
const PANEL_NAME = /^[a-z0-9_-]{1,32}$/;

type Draft = { autorole: S["AutoRoles"]; autonick: S["AutoNickRule"][]; panels: ReactionRolePanel[] };

/** A panel as it is written. The message fields are the bot's, so they don't count as a change. */
const panelBody = (panel: ReactionRolePanel): ReactionRolePanel =>
  ({
    ...panel,
    enabled: panel.enabled ?? true,
    exclusive: panel.exclusive ?? false,
    title: panel.title?.trim() || null,
    description: panel.description?.trim() || null,
    message_channel_id: null,
    message_id: null,
    options:
      panel.kind === "select"
        ? panel.options.map((option) => ({
            role_id: option.role_id,
            emoji: option.emoji ?? null,
            label: option.label?.trim() || null,
            description: option.description?.trim() || null,
          }))
        : panel.options.map((option) => ({ role_id: option.role_id, emoji: option.emoji })),
  }) as ReactionRolePanel;

const normalizeDraft = (draft: Draft) => ({
  autorole: {
    role_ids: new Set(draft.autorole.role_ids ?? []),
    bot_role_ids: new Set(draft.autorole.bot_role_ids ?? []),
  },
  autonick: draft.autonick,
  panels: Object.fromEntries(draft.panels.map((panel) => [panel.name, panelBody(panel)])),
});

/** Why the API would refuse the panel's fields, as an `errors` key. */
function panelProblem(panel: ReactionRolePanel): keyof Errors | null {
  const { options } = panel;
  if (!PANEL_NAME.test(panel.name) || !panel.channel_id) return "invalid_request";
  if (options.length === 0 || options.length > MAX_OPTIONS[panel.kind]) return "invalid_request";
  if (panel.kind === "reactions") {
    const emojis = options.map((option) => option.emoji);
    if (emojis.some((emoji) => !emoji) || new Set(emojis).size !== emojis.length) return "invalid_emoji";
  }
  return null;
}

function panelOps(saved: ReactionRolePanel[], draft: ReactionRolePanel[]) {
  const before = new Map(saved.map((panel) => [panel.name, panelBody(panel)]));
  const after = draft.map(panelBody);
  // A kind can't change, so a panel re-created under the same name with another kind is a delete and a create.
  const kept = (panel: ReactionRolePanel) => after.some((other) => other.name === panel.name && other.kind === panel.kind);
  return {
    deleted: [...before.values()].filter((panel) => !kept(panel)).map((panel) => panel.name),
    updated: after
      .filter((panel) => before.get(panel.name)?.kind === panel.kind && !isEqual(before.get(panel.name), panel))
      .map((panel) => ({ name: panel.name, panel })),
    created: after.filter((panel) => before.get(panel.name)?.kind !== panel.kind),
  };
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
  errors,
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
  errors: Errors;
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

  const form = useDirtyState<Draft>({ autorole, autonick: rules, panels }, normalizeDraft);
  const action = useAction();
  const change = <K extends keyof Draft>(key: K, value: Draft[K]) => form.setDraft((draft) => ({ ...draft, [key]: value }));

  function save() {
    const sent = form.draft;
    const { saved } = form;
    const ops = panelOps(saved.panels, sent.panels);
    for (const panel of [...ops.updated.map((update) => update.panel), ...ops.created]) {
      const problem = panelProblem(panel);
      if (problem) return action.setError(`${panel.name}: ${errors[problem]}`);
    }
    action.run(
      () =>
        saveRolesPageAction(guildId, {
          autorole: isEqual(saved.autorole, sent.autorole) ? undefined : sent.autorole,
          autonick: isEqual(saved.autonick, sent.autonick) ? undefined : sent.autonick,
          panels: ops,
        }),
      () => form.markSaved({ ...sent, panels: sent.panels.map(panelBody) }, sent),
    );
  }

  return (
    <>
      <PageTitle>{title}</PageTitle>
      <Autorole
        copy={copy}
        common={common}
        value={form.draft.autorole}
        onChange={(value) => change("autorole", value)}
        roles={roles}
        assignable={assignable}
      />
      <Divider />
      <Autonick
        copy={copy}
        common={common}
        rules={form.draft.autonick}
        onChange={(value) => change("autonick", value)}
        roles={roles}
        choices={named}
      />
      <Divider />
      <Panels
        copy={copy}
        common={common}
        errors={errors}
        panels={form.draft.panels}
        onChange={(value) => change("panels", value)}
        channels={channels}
        roles={roles}
        assignable={assignable}
        emojis={emojis}
      />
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

function Autorole({
  copy,
  common,
  value,
  onChange,
  roles,
  assignable,
}: {
  copy: Copy;
  common: Common;
  value: S["AutoRoles"];
  onChange: (value: S["AutoRoles"]) => void;
  roles: S["GuildRole"][];
  assignable: S["GuildRole"][];
}) {
  return (
    <Section id="autorole" title={copy.autorole} description={copy.autoroleDescription}>
      {(["role_ids", "bot_role_ids"] as const).map((key) => (
        <Field key={key} label={key === "role_ids" ? common.members : copy.bots}>
          <MultiSelect
            options={roleOptions(assignable)}
            value={value[key] ?? []}
            onChange={(ids) => onChange({ ...value, [key]: ids })}
            renderChip={(id, onRemove) => <RolePill role={findRole(roles, id)} onRemove={onRemove} />}
            placeholder={common.addRole}
            max={MAX_AUTOROLES}
            mobileChipsAbove
          />
        </Field>
      ))}
    </Section>
  );
}

function Autonick({
  copy,
  common,
  rules,
  onChange,
  roles,
  choices,
}: {
  copy: Copy;
  common: Common;
  rules: S["AutoNickRule"][];
  onChange: (rules: S["AutoNickRule"][]) => void;
  roles: S["GuildRole"][];
  choices: S["GuildRole"][];
}) {
  const [roleId, setRoleId] = useState<string | null>(null);
  const [template, setTemplate] = useState("");

  function add() {
    if (!roleId) return;
    onChange([...rules, { role_id: roleId, template }]);
    setRoleId(null);
    setTemplate("");
  }

  return (
    <Section id="autonick" title={copy.autonick} description={copy.autonickDescription}>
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
                onClick={() => onChange(rules.filter((other) => other.role_id !== rule.role_id))}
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
        <AddButton onClick={add} disabled={!roleId || !template.trim() || rules.length >= MAX_RULES} />
      </div>
      <p className="text-[0.6875rem] text-text-muted">{copy.placeholders}</p>
    </Section>
  );
}

type EditorProps = {
  copy: Copy;
  common: Common;
  errors: Errors;
  channels: S["GuildChannel"][];
  roles: S["GuildRole"][];
  assignable: S["GuildRole"][];
  emojis: S["GuildEmoji"][];
};

const emptyPanel: ReactionRolePanel = {
  name: "",
  channel_id: "",
  kind: "reactions",
  enabled: true,
  exclusive: false,
  title: null,
  description: null,
  options: [],
};

function Panels({
  panels,
  onChange,
  ...props
}: EditorProps & { panels: ReactionRolePanel[]; onChange: (panels: ReactionRolePanel[]) => void }) {
  const { copy, common, errors, channels } = props;
  // The panel in the editor: one of the draft's by name, or a new one that isn't in the draft yet.
  const [selected, setSelected] = useState<string | null>(null);
  const [created, setCreated] = useState<ReactionRolePanel | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);
  const editing = panels.find((panel) => panel.name === selected);

  const replace = (next: ReactionRolePanel) => onChange(panels.map((panel) => (panel.name === next.name ? next : panel)));
  const channelName = (id: string) => `# ${channels.find((channel) => channel.id === id)?.name ?? id}`;

  function open(name: string | null, panel: ReactionRolePanel | null) {
    setSelected(name);
    setCreated(panel);
    setCreateError(null);
  }

  function add() {
    if (!created) return;
    const problem = panels.some((panel) => panel.name === created.name)
      ? "reaction_role_name_taken"
      : panelProblem(created);
    if (problem) return setCreateError(errors[problem]);
    onChange([...panels, created]);
    open(created.name, null);
  }

  return (
    <Section id="reaction-roles" title={copy.panels} description={copy.panelsDescription}>
      <DataTable
        aria-label={copy.panels}
        rows={panels}
        rowKey={(panel) => panel.name}
        selectedKey={selected}
        onRowClick={(panel) => open(panel.name, null)}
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
                checked={panel.enabled ?? true}
                onChange={(enabled) => replace({ ...panel, enabled })}
              />
            ),
          },
        ]}
      />
      {panels.length < MAX_PANELS && (
        <Button variant="outline" size="sm" className="self-start" onClick={() => open(null, emptyPanel)}>
          {copy.newPanel}
        </Button>
      )}
      {created ? (
        <PanelEditor key="" {...props} isNew panel={created} onChange={setCreated}>
          <div className="flex gap-2">
            <Button onClick={add}>{common.add}</Button>
            <Button variant="outline" onClick={() => open(null, null)}>
              {common.cancel}
            </Button>
          </div>
          {createError && <InlineNotice>{createError}</InlineNotice>}
        </PanelEditor>
      ) : (
        editing && (
          <PanelEditor key={editing.name} {...props} panel={editing} onChange={replace}>
            <Button
              variant="outline"
              className="self-start"
              onClick={() => {
                onChange(panels.filter((panel) => panel.name !== editing.name));
                open(null, null);
              }}
            >
              {common.delete}
            </Button>
          </PanelEditor>
        )
      )}
    </Section>
  );
}

function PanelEditor({
  copy,
  common,
  errors,
  channels,
  roles,
  assignable,
  emojis,
  panel,
  isNew,
  onChange,
  children,
}: EditorProps & {
  panel: ReactionRolePanel;
  /** Only a new panel's name and kind can be set. */
  isNew?: boolean;
  onChange: (panel: ReactionRolePanel) => void;
  /** The editor's buttons. */
  children: ReactNode;
}) {
  const [added, setAdded] = useState<{ emoji: string | null; roleId: string | null; label: string; description: string }>({
    emoji: null,
    roleId: null,
    label: "",
    description: "",
  });
  const ui = useUiCopy();

  const { kind } = panel;
  const options: Option[] = panel.options;
  const change = (patch: Partial<Omit<ReactionRolePanel, "kind" | "options">>) => onChange({ ...panel, ...patch });
  const setOptions = (next: Option[], nextKind: Kind = kind) =>
    onChange({ ...panel, kind: nextKind, options: next } as ReactionRolePanel);
  const emojiTaken = kind === "reactions" && options.some((option) => option.emoji === added.emoji);
  const canAdd =
    !!added.roleId && (kind === "select" || !!added.emoji) && !emojiTaken && options.length < MAX_OPTIONS[kind];

  function changeKind(next: Kind) {
    // Reaction options need an emoji each, all different, and nothing else.
    setOptions(
      next === "reactions"
        ? options
            .filter((option, i) => option.emoji && options.findIndex((other) => other.emoji === option.emoji) === i)
            .slice(0, MAX_OPTIONS.reactions)
            .map(({ role_id, emoji }) => ({ role_id, emoji }))
        : options,
      next,
    );
  }

  function addOption() {
    if (!added.roleId) return;
    const { roleId: role_id, emoji } = added;
    setOptions([
      ...options,
      kind === "reactions"
        ? { role_id, emoji }
        : { role_id, emoji, label: added.label.trim() || null, description: added.description.trim() || null },
    ]);
    setAdded({ emoji: null, roleId: null, label: "", description: "" });
  }

  return (
    <Card>
      <div className="flex items-center justify-between gap-3">
        <h3 className="truncate text-sm font-semibold">{isNew ? copy.newPanel : panel.name}</h3>
        <Toggle aria-label={common.on} checked={panel.enabled ?? true} onChange={(enabled) => change({ enabled })} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={common.name} hint={isNew ? copy.nameHint : undefined}>
          <TextInput value={panel.name} onChange={(name) => change({ name })} maxLength={32} disabled={!isNew} />
        </Field>
        <Field label={common.channel}>
          <Select
            options={channels
              .filter((channel) => channel.type === "text")
              .map((channel) => ({ value: channel.id, label: `# ${channel.name}` }))}
            value={panel.channel_id || null}
            onChange={(channelId) => change({ channel_id: channelId ?? "" })}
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
          disabled={!isNew}
        />
      </Field>
      <Field label={copy.title}>
        <TextInput
          value={panel.title ?? ""}
          onChange={(title) => change({ title: title || null })}
          maxLength={256}
          placeholder={copy.titlePlaceholder}
        />
      </Field>
      <Field label={copy.description}>
        <TextArea
          value={panel.description ?? ""}
          onChange={(description) => change({ description: description || null })}
          maxLength={3000}
          placeholder={copy.descriptionPlaceholder}
        />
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
          <Field label={common.emoji} error={emojiTaken && added.emoji ? errors.invalid_emoji : undefined}>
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
      <ToggleRow title={copy.onlyOne} subtitle={copy.onlyOneDescription} checked={panel.exclusive ?? false} onChange={(exclusive) => change({ exclusive })} />
      {children}
    </Card>
  );
}
