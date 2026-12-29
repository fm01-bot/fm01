"use client";

import type { components } from "@fm01/api";
import {
  DataTable,
  Divider,
  MemberChip,
  PageTitle,
  RolePill,
  Section,
  UnsavedChangesBar,
  useAction,
  useDirtyState,
  type UnsavedCopy,
} from "@/components/ui";
import type { ReactionRolePanel } from "@/lib/api";
import type { Dictionary } from "@/lib/i18n";
import { isEqual } from "@/lib/equal";
import { saveRolesPageAction } from "@/lib/guild-actions";
import type { MemberSummary } from "@/lib/members";
import type { Renamable } from "@/lib/rename";
import { panelBody, panelOps, panelProblem } from "@/lib/reaction-roles";
import { Autorole } from "@/components/guild/Autorole";
import { Autonick } from "@/components/guild/Autonick";
import { Panels } from "@/components/guild/ReactionRolePanels";

type S = components["schemas"];
type Copy = Dictionary["pages"]["roles"];
type Common = Dictionary["common"];
type Errors = Dictionary["errors"];
type Draft = { autorole: S["AutoRoles"]; autonick: S["AutoNickRule"][]; panels: Renamable<ReactionRolePanel>[] };

const normalizeDraft = (draft: Draft) => ({
  autorole: {
    role_ids: new Set(draft.autorole.role_ids ?? []),
    bot_role_ids: new Set(draft.autorole.bot_role_ids ?? []),
  },
  autonick: draft.autonick,
  panels: Object.fromEntries(draft.panels.map((panel) => [panel.name, panelBody(panel)])),
});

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
  tempRoles,
  members,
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
  /** `expires` is already formatted. */
  tempRoles: S["TempRole"][];
  members: MemberSummary[];
  channels: S["GuildChannel"][];
  roles: S["GuildRole"][];
  emojis: S["GuildEmoji"][];
}) {
  // The guild ID is `@everyone`'s role ID.
  const named = roles.filter((role) => role.id !== guildId).sort((a, b) => b.position - a.position);
  const assignable = named.filter((role) => !role.managed);

  const byId = new Map(members.map((member) => [member.id, member]));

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
        savedNames={form.saved.panels.map((panel) => panel.name)}
        onChange={(value) => change("panels", value)}
        channels={channels}
        roles={roles}
        assignable={assignable}
        emojis={emojis}
      />
      <Divider />
      <Section id="temp-roles" title={copy.tempRoles} description={copy.tempRolesDescription}>
        <DataTable
          aria-label={copy.tempRoles}
          rows={tempRoles}
          rowKey={(row) => row.id}
          empty={copy.noTempRoles}
          columns={[
            { key: "member", header: common.member, cell: (row) => <MemberChip id={row.user_id} member={byId.get(row.user_id)} /> },
            { key: "role", header: common.role, cell: (row) => <RolePill role={roles.find((role) => role.id === row.role_id) ?? { name: row.role_id }} /> },
            { key: "expires", header: copy.expires, cell: (row) => row.expires },
          ]}
        />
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
