import "server-only";
import type { components } from "@fm01/api";
import { quoteLargeSnowflakeInts, type AutoModFeature } from "@/lib/automod";
import { API_URL } from "@/lib/config";
import { devPreviewRequest, getKnownMembers, isDevPreviewSession } from "@/lib/dev-preview";
import type { MemberSummary } from "@/lib/members";
import { ApiError } from "@/lib/errors";
import { isSnowflake } from "@/lib/guilds";

export { ApiError };

type S = components["schemas"];
export type ReactionRolePanel = S["ReactionsPanel"] | S["SelectPanel"];
export type FeatureUpdate =
  | S["PhraseRuleUpdate"]
  | S["LinkRuleUpdate"]
  | S["InviteRuleUpdate"]
  | S["SpamRuleUpdate"]
  | S["MentionRuleUpdate"]
  | S["LinesRuleUpdate"];
export type CaseQuery = {
  which?: "open" | "active" | "expired" | "all";
  type?: number;
  user_id?: string;
  offset?: number;
  limit?: number;
};
type Page = { offset?: number; limit?: number };
type Query = Record<string, string | number | null | undefined>;

/** Builds a path with every value encoded, so an argument can't change which endpoint is called. */
function path(parts: TemplateStringsArray, ...values: (string | number)[]): string {
  return parts.reduce((result, part, i) => {
    if (i === 0) return part;
    const value = String(values[i - 1]);
    if (value === "" || value === "." || value === "..") throw new ApiError(422, "invalid_request", "bad path value");
    return result + encodeURIComponent(value) + part;
  }, "");
}

async function request<T>(
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
  endpoint: string,
  { token, body, query }: { token?: string; body?: unknown; query?: Query } = {},
): Promise<T> {
  if (token && isDevPreviewSession(token)) return devPreviewRequest(method, endpoint, body, query) as T;

  const url = new URL(`/dashboard${endpoint}`, API_URL);
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null) url.searchParams.set(key, String(value));
  }
  const response = await fetch(url, {
    method,
    cache: "no-store",
    headers: {
      ...(token && { authorization: `Bearer ${token}` }),
      ...(body !== undefined && { "content-type": "application/json" }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(10_000),
  }).catch(() => {
    throw new ApiError(503, "api_unavailable", "the API can't be reached");
  });

  if (!response.ok) {
    const error = (await response.json().catch(() => null)) as Partial<S["ErrorBody"]> | null;
    throw new ApiError(response.status, error?.code ?? "api_unavailable", error?.message ?? response.statusText);
  }
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  // AutoMod's bypass IDs are JSON numbers too large for JavaScript.
  return JSON.parse(endpoint.includes("/automod/") ? quoteLargeSnowflakeInts(text) : text) as T;
}

const get = <T>(token: string, endpoint: string, query?: Query) => request<T>("GET", endpoint, { token, query });
const post = <T>(token: string, endpoint: string, body?: unknown) => request<T>("POST", endpoint, { token, body });
const put = <T>(token: string, endpoint: string, body: unknown) => request<T>("PUT", endpoint, { token, body });
const patch = <T>(token: string, endpoint: string, body: unknown) => request<T>("PATCH", endpoint, { token, body });
const del = (token: string, endpoint: string, query?: Query) => request<void>("DELETE", endpoint, { token, query });

const g = (guildId: string) => path`/guilds/${guildId}`;
const settings = (guildId: string) => `${g(guildId)}/settings`;

/** Every Dashboard API endpoint. `t` is the dashboard session token, `id` the guild ID. */
export const dashboardApi = {
  exchange: (body: S["SessionExchange"]) => request<S["SessionGrant"]>("POST", "/auth/exchange", { body }),
  logout: (t: string) => post<void>(t, "/auth/logout"),
  me: (t: string) => get<S["DashboardUser"]>(t, "/me"),
  lookupUsers: (t: string, userIds: string[]) =>
    post<S["DashboardUser"][]>(t, "/users/lookup", { user_ids: userIds } satisfies S["UserLookup"]),
  guilds: (t: string) => get<S["ManagedGuild"][]>(t, "/guilds"),
  guildSetup: (t: string, id: string) => get<S["GuildSetupStatus"]>(t, `${g(id)}/setup`),
  guildChannels: (t: string, id: string) => get<S["GuildChannel"][]>(t, `${g(id)}/channels`),
  guildRoles: (t: string, id: string) => get<S["GuildRole"][]>(t, `${g(id)}/roles`),
  guildEmojis: (t: string, id: string) => get<S["GuildEmoji"][]>(t, `${g(id)}/emojis`),

  finishFirstSetup: (t: string, id: string) => del(t, `${settings(id)}/first-setup`),
  getPrefix: (t: string, id: string) => get<S["Prefix"]>(t, `${settings(id)}/prefix`),
  putPrefix: (t: string, id: string, body: S["Prefix"]) => put<S["Prefix"]>(t, `${settings(id)}/prefix`, body),
  getLocale: (t: string, id: string) => get<S["DashboardLocale"]>(t, `${settings(id)}/locale`),
  putLocale: (t: string, id: string, body: S["LocaleOverride"]) =>
    put<S["LocaleOverride"]>(t, `${settings(id)}/locale`, body),
  getGreeting: (t: string, id: string, kind: "join" | "leave") =>
    get<S["GreetingConfig"]>(t, settings(id) + path`/greetings/${kind}`),
  patchGreeting: (t: string, id: string, kind: "join" | "leave", body: S["DashboardGreetingUpdate"]) =>
    patch<S["GreetingConfig"]>(t, settings(id) + path`/greetings/${kind}`, body),
  getNamedays: (t: string, id: string) => get<S["NamedayConfig"]>(t, `${settings(id)}/namedays`),
  putNamedays: (t: string, id: string, body: S["NamedayConfig"]) =>
    put<S["NamedayConfig"]>(t, `${settings(id)}/namedays`, body),
  getServerStats: (t: string, id: string) => get<S["ServerStatsConfig"]>(t, `${settings(id)}/server-stats`),
  putServerStats: (t: string, id: string, body: S["DashboardServerStatsConfig"]) =>
    put<S["ServerStatsConfig"]>(t, `${settings(id)}/server-stats`, body),
  getSuggestionsConfig: (t: string, id: string) => get<S["SuggestionConfig"]>(t, `${settings(id)}/suggestions`),
  putSuggestionsConfig: (t: string, id: string, body: S["SuggestionConfig"]) =>
    put<S["SuggestionConfig"]>(t, `${settings(id)}/suggestions`, body),
  getSuggestions: (t: string, id: string, query?: Page & { status?: "open" | "approved" | "denied" | "all" }) =>
    get<S["Suggestion"][]>(t, `${g(id)}/suggestions`, query),
  getSuggestion: (t: string, id: string, number: number) =>
    get<S["Suggestion"]>(t, g(id) + path`/suggestions/${number}`),
  getStarboards: (t: string, id: string) => get<S["Starboard"][]>(t, `${settings(id)}/starboards`),
  createStarboard: (t: string, id: string, body: S["Starboard"]) =>
    post<S["Starboard"]>(t, `${settings(id)}/starboards`, body),
  patchStarboard: (t: string, id: string, name: string, body: S["StarboardUpdate"]) =>
    patch<S["Starboard"]>(t, settings(id) + path`/starboards/${name}`, body),
  deleteStarboard: (t: string, id: string, name: string) => del(t, settings(id) + path`/starboards/${name}`),
  getStarboardBlocks: (t: string, id: string, name: string) =>
    get<S["StarboardBlock"][]>(t, settings(id) + path`/starboards/${name}/blocks`),
  unblockStarboardEntry: (t: string, id: string, name: string, messageId: string) =>
    del(t, settings(id) + path`/starboards/${name}/blocks/${messageId}`),
  getGiveaways: (t: string, id: string, query?: Page & { status?: "active" | "ended" | "cancelled" }) =>
    get<S["GiveawayRecord"][]>(t, `${g(id)}/giveaways`, query),
  getGiveaway: (t: string, id: string, giveawayId: number) =>
    get<S["GiveawayRecord"]>(t, g(id) + path`/giveaways/${giveawayId}`),

  getShopItems: (t: string, id: string) => get<S["ShopItem"][]>(t, `${settings(id)}/shop/items`),
  createShopItem: (t: string, id: string, body: S["ShopItemCreate"]) =>
    post<S["ShopItem"]>(t, `${settings(id)}/shop/items`, body),
  deleteShopItem: (t: string, id: string, name: string) => del(t, settings(id) + path`/shop/items/${name}`),
  getEconomyLeaderboard: (t: string, id: string, limit?: number) =>
    get<S["LeaderboardEntry"][]>(t, `${g(id)}/economy/leaderboard`, { limit }),
  getBalance: (t: string, id: string, userId: string) =>
    get<S["Balance"]>(t, g(id) + path`/economy/accounts/${userId}`),
  addMoney: (t: string, id: string, body: S["AddMoneyRequest"]) =>
    post<S["Balance"]>(t, `${g(id)}/economy/add-money`, body),
  removeMoney: (t: string, id: string, body: S["RemoveMoneyRequest"]) =>
    post<S["Balance"]>(t, `${g(id)}/economy/remove-money`, body),

  getLogConfig: (t: string, id: string) => get<S["LogConfig"]>(t, `${settings(id)}/log/config`),
  patchLogConfig: (t: string, id: string, body: S["LogConfigUpdate"]) =>
    patch<S["LogConfig"]>(t, `${settings(id)}/log/config`, body),
  deleteLogConfig: (t: string, id: string) => del(t, `${settings(id)}/log/config`),
  patchLogModules: (t: string, id: string, body: S["LogModulesUpdate"]) =>
    patch<S["LogConfig"]>(t, `${settings(id)}/log/modules`, body),
  putLogEventChannel: (t: string, id: string, event: string, body: S["LogEventChannelUpdate"]) =>
    put<S["LogConfig"]>(t, settings(id) + path`/log/channels/${event}`, body),

  getCaseRetention: (t: string, id: string) => get<S["CaseRetention"]>(t, `${settings(id)}/case-retention/config`),
  putCaseRetention: (t: string, id: string, body: S["CaseRetention"]) =>
    put<S["CaseRetention"]>(t, `${settings(id)}/case-retention/config`, body),
  getCaseEscalation: (t: string, id: string) => get<S["CaseEscalationConfig"]>(t, `${settings(id)}/case-escalation`),
  putCaseEscalation: (t: string, id: string, body: S["CaseEscalationConfig"]) =>
    put<S["CaseEscalationConfig"]>(t, `${settings(id)}/case-escalation`, body),
  getCases: (t: string, id: string, query?: CaseQuery) => get<S["CaseRecord"][]>(t, `${g(id)}/cases`, query),
  getCase: (t: string, id: string, caseId: string) => get<S["CaseRecord"]>(t, g(id) + path`/cases/${caseId}`),
  patchCase: (t: string, id: string, caseId: string, body: S["CasePatch"]) =>
    patch<S["CaseRecord"]>(t, g(id) + path`/cases/${caseId}`, body),
  getTempRoles: (t: string, id: string) => get<S["TempRole"][]>(t, `${g(id)}/temp-roles`),
  getAutoMod: (t: string, id: string) => get<S["AutoModConfig"]>(t, `${settings(id)}/automod/config`),
  patchAutoModEnabled: (t: string, id: string, enabled: boolean) =>
    patch<S["AutoModConfig"]>(t, `${settings(id)}/automod/config`, { enabled }),
  patchAutoModFeature: (t: string, id: string, feature: AutoModFeature, body: FeatureUpdate) =>
    patch<S["AutoModConfig"]>(t, settings(id) + path`/automod/features/${feature}`, body),
  patchAutoModBypasses: (t: string, id: string, body: S["AutoModBypassesPatch"]) =>
    patch<S["AutoModConfig"]>(t, `${settings(id)}/automod/bypasses`, body),
  patchAutoModActions: (t: string, id: string, body: Partial<S["AutoModActionsPatch"]>) =>
    patch<S["AutoModConfig"]>(t, `${settings(id)}/automod/actions`, body),
  getTicketConfig: (t: string, id: string) => get<S["TicketConfig"]>(t, `${settings(id)}/tickets/config`),
  patchTicketConfig: (t: string, id: string, body: S["TicketConfigUpdate"]) =>
    patch<S["TicketConfig"]>(t, `${settings(id)}/tickets/config`, body),
  getTickets: (t: string, id: string, query?: Page & { status?: "open" | "closed" | "all" }) =>
    get<S["Ticket"][]>(t, `${g(id)}/tickets`, query),

  getAutorole: (t: string, id: string) => get<S["AutoRoles"]>(t, `${settings(id)}/autorole`),
  putAutorole: (t: string, id: string, body: S["AutoRoles"]) => put<S["AutoRoles"]>(t, `${settings(id)}/autorole`, body),
  getAutonick: (t: string, id: string) => get<S["AutoNickConfig"]>(t, `${settings(id)}/autonick`),
  putAutonick: (t: string, id: string, body: S["AutoNickConfig"]) =>
    put<S["AutoNickConfig"]>(t, `${settings(id)}/autonick`, body),
  getReactionRoles: (t: string, id: string) => get<ReactionRolePanel[]>(t, `${settings(id)}/reaction-roles`),
  createReactionRole: (t: string, id: string, body: ReactionRolePanel) =>
    post<ReactionRolePanel>(t, `${settings(id)}/reaction-roles`, body),
  putReactionRole: (t: string, id: string, name: string, body: ReactionRolePanel) =>
    put<ReactionRolePanel>(t, settings(id) + path`/reaction-roles/${name}`, body),
  deleteReactionRole: (t: string, id: string, name: string) => del(t, settings(id) + path`/reaction-roles/${name}`),

  getAlerts: (t: string, id: string) => get<S["MediaAlert"][]>(t, `${settings(id)}/alerts/items`),
  createAlert: (t: string, id: string, body: S["DashboardAlertCreate"]) =>
    post<S["MediaAlert"]>(t, `${settings(id)}/alerts/items`, body),
  patchAlert: (t: string, id: string, alertId: number, body: S["AlertEnabled"]) =>
    patch<S["MediaAlert"]>(t, settings(id) + path`/alerts/items/${alertId}`, body),
  deleteAlert: (t: string, id: string, alertId: number) => del(t, settings(id) + path`/alerts/items/${alertId}`),

  getDefense: (t: string, id: string) => get<S["ServerDefenseConfig"]>(t, `${settings(id)}/defense`),
  putDefense: (t: string, id: string, body: S["ServerDefenseConfig"]) =>
    put<S["ServerDefenseConfig"]>(t, `${settings(id)}/defense`, body),
  getBearTrap: (t: string, id: string) => get<S["BearTrap"]>(t, `${settings(id)}/bear-trap`),
  putBearTrap: (t: string, id: string, body: S["BearTrapChannel"]) =>
    put<S["BearTrap"]>(t, `${settings(id)}/bear-trap`, body),

  getLevelConfig: (t: string, id: string) => get<S["LevelConfig"]>(t, `${settings(id)}/levels/config`),
  patchLevelConfig: (t: string, id: string, body: S["LevelConfigUpdate"]) =>
    patch<S["LevelConfig"]>(t, `${settings(id)}/levels/config`, body),
  getLevelRewards: (t: string, id: string) => get<S["LevelReward"][]>(t, `${settings(id)}/levels/rewards`),
  createLevelReward: (t: string, id: string, body: S["LevelReward"]) =>
    post<void>(t, `${settings(id)}/levels/rewards`, body),
  deleteLevelReward: (t: string, id: string, level: number, roleId?: string) =>
    del(t, settings(id) + path`/levels/rewards/${level}`, { role_id: roleId }),
  getLevelOverrides: (t: string, id: string) => get<S["LevelOverrides"]>(t, `${settings(id)}/levels/overrides`),
  patchLevelOverride: (
    t: string,
    id: string,
    kind: "channel" | "role",
    targetId: string,
    body: S["LevelOverrideUpdate"],
  ) => patch<S["LevelOverride"]>(t, settings(id) + path`/levels/overrides/${kind}/${targetId}`, body),
  getLevelLeaderboard: (t: string, id: string, query?: Page) =>
    get<S["Leaderboard"]>(t, `${g(id)}/levels/leaderboard`, query),

  getSnapshots: (t: string, id: string) => get<S["Snapshot"][]>(t, `${g(id)}/snapshots`),
  getSnapshot: (t: string, id: string, code: string) => get<S["Snapshot"]>(t, g(id) + path`/snapshots/${code}`),
  deleteSnapshot: (t: string, id: string, code: string) => del(t, g(id) + path`/snapshots/${code}`),
};

const toMemberSummary = (user: S["DashboardUser"]): MemberSummary => ({
  id: user.id,
  username: user.username,
  avatar: user.avatar ?? null,
});

const USER_LOOKUP_BATCH = 100;

/** Looks up user profiles in batches of 100; swallows errors so callers fall back to raw IDs. */
export async function lookupMemberSummaries(token: string, userIds: Iterable<string>): Promise<MemberSummary[]> {
  const unique = [...new Set(userIds)].filter(isSnowflake);
  if (!unique.length) return [];
  const chunks: string[][] = [];
  for (let i = 0; i < unique.length; i += USER_LOOKUP_BATCH) {
    chunks.push(unique.slice(i, i + USER_LOOKUP_BATCH));
  }
  const results = await Promise.all(
    chunks.map((chunk) => dashboardApi.lookupUsers(token, chunk).catch(() => [] as S["DashboardUser"][])),
  );
  return results.flat().map(toMemberSummary);
}

/** Resolves displayed Discord user IDs for a guild page, seeded with the signed-in user or preview fixtures. */
export async function resolveMembers(
  token: string,
  guildId: string,
  sessionUser: S["DashboardUser"],
  userIds: Iterable<string>,
): Promise<MemberSummary[]> {
  if (isDevPreviewSession(token)) return getKnownMembers(guildId, sessionUser);
  const byId = new Map<string, MemberSummary>([[sessionUser.id, toMemberSummary(sessionUser)]]);
  const missing = [...userIds].filter((id) => !byId.has(id));
  for (const member of await lookupMemberSummaries(token, missing)) byId.set(member.id, member);
  return [...byId.values()];
}
