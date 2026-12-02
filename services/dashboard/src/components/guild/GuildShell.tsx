"use client";

import { useState, type ReactNode } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { NAV_ICONS } from "@/components/guild/nav-icons";
import { GUILD_MODULES } from "@/lib/guild-modules";
import type { Dictionary } from "@/lib/i18n";

type Copy = Dictionary["guild"];

export type GuildShellProps = {
  guild: { id: string; name: string; icon: string | null };
  copy: Copy;
  /** The server list. */
  homeHref: string;
  docsHref: string;
  children: ReactNode;
};

/**
 * The frame every server page shares: a sidebar fixed to the screen height on medium screens and up, and the page
 * content beside it. Its links go to `/<guildId>/<module>`. Collapsing it leaves an icon rail.
 */
export default function GuildShell({ guild, copy, homeHref, docsHref, children }: GuildShellProps) {
  const [collapsed, setCollapsed] = useState(false);
  const pathname = usePathname();
  const base = `/${guild.id}`;

  // The page enters from below when the sidebar item clicked is lower than the one before, and from above when higher.
  const [entered, setEntered] = useState<{ path: string; enterClass: string }>({ path: pathname, enterClass: "" });
  let enterClass = entered.enterClass;
  if (entered.path !== pathname) {
    enterClass = enterAnimation(entered.path, pathname);
    setEntered({ path: pathname, enterClass });
  }

  const moduleLinks = GUILD_MODULES.map((module) => ({
    href: module.slug ? `${base}/${module.slug}` : base,
    label: copy.nav[module.index],
    position: module.index,
  }));

  return (
    <div className="flex min-h-screen flex-wrap bg-bg font-sans text-text">
      {collapsed ? (
        <nav
          aria-label={copy.navLabel}
          className="flex flex-col items-center bg-surface-sidebar px-3 pt-[22px] pb-8 md:fixed md:inset-y-0 md:left-0 md:z-40 md:h-dvh md:overflow-y-auto"
        >
          <button
            type="button"
            onClick={() => setCollapsed(false)}
            aria-label={copy.expandSidebar}
            aria-expanded="false"
            className="flex size-11 items-center justify-center rounded-lg text-text-nav transition-all duration-200 hover:bg-fill hover:text-text"
          >
            <MenuIcon size={26} />
          </button>
          <ul className="mt-[18px] flex flex-col gap-1">
            {moduleLinks.map((link) => (
              <li key={link.href}>
                <NavLink link={link} current={pathname === link.href} rail />
              </li>
            ))}
          </ul>
          <div className="mt-auto flex flex-col items-center gap-1">
            <a
              href={homeHref}
              aria-label={copy.backToServers}
              title={copy.backToServers}
              className="flex h-12 w-[52px] items-center justify-center rounded-xl bg-fill text-text transition-all duration-200 hover:bg-text/20"
            >
              <ServersIcon />
            </a>
            <a
              href={docsHref}
              aria-label={copy.docs}
              title={copy.docs}
              className="flex h-12 w-[52px] items-center justify-center rounded-lg text-text-nav transition-all duration-200 hover:bg-fill hover:text-text"
            >
              <DocsIcon />
            </a>
          </div>
        </nav>
      ) : (
        <nav
          aria-label={copy.navLabel}
          className="flex flex-[1_1_351px] max-w-full flex-col gap-6 bg-surface-sidebar px-8 pt-7 pb-8 md:fixed md:inset-y-0 md:left-0 md:z-40 md:h-dvh md:w-[351px] md:max-w-none md:overflow-y-auto"
        >
          <div className="flex min-h-8 items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xl font-bold tracking-wide text-text-nav uppercase">
              {guild.icon && (
                <Image
                  src={`https://cdn.discordapp.com/icons/${guild.id}/${guild.icon}.png?size=64`}
                  alt=""
                  width={24}
                  height={24}
                  className="size-6 rounded-full"
                />
              )}
              <span>{guild.name}</span>
            </div>
            <button
              type="button"
              onClick={() => setCollapsed(true)}
              aria-label={copy.collapseSidebar}
              aria-expanded="true"
              className="-mr-2.5 flex size-11 items-center justify-center rounded-lg text-text-nav transition-all duration-200 hover:bg-fill hover:text-text"
            >
              <MenuIcon size={26} />
            </button>
          </div>
          <ul className="-mt-3 flex flex-col">
            {moduleLinks.map((link) => (
              <li key={link.href}>
                <NavLink link={link} current={pathname === link.href} />
              </li>
            ))}
          </ul>
          <a
            href={homeHref}
            className="mt-auto flex h-12 items-center gap-2.5 rounded-xl bg-fill px-3.5 text-xl text-text transition-colors duration-200 hover:bg-text/20"
          >
            <ServersIcon />
            <span>{copy.backToServers}</span>
          </a>
          <a href={docsHref} className="inline-flex items-center gap-3 px-4 py-2 text-xl font-bold text-text-nav hover:text-text">
            <DocsIcon width={20} height={22} />
            {copy.docs}
          </a>
        </nav>
      )}

      <main
        className={`min-w-0 flex-[999_1_560px] px-8 pt-[60px] pb-12 ${collapsed ? "md:ml-[76px]" : "md:ml-[351px]"}`}
      >
        {/* Keyed on the path, so every change of page replays the entrance animation. */}
        <div key={pathname} className={enterClass}>
          {children}
        </div>
      </main>
    </div>
  );
}

/** The entrance animation for a move between two server pages, by their order in the sidebar. */
function enterAnimation(fromPath: string, toPath: string): string {
  const from = moduleOrder(fromPath);
  const to = moduleOrder(toPath);
  if (from === null || to === null || from === to) return "";
  return to > from ? "page-enter-from-below" : "page-enter-from-above";
}

/** The sidebar position of a server page path (`/<guildId>` is the overview). */
function moduleOrder(path: string): number | null {
  const slug = path.split("/").filter(Boolean)[1] ?? "";
  const position = GUILD_MODULES.findIndex((module) => module.slug === slug);
  return position === -1 ? null : position;
}

function NavLink({
  link,
  current,
  rail,
}: {
  link: { href: string; label: string; position: number };
  current: boolean;
  rail?: boolean;
}) {
  const [p1, p2, p3] = NAV_ICONS[link.position] ?? ["", "", ""];
  const className = rail
    ? `flex h-[52px] w-[52px] items-center justify-center rounded-lg ${current ? "bg-fill text-text" : "text-text-nav hover:bg-fill hover:text-text"}`
    : `flex h-14 items-center gap-3.5 rounded-lg px-4 text-xl transition-colors duration-200 ${current ? "bg-fill text-text" : "text-text-nav hover:bg-fill hover:text-text"}`;

  return (
    <Link
      href={link.href}
      aria-current={current ? "page" : undefined}
      aria-label={rail ? link.label : undefined}
      title={rail ? link.label : undefined}
      className={className}
    >
      <svg width="22" height="22" viewBox={`16 ${16 + 56 * link.position} 24 24`} fill="currentColor" aria-hidden="true" className="shrink-0">
        {[p1, p2, p3].map((d, i) => (d ? <path key={i} fillRule="evenodd" d={d} /> : null))}
      </svg>
      {!rail && <span>{link.label}</span>}
    </Link>
  );
}

function MenuIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <path d="M3 6h18M3 12h18M3 18h18" />
    </svg>
  );
}

function ServersIcon() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" fillOpacity="0.5" aria-hidden="true">
      <path d="M9.5 3H4.5C3.67157 3 3 3.67157 3 4.5V9.5C3 10.3284 3.67157 11 4.5 11H9.5C10.3284 11 11 10.3284 11 9.5V4.5C11 3.67157 10.3284 3 9.5 3Z" />
      <path d="M19.5 3H14.5C13.6716 3 13 3.67157 13 4.5V9.5C13 10.3284 13.6716 11 14.5 11H19.5C20.3284 11 21 10.3284 21 9.5V4.5C21 3.67157 20.3284 3 19.5 3Z" />
      <path d="M9.5 13H4.5C3.67157 13 3 13.6716 3 14.5V19.5C3 20.3284 3.67157 21 4.5 21H9.5C10.3284 21 11 20.3284 11 19.5V14.5C11 13.6716 10.3284 13 9.5 13Z" />
      <path d="M18 13H16V16H13V18H16V21H18V18H21V16H18V13Z" />
    </svg>
  );
}

function DocsIcon({ width = 20, height = 22 }: { width?: number; height?: number }) {
  return (
    <svg width={width} height={height} viewBox="0 0 20 22" aria-hidden="true">
      <rect x="1" y="1" width="18" height="20" rx="2.5" fill="currentColor" />
      <rect x="12" y="1" width="4" height="9" fill="#0e0e0f" />
    </svg>
  );
}
