/** Every module of `LOG_MODULES` in shared/schemas/api/log.py, grouped as on the Logging page. */
export const LOG_EVENT_CATEGORIES = [
  {
    key: "messages",
    label: "Messages",
    events: [
      "on_message_delete",
      "on_bulk_message_delete",
      "on_message_edit",
      "on_reaction_add",
      "on_reaction_remove",
      "on_reaction_clear",
      "on_reaction_clear_emoji",
      "on_poll_vote_add",
      "on_poll_vote_remove",
    ],
  },
  {
    key: "members",
    label: "Members",
    events: [
      "on_member_join",
      "on_member_remove",
      "on_member_update",
      "on_member_ban",
      "on_member_unban",
      "on_voice_state_update",
    ],
  },
  {
    key: "roles",
    label: "Roles",
    events: ["on_guild_role_create", "on_guild_role_update", "on_guild_role_delete"],
  },
  {
    key: "channels",
    label: "Channels & threads",
    events: [
      "on_guild_channel_create",
      "on_guild_channel_delete",
      "on_thread_create",
      "on_thread_delete",
      "on_thread_update",
      "on_thread_join",
      "on_thread_remove",
      "on_thread_member_join",
      "on_thread_member_remove",
      "on_guild_channel_update",
      "on_guild_channel_pins_update",
      "on_webhooks_update",
    ],
  },
  {
    key: "server",
    label: "Server & invites",
    events: [
      "on_guild_update",
      "on_guild_emojis_update",
      "on_guild_stickers_update",
      "on_invite_create",
      "on_invite_delete",
      "on_guild_integrations_update",
      "on_raw_integration_delete",
    ],
  },
  {
    key: "automod",
    label: "AutoMod & moderation",
    events: ["on_automod_rule_create", "on_automod_rule_update", "on_automod_rule_delete", "on_automod_action"],
  },
  {
    key: "events",
    label: "Events, stage & soundboard",
    events: [
      "on_scheduled_event_create",
      "on_scheduled_event_delete",
      "on_scheduled_event_update",
      "on_stage_instance_create",
      "on_stage_instance_delete",
      "on_stage_instance_update",
      "on_soundboard_sound_create",
      "on_soundboard_sound_delete",
      "on_soundboard_sound_update",
    ],
  },
] as const;

export type LogEvent = (typeof LOG_EVENT_CATEGORIES)[number]["events"][number];
export type LogCategoryKey = (typeof LOG_EVENT_CATEGORIES)[number]["key"];

export const ALL_LOG_EVENTS: readonly LogEvent[] = LOG_EVENT_CATEGORIES.flatMap((category) => [...category.events]);
export const ALL_LOG_MODULES = "*";

/** `on_guild_role_create` -> "Guild role create". */
export function logEventLabel(event: string): string {
  const words = event.replace(/^on_(raw_)?/, "").replaceAll("_", " ").replace("automod", "AutoMod");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function expandEnabledModules(modules: readonly string[]): Set<string> {
  return new Set<string>(modules.includes(ALL_LOG_MODULES) ? ALL_LOG_EVENTS : modules);
}

/** The `PATCH .../log/modules` body. Selecting every event sends `*`, which also covers events added later. */
export function computeModulesDiff(initial: ReadonlySet<string>, next: ReadonlySet<string>) {
  const enable = [...next].filter((event) => !initial.has(event));
  const disable = [...initial].filter((event) => !next.has(event));
  if (enable.length && ALL_LOG_EVENTS.every((event) => next.has(event))) return { enable: [ALL_LOG_MODULES], disable: [] };
  return { enable, disable };
}
