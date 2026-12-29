"use client";

import type { components } from "@fm01/api";
import { useState } from "react";
import { AddButton, DataTable, Field, RolePill, Section, Select, TextInput } from "@/components/ui";
import type { Dictionary } from "@/lib/i18n";
import { RemoveButton, findRole, roleOptions } from "@/components/guild/role-options";

type S = components["schemas"];
type Copy = Dictionary["pages"]["roles"];
type Common = Dictionary["common"];

// The API's limits (`shared/schemas/api`).
const MAX_RULES = 25;

export function Autonick({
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
