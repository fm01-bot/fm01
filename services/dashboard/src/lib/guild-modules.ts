import type { Dictionary } from "@/lib/i18n";

/** `id` is the `<Section id>` on the module's page. `optional` hides the link when the section isn't mounted. */
export type GuildSection = { id: string; labelKey: keyof Dictionary["guild"]["sections"]; optional?: true };

/** The server pages in sidebar order. `index` is the position in `guild.nav` and in `NAV_ICONS`. */
export const GUILD_MODULES: readonly { index: number; key: string; slug: string; sections: readonly GuildSection[] }[] = [
  {
    index: 0,
    key: "home",
    slug: "",
    sections: [
      { id: "quick-settings", labelKey: "quickSettings" },
      { id: "server-setup", labelKey: "serverSetup" },
    ],
  },
  {
    index: 1,
    key: "config",
    slug: "config",
    sections: [
      { id: "prefix", labelKey: "prefix" },
      { id: "language", labelKey: "language" },
      { id: "greetings", labelKey: "greetings" },
      { id: "namedays", labelKey: "namedays", optional: true },
      { id: "server-stats", labelKey: "serverStats" },
      { id: "suggestions", labelKey: "suggestions" },
      { id: "starboards", labelKey: "starboards" },
    ],
  },
  {
    index: 2,
    key: "economy",
    slug: "economy",
    sections: [
      { id: "shop", labelKey: "shop" },
      { id: "balance", labelKey: "balance" },
      { id: "leaderboard", labelKey: "leaderboard" },
    ],
  },
  {
    index: 3,
    key: "logging",
    slug: "logging",
    sections: [
      { id: "logging", labelKey: "logging" },
      { id: "events", labelKey: "events" },
      { id: "per-event", labelKey: "perEvent" },
    ],
  },
  {
    index: 4,
    key: "moderation",
    slug: "moderation",
    sections: [
      { id: "cases", labelKey: "cases" },
      { id: "case-escalation", labelKey: "caseEscalation" },
      { id: "retention", labelKey: "retention" },
      { id: "automod", labelKey: "automod" },
      { id: "tickets", labelKey: "tickets" },
      { id: "temp-roles", labelKey: "tempRoles" },
    ],
  },
  {
    index: 5,
    key: "roles",
    slug: "roles",
    sections: [
      { id: "autorole", labelKey: "autorole" },
      { id: "autonick", labelKey: "autonick" },
      { id: "reaction-roles", labelKey: "reactionRoles" },
    ],
  },
  {
    index: 6,
    key: "socials",
    slug: "socials",
    sections: [
      { id: "alerts", labelKey: "alerts" },
      { id: "new-alert", labelKey: "newAlert" },
    ],
  },
  {
    index: 7,
    key: "protection",
    slug: "protection",
    sections: [
      { id: "verification", labelKey: "verification" },
      { id: "anti-alt", labelKey: "antiAlt" },
      { id: "whitelist", labelKey: "whitelist" },
      { id: "bear-trap", labelKey: "bearTrap" },
    ],
  },
  {
    index: 8,
    key: "levels",
    slug: "levels",
    sections: [
      { id: "leveling", labelKey: "leveling" },
      { id: "level-up", labelKey: "levelUp" },
      { id: "rewards", labelKey: "rewards" },
      { id: "overrides", labelKey: "overrides" },
      { id: "leaderboard", labelKey: "leaderboard" },
    ],
  },
  {
    index: 9,
    key: "snapshots",
    slug: "snapshots",
    sections: [
      { id: "snapshots", labelKey: "snapshots" },
    ],
  },
];
