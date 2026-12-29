"use client";

import type { components } from "@fm01/api";
import { Field, Limit, MultiSelect, RolePill, Section } from "@/components/ui";
import type { Dictionary } from "@/lib/i18n";
import { findRole, roleOptions } from "@/components/guild/role-options";

type S = components["schemas"];
type Copy = Dictionary["pages"]["roles"];
type Common = Dictionary["common"];

// The API's limits (`shared/schemas/api`).
const MAX_AUTOROLES = 10;

export function Autorole({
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
        <Field
          key={key}
          label={
            <>
              {key === "role_ids" ? common.members : copy.bots}
              <Limit count={value[key]?.length ?? 0} max={MAX_AUTOROLES} />
            </>
          }
        >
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
