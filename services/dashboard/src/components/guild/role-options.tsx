"use client";

import type { components } from "@fm01/api";
import { RolePill, useUiCopy, XIcon } from "@/components/ui";

type S = components["schemas"];

/** A role by ID. One Discord no longer has shows as its ID. */
export const findRole = (roles: S["GuildRole"][], id: string) => roles.find((role) => role.id === id) ?? { name: id };

export const roleOptions = (roles: S["GuildRole"][]) =>
  roles.map((role) => ({ value: role.id, label: role.name, content: <RolePill role={role} /> }));

export function RemoveButton({ name, onClick, disabled }: { name: string; onClick: () => void; disabled?: boolean }) {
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
