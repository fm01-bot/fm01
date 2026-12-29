import type { components } from "@fm01/api";
import { isEqual } from "./equal.ts";

type S = components["schemas"];

export const normalizeBoard = (board: S["Starboard"]): S["Starboard"] => ({
  ...board,
  emoji: board.emoji ?? null,
  max_age_days: board.max_age_days ?? null,
  channel_ids: board.channel_ids ?? [],
});

/** What a save has to delete, create and patch. `removed` holds the boards deleted here: others missing from the draft are new on the server. */
export function diffStarboards(saved: S["Starboard"][], draft: S["Starboard"][], removed: Set<string>) {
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
