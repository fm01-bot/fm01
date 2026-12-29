import assert from "node:assert/strict";
import { test } from "node:test";
import {
  applyPlaceholder,
  filterPlaceholders,
  findActivePlaceholder,
  handleBracketKey,
  type TemplatePlaceholder,
} from "../template-autocomplete.ts";

const PLACEHOLDERS: readonly TemplatePlaceholder[] = [
  { token: "user", description: "Display name of the member" },
  { token: "user.mention", description: "Mentions the member" },
  { token: "server.name", description: "Name of the guild" },
  { token: "member_count", description: "Total user count" },
  { token: "guild.id", description: "Numeric server ID" },
];

test("handleBracketKey auto-closes { at start, middle, and end", () => {
  assert.deepEqual(handleBracketKey("", 0, 0, "{"), { value: "{}", cursorStart: 1, cursorEnd: 1 });
  assert.deepEqual(handleBracketKey("hi !", 3, 3, "{"), { value: "hi {}!", cursorStart: 4, cursorEnd: 4 });
  assert.deepEqual(handleBracketKey("hi ", 3, 3, "{"), { value: "hi {}", cursorStart: 4, cursorEnd: 4 });
});

test("handleBracketKey wraps selected text with { and keeps selection inside", () => {
  assert.deepEqual(handleBracketKey("hi user!", 3, 7, "{"), {
    value: "hi {user}!",
    cursorStart: 4,
    cursorEnd: 8,
  });
});

test("handleBracketKey enforces maxLength when inserting {", () => {
  assert.equal(handleBracketKey("abcd", 4, 4, "{", 5), null);
  assert.equal(handleBracketKey("abcd", 0, 2, "{", 5), null);
  assert.deepEqual(handleBracketKey("abc", 3, 3, "{", 5), {
    value: "abc{}",
    cursorStart: 4,
    cursorEnd: 4,
  });
});

test("handleBracketKey skips over } only when collapsed before }", () => {
  assert.deepEqual(handleBracketKey("{}", 1, 1, "}"), { value: "{}", cursorStart: 2, cursorEnd: 2 });
  assert.equal(handleBracketKey("{u}", 1, 1, "}"), null);
  assert.equal(handleBracketKey("{}", 2, 2, "}"), null);
  assert.equal(handleBracketKey("{}", 1, 2, "}"), null);
});

test("handleBracketKey deletes empty {} pair on Backspace and leaves non-empty pairs alone", () => {
  assert.deepEqual(handleBracketKey("{}", 1, 1, "Backspace"), { value: "", cursorStart: 0, cursorEnd: 0 });
  assert.deepEqual(handleBracketKey("hi {}!", 4, 4, "Backspace"), { value: "hi !", cursorStart: 3, cursorEnd: 3 });
  assert.deepEqual(handleBracketKey("{{}}", 2, 2, "Backspace"), { value: "{}", cursorStart: 1, cursorEnd: 1 });
  assert.equal(handleBracketKey("{u}", 2, 2, "Backspace"), null);
  assert.equal(handleBracketKey("{u}", 1, 1, "Backspace"), null);
  assert.equal(handleBracketKey("{", 1, 1, "Backspace"), null);
  assert.equal(handleBracketKey("}", 0, 0, "Backspace"), null);
  assert.equal(handleBracketKey("{}", 0, 1, "Backspace"), null);
});

test("handleBracketKey ignores unrelated keys", () => {
  assert.equal(handleBracketKey("{}", 1, 1, "a"), null);
  assert.equal(handleBracketKey("{}", 1, 1, "Enter"), null);
  assert.equal(handleBracketKey("{}", 1, 1, "("), null);
});

test("findActivePlaceholder detects unescaped tokens and absorbs closing }", () => {
  assert.deepEqual(findActivePlaceholder("{}", 1), { openIndex: 0, replaceEnd: 2, query: "" });
  assert.deepEqual(findActivePlaceholder("{u}", 2), { openIndex: 0, replaceEnd: 3, query: "u" });
  assert.deepEqual(findActivePlaceholder("hi {user.m}!", 10), { openIndex: 3, replaceEnd: 11, query: "user.m" });
  assert.deepEqual(findActivePlaceholder("{user.mention}", 5), { openIndex: 0, replaceEnd: 14, query: "user" });
  assert.deepEqual(findActivePlaceholder("hi {us world", 6), { openIndex: 3, replaceEnd: 6, query: "us" });
  assert.deepEqual(findActivePlaceholder("{{{", 3), { openIndex: 2, replaceEnd: 3, query: "" });
});

test("findActivePlaceholder returns null outside valid unescaped placeholder contexts", () => {
  assert.equal(findActivePlaceholder("", 0), null);
  assert.equal(findActivePlaceholder("{user}", 6), null);
  assert.equal(findActivePlaceholder("{{", 2), null);
  assert.equal(findActivePlaceholder("{{user", 6), null);
  assert.equal(findActivePlaceholder("{foo bar", 8), null);
  assert.equal(findActivePlaceholder("{foo\nbar", 8), null);
  assert.equal(findActivePlaceholder("{user!name", 10), null);
  assert.equal(findActivePlaceholder("plain text", 5), null);
});

test("filterPlaceholders returns all items for empty query and ranks matches without duplicates", () => {
  const all = filterPlaceholders(PLACEHOLDERS, "");
  assert.deepEqual(all, PLACEHOLDERS);
  assert.notEqual(all, PLACEHOLDERS);

  assert.deepEqual(
    filterPlaceholders(PLACEHOLDERS, "USER").map((item) => item.token),
    ["user", "user.mention", "member_count"],
  );
  assert.deepEqual(
    filterPlaceholders(PLACEHOLDERS, "name").map((item) => item.token),
    ["server.name", "user"],
  );
  assert.deepEqual(filterPlaceholders(PLACEHOLDERS, "nope"), []);
});

test("applyPlaceholder replaces active range without doubling } and inserts } when missing", () => {
  const inEmpty = findActivePlaceholder("hi {}!", 4);
  assert.ok(inEmpty);
  assert.deepEqual(applyPlaceholder("hi {}!", inEmpty, "user"), {
    value: "hi {user}!",
    cursorStart: 9,
    cursorEnd: 9,
  });

  const midToken = findActivePlaceholder("{us.x}", 3);
  assert.ok(midToken);
  assert.deepEqual(applyPlaceholder("{us.x}", midToken, "user.mention"), {
    value: "{user.mention}",
    cursorStart: 14,
    cursorEnd: 14,
  });

  const missingClose = findActivePlaceholder("hi {us world", 6);
  assert.ok(missingClose);
  assert.deepEqual(applyPlaceholder("hi {us world", missingClose, "user"), {
    value: "hi {user} world",
    cursorStart: 9,
    cursorEnd: 9,
  });
});
