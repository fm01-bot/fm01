"use server";

import type { components } from "@fm01/api";
import { revalidatePath } from "next/cache";
import { cookies, headers } from "next/headers";
import { unstable_rethrow } from "next/navigation";
import { ApiError, dashboardApi, type CaseQuery, type FeatureUpdate, type ReactionRolePanel } from "@/lib/api";
import { AUTOMOD_FEATURES, type AutoModFeature } from "@/lib/automod";
import { getDictionary, negotiate } from "@/lib/i18n";
import { isLocale, LOCALE_COOKIE } from "@/lib/locales";
import { getSession } from "@/lib/session";

// Every export is a public endpoint: each one re-checks the session, and the API validates the arguments and the
// caller's rights to the guild.

type S = components["schemas"];

export type ActionResult<T = null> = { ok: true; data: T } | { ok: false; error: string; code?: string };

async function failure(code: string): Promise<ActionResult<never>> {
  const saved = (await cookies()).get(LOCALE_COOKIE)?.value;
  const locale = isLocale(saved) ? saved : negotiate((await headers()).get("accept-language"));
  const errors: Record<string, string> = (await getDictionary(locale)).errors;
  return { ok: false, code, error: errors[code] ?? errors.generic };
}

async function read<T>(call: (token: string) => Promise<T>): Promise<ActionResult<T>> {
  try {
    const session = await getSession();
    if (!session) return failure("unauthorized");
    return { ok: true, data: await call(session.token) };
  } catch (error) {
    unstable_rethrow(error);
    if (error instanceof ApiError) return failure(error.code);
    console.error(error);
    return failure("generic");
  }
}

/** A write. Pages are refreshed even when it fails, because a batch may have saved some of its parts. */
async function write<T>(call: (token: string) => Promise<T>): Promise<ActionResult<T>> {
  const result = await read(call);
  revalidatePath("/[lang]/[guildId]", "layout");
  return result;
}

const done = async (call: Promise<unknown>) => {
  await call;
  return null;
};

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
  });
}

// Configuration

export async function saveConfigSettingsAction(
  guildId: string,
  patch: {
    prefix?: S["Prefix"];
    locale?: string | null;
    join?: S["DashboardGreetingUpdate"];
    leave?: S["DashboardGreetingUpdate"];
    namedays?: Pick<S["NamedayConfig"], "enabled" | "channel_id" | "message">;
    suggestions?: S["SuggestionConfig"];
  },
): Promise<ActionResult> {
  return write(async (token) => {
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
    return null;
  });
}

export async function saveServerStatsAction(guildId: string, channels: S["StatsChannel"][]) {
  return write((token) => dashboardApi.putServerStats(token, guildId, { channels }));
}

export async function createStarboardAction(guildId: string, board: S["Starboard"]) {
  return write((token) => dashboardApi.createStarboard(token, guildId, board));
}

export async function updateStarboardAction(guildId: string, name: string, patch: S["StarboardUpdate"]) {
  return write((token) => dashboardApi.patchStarboard(token, guildId, name, patch));
}

export async function deleteStarboardAction(guildId: string, name: string) {
  return write((token) => done(dashboardApi.deleteStarboard(token, guildId, name)));
}

export async function getStarboardBlocksAction(guildId: string, name: string) {
  return read((token) => dashboardApi.getStarboardBlocks(token, guildId, name));
}

export async function unblockStarboardAction(guildId: string, name: string, messageId: string) {
  return write((token) => done(dashboardApi.unblockStarboardEntry(token, guildId, name, messageId)));
}

// Economy

export async function createShopItemAction(guildId: string, item: S["ShopItemCreate"]) {
  return write((token) => dashboardApi.createShopItem(token, guildId, item));
}

export async function deleteShopItemAction(guildId: string, name: string) {
  return write((token) => done(dashboardApi.deleteShopItem(token, guildId, name)));
}

export async function lookupBalanceAction(guildId: string, userId: string) {
  return read((token) => dashboardApi.getBalance(token, guildId, userId));
}

export async function adjustBalanceAction(guildId: string, op: "add" | "remove", req: S["AddMoneyRequest"]) {
  return write((token) =>
    op === "add" ? dashboardApi.addMoney(token, guildId, req) : dashboardApi.removeMoney(token, guildId, req),
  );
}

// Logging

export async function saveLogConfigAction(guildId: string, patch: S["LogConfigUpdate"]) {
  return write((token) => dashboardApi.patchLogConfig(token, guildId, patch));
}

export async function resetLogConfigAction(guildId: string) {
  return write((token) => done(dashboardApi.deleteLogConfig(token, guildId)));
}

export async function saveLogModulesAction(guildId: string, patch: S["LogModulesUpdate"]) {
  return write((token) => dashboardApi.patchLogModules(token, guildId, patch));
}

export async function setLogEventChannelAction(guildId: string, event: string, channelId: string | null) {
  return write((token) => dashboardApi.putLogEventChannel(token, guildId, event, { channel_id: channelId }));
}

// Moderation

export async function fetchCasesAction(guildId: string, filter: CaseQuery) {
  return read((token) => dashboardApi.getCases(token, guildId, filter));
}

export async function updateCaseReasonAction(guildId: string, caseId: string, reason: string) {
  return write((token) => dashboardApi.patchCase(token, guildId, caseId, { reason }));
}

export async function saveCaseRetentionAction(guildId: string, retention: S["CaseRetention"]["retention"]) {
  return write((token) => dashboardApi.putCaseRetention(token, guildId, { retention }));
}

/** Only what changed. `actions` and `bypasses` carry their own `scope`. */
export async function saveAutoModAction(
  guildId: string,
  ops: {
    enabled?: boolean;
    features?: Partial<Record<AutoModFeature, FeatureUpdate>>;
    actions?: Partial<S["AutoModActionsPatch"]>[];
    bypasses?: S["AutoModBypassesPatch"][];
  },
) {
  return write(async (token) => {
    if (ops.enabled !== undefined) await dashboardApi.patchAutoModEnabled(token, guildId, ops.enabled);
    for (const feature of AUTOMOD_FEATURES) {
      const update = ops.features?.[feature];
      if (update) await dashboardApi.patchAutoModFeature(token, guildId, feature, update);
    }
    for (const action of ops.actions ?? []) await dashboardApi.patchAutoModActions(token, guildId, action);
    for (const bypass of ops.bypasses ?? []) await dashboardApi.patchAutoModBypasses(token, guildId, bypass);
    return dashboardApi.getAutoMod(token, guildId);
  });
}

export async function saveTicketConfigAction(guildId: string, patch: S["TicketConfigUpdate"]) {
  return write((token) => dashboardApi.patchTicketConfig(token, guildId, patch));
}

// Roles

export async function saveAutoroleAction(guildId: string, roles: S["AutoRoles"]) {
  return write((token) => dashboardApi.putAutorole(token, guildId, roles));
}

export async function saveAutonickAction(guildId: string, rules: S["AutoNickRule"][]) {
  return write((token) => dashboardApi.putAutonick(token, guildId, { rules }));
}

export async function createReactionRoleAction(guildId: string, panel: ReactionRolePanel) {
  return write((token) => dashboardApi.createReactionRole(token, guildId, panel));
}

export async function updateReactionRoleAction(guildId: string, name: string, panel: ReactionRolePanel) {
  return write((token) => dashboardApi.putReactionRole(token, guildId, name, panel));
}

export async function deleteReactionRoleAction(guildId: string, name: string) {
  return write((token) => done(dashboardApi.deleteReactionRole(token, guildId, name)));
}

// Social notifications

export async function createAlertAction(guildId: string, alert: S["DashboardAlertCreate"]) {
  return write((token) => dashboardApi.createAlert(token, guildId, alert));
}

export async function toggleAlertAction(guildId: string, alertId: number, enabled: boolean) {
  return write((token) => dashboardApi.patchAlert(token, guildId, alertId, { enabled }));
}

export async function deleteAlertAction(guildId: string, alertId: number) {
  return write((token) => done(dashboardApi.deleteAlert(token, guildId, alertId)));
}

// Protection

export async function saveProtectionAction(
  guildId: string,
  patch: { defense?: S["ServerDefenseConfig"]; bearTrapChannelId?: string | null },
): Promise<ActionResult> {
  return write(async (token) => {
    const { defense, bearTrapChannelId } = patch;
    if (defense) {
      // The bot records the verification panel's message here; the form doesn't know it.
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
          message_id: current.verification?.message_id,
        },
      });
    }
    if (bearTrapChannelId !== undefined) {
      await dashboardApi.putBearTrap(token, guildId, { channel_id: bearTrapChannelId });
    }
    return null;
  });
}

// Leveling

export async function saveLevelConfigAction(guildId: string, patch: S["LevelConfigUpdate"]) {
  return write((token) => dashboardApi.patchLevelConfig(token, guildId, patch));
}

export async function addLevelRewardAction(guildId: string, reward: S["LevelReward"]) {
  return write((token) => done(dashboardApi.createLevelReward(token, guildId, reward)));
}

export async function deleteLevelRewardAction(guildId: string, level: number, roleId: string) {
  return write((token) => done(dashboardApi.deleteLevelReward(token, guildId, level, roleId)));
}

export async function setLevelOverrideAction(
  guildId: string,
  kind: "channel" | "role",
  targetId: string,
  patch: S["LevelOverrideUpdate"],
) {
  return write((token) => dashboardApi.patchLevelOverride(token, guildId, kind, targetId, patch));
}

// Snapshots

export async function deleteSnapshotAction(guildId: string, code: string) {
  return write((token) => done(dashboardApi.deleteSnapshot(token, guildId, code)));
}
