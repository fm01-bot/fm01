/**
 * A fake, in-memory Dashboard API for working on the pages without a Discord sign-in or a running backend.
 * Only on outside production with `DASHBOARD_DEV_PREVIEW=1`. Writes last until the server restarts.
 * This file answers the requests; the data is in `dev-preview-fixtures.ts`.
 *
 * shortcut: it doesn't validate like the API does (limits, hierarchy, permissions), so check error paths against the
 * real API.
 */
import type { components } from "@fm01/api";
import type { AutoModFeature } from "@/lib/automod";
import { channels, emojis, guilds, members, roles, seed } from "@/lib/dev-preview-fixtures";
import { ApiError } from "@/lib/errors";
import { ALL_LOG_EVENTS, ALL_LOG_MODULES, expandEnabledModules } from "@/lib/log-events";
import type { MemberSummary } from "@/lib/members";

type S = components["schemas"];

export const DEV_PREVIEW_PATH = "/test";
const DEV_PREVIEW_TOKEN = "dev-preview";

export function devPreviewEnabled(): boolean {
  return process.env.NODE_ENV !== "production" && process.env.DASHBOARD_DEV_PREVIEW === "1";
}

export function isDevPreviewSession(token: string): boolean {
  return devPreviewEnabled() && token === DEV_PREVIEW_TOKEN;
}

export const devPreviewSession = {
  token: DEV_PREVIEW_TOKEN,
  user: { id: "210000000000000001", username: "alex", global_name: "alex", avatar: null } satisfies S["DashboardUser"],
};

/**
 * Members a picker can offer. The API has no member search, so outside the preview this is only the signed-in user;
 * pickers accept a pasted ID for anyone else.
 */
export function getKnownMembers(guildId: string, sessionUser: S["DashboardUser"]): MemberSummary[] {
  void guildId;
  if (devPreviewEnabled() && sessionUser.id === devPreviewSession.user.id) return members;
  return [{ id: sessionUser.id, username: sessionUser.username, avatar: sessionUser.avatar ?? null }];
}

// On `globalThis` so writes survive hot reloads.
const store = globalThis as typeof globalThis & { fm01DevPreview?: Map<string, ReturnType<typeof seed>> };

const notFound = () => new ApiError(404, "not_found", "no such fixture");

function found<T>(value: T | undefined): T {
  if (value === undefined) throw notFound();
  return value;
}

function remove<T>(list: T[], matches: (item: T) => boolean): void {
  const index = list.findIndex(matches);
  if (index < 0) throw notFound();
  list.splice(index, 1);
}

/** Answers one Dashboard API request from the fixtures. `endpoint` is the path after `/dashboard`. */
export function devPreviewRequest(
  method: string,
  endpoint: string,
  body?: unknown,
  query: Record<string, string | number | null | undefined> = {},
): unknown {
  // Round-trip like the network would, which also drops `undefined` fields. A request without a body passes its query.
  const input = JSON.parse(JSON.stringify(body ?? query));
  const result = route(method, endpoint.split("/").slice(1).map(decodeURIComponent), input, query);
  return result === undefined ? undefined : structuredClone(result);
}

function route(
  method: string,
  parts: string[],
  body: any, // eslint-disable-line @typescript-eslint/no-explicit-any
  query: Record<string, string | number | null | undefined>,
): unknown {
  if (parts[0] === "me") return devPreviewSession.user;
  if (parts[0] === "auth") return undefined;
  if (parts[0] === "users" && parts[1] === "lookup") {
    const ids = new Set<string>(Array.isArray(body?.user_ids) ? body.user_ids : []);
    return members
      .filter((m) => ids.has(m.id))
      .map((m): S["DashboardUser"] => ({ id: m.id, username: m.username, global_name: m.username, avatar: m.avatar }));
  }
  if (parts.length === 1) {
    return guilds.map((item) => ({
      ...item,
      first_setup_pending: item.first_setup_pending && !store.fm01DevPreview?.get(item.id)?.firstSetupDone,
    }));
  }

  const [, guildId, area, ...rest] = parts;
  if (!guilds.some((item) => item.id === guildId && item.is_in_server)) throw notFound();
  const all = (store.fm01DevPreview ??= new Map<string, ReturnType<typeof seed>>());
  let data = all.get(guildId);
  if (!data) all.set(guildId, (data = seed(guildId)));

  const page = <T>(items: T[]) => {
    const offset = Number(query.offset ?? 0);
    return items.slice(offset, offset + Number(query.limit ?? 100));
  };

  switch (area) {
    case "setup":
      return {
        is_setup: guilds.find((item) => item.id === guildId)!.is_setup,
        mfa_required: true,
        verification_enabled: true,
        everyone_no_mod_perms: true,
        everyone_read_history: true,
        single_admin_role: false,
        everyone_no_external_apps: false,
      } satisfies S["GuildSetupStatus"];
    case "channels":
      return channels;
    case "roles":
      return roles;
    case "emojis":
      return emojis;
    case "temp-roles":
      return data.tempRoles;
    case "giveaways":
    case "suggestions":
      if (rest.length) throw notFound();
      return [];
    case "tickets": {
      const status = query.status ?? "all";
      return page(data.tickets.filter((t) => status === "all" || t.closed === (status === "closed")));
    }
    case "cases": {
      if (rest[0]) {
        const item = found(data.cases.find((c) => c.case_id === rest[0]));
        if (method === "PATCH") Object.assign(item, body);
        return item;
      }
      const which = query.which ?? "all";
      const expired = (c: S["CaseRecord"]) => !!c.expires && Date.parse(c.expires) < Date.now();
      return page(
        data.cases.filter(
          (c) =>
            (!query.user_id || c.user_id === query.user_id) &&
            (!query.type || c.type === Number(query.type)) &&
            (which === "all" ||
              (which === "open" && c.active) ||
              (which === "active" && c.active && !expired(c)) ||
              (which === "expired" && (!c.active || expired(c)))),
        ),
      );
    }
    case "economy": {
      const balance = (userId: string) => (data.balances[userId] ??= { cash: 0, bank: 0 });
      if (rest[0] === "accounts") return balance(rest[1]);
      if (rest[0] === "leaderboard") {
        return Object.entries(data.balances)
          .map(([user_id, b]) => ({ user_id, ...b }))
          .sort((a, b) => b.cash + b.bank - (a.cash + a.bank))
          .slice(0, Number(query.limit ?? 10));
      }
      const account = balance(body.user_id);
      const wallet = body.wallet === "bank" ? "bank" : "cash";
      if (rest[0] === "add-money") account[wallet] += body.amount;
      else if (account[wallet] < body.amount) throw new ApiError(409, "insufficient_funds", "not enough money");
      else account[wallet] -= body.amount;
      return account;
    }
    case "levels":
      return { total: data.levels.length, entries: page(data.levels) };
    case "snapshots":
      if (method === "DELETE") return remove(data.snapshots, (s) => s.code === rest[0]);
      return rest[0] ? found(data.snapshots.find((s) => s.code === rest[0])) : data.snapshots;
    case "settings":
      if (rest[0] === "first-setup") {
        data.firstSetupDone = true;
        return undefined;
      }
      return settingsRoute(method, rest, body, data);
  }
  throw notFound();
}

function settingsRoute(
  method: string,
  [name, ...rest]: string[],
  body: any, // eslint-disable-line @typescript-eslint/no-explicit-any
  data: ReturnType<typeof seed>,
): unknown {
  const log = data.settings["log/config"] as Required<S["LogConfig"]>;

  if (name === "automod") {
    const { automod } = data;
    const [part, feature] = rest as [string, AutoModFeature | undefined];
    if (method === "GET") return automod;
    if (part === "config") automod.enabled = body.enabled;
    if (part === "features") Object.assign(automod.settings.rules[feature!], body);
    if (part === "bypasses") {
      const { scope, ...changes } = body;
      const target =
        scope === "global" ? automod.settings.bypasses.global : automod.settings.bypasses.features[scope as AutoModFeature];
      Object.assign(target, changes);
    }
    if (part === "actions") {
      const { scope = "default", ...changes } = body;
      const { actions } = automod.settings;
      const target = scope === "default" ? actions.default : (actions.features[scope as AutoModFeature] ??= {});
      Object.assign(target, changes);
    }
    return automod;
  }

  if (name === "log" && rest[0] === "modules") {
    const enabled = expandEnabledModules(log.modules);
    if (body.enable?.includes(ALL_LOG_MODULES)) log.modules = [ALL_LOG_MODULES];
    else {
      for (const event of body.enable ?? []) enabled.add(event);
      for (const event of body.disable ?? []) enabled.delete(event);
      log.modules = body.enable?.length || body.disable?.length ? ALL_LOG_EVENTS.filter((e) => enabled.has(e)) : log.modules;
    }
    return log;
  }
  if (name === "log" && rest[0] === "channels") {
    if (body.channel_id) log.channels[rest[1]] = body.channel_id;
    else delete log.channels[rest[1]];
    return log;
  }
  if (name === "log" && method === "DELETE") {
    Object.assign(log, { enabled: true, channel_id: null, channels: {}, excluded_channels: [], modules: ["*"] });
    return undefined;
  }

  if (name === "starboards") {
    const [boardName, sub, messageId] = rest;
    if (!boardName) {
      if (method === "GET") return data.starboards;
      if (data.starboards.some((b) => b.name === body.name)) {
        throw new ApiError(409, "starboard_name_taken", "name taken");
      }
      data.starboards.push(body);
      return body;
    }
    if (sub === "blocks") {
      const blocks = (data.starboardBlocks[boardName] ??= []);
      return method === "DELETE" ? remove(blocks, (b) => b.message_id === messageId) : blocks;
    }
    if (method === "DELETE") return remove(data.starboards, (b) => b.name === boardName);
    return Object.assign(found(data.starboards.find((b) => b.name === boardName)), body);
  }

  if (name === "shop") {
    const [, itemName] = rest;
    if (method === "DELETE") return remove(data.shop, (i) => i.name === itemName);
    if (method === "GET") return data.shop;
    if (data.shop.some((i) => i.name === body.name)) throw new ApiError(409, "shop_item_taken", "name taken");
    const item = { ...body, creator_id: devPreviewSession.user.id };
    data.shop.push(item);
    return item;
  }

  if (name === "reaction-roles") {
    const [panelName] = rest;
    const panels = data.reactionRoles;
    if (method === "GET") return panels;
    if (method === "DELETE") return remove(panels, (p) => p.name === panelName);
    if (panels.some((p) => p.name === body.name && p.name !== panelName)) {
      throw new ApiError(409, "reaction_role_name_taken", "name taken");
    }
    if (method === "POST") panels.push(body);
    else {
      const index = panels.findIndex((p) => p.name === panelName);
      if (index < 0) throw notFound();
      panels[index] = body;
    }
    return body;
  }

  if (name === "alerts") {
    const id = Number(rest[1]);
    if (method === "GET") return data.alerts;
    if (method === "DELETE") return remove(data.alerts, (a) => a.id === id);
    if (method === "PATCH") return Object.assign(found(data.alerts.find((a) => a.id === id)), body);
    if (data.alerts.length >= 5) throw new ApiError(409, "alert_limit", "too many alerts");
    const alert = {
      ...body,
      id: Math.max(0, ...data.alerts.map((a) => a.id)) + 1,
      guild_id: data.cases[0]?.guild_id ?? "",
      enabled: true,
      created_at: new Date().toISOString(),
    };
    data.alerts.push(alert);
    return alert;
  }

  if (name === "levels" && rest[0] === "rewards") {
    const level = Number(rest[1]);
    if (method === "GET") return data.levelRewards;
    if (method === "POST") {
      if (!data.levelRewards.some((r) => r.level === body.level && r.role_id === body.role_id)) {
        data.levelRewards.push(body);
        data.levelRewards.sort((a, b) => a.level - b.level);
      }
      return undefined;
    }
    // Without a role ID the API removes every reward of the level.
    data.levelRewards = data.levelRewards.filter((r) => r.level !== level || (body.role_id && r.role_id !== body.role_id));
    return undefined;
  }
  if (name === "levels" && rest[0] === "overrides") {
    if (method === "GET") return data.levelOverrides;
    const [, kind, id] = rest;
    const list = data.levelOverrides[kind === "role" ? "roles" : "channels"];
    let entry = list.find((o) => o.id === id);
    if (!entry) list.push((entry = { id, ignored: false, multiplier: 1 }));
    return Object.assign(entry, body);
  }

  if (name === "server-stats" && method !== "GET") {
    const nextChannels = (body.channels ?? []).map((entry: S["DashboardStatsChannel"], i: number) => {
      if (entry.channel_id) return entry;
      const id = String(BigInt("390000000000000000") + BigInt(Date.now() % 100_000) * BigInt(10) + BigInt(i));
      channels.push({ id, name: entry.template.replace("{count}", "0"), type: "voice", position: channels.length, parent_id: null });
      return { ...entry, channel_id: id };
    });
    const saved = { channels: nextChannels } as S["ServerStatsConfig"];
    data.settings["server-stats"] = saved;
    return saved;
  }

  const key = [name, ...rest].join("/");
  const current = data.settings[key];
  if (!current) throw notFound();
  if (method !== "GET") Object.assign(current, body);
  return current;
}

