import assert from "node:assert/strict";
import { test } from "node:test";
import { withFallback } from "../locales.ts";
import { panelOps, panelProblem } from "../reaction-roles.ts";
import { rename } from "../rename.ts";
import { diffStarboards, normalizeBoard } from "../starboards.ts";

type Panel = Parameters<typeof panelProblem>[0];
type Board = Parameters<typeof normalizeBoard>[0];

const panel = (fields: object = {}) =>
  ({ name: "colors", channel_id: "1", kind: "reactions", options: [{ role_id: "10", emoji: "🔴" }], ...fields }) as Panel;
const board = (fields: object = {}) =>
  normalizeBoard({ name: "stars", channel_id: "1", emoji: "⭐", threshold: 3, enabled: true, channel_mode: "blocklist", ...fields } as Board);

test("panelProblem accepts a complete panel and names what the API would refuse", () => {
  assert.equal(panelProblem(panel()), null);
  assert.equal(panelProblem(panel({ name: "Not Valid" })), "invalid_request");
  assert.equal(panelProblem(panel({ channel_id: "" })), "invalid_request");
  assert.equal(panelProblem(panel({ options: [] })), "invalid_request");
  assert.equal(panelProblem(panel({ options: [{ role_id: "10", emoji: "🔴" }, { role_id: "11", emoji: "🔴" }] })), "invalid_emoji");
  assert.equal(panelProblem(panel({ kind: "select", options: [{ role_id: "10" }] })), null);
});

test("panelOps ignores the bot's message fields and sorts changes into updates, creates and deletes", () => {
  const saved = [panel({ message_id: "99", message_channel_id: "1" }), panel({ name: "gone" })];
  const none = panelOps([saved[0]], [panel()]);
  assert.deepEqual([none.deleted, none.updated, none.created], [[], [], []]);

  const ops = panelOps(saved, [panel({ title: "Colors" }), panel({ name: "new" })]);
  assert.deepEqual(ops.deleted, ["gone"]);
  assert.deepEqual(ops.updated.map((item) => item.name), ["colors"]);
  assert.deepEqual(ops.created.map((item) => item.name), ["new"]);
});

test("panelOps re-creates a panel whose kind changed, because the API can't change a kind", () => {
  const ops = panelOps([panel()], [panel({ kind: "select" })]);
  assert.deepEqual(ops.deleted, ["colors"]);
  assert.deepEqual(ops.created.map((item) => item.kind), ["select"]);
  assert.deepEqual(ops.updated, []);
});

test("diffStarboards patches only changed fields and keeps boards this page didn't remove", () => {
  const saved = [board(), board({ name: "mine" }), board({ name: "added-elsewhere" })];
  const diff = diffStarboards(saved, [board({ threshold: 5 }), board({ name: "new" })], new Set(["mine"]));
  assert.deepEqual(diff.deleted, ["mine"]);
  assert.deepEqual(diff.updated, [{ name: "stars", patch: { threshold: 5 } }]);
  assert.deepEqual(diff.created.map((item) => item.name), ["new"]);
});

test("withFallback fills missing translations with English", () => {
  const english = { title: "Tickets", nested: { panel: "Panel channel", role: "Role" } };
  assert.deepEqual(withFallback(english, { nested: { role: "Rang" } }), {
    title: "Tickets",
    nested: { panel: "Panel channel", role: "Rang" },
  });
});

test("rename keeps the saved name, so a save updates the item instead of creating another", () => {
  const saved = [board()];
  const renamed = rename(saved, saved[0], "best", ["stars"])!;
  const diff = diffStarboards(saved, renamed, new Set());
  assert.deepEqual(diff, { deleted: [], created: [], updated: [{ name: "stars", patch: { name: "best" } }] });

  const panels = [panel()];
  const ops = panelOps(panels, rename(panels, panels[0], "colours", ["colors"])!);
  assert.deepEqual([ops.deleted, ops.created], [[], []]);
  assert.deepEqual(ops.updated.map((item) => [item.name, item.panel.name]), [["colors", "colours"]]);

  const back = rename(renamed, renamed[0], "stars", ["stars"])!;
  assert.deepEqual(diffStarboards(saved, back, new Set()).updated, []);
});

test("rename refuses a name another item has, here or on the server", () => {
  const items = [board(), board({ name: "b" })];
  assert.equal(rename(items, items[0], "b", ["stars", "b"]), null);
  assert.equal(rename([items[0]], items[0], "b", ["stars", "b"]), null);
  const freed = rename(items, items[1], "c", ["stars", "b"])!;
  assert.equal(rename(freed, freed[0], "b", ["stars", "b"]), null);
});
