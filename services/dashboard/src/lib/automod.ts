/** AutoMod's `settings` object, which the API types as `unknown`. Field names are the wire names. */
export const AUTOMOD_FEATURES = ["phrase", "link", "invite", "spam", "mention", "lines"] as const;
export type AutoModFeature = (typeof AUTOMOD_FEATURES)[number];

export type AutoModAction = {
  delete: boolean;
  notify: boolean;
  notify_duration: number;
  case: "warn" | "mute" | "kick" | "ban" | null;
  mute_duration: string;
};

export type AutoModBypasses = { channels: string[]; categories: string[]; users: string[]; roles: string[] };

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

export const MUTE_DURATION_OPTIONS = ["1m", "5m", "10m", "30m", "1h", "6h", "1d"] as const;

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

function bypasses(value: unknown): AutoModBypasses {
  const raw = object(value);
  return {
    channels: list(raw.channels),
    categories: list(raw.categories),
    users: list(raw.users),
    roles: list(raw.roles),
  };
}

function partialAction(value: unknown): Partial<AutoModAction> {
  const raw = object(value);
  const action: Partial<AutoModAction> = {};
  if (typeof raw.delete === "boolean") action.delete = raw.delete;
  if (typeof raw.notify === "boolean") action.notify = raw.notify;
  if (typeof raw.notify_duration === "number") action.notify_duration = raw.notify_duration;
  if (raw.case === null || raw.case === "warn" || raw.case === "mute" || raw.case === "kick" || raw.case === "ban") {
    action.case = raw.case;
  }
  if (typeof raw.mute_duration === "string") action.mute_duration = raw.mute_duration;
  return action;
}

/** Fills in the API's defaults (services/api/app/automod/store.py) for whatever is missing or mistyped. */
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
        notify: true,
        notify_duration: 5,
        case: null,
        mute_duration: "5m",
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

/** The "Create case" and "Mute" boxes. The bot opens a case only for `warn` and `mute`, so a mute is also a case. */
export function caseFlags(value: AutoModAction["case"]) {
  return { createCase: value !== null, mute: value === "mute" };
}

export function caseFromFlags(
  createCase: boolean,
  mute: boolean,
  savedCase: AutoModAction["case"] = null,
): AutoModAction["case"] {
  if (mute) return "mute";
  if (!createCase) return null;
  return savedCase === "kick" || savedCase === "ban" ? savedCase : "warn";
}
