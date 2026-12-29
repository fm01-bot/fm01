// Run with `node --test src/lib/__tests__/helpers.test.ts`.
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  DEFAULT_AUTOMOD_CASE_DURATION_SECONDS,
  MAX_AUTOMOD_MUTE_SECONDS,
  bypassKeys,
  bypassLists,
  defaultAutoModCase,
  normalizeAutoModAction,
  parseAutoModSettings,
  quoteLargeSnowflakeInts,
  withAutoModCaseType,
} from "../automod.ts";
import { effectiveBotLocale, serverDefaultLanguage } from "../locales.ts";
import { amountRange, pickUnit, toAmount, toSeconds } from "../duration.ts";
import { isEqual } from "../equal.ts";
import { isSnowflake, roleColorHex, sortGuilds } from "../guilds.ts";
import { levelProgressFromTotalXp, totalXpForLevel } from "../leveling.ts";
import { ALL_LOG_EVENTS, computeModulesDiff, expandEnabledModules, logEventLabel } from "../log-events.ts";
import { allUndoneChecksDismissed } from "../setup-dismissal.ts";

test("quoteLargeSnowflakeInts keeps 19-digit IDs exact and leaves strings and small numbers alone", () => {
  const raw =
    '{"bypasses":{"global":{"users":[1234567890123456789, 987654321098765432]}},"limit":5,"window":6.5,"text":"id 1234567890123456789 \\" 1234567890123456789"}';
  const parsed = JSON.parse(quoteLargeSnowflakeInts(raw));
  assert.deepEqual(parsed.bypasses.global.users, ["1234567890123456789", "987654321098765432"]);
  assert.equal(parsed.limit, 5);
  assert.equal(parsed.window, 6.5);
  assert.equal(parsed.text, 'id 1234567890123456789 " 1234567890123456789');
});

test("parseAutoModSettings fills defaults and validates case actions", () => {
  const empty = parseAutoModSettings(undefined);
  assert.equal(empty.rules.spam.max_messages, 5);
  assert.deepEqual(empty.actions.default, { delete: true, case: null });
  assert.deepEqual(empty.bypasses.features.lines.roles, []);

  const set = parseAutoModSettings({
    rules: { phrase: { enabled: true, phrases: ["a"] }, mention: { limit: "x" } },
    actions: {
      default: { case: { type: "warn", duration_seconds: 604_800, reason: "default reason" } },
      features: {
        spam: { case: null, delete: false },
        link: { case: { type: "mute", duration_seconds: Number.POSITIVE_INFINITY, reason: 42 } },
        invite: { case: "legacy" },
        lines: { case: { type: "bogus", duration_seconds: 600, reason: "nope" } },
      },
    },
  });
  assert.deepEqual(set.rules.phrase, { enabled: true, phrases: ["a"] });
  assert.equal(set.rules.mention.limit, 5);
  assert.deepEqual(set.actions.default, {
    delete: true,
    case: { type: "warn", duration_seconds: 604_800, reason: "default reason" },
  });
  assert.deepEqual(set.actions.features, {
    spam: { case: null, delete: false },
    link: { case: { type: "mute", duration_seconds: null, reason: null } },
    invite: {},
    lines: {},
  });
});

test("AutoMod case helpers handle defaults, type transitions, and normalization", () => {
  const initial = defaultAutoModCase("[AutoMod] Spam");
  assert.deepEqual(initial, {
    type: "warn",
    duration_seconds: DEFAULT_AUTOMOD_CASE_DURATION_SECONDS,
    reason: "[AutoMod] Spam",
  });
  assert.equal(DEFAULT_AUTOMOD_CASE_DURATION_SECONDS, 7 * 86_400);

  assert.equal(withAutoModCaseType({ ...initial, duration_seconds: null }, "mute").duration_seconds, 3_600);
  assert.equal(
    withAutoModCaseType({ ...initial, duration_seconds: 60 * 86_400 }, "mute").duration_seconds,
    MAX_AUTOMOD_MUTE_SECONDS,
  );
  assert.equal(withAutoModCaseType(initial, "kick").duration_seconds, null);
  assert.equal(withAutoModCaseType(initial, "softban").duration_seconds, null);
  assert.equal(withAutoModCaseType(initial, "ban").duration_seconds, DEFAULT_AUTOMOD_CASE_DURATION_SECONDS);
  assert.equal(withAutoModCaseType({ ...initial, duration_seconds: 1200 }, "warn").duration_seconds, 1200);

  assert.deepEqual(normalizeAutoModAction({ delete: true, case: null }), { delete: true, case: null });
  assert.deepEqual(
    normalizeAutoModAction({ delete: false, case: { type: "warn", duration_seconds: 3600, reason: "   " } }),
    { delete: false, case: { type: "warn", duration_seconds: 3600, reason: null } },
  );
  assert.deepEqual(
    normalizeAutoModAction({ delete: true, case: { type: "kick", duration_seconds: 3600, reason: "  bye  " } }),
    { delete: true, case: { type: "kick", duration_seconds: null, reason: "bye" } },
  );
  assert.deepEqual(
    normalizeAutoModAction({ delete: true, case: { type: "softban", duration_seconds: 3600, reason: "clean" } }),
    { delete: true, case: { type: "softban", duration_seconds: null, reason: "clean" } },
  );
});

test("effectiveBotLocale prefers override, then server language, then English", () => {
  assert.equal(effectiveBotLocale({ locale: "hu", server_locale: "en-US" }), "hu");
  assert.equal(effectiveBotLocale({ locale: null, server_locale: "hu-HU" }), "hu");
  assert.equal(effectiveBotLocale({ locale: undefined, server_locale: "HU-hu" }), "hu");
  assert.equal(effectiveBotLocale({ locale: "de", server_locale: "hu-HU" }), "en");
  assert.equal(effectiveBotLocale({ locale: null, server_locale: "fr-FR" }), "en");
  assert.equal(effectiveBotLocale({}), "en");
});

test("serverDefaultLanguage resolves the server locale native name into the template", () => {
  const template = "Server default ({language})";
  assert.equal(serverDefaultLanguage("en-US", template), "Server default (English)");
  assert.equal(serverDefaultLanguage("hu-HU", template), "Server default (Magyar)");
  assert.equal(serverDefaultLanguage("fr-FR", template), "Server default (English)");
  assert.equal(serverDefaultLanguage(null, template), "Server default (English)");
  assert.equal(serverDefaultLanguage(undefined, template), "Server default (English)");
});

test("level progress matches shared/schemas/api/leveling.py", () => {
  assert.deepEqual(levelProgressFromTotalXp(0), { level: 0, currentXp: 0, neededXp: 100, totalXp: 0 });
  assert.equal(levelProgressFromTotalXp(99).level, 0);
  assert.equal(levelProgressFromTotalXp(100).level, 1);
  assert.deepEqual(levelProgressFromTotalXp(255), { level: 2, currentXp: 0, neededXp: 220, totalXp: 255 });
  assert.equal(levelProgressFromTotalXp(475).level, 3);
  assert.equal(totalXpForLevel(10), 4675);
});

test("log modules: wildcard, diff and labels", () => {
  assert.equal(ALL_LOG_EVENTS.length, 50);
  assert.equal(expandEnabledModules(["*"]).size, 50);
  const some = expandEnabledModules(["on_member_join", "on_member_ban"]);
  assert.deepEqual(computeModulesDiff(some, new Set(["on_member_join", "on_thread_create"])), {
    enable: ["on_thread_create"],
    disable: ["on_member_ban"],
  });
  assert.deepEqual(computeModulesDiff(some, new Set(ALL_LOG_EVENTS)), { enable: ["*"], disable: [] });
  assert.deepEqual(computeModulesDiff(expandEnabledModules(["*"]), expandEnabledModules(["*"])), { enable: [], disable: [] });
  assert.equal(logEventLabel("on_raw_integration_delete"), "Integration delete");
  assert.equal(logEventLabel("on_automod_action"), "AutoMod action");
});

test("log events match LOG_MODULES in the schema", async () => {
  const { readFileSync } = await import("node:fs");
  const python = readFileSync(new URL("../../../../../shared/schemas/api/log.py", import.meta.url), "utf8");
  const block = python.slice(python.indexOf("LOG_MODULES: frozenset"), python.indexOf("class LogConfig"));
  const modules = [...block.matchAll(/"(on_\w+)"/g)].map((match) => match[1]);
  assert.deepEqual([...ALL_LOG_EVENTS].sort(), modules.sort());
});

test("sortGuilds and roleColorHex", () => {
  const guilds = [
    { name: "Zeta", is_in_server: false },
    { name: "beta", is_in_server: true },
    { name: "Alpha", is_in_server: false },
    { name: "Árpád", is_in_server: true },
  ];
  assert.deepEqual(sortGuilds(guilds, "hu").map((g) => g.name), ["Árpád", "beta", "Alpha", "Zeta"]);
  assert.equal(roleColorHex(0), "#99aab5");
  assert.equal(roleColorHex(0x00ff00), "#00ff00");
});

test("isEqual compares drafts structurally", () => {
  assert.ok(isEqual({ a: [1, 2], s: new Set(["x"]) }, { a: [1, 2], s: new Set(["x"]), b: undefined }));
  assert.ok(!isEqual([1, 2], [2, 1]));
  assert.ok(!isEqual(new Set(["x"]), new Set(["y"])));
  assert.ok(!isEqual(null, {}));
});

test("isSnowflake matches the API's unsigned 64-bit snowflake rules", () => {
  assert.ok(isSnowflake("0"));
  assert.ok(isSnowflake("1234567890123456789"));
  assert.ok(isSnowflake("18446744073709551615"));
  assert.ok(!isSnowflake("18446744073709551616"));
  assert.ok(!isSnowflake(""));
  assert.ok(!isSnowflake("abc"));
  assert.ok(!isSnowflake("-1"));
});

test("allUndoneChecksDismissed only hides the badge when every unmet check is dismissed", () => {
  const unmet = {
    is_setup: false,
    mfa_required: true,
    verification_enabled: true,
    everyone_no_mod_perms: true,
    everyone_read_history: true,
    single_admin_role: false,
    everyone_no_external_apps: false,
  };
  assert.equal(allUndoneChecksDismissed(unmet, []), false);
  assert.equal(allUndoneChecksDismissed(unmet, ["single_admin_role"]), false);
  assert.equal(allUndoneChecksDismissed(unmet, ["single_admin_role", "everyone_no_external_apps"]), true);
  assert.equal(allUndoneChecksDismissed(unmet, ["mfa_required", "single_admin_role", "everyone_no_external_apps"]), true);
  assert.equal(
    allUndoneChecksDismissed({ ...unmet, is_setup: true, single_admin_role: true, everyone_no_external_apps: true }, []),
    false,
  );
});

test("durations take decimals and keep the unit they were typed in", () => {
  const units = ["minutes", "hours", "days", "weeks"] as const;
  assert.equal(toSeconds(0.5, "days"), 43_200);
  assert.equal(toAmount(43_200, "days"), 0.5);
  assert.equal(pickUnit(43_200, units, "days"), "days");
  assert.equal(pickUnit(toSeconds(0.33, "days"), units, "days"), "days");
  // One hour is not a two-decimal number of days.
  assert.equal(pickUnit(3_600, units, "days"), "hours");
  for (const unit of units) assert.ok(toSeconds(amountRange(unit, 31_536_000).min, unit) >= 60);
  assert.ok(toSeconds(amountRange("weeks", 31_536_000).max, "weeks") <= 31_536_000);
});

test("bypassKeys and bypassLists turn the four bypass lists into one and back", () => {
  const lists = { channels: ["1"], categories: ["2"], roles: ["3"], users: ["4"] };
  assert.deepEqual(bypassLists(bypassKeys(lists), []), lists);
  // Pasted IDs: a known role, an unknown one, and one that is already in the list.
  assert.deepEqual(bypassLists(["roles:3", "3", "5"], ["roles:3"]), {
    channels: [],
    categories: [],
    roles: ["3"],
    users: ["5"],
  });
});
