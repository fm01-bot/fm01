"use server";

import type { components } from "@fm01/api";
import { revalidatePath } from "next/cache";
import { cookies, headers } from "next/headers";
import { unstable_rethrow } from "next/navigation";
import {
  ApiError,
  dashboardApi,
  lookupMemberSummaries,
  type CaseQuery,
  type FeatureUpdate,
  type ReactionRolePanel,
} from "@/lib/api";
import { AUTOMOD_FEATURES, type AutoModFeature } from "@/lib/automod";
import { getDictionary, negotiate, type Locale } from "@/lib/i18n";
import { effectiveBotLocale, isLocale, LOCALE_COOKIE } from "@/lib/locales";
import { getSession } from "@/lib/session";

// Every export is a public endpoint: each one re-checks the session, and the API validates the arguments and the
// caller's rights to the guild.

type S = components["schemas"];

export type ActionResult<T = null> = { ok: true; data: T } | { ok: false; error: string; code?: string };

async function resolveErrorLocale(context?: { token: string; guildId: string }): Promise<Locale> {
  if (context) {
    try {
      return effectiveBotLocale(await dashboardApi.getLocale(context.token, context.guildId));
    } catch {
      // Fall back to the request locale when the guild locale can't be loaded.
    }
  }
  const saved = (await cookies()).get(LOCALE_COOKIE)?.value;
  return isLocale(saved) ? saved : negotiate((await headers()).get("accept-language"));
}

async function failure(code: string, context?: { token: string; guildId: string }): Promise<ActionResult<never>> {
  const locale = await resolveErrorLocale(context);
  const errors: Record<string, string> = (await getDictionary(locale)).errors;
  return { ok: false, code, error: errors[code] ?? errors.generic };
}

async function read<T>(call: (token: string) => Promise<T>, guildId?: string): Promise<ActionResult<T>> {
  let session: Awaited<ReturnType<typeof getSession>> = null;
  try {
    session = await getSession();
    if (!session) return failure("unauthorized");
    return { ok: true, data: await call(session.token) };
  } catch (error) {
    unstable_rethrow(error);
    const context =
      session && guildId && !(error instanceof ApiError && error.status === 401)
        ? { token: session.token, guildId }
        : undefined;
    if (error instanceof ApiError) {
      // The API returns `forbidden` when enabling namedays on a non-Hungarian or non-Community guild.
      const code =
        error.code === "forbidden" && error.message.toLowerCase().includes("name days")
          ? "namedays_unavailable"
          : error.code;
      return failure(code, context);
    }
    console.error(error);
    return failure("generic", context);
  }
}

/** A write. Pages are refreshed even when it fails, because a batch may have saved some of its parts. */
async function write<T>(call: (token: string) => Promise<T>, guildId: string): Promise<ActionResult<T>> {
  const result = await read(call, guildId);
  revalidatePath("/[lang]/[guildId]", "layout");
  return result;
}

const done = async (call: Promise<unknown>) => {
  await call;
  return null;
};

// Users

export async function lookupUsersAction(userIds: string[]) {
  return read((token) => lookupMemberSummaries(token, userIds));
}

// Home

export async function saveQuickSettingsAction(
  guildId: string,
  patch: {
    prefix?: string;
    locale?: string | null;
    logChannelId?: string | null;
    roleIds?: string[];
    automodEnabled?: boolean;
    whitelistEnabled?: boolean;
  },
): Promise<ActionResult> {
  return write(async (token) => {
    const { prefix, locale, logChannelId, roleIds, automodEnabled, whitelistEnabled } = patch;
    // Settings written as a whole are read first, so the fields not on the Home page survive.
    if (prefix !== undefined) {
      const current = await dashboardApi.getPrefix(token, guildId);
      await dashboardApi.putPrefix(token, guildId, { ...current, prefix });
    }
    if (locale !== undefined) await dashboardApi.putLocale(token, guildId, { locale });
    if (logChannelId !== undefined) await dashboardApi.patchLogConfig(token, guildId, { channel_id: logChannelId });
    if (roleIds !== undefined) {
      const current = await dashboardApi.getAutorole(token, guildId);
      await dashboardApi.putAutorole(token, guildId, { ...current, role_ids: roleIds });
    }
    if (automodEnabled !== undefined) await dashboardApi.patchAutoModEnabled(token, guildId, automodEnabled);
    if (whitelistEnabled !== undefined) {
      const current = await dashboardApi.getDefense(token, guildId);
      await dashboardApi.putDefense(token, guildId, {
        ...current,
        whitelist: { user_ids: [], ...current.whitelist, enabled: whitelistEnabled },
      });
    }
    return null;
  }, guildId);
}

// First setup

/** Saves what the first setup collected, then closes it. If a write fails it stays open, and saving again is safe. */
export async function finishFirstSetupAction(
  guildId: string,
  ops: {
    config: ConfigPatch;
    logChannelId?: string;
    retention?: S["CaseRetention"]["retention"];
    tickets?: S["TicketConfigUpdate"];
    roleIds?: string[];
    automodRules?: AutoModOps["features"];
    verification?: S["VerificationConfig"];
    levels?: S["LevelConfigUpdate"];
  },
): Promise<ActionResult> {
  return write(async (token) => {
    await writeConfig(token, guildId, ops.config);
    if (ops.logChannelId) await dashboardApi.patchLogConfig(token, guildId, { channel_id: ops.logChannelId });
    if (ops.retention) await dashboardApi.putCaseRetention(token, guildId, { retention: ops.retention });
    if (ops.tickets) await dashboardApi.patchTicketConfig(token, guildId, ops.tickets);
    if (ops.roleIds) {
      const current = await dashboardApi.getAutorole(token, guildId);
      await dashboardApi.putAutorole(token, guildId, { ...current, role_ids: ops.roleIds });
    }
    if (ops.automodRules) await writeAutoMod(token, guildId, { enabled: true, features: ops.automodRules });
    if (ops.verification) await writeDefense(token, guildId, { defense: { verification: ops.verification } });
    if (ops.levels) await dashboardApi.patchLevelConfig(token, guildId, ops.levels);
    await dashboardApi.finishFirstSetup(token, guildId);
    return null;
  }, guildId);
}

// Configuration

type ConfigPatch = {
  prefix?: S["Prefix"];
  locale?: string | null;
  join?: S["DashboardGreetingUpdate"];
  leave?: S["DashboardGreetingUpdate"];
  namedays?: Pick<S["NamedayConfig"], "enabled" | "channel_id" | "message">;
  suggestions?: S["SuggestionConfig"];
};

async function writeConfig(token: string, guildId: string, patch: ConfigPatch) {
  const { prefix, locale, join, leave, namedays, suggestions } = patch;
  if (prefix) await dashboardApi.putPrefix(token, guildId, prefix);
  if (locale !== undefined) await dashboardApi.putLocale(token, guildId, { locale });
  if (join) await dashboardApi.patchGreeting(token, guildId, "join", join);
  if (leave) await dashboardApi.patchGreeting(token, guildId, "leave", leave);
  if (namedays) {
    const current = await dashboardApi.getNamedays(token, guildId);
    await dashboardApi.putNamedays(token, guildId, { ...current, ...namedays });
  }
  if (suggestions) await dashboardApi.putSuggestionsConfig(token, guildId, suggestions);
}

/** The whole Configuration page. Starboards are deleted first, which frees their names, tiers and slots. */
export async function saveConfigPageAction(
  guildId: string,
  ops: ConfigPatch & {
    serverStats?: S["DashboardStatsChannel"][];
    starboards?: { created?: S["Starboard"][]; updated?: { name: string; patch: S["StarboardUpdate"] }[]; deleted?: string[] };
  },
): Promise<ActionResult<{ serverStats: S["ServerStatsConfig"] | null }>> {
  return write(async (token) => {
    await writeConfig(token, guildId, ops);
    const serverStats = ops.serverStats
      ? await dashboardApi.putServerStats(token, guildId, { channels: ops.serverStats })
      : null;
    for (const name of ops.starboards?.deleted ?? []) await dashboardApi.deleteStarboard(token, guildId, name);
    for (const { name, patch } of ops.starboards?.updated ?? []) await dashboardApi.patchStarboard(token, guildId, name, patch);
    for (const board of ops.starboards?.created ?? []) await dashboardApi.createStarboard(token, guildId, board);
    return { serverStats };
  }, guildId);
}

export async function getStarboardBlocksAction(guildId: string, name: string) {
  return read((token) => dashboardApi.getStarboardBlocks(token, guildId, name), guildId);
}

export async function unblockStarboardAction(guildId: string, name: string, messageId: string) {
  return write((token) => done(dashboardApi.unblockStarboardEntry(token, guildId, name, messageId)), guildId);
}

// Economy

export async function saveEconomyShopAction(
  guildId: string,
  ops: { deleted?: string[]; created?: S["ShopItemCreate"][] },
): Promise<ActionResult> {
  return write(async (token) => {
    // Deletes first, so an item can be replaced by one with the same name.
    for (const name of ops.deleted ?? []) await dashboardApi.deleteShopItem(token, guildId, name);
    for (const item of ops.created ?? []) await dashboardApi.createShopItem(token, guildId, item);
    return null;
  }, guildId);
}

export async function lookupBalanceAction(guildId: string, userId: string) {
  return read((token) => dashboardApi.getBalance(token, guildId, userId), guildId);
}

export async function adjustBalanceAction(guildId: string, op: "add" | "remove", req: S["AddMoneyRequest"]) {
  return write(
    (token) => (op === "add" ? dashboardApi.addMoney(token, guildId, req) : dashboardApi.removeMoney(token, guildId, req)),
    guildId,
  );
}

// Logging

export async function resetLogConfigAction(guildId: string) {
  return write((token) => done(dashboardApi.deleteLogConfig(token, guildId)), guildId);
}

export async function saveLoggingPageAction(
  guildId: string,
  ops: {
    config?: S["LogConfigUpdate"];
    modules?: S["LogModulesUpdate"];
    eventChannels?: { event: string; channelId: string | null }[];
  },
): Promise<ActionResult> {
  return write(async (token) => {
    if (ops.config) await dashboardApi.patchLogConfig(token, guildId, ops.config);
    if (ops.modules) await dashboardApi.patchLogModules(token, guildId, ops.modules);
    for (const { event, channelId } of ops.eventChannels ?? []) {
      await dashboardApi.putLogEventChannel(token, guildId, event, { channel_id: channelId });
    }
    return null;
  }, guildId);
}

// Moderation

export async function fetchCasesAction(guildId: string, filter: CaseQuery) {
  return read(async (token) => {
    const cases = await dashboardApi.getCases(token, guildId, filter);
    const ids = [...(filter.user_id ? [filter.user_id] : []), ...cases.flatMap((c) => [c.user_id, c.moderator_id])];
    const users = await lookupMemberSummaries(token, ids);
    return { cases, users };
  }, guildId);
}

/** `data.automod` is the saved AutoMod configuration when `ops.automod` was sent. */
export async function saveModerationPageAction(
  guildId: string,
  ops: {
    caseReasons?: { caseId: string; reason: string }[];
    retention?: S["CaseRetention"]["retention"];
    tickets?: S["TicketConfigUpdate"];
    escalation?: S["CaseEscalationConfig"];
    automod?: AutoModOps;
  },
) {
  return write(async (token) => {
    // Reasons before retention, which decides what happens to closed cases.
    for (const { caseId, reason } of ops.caseReasons ?? []) await dashboardApi.patchCase(token, guildId, caseId, { reason });
    if (ops.retention !== undefined) await dashboardApi.putCaseRetention(token, guildId, { retention: ops.retention });
    if (ops.tickets) await dashboardApi.patchTicketConfig(token, guildId, ops.tickets);
    if (ops.escalation) await dashboardApi.putCaseEscalation(token, guildId, ops.escalation);
    return { automod: ops.automod ? await writeAutoMod(token, guildId, ops.automod) : null };
  }, guildId);
}

/** Only what changed. `actions` and `bypasses` carry their own `scope`. */
export type AutoModOps = {
  enabled?: boolean;
  features?: Partial<Record<AutoModFeature, FeatureUpdate>>;
  actions?: Partial<S["AutoModActionsPatch"]>[];
  bypasses?: S["AutoModBypassesPatch"][];
};

async function writeAutoMod(token: string, guildId: string, ops: AutoModOps) {
  if (ops.enabled !== undefined) await dashboardApi.patchAutoModEnabled(token, guildId, ops.enabled);
  for (const feature of AUTOMOD_FEATURES) {
    const update = ops.features?.[feature];
    if (update) await dashboardApi.patchAutoModFeature(token, guildId, feature, update);
  }
  for (const action of ops.actions ?? []) await dashboardApi.patchAutoModActions(token, guildId, action);
  for (const bypass of ops.bypasses ?? []) await dashboardApi.patchAutoModBypasses(token, guildId, bypass);
  return dashboardApi.getAutoMod(token, guildId);
}

// Roles

export async function saveRolesPageAction(
  guildId: string,
  ops: {
    autorole?: S["AutoRoles"];
    autonick?: S["AutoNickRule"][];
    panels?: { deleted?: string[]; created?: ReactionRolePanel[]; updated?: { name: string; panel: ReactionRolePanel }[] };
  },
): Promise<ActionResult> {
  return write(async (token) => {
    if (ops.autorole) await dashboardApi.putAutorole(token, guildId, ops.autorole);
    if (ops.autonick) await dashboardApi.putAutonick(token, guildId, { rules: ops.autonick });
    // Deletes first, which frees names and slots.
    for (const name of ops.panels?.deleted ?? []) await dashboardApi.deleteReactionRole(token, guildId, name);
    for (const { name, panel } of ops.panels?.updated ?? []) await dashboardApi.putReactionRole(token, guildId, name, panel);
    for (const panel of ops.panels?.created ?? []) await dashboardApi.createReactionRole(token, guildId, panel);
    return null;
  }, guildId);
}

// Social notifications

/** Deletes first, so an alert can be replaced at the alert limit. */
export async function saveSocialsPageAction(
  guildId: string,
  ops: { deleted?: number[]; toggled?: { id: number; enabled: boolean }[]; created?: S["DashboardAlertCreate"][] },
): Promise<ActionResult> {
  return write(async (token) => {
    for (const id of ops.deleted ?? []) await dashboardApi.deleteAlert(token, guildId, id);
    for (const { id, enabled } of ops.toggled ?? []) await dashboardApi.patchAlert(token, guildId, id, { enabled });
    for (const alert of ops.created ?? []) await dashboardApi.createAlert(token, guildId, alert);
    return null;
  }, guildId);
}

// Protection

type DefensePatch = {
  defense?: S["ServerDefenseConfig"];
  bearTrapChannelId?: string | null;
};

async function writeDefense(token: string, guildId: string, { defense, bearTrapChannelId }: DefensePatch) {
  if (defense) {
    // The bot records the verification panel's message location here; the form doesn't know it.
    const current = await dashboardApi.getDefense(token, guildId);
    await dashboardApi.putDefense(token, guildId, {
      ...current,
      ...defense,
      verification: {
        enabled: false,
        mode: "code",
        max_attempts: 3,
        ...current.verification,
        ...defense.verification,
        message_channel_id: current.verification?.message_channel_id,
        message_id: current.verification?.message_id,
      },
    });
  }
  if (bearTrapChannelId !== undefined) {
    await dashboardApi.putBearTrap(token, guildId, { channel_id: bearTrapChannelId });
  }
}

export async function saveProtectionPageAction(guildId: string, ops: DefensePatch): Promise<ActionResult> {
  return write(async (token) => {
    await writeDefense(token, guildId, ops);
    return null;
  }, guildId);
}

// Leveling

export async function saveLevelingPageAction(
  guildId: string,
  ops: {
    config?: S["LevelConfigUpdate"];
    deletedRewards?: { level: number; roleId: string }[];
    addedRewards?: S["LevelReward"][];
    overrides?: { kind: "channel" | "role"; targetId: string; patch: S["LevelOverrideUpdate"] }[];
  },
): Promise<ActionResult> {
  return write(async (token) => {
    if (ops.config) await dashboardApi.patchLevelConfig(token, guildId, ops.config);
    for (const { level, roleId } of ops.deletedRewards ?? []) await dashboardApi.deleteLevelReward(token, guildId, level, roleId);
    for (const reward of ops.addedRewards ?? []) await dashboardApi.createLevelReward(token, guildId, reward);
    for (const { kind, targetId, patch } of ops.overrides ?? []) {
      await dashboardApi.patchLevelOverride(token, guildId, kind, targetId, patch);
    }
    return null;
  }, guildId);
}

// Snapshots

export async function deleteSnapshotAction(guildId: string, code: string) {
  return write((token) => done(dashboardApi.deleteSnapshot(token, guildId, code)), guildId);
}
