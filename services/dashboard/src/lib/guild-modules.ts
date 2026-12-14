export type GuildSection = { id: string; labelKey: "quickSettings" | "serverSetup" };

/** The server pages in sidebar order. `index` is the position in `guild.nav` and in `NAV_ICONS`. */
export const GUILD_MODULES: readonly { index: number; key: string; slug: string; sections?: readonly GuildSection[] }[] = [
  {
    index: 0,
    key: "home",
    slug: "",
    sections: [
      { id: "quick-settings", labelKey: "quickSettings" },
      { id: "server-setup", labelKey: "serverSetup" },
    ],
  },
  { index: 1, key: "config", slug: "config" },
  { index: 2, key: "economy", slug: "economy" },
  { index: 3, key: "logging", slug: "logging" },
  { index: 4, key: "moderation", slug: "moderation" },
  { index: 5, key: "roles", slug: "roles" },
  { index: 6, key: "socials", slug: "socials" },
  { index: 7, key: "protection", slug: "protection" },
  { index: 8, key: "levels", slug: "levels" },
  { index: 9, key: "snapshots", slug: "snapshots" },
];
