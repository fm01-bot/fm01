import type { ReactionRolePanel } from "@/lib/api";
import type { Dictionary } from "@/lib/i18n";
import { isEqual } from "./equal.ts";
import { savedVersion, type Renamable } from "./rename.ts";

type Errors = Dictionary["errors"];
type Kind = ReactionRolePanel["kind"];

// The API's limits (`shared/schemas/api`).
export const MAX_OPTIONS: Record<Kind, number> = { reactions: 20, select: 25 };
const PANEL_NAME = /^[a-z0-9_-]{1,32}$/;

/** A panel as it is written. The message fields are the bot's, so they don't count as a change. */
export const panelBody = (panel: Renamable<ReactionRolePanel>): ReactionRolePanel =>
  ({
    ...panel,
    savedName: undefined,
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
  }) as Renamable<ReactionRolePanel>;

/** Why the API would refuse the panel's fields, as an `errors` key. */
export function panelProblem(panel: ReactionRolePanel): keyof Errors | null {
  const { options } = panel;
  if (!PANEL_NAME.test(panel.name) || !panel.channel_id) return "invalid_request";
  if (options.length === 0 || options.length > MAX_OPTIONS[panel.kind]) return "invalid_request";
  if (panel.kind === "reactions") {
    const emojis = options.map((option) => option.emoji);
    if (emojis.some((emoji) => !emoji) || new Set(emojis).size !== emojis.length) return "invalid_emoji";
  }
  return null;
}

export function panelOps(saved: ReactionRolePanel[], draft: Renamable<ReactionRolePanel>[]) {
  const before = new Map(saved.map((panel) => [panel.name, panelBody(panel)]));
  const pairs = draft.map((item) => {
    const old = savedVersion(before, item);
    // A kind can't change, so a panel re-created under the same name with another kind is a delete and a create.
    return { panel: panelBody(item), old: old?.kind === item.kind ? old : undefined };
  });
  return {
    deleted: [...before.values()].filter((panel) => !pairs.some(({ old }) => old === panel)).map((panel) => panel.name),
    updated: pairs.flatMap(({ panel, old }) => (old && !isEqual(old, panel) ? [{ name: old.name, panel }] : [])),
    created: pairs.filter(({ old }) => !old).map(({ panel }) => panel),
  };
}
