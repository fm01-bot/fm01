/**
 * A fake, in-memory Dashboard API for working on the pages without a Discord sign-in or a running backend.
 * Only on outside production with `DASHBOARD_DEV_PREVIEW=1`. Writes last until the server restarts.
 *
 * shortcut: it doesn't validate like the API does (limits, hierarchy, permissions), so check error paths against the
 * real API.
 */
import type { components } from "@fm01/api";
import { parseAutoModSettings, type AutoModFeature } from "@/lib/automod";
import { ApiError } from "@/lib/errors";
import { levelProgressFromTotalXp } from "@/lib/leveling";
import { ALL_LOG_EVENTS, ALL_LOG_MODULES, expandEnabledModules } from "@/lib/log-events";

type S = components["schemas"];
export type MemberSummary = { id: string; username: string; avatar: string | null };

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

const member = (n: number, username: string): MemberSummary => ({
  id: `21000000000000000${n}`,
  username,
  avatar: null,
});
const members = [
  member(1, "alex"),
  member(2, "lumi"),
  member(3, "kristof"),
  member(4, "anna"),
  member(5, "spam_bot"),
  member(6, "raider"),
  member(7, "newbie"),
  member(8, "partner_bot"),
];
const [alex, lumi, kristof, anna, spamBot, raider, newbie, partnerBot] = members.map((m) => m.id);

/**
 * Members a picker can offer. The API has no member search, so outside the preview this is only the signed-in user;
 * pickers accept a pasted ID for anyone else.
 */
export function getKnownMembers(guildId: string, sessionUser: S["DashboardUser"]): MemberSummary[] {
  void guildId;
  if (devPreviewEnabled() && sessionUser.id === devPreviewSession.user.id) return members;
  return [{ id: sessionUser.id, username: sessionUser.username, avatar: sessionUser.avatar ?? null }];
}

const guild = (n: number, name: string, inServer = true, setup = true): S["ManagedGuild"] => ({
  id: `11000000000000000${n}`,
  name,
  icon: null,
  is_in_server: inServer,
  is_setup: setup,
  first_setup_pending: false,
});
const guilds = [
  guild(1, "FM01 | SUPPORT"),
  guild(2, "Körte Birodalom"),
  guild(3, "silly tag"),
  guild(4, "Project Lumin", true, false),
  guild(5, "TECHNOSCOPE"),
  guild(6, "13.C Tanya, (gyp)"),
  guild(7, "omani lgbtqia+ community"),
  guild(8, "Firka", false, false),
  { ...guild(9, "Fresh Server", true, false), first_setup_pending: true },
];

const channelId = {
  welcome: "310000000000000001",
  general: "310000000000000002",
  modLogs: "310000000000000003",
  joinLogs: "310000000000000004",
  messageLogs: "310000000000000005",
  staff: "310000000000000006",
  botCommands: "310000000000000007",
  suggestions: "310000000000000008",
  starboard: "310000000000000009",
  bestMemes: "310000000000000010",
  levelUps: "310000000000000011",
  roles: "310000000000000012",
  verify: "310000000000000013",
  doNotPost: "310000000000000014",
  videos: "310000000000000015",
  streams: "310000000000000016",
  clips: "310000000000000017",
  ticketLogs: "310000000000000018",
  statsMembers: "310000000000000019",
  statsHumans: "310000000000000020",
  statsBoosts: "310000000000000021",
  statsSpare: "310000000000000022",
  adminCategory: "310000000000000023",
  ticketCategory: "310000000000000024",
};

const channel = (id: string, name: string, type = "text", position = 0): S["GuildChannel"] => ({
  id,
  name,
  type,
  position,
  parent_id: null,
});
const channels = [
  ...(
    [
      [channelId.welcome, "welcome"],
      [channelId.general, "general"],
      [channelId.modLogs, "mod-logs"],
      [channelId.joinLogs, "join-logs"],
      [channelId.messageLogs, "message-logs"],
      [channelId.staff, "staff"],
      [channelId.botCommands, "bot-commands"],
      [channelId.suggestions, "suggestions"],
      [channelId.starboard, "starboard"],
      [channelId.bestMemes, "best-memes"],
      [channelId.levelUps, "level-ups"],
      [channelId.roles, "roles"],
      [channelId.verify, "verify"],
      [channelId.doNotPost, "do-not-post"],
      [channelId.videos, "videos"],
      [channelId.streams, "streams"],
      [channelId.clips, "clips"],
      [channelId.ticketLogs, "ticket-logs"],
    ] as const
  ).map(([id, name], position) => channel(id, name, "text", position)),
  channel(channelId.statsMembers, "Members: 1,204", "voice", 30),
  channel(channelId.statsHumans, "Humans: 1,180", "voice", 31),
  channel(channelId.statsBoosts, "Boosts: 14", "voice", 32),
  channel(channelId.statsSpare, "Humans", "voice", 33),
  channel(channelId.adminCategory, "Admin", "category", 40),
  channel(channelId.ticketCategory, "Tickets", "category", 41),
];

const roleId = {
  member: "410000000000000001",
  notifications: "410000000000000002",
  bots: "410000000000000003",
  moderator: "410000000000000004",
  partner: "410000000000000005",
  announcements: "410000000000000006",
  events: "410000000000000007",
  gameNight: "410000000000000008",
  regular: "410000000000000009",
  level10: "410000000000000010",
  veteran: "410000000000000011",
  booster: "410000000000000012",
  vip: "410000000000000013",
  blue: "410000000000000014",
  verified: "410000000000000015",
  support: "410000000000000016",
  eventHost: "410000000000000017",
  muted: "410000000000000018",
};

const roles: S["GuildRole"][] = (
  [
    [roleId.moderator, "Moderator", 0x2ecc71],
    [roleId.support, "Support", 0x3498db],
    [roleId.member, "Member", 0x2ecc71],
    [roleId.notifications, "Notifications", 0xe67e22],
    [roleId.bots, "Bots", 0x95a5a6],
    [roleId.partner, "Partner", 0xf1c40f],
    [roleId.vip, "VIP", 0xf1c40f],
    [roleId.blue, "Blue", 0x3498db],
    [roleId.announcements, "Announcements", 0xe74c3c],
    [roleId.events, "Events", 0x9b59b6],
    [roleId.gameNight, "Game night", 0x1abc9c],
    [roleId.regular, "Regular", 0x3498db],
    [roleId.level10, "Level 10", 0x2ecc71],
    [roleId.veteran, "Veteran", 0xe67e22],
    [roleId.booster, "Booster", 0xf47fff],
    [roleId.verified, "Verified", 0x2ecc71],
    [roleId.eventHost, "Event host", 0x9b59b6],
    [roleId.muted, "Muted", 0x95a5a6],
  ] as const
).map(([id, name, color], i) => ({
  id,
  name,
  color,
  position: 30 - i,
  permissions: "0",
  managed: false,
  mentionable: false,
}));

const emojis: S["GuildEmoji"][] = [];

const day = 86_400_000;
const at = (offset: number) => new Date(Date.now() + offset).toISOString();

function seed(guildId: string) {
  const levels = [118_020, 84_510, 41_300, 16_880];
  return {
    firstSetupDone: false,
    // Endpoints that read and write one object, keyed by their path under `/settings/`.
    settings: {
      prefix: { prefix: "?!", mention: true } as S["Prefix"],
      locale: { locale: null, server_locale: guildId === "110000000000000002" ? "hu" : "en-US" } as S["DashboardLocale"],
      "greetings/join": {
        enabled: true,
        channel_id: channelId.welcome,
        message: "Welcome {user} to {server}!",
      } as S["GreetingConfig"],
      "greetings/leave": { enabled: false, channel_id: null, message: null } as S["GreetingConfig"],
      namedays: {
        enabled: true,
        channel_id: channelId.general,
        message: "Happy nameday, {names}!",
      } as S["NamedayConfig"],
      "server-stats": {
        channels: [
          { channel_id: channelId.statsMembers, metric: "members", template: "Members: {count}" },
          { channel_id: channelId.statsHumans, metric: "humans", template: "Humans: {count}" },
          { channel_id: channelId.statsBoosts, metric: "boosts", template: "Boosts: {count}" },
        ],
      } as S["ServerStatsConfig"],
      suggestions: { channel_id: channelId.suggestions, threads: true } as S["SuggestionConfig"],
      "log/config": {
        enabled: true,
        channel_id: channelId.modLogs,
        excluded_channels: [channelId.staff, channelId.botCommands],
        channels: {
          on_member_join: channelId.joinLogs,
          on_member_remove: channelId.joinLogs,
          on_message_delete: channelId.messageLogs,
        },
        modules: [
          "on_message_delete",
          "on_bulk_message_delete",
          "on_message_edit",
          "on_member_join",
          "on_member_remove",
          "on_member_update",
          "on_member_ban",
          "on_member_unban",
          "on_voice_state_update",
          "on_guild_role_create",
          "on_guild_role_update",
          "on_guild_role_delete",
          "on_guild_channel_create",
          "on_guild_channel_delete",
        ],
      } as S["LogConfig"],
      "case-retention/config": { retention: "keep" } as S["CaseRetention"],
      "case-escalation": { enabled: false, rules: [] } as S["CaseEscalationConfig"],
      "tickets/config": {
        enabled: true,
        category_id: channelId.ticketCategory,
        log_channel_id: channelId.ticketLogs,
        support_role_id: roleId.support,
        max_tickets: 2,
        topic_min_length: 5,
        topic_max_length: 100,
        description_min_length: 0,
        description_max_length: 1000,
        dm_transcript: true,
      } as S["TicketConfig"],
      autorole: { role_ids: [roleId.member, roleId.notifications], bot_role_ids: [roleId.bots] } as S["AutoRoles"],
      autonick: {
        rules: [
          { role_id: roleId.moderator, template: "[MOD] {display_name}" },
          { role_id: roleId.partner, template: "★ {name}" },
        ],
      } as S["AutoNickConfig"],
      defense: {
        antialt: { enabled: true, min_account_age_days: 7 },
        verification: {
          enabled: true,
          channel_id: channelId.verify,
          role_id: roleId.verified,
          mode: "image",
          max_attempts: 3,
          message_id: "510000000000000001",
        },
        whitelist: { enabled: false, user_ids: [alex, partnerBot] },
      } as S["ServerDefenseConfig"],
      "bear-trap": { channel_id: channelId.doNotPost, kicks: 27 } as S["BearTrap"],
      "levels/config": {
        enabled: true,
        min_xp: 15,
        max_xp: 25,
        cooldown: 60,
        multiplier: 1,
        stack_roles: false,
        message_mode: "channel",
        message_channel_id: channelId.levelUps,
        levelup_message: "GG {user}, you reached level {level}!",
      } as S["LevelConfig"],
    } as Record<string, object>,
    automod: {
      enabled: true,
      settings: parseAutoModSettings({
        rules: {
          phrase: { enabled: true, phrases: ["free nitro", "discord.gift"] },
          link: { enabled: true, allowlist: ["youtube.com", "github.com"] },
          invite: { enabled: false, allowlist: ["fm01"] },
          spam: { enabled: true, max_messages: 5, window_seconds: 10 },
          mention: { enabled: true, limit: 6 },
          lines: { enabled: false, limit: 30 },
        },
        bypasses: {
          global: {
            channels: [channelId.staff],
            categories: [channelId.adminCategory],
            roles: [roleId.moderator],
            users: [alex],
          },
        },
        actions: {
          default: { delete: true, case: null },
          features: {
            phrase: { case: { type: "warn", duration_seconds: 604_800, reason: "[AutoMod] Message contained forbidden phrase" } },
            invite: { case: { type: "warn", duration_seconds: 604_800, reason: "[AutoMod] Server invite link posted" } },
            spam: { case: { type: "mute", duration_seconds: 600, reason: "[AutoMod] Message spam threshold exceeded" } },
            mention: { case: { type: "warn", duration_seconds: 604_800, reason: "[AutoMod] Excessive mentions" } },
          },
        },
      }),
    },
    starboards: [
      {
        name: "hall-of-fame",
        channel_id: channelId.starboard,
        emoji: "⭐",
        threshold: 5,
        max_age_days: 7,
        enabled: true,
        channel_mode: "blocklist",
        channel_ids: [channelId.staff, channelId.botCommands],
      },
      {
        name: "memes",
        channel_id: channelId.bestMemes,
        emoji: "😂",
        threshold: 10,
        max_age_days: null,
        enabled: false,
        channel_mode: "blocklist",
        channel_ids: [],
      },
    ] as S["Starboard"][],
    starboardBlocks: { "hall-of-fame": [{ message_id: "520000000000000001" }] } as Record<string, S["StarboardBlock"][]>,
    shop: [
      { name: "VIP Pass", description: "Access to the VIP lounge", price: 5000, role_id: roleId.vip },
      { name: "Color: Blue", description: "Blue name color", price: 1200, role_id: roleId.blue },
      { name: "Coffee", description: "Buy the mods a coffee", price: 50, role_id: roleId.member },
    ].map((item) => ({ ...item, creator_id: alex })) as S["ShopItem"][],
    balances: {
      [alex]: { cash: 12_450, bank: 80_000 },
      [lumi]: { cash: 3100, bank: 40_200 },
      [kristof]: { cash: 800, bank: 22_000 },
      [anna]: { cash: 5400, bank: 9000 },
    } as Record<string, S["Balance"]>,
    cases: (
      [
        [48, 4, spamBot, "Advertising", 4],
        [47, 2, lumi, "Spamming in #general", 5],
        [46, 1, kristof, "Off-topic in #help", 6],
        [45, 3, anna, "Alt account", 8],
        [44, 5, raider, "Raid", 12],
      ] as const
    ).map(([caseId, type, userId, reason, daysAgo]) => ({
      case_id: String(caseId),
      guild_id: guildId,
      type,
      user_id: userId,
      moderator_id: alex,
      reason,
      message: null,
      active: true,
      created: at(-daysAgo * day),
      expires: type === 2 ? at(-daysAgo * day + 3_600_000) : null,
    })) as S["CaseRecord"][],
    tempRoles: [
      { id: 1, guild_id: guildId, user_id: lumi, role_id: roleId.eventHost, expires: at(3 * day) },
      { id: 2, guild_id: guildId, user_id: anna, role_id: roleId.muted, expires: at(2 * 3_600_000) },
    ] as S["TempRole"][],
    tickets: [
      { id: 19, user_id: newbie, title: "Can't verify", closed: false },
      { id: 18, user_id: raider, title: "Ban appeal", closed: true },
    ].map((ticket) => ({
      ...ticket,
      guild_id: guildId,
      channel_id: channelId.general,
      description: ticket.title,
      archived: false,
      created_at: at(-2 * day),
    })) as S["Ticket"][],
    reactionRoles: [
      {
        kind: "select",
        name: "colors",
        channel_id: channelId.roles,
        enabled: true,
        exclusive: true,
        title: "Pick a color",
        description: null,
        options: [{ role_id: roleId.blue, label: "Blue", emoji: "🔵" }],
      },
      {
        kind: "reactions",
        name: "pings",
        channel_id: channelId.roles,
        enabled: true,
        exclusive: false,
        title: "Pick your pings",
        description: null,
        options: [
          { role_id: roleId.announcements, emoji: "📢" },
          { role_id: roleId.events, emoji: "🎉" },
          { role_id: roleId.gameNight, emoji: "🎮" },
        ],
      },
      {
        kind: "select",
        name: "pronouns",
        channel_id: channelId.roles,
        enabled: false,
        exclusive: false,
        title: "Pronouns",
        description: null,
        options: [{ role_id: roleId.member, label: "they/them" }],
      },
    ] as (S["ReactionsPanel"] | S["SelectPanel"])[],
    alerts: (
      [
        [1, "youtube", "@fm01dev", channelId.videos, true],
        [2, "twitch", "fm01live", channelId.streams, true],
        [3, "tiktok", "@fm01", channelId.clips, false],
      ] as const
    ).map(([id, platform, account, target, enabled]) => ({
      id,
      guild_id: guildId,
      platform,
      channel_account: account,
      target_channel_id: target,
      enabled,
      created_at: at(-30 * day),
    })) as S["MediaAlert"][],
    levelRewards: [
      { level: 5, role_id: roleId.regular },
      { level: 10, role_id: roleId.level10 },
      { level: 25, role_id: roleId.veteran },
    ] as S["LevelReward"][],
    levelOverrides: {
      channels: [{ id: channelId.botCommands, ignored: true, multiplier: 1 }],
      roles: [{ id: roleId.booster, ignored: false, multiplier: 2 }],
    } as Required<S["LevelOverrides"]>,
    levels: [alex, lumi, kristof, anna].map((user_id, i) => ({
      user_id,
      xp: levels[i],
      level: levelProgressFromTotalXp(levels[i]).level,
      rank: i + 1,
    })) as S["MemberLevel"][],
    snapshots: (
      [
        ["Before AutoMod changes", "K7Q2-9XLM", alex, 4],
        ["Launch setup", "B3T8-1PZA", lumi, 23],
        ["Empty template", "Q0D4-7RNE", alex, 73],
      ] as const
    ).map(([name, code, author_id, daysAgo]) => ({
      name,
      code,
      author_id,
      guild_id: guildId,
      date: at(-daysAgo * day),
      payload: {},
    })) as S["Snapshot"][],
  };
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
