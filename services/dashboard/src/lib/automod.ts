/** AutoMod's `settings` object, which the API types as `unknown`. Field names are the wire names. */
export const AUTOMOD_FEATURES = ["phrase", "link", "invite", "spam", "mention", "lines"] as const;
export type AutoModFeature = (typeof AUTOMOD_FEATURES)[number];

export const AUTOMOD_CASE_TYPES = ["warn", "mute", "kick", "ban", "softban"] as const;
export type AutoModCaseType = (typeof AUTOMOD_CASE_TYPES)[number];

export const DEFAULT_AUTOMOD_CASE_DURATION_SECONDS = 7 * 86_400;
export const MAX_AUTOMOD_MUTE_SECONDS = 28 * 86_400;
export const MAX_AUTOMOD_DURATION_SECONDS = 365 * 86_400;

export type AutoModCaseConfig = {
  type: AutoModCaseType;
  duration_seconds: number | null;
  reason: string | null;
};

export type AutoModAction = {
  delete: boolean;
  case: AutoModCaseConfig | null;
};

export type AutoModBypasses = { channels: string[]; categories: string[]; users: string[]; roles: string[] };

const BYPASS_KINDS = ["channels", "categories", "roles", "users"] as const;

/** The four lists as one, each ID behind its kind: `roles:123`. */
export const bypassKeys = (lists: AutoModBypasses) => BYPASS_KINDS.flatMap((kind) => lists[kind].map((id) => `${kind}:${id}`));

/** The reverse. A pasted ID has no kind: it takes the one it has in `known`, or is a member the dashboard doesn't know. */
export function bypassLists(keys: string[], known: string[]): AutoModBypasses {
  const lists: AutoModBypasses = { channels: [], categories: [], users: [], roles: [] };
  for (const key of keys) {
    const full = key.includes(":") ? key : (known.find((other) => other.endsWith(`:${key}`)) ?? `users:${key}`);
    const [kind, id] = full.split(":") as [(typeof BYPASS_KINDS)[number], string];
    if (!lists[kind].includes(id)) lists[kind].push(id);
  }
  return lists;
}

export type AutoModSettings = {
  rules: {
    phrase: { enabled: boolean; phrases: string[] };
    link: { enabled: boolean; allowlist: string[] };
    invite: { enabled: boolean; allowlist: string[] };
    spam: { enabled: boolean; max_messages: number; window_seconds: number };
    mention: { enabled: boolean; limit: number };
    lines: { enabled: boolean; limit: number };
  };
  bypasses: { global: AutoModBypasses; features: Record<AutoModFeature, AutoModBypasses> };
  actions: { default: AutoModAction; features: Partial<Record<AutoModFeature, Partial<AutoModAction>>> };
};

/**
 * The bot stores bypass IDs as JSON numbers, which `JSON.parse` would round. Quote every bare integer of 16 to 20
 * digits first. Strings are matched too, so digits inside them are left alone.
 */
export function quoteLargeSnowflakeInts(rawJson: string): string {
  return rawJson.replace(/"(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g, (token) =>
    /^\d{16,20}$/.test(token) ? `"${token}"` : token,
  );
}

type Json = Record<string, unknown>;
const object = (value: unknown): Json =>
  typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Json) : {};
const bool = (value: unknown, fallback: boolean) => (typeof value === "boolean" ? value : fallback);
const num = (value: unknown, fallback: number) => (typeof value === "number" ? value : fallback);
const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);
const isAutoModCaseType = (value: unknown): value is AutoModCaseType =>
  (AUTOMOD_CASE_TYPES as readonly unknown[]).includes(value);

function bypasses(value: unknown): AutoModBypasses {
  const raw = object(value);
  return {
    channels: list(raw.channels),
    categories: list(raw.categories),
    users: list(raw.users),
    roles: list(raw.roles),
  };
}

function parseAutoModCase(value: unknown): AutoModCaseConfig | null | undefined {
  if (value === null) return null;
  if (typeof value !== "object" || Array.isArray(value)) return undefined;
  const raw = object(value);
  if (!isAutoModCaseType(raw.type)) return undefined;
  const duration_seconds =
    typeof raw.duration_seconds === "number" && Number.isFinite(raw.duration_seconds) ? raw.duration_seconds : null;
  const reason = typeof raw.reason === "string" ? raw.reason : null;
  return { type: raw.type, duration_seconds, reason };
}

function partialAction(value: unknown): Partial<AutoModAction> {
  const raw = object(value);
  const action: Partial<AutoModAction> = {};
  if (typeof raw.delete === "boolean") action.delete = raw.delete;
  if ("case" in raw) {
    const parsed = parseAutoModCase(raw.case);
    if (parsed !== undefined) action.case = parsed;
  }
  return action;
}

export function parseAutoModSettings(raw: unknown): AutoModSettings {
  const settings = object(raw);
  const rules = object(settings.rules);
  const [phrase, link, invite, spam, mention, lines] = AUTOMOD_FEATURES.map((feature) => object(rules[feature]));
  const rawBypasses = object(settings.bypasses);
  const actions = object(settings.actions);
  const featureActions = object(actions.features);
  return {
    rules: {
      phrase: { enabled: bool(phrase.enabled, false), phrases: list(phrase.phrases) },
      link: { enabled: bool(link.enabled, false), allowlist: list(link.allowlist) },
      invite: { enabled: bool(invite.enabled, false), allowlist: list(invite.allowlist) },
      spam: {
        enabled: bool(spam.enabled, false),
        max_messages: num(spam.max_messages, 5),
        window_seconds: num(spam.window_seconds, 6),
      },
      mention: { enabled: bool(mention.enabled, false), limit: num(mention.limit, 5) },
      lines: { enabled: bool(lines.enabled, false), limit: num(lines.limit, 15) },
    },
    bypasses: {
      global: bypasses(rawBypasses.global),
      features: Object.fromEntries(
        AUTOMOD_FEATURES.map((feature) => [feature, bypasses(object(rawBypasses.features)[feature])]),
      ) as Record<AutoModFeature, AutoModBypasses>,
    },
    actions: {
      default: {
        delete: true,
        case: null,
        ...partialAction(actions.default),
      },
      features: Object.fromEntries(
        AUTOMOD_FEATURES.filter((feature) => feature in featureActions).map((feature) => [
          feature,
          partialAction(featureActions[feature]),
        ]),
      ),
    },
  };
}

/** What a feature does on a violation: its own overrides over the default. */
export function effectiveAction(settings: AutoModSettings, feature: AutoModFeature): AutoModAction {
  return { ...settings.actions.default, ...settings.actions.features[feature] };
}

export function defaultAutoModCase(reason: string): AutoModCaseConfig {
  return { type: "warn", duration_seconds: DEFAULT_AUTOMOD_CASE_DURATION_SECONDS, reason };
}

export function withAutoModCaseType(current: AutoModCaseConfig, nextType: AutoModCaseType): AutoModCaseConfig {
  switch (nextType) {
    case "mute":
      return {
        ...current,
        type: nextType,
        duration_seconds:
          current.duration_seconds === null ? 3_600 : Math.min(MAX_AUTOMOD_MUTE_SECONDS, current.duration_seconds),
      };
    case "kick":
    case "softban":
      return { ...current, type: nextType, duration_seconds: null };
    case "warn":
    case "ban":
      return { ...current, type: nextType };
  }
}

export function normalizeAutoModAction(action: AutoModAction): AutoModAction {
  if (action.case === null) return { delete: action.delete, case: null };
  return {
    delete: action.delete,
    case: {
      type: action.case.type,
      duration_seconds:
        action.case.type === "kick" || action.case.type === "softban" ? null : action.case.duration_seconds,
      reason: action.case.reason?.trim() || null,
    },
  };
}
