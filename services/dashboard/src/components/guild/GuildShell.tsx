"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type CSSProperties, type ReactNode } from "react";
import Image from "next/image";
import Link from "next/link";
import { useSelectedLayoutSegment } from "next/navigation";
import { NAV_ICONS } from "@/components/guild/nav-icons";
import {
  // DocsIcon,
  MenuIcon,
  PanelLeftCloseIcon,
  ServersIcon,
  shakeElement,
  UiCopyProvider,
  UnsavedGuardProvider,
  XIcon,
  type UiCopyValues,
} from "@/components/ui";
import { guildIconUrl } from "@/lib/avatar";
import { GUILD_MODULES, type GuildSection } from "@/lib/guild-modules";
import type { Dictionary } from "@/lib/i18n";

export type GuildShellProps = {
  guild: { id: string; name: string; icon: string | null };
  copy: Dictionary["guild"];
  ui: UiCopyValues;
  /** The server list. */
  homeHref: string;
  docsHref: string;
  children: ReactNode;
};

const DESKTOP_QUERY = "(min-width: 1280px)";

function subscribeDesktop(onChange: () => void) {
  const mq = window.matchMedia(DESKTOP_QUERY);
  mq.addEventListener("change", onChange);
  return () => mq.removeEventListener("change", onChange);
}

const getDesktop = () => window.matchMedia(DESKTOP_QUERY).matches;
const getServerDesktop = () => true;

/**
 * The frame every server page shares: a sidebar from `md` up (collapsed by default on tablet `md..xl`, expanded on
 * desktop `xl+`) and a top bar with a full-screen menu below `md`. Sets `--sidebar-width` for fixed elements.
 */
export default function GuildShell({ children, ...props }: GuildShellProps) {
  const isDesktop = useSyncExternalStore(subscribeDesktop, getDesktop, getServerDesktop);
  // Scoped to the current breakpoint so resizing across `xl` returns to that viewport's default automatically.
  const [override, setOverride] = useState<{ forDesktop: boolean; collapsed: boolean } | null>(null);
  const drawer = useRef<HTMLDialogElement>(null);
  const shellRef = useRef<HTMLDivElement>(null);
  const { guild, copy, ui } = props;
  const segment = useSelectedLayoutSegment() ?? "";

  useEffect(() => drawer.current?.close(), [segment]);

  const shakeShell = useCallback(() => {
    shakeElement(shellRef.current);
  }, []);

  const activeOverride = override && override.forDesktop === isDesktop ? override.collapsed : null;
  const collapsed = activeOverride ?? !isDesktop;
  const sidebarMode = activeOverride === null ? "auto" : activeOverride ? "collapsed" : "expanded";
  const headerFade =
    sidebarMode === "auto"
      ? "pointer-events-none opacity-0 xl:pointer-events-auto xl:opacity-100"
      : sidebarMode === "collapsed"
        ? "pointer-events-none opacity-0"
        : "opacity-100";

  return (
    <UiCopyProvider value={ui}>
      <UnsavedGuardProvider onBlocked={shakeShell}>
        <div
          ref={shellRef}
          className={`relative min-h-screen ${activeOverride === null ? "md:[--sidebar-width:4.125rem] xl:[--sidebar-width:15.5rem]" : ""}`}
          style={activeOverride === null ? undefined : ({ "--sidebar-width": activeOverride ? "4.125rem" : "15.5rem" } as CSSProperties)}
        >
        <nav
          aria-label={copy.navLabel}
          className="fixed inset-y-0 left-0 z-20 hidden h-dvh w-[var(--sidebar-width)] flex-col overflow-clip bg-surface-sidebar py-3 transition-[width] duration-200 ease-out md:flex"
        >
          <div className="relative mx-3 mb-2 flex h-9 shrink-0 items-center overflow-clip">
            <div className={`min-w-0 pr-10 pl-2 transition-opacity duration-150 ${headerFade}`}>
              <GuildName guild={guild} iconSize="size-5" />
            </div>
            <button
              type="button"
              onClick={() => setOverride({ forDesktop: isDesktop, collapsed: !collapsed })}
              aria-label={collapsed ? copy.expandSidebar : copy.collapseSidebar}
              aria-expanded={!collapsed}
              className="absolute top-0.5 right-1 flex size-8 items-center justify-center rounded-md text-text-nav hover:bg-fill hover:text-text focus-visible:-outline-offset-2"
            >
              {sidebarMode === "auto" ? (
                <>
                  <MenuIcon className="size-[1.125rem] xl:hidden" />
                  <PanelLeftCloseIcon className="hidden size-[1.125rem] xl:block" />
                </>
              ) : collapsed ? (
                <MenuIcon className="size-[1.125rem]" />
              ) : (
                <PanelLeftCloseIcon className="size-[1.125rem]" />
              )}
            </button>
          </div>
          <DesktopLinks {...props} segment={segment} collapsed={collapsed} mode={sidebarMode} />
        </nav>

        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 bg-bg px-4 md:hidden">
          <GuildName guild={guild} iconSize="size-6" />
          <button
            type="button"
            onClick={() => drawer.current?.showModal()}
            aria-label={copy.openMenu}
            aria-haspopup="dialog"
            className="-mr-1.5 flex size-10 shrink-0 items-center justify-center rounded-md text-text-nav hover:bg-fill"
          >
            <MenuIcon className="size-6" />
          </button>
        </header>

        {/* A native modal dialog: it traps focus and closes on Escape. */}
        <dialog
          ref={drawer}
          aria-label={copy.navLabel}
          onClick={(event) => {
            if (event.target === event.currentTarget || (event.target as HTMLElement).closest("a")) event.currentTarget.close();
          }}
          className="m-0 h-dvh max-h-none w-dvw max-w-none border-0 bg-surface-sidebar p-0 text-text backdrop:bg-black/60 md:hidden"
        >
          <nav aria-label={copy.navLabel} className="flex h-full flex-col overflow-hidden">
            <div className="relative flex h-14 shrink-0 items-center justify-center px-4">
              <div className="max-w-full px-10">
                <GuildName guild={guild} iconSize="size-6" />
              </div>
              <button
                type="button"
                onClick={() => drawer.current?.close()}
                aria-label={copy.closeMenu}
                className="absolute right-2.5 flex size-10 shrink-0 items-center justify-center rounded-md text-text-nav hover:bg-fill"
              >
                <XIcon className="size-5" />
              </button>
            </div>
            <MobileLinks {...props} segment={segment} />
          </nav>
        </dialog>

        <main className="transition-[padding] duration-200 ease-out md:pl-[var(--sidebar-width)]">
          <div className="mx-auto w-full max-w-[40rem] px-4 pt-4 pb-80 sm:px-6 md:pt-8">
            <div key={segment} className="fm-fade-in">
              {children}
            </div>
          </div>
        </main>
        </div>
      </UnsavedGuardProvider>
    </UiCopyProvider>
  );
}

function GuildName({ guild, iconSize }: { guild: GuildShellProps["guild"]; iconSize: string }) {
  return (
    <div className="flex min-w-0 items-center gap-2">
      {guild.icon ? (
        <Image src={guildIconUrl(guild.id, guild.icon, 64)} alt="" width={24} height={24} className={`shrink-0 rounded-full ${iconSize}`} />
      ) : (
        <span aria-hidden="true" className={`flex shrink-0 items-center justify-center rounded-full bg-btn text-[0.625rem] font-bold ${iconSize}`}>
          {guild.name.charAt(0).toUpperCase()}
        </span>
      )}
      <span className="truncate text-sm font-bold text-text-nav uppercase">{guild.name}</span>
    </div>
  );
}

function DesktopLinks({
  guild,
  copy,
  homeHref,
  // docsHref,
  segment,
  collapsed,
  mode,
}: Omit<GuildShellProps, "children" | "ui"> & { segment: string; collapsed: boolean; mode: "auto" | "collapsed" | "expanded" }) {
  // The same padding collapsed and expanded, so the icons never move: 0.75 (gutter) + 0.75 + 1.125 (icon) + 0.75 + 0.75 = 4.125rem.
  const row = "flex h-9 items-center gap-2.5 overflow-clip rounded-md px-3 text-sm whitespace-nowrap transition-colors";
  const textFade = mode === "auto" ? "opacity-0 xl:opacity-100" : mode === "collapsed" ? "opacity-0" : "opacity-100";
  const text = `truncate transition-opacity duration-150 ${textFade}`;
  const idle = "text-text-nav hover:bg-fill hover:text-text";
  return (
    <>
      {/* Plain block scroll container (not flex) with overflow-clip on children so Firefox/Zen mouse-wheel scrolling works on short viewports. */}
      <div className="min-h-0 flex-1 overflow-x-clip overflow-y-auto overscroll-y-contain px-3">
        <ul className="flex flex-col gap-0.5">
          {GUILD_MODULES.map((module) => {
            const current = segment === module.slug;
            const label = copy.nav[module.index];
            const open = current && !collapsed;
            const sectionsClass = !current
              ? "pointer-events-none grid-rows-[0fr] opacity-0"
              : mode === "auto"
                ? "pointer-events-none grid-rows-[0fr] opacity-0 xl:pointer-events-auto xl:grid-rows-[1fr] xl:opacity-100"
                : mode === "expanded"
                  ? "grid-rows-[1fr] opacity-100"
                  : "pointer-events-none grid-rows-[0fr] opacity-0";
            return (
              <li key={module.key} className="shrink-0">
                <Link
                  href={module.slug ? `/${guild.id}/${module.slug}` : `/${guild.id}`}
                  aria-current={current ? "page" : undefined}
                  aria-label={collapsed ? label : undefined}
                  title={collapsed ? label : undefined}
                  className={`${row} ${current ? "bg-fill text-text" : idle}`}
                >
                  <svg viewBox={`16 ${16 + 56 * module.index} 24 24`} fill="currentColor" aria-hidden="true" className="size-[1.125rem] shrink-0">
                    {NAV_ICONS[module.index].map((d, i) => d && <path key={i} fillRule="evenodd" d={d} />)}
                  </svg>
                  <span className={text}>{label}</span>
                </Link>
                <div inert={!open} className={`grid transition-[grid-template-rows,opacity] duration-200 ease-out ${sectionsClass}`}>
                  <div className="min-h-0 overflow-clip">
                    <SectionLinks sections={module.sections} labels={copy.sections} current={current} />
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      </div>
      <div className="flex shrink-0 flex-col gap-0.5 px-3 pt-3 font-semibold">
        <Link href={homeHref} aria-label={collapsed ? copy.backToServers : undefined} title={collapsed ? copy.backToServers : undefined} className={`${row} ${idle}`}>
          <ServersIcon className="size-[1.125rem] shrink-0" />
          <span className={text}>{copy.backToServers}</span>
        </Link>
        {/* <a href={docsHref} aria-label={collapsed ? copy.docs : undefined} title={collapsed ? copy.docs : undefined} className={`${row} ${idle}`}>
          <DocsIcon className="size-[1.125rem] shrink-0" />
          <span className={text}>{copy.docs}</span>
        </a> */}
      </div>
    </>
  );
}

function MobileLinks({
  guild,
  copy,
  homeHref,
  // docsHref,
  segment,
}: Omit<GuildShellProps, "children" | "ui"> & { segment: string }) {
  const row = "flex h-11 w-full max-w-[280px] items-center justify-center rounded-lg px-4 text-center text-lg transition-colors";
  const idle = "text-text-nav hover:bg-fill hover:text-text";
  return (
    <>
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto px-6 py-4">
        <ul className="my-auto flex flex-col items-center gap-1">
          {GUILD_MODULES.map((module) => {
            const current = segment === module.slug;
            return (
              <li key={module.key} className="flex w-full justify-center">
                <Link
                  href={module.slug ? `/${guild.id}/${module.slug}` : `/${guild.id}`}
                  aria-current={current ? "page" : undefined}
                  className={`${row} ${current ? "bg-fill font-semibold text-text" : idle}`}
                >
                  {copy.nav[module.index]}
                </Link>
              </li>
            );
          })}
        </ul>
      </div>
      <div className="flex shrink-0 flex-col items-center gap-1 border-t border-divider px-6 pt-4 pb-6 font-semibold">
        <Link href={homeHref} className={`flex h-10 w-full max-w-[280px] items-center justify-center rounded-lg px-4 text-center text-base transition-colors ${idle}`}>
          {copy.backToServers}
        </Link>
        {/* <a href={docsHref} className={`flex h-10 w-full max-w-[280px] items-center justify-center rounded-lg px-4 text-center text-base transition-colors ${idle}`}>
          {copy.docs}
        </a> */}
      </div>
    </>
  );
}

/** A page's sections, marking the one being read while that page is the current one. */
function SectionLinks({
  sections,
  labels,
  current,
}: {
  sections: readonly GuildSection[];
  labels: Dictionary["guild"]["sections"];
  current: boolean;
}) {
  const [presentOptional, setPresentOptional] = useState<string[]>([]);
  const visible = sections.filter((section) => !section.optional || (current && presentOptional.includes(section.id)));
  const [active, setActive] = useState(sections[0].id);
  const activeIndex = Math.max(0, visible.findIndex((section) => section.id === active));
  // Smooth scroll after a jump-link click can hit the bottom of a short page; hold the clicked section until the user scrolls again.
  const scrollState = useRef<{ scrolling: boolean; settledY: number | null; timer: number | null }>({
    scrolling: false,
    settledY: null,
    timer: null,
  });

  useEffect(() => {
    const optional = sections.filter((section) => section.optional);
    if (!current || !optional.length) return;
    const sync = () => {
      const next = optional.filter((section) => document.getElementById(section.id)).map((section) => section.id);
      setPresentOptional((prev) => (prev.length === next.length && prev.every((id, i) => id === next[i]) ? prev : next));
    };
    const frame = requestAnimationFrame(sync);
    const root = document.querySelector("main") ?? document.body;
    const observer = new MutationObserver(sync);
    observer.observe(root, { childList: true, subtree: true });
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, [sections, current]);

  useEffect(() => {
    if (!current) return;
    const state = scrollState.current;
    state.scrolling = false;
    state.settledY = null;

    function settle() {
      if (!state.scrolling) return;
      state.scrolling = false;
      state.settledY = window.scrollY;
      if (state.timer !== null) {
        window.clearTimeout(state.timer);
        state.timer = null;
      }
    }

    // A scroll listener rather than an observer: the page streams in after the sidebar has mounted.
    function update() {
      if (state.scrolling) {
        if (state.timer !== null) window.clearTimeout(state.timer);
        state.timer = window.setTimeout(settle, 140);
        return;
      }
      if (state.settledY !== null) {
        if (Math.abs(window.scrollY - state.settledY) <= 2) return;
        state.settledY = null;
      }
      const list = sections.filter((section) => !section.optional || document.getElementById(section.id));
      if (!list.length) return;
      const atEnd = window.scrollY > 0 && window.innerHeight + window.scrollY >= document.body.scrollHeight - 4;
      const passed = list.filter((section) => (document.getElementById(section.id)?.getBoundingClientRect().top ?? Infinity) <= 120);
      setActive((atEnd ? list.at(-1) : (passed.at(-1) ?? list[0]))!.id);
    }

    // Drops what was marked on the last visit.
    const frame = requestAnimationFrame(update);
    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("scrollend", settle, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      if (state.timer !== null) window.clearTimeout(state.timer);
      window.removeEventListener("scroll", update);
      window.removeEventListener("scrollend", settle);
    };
  }, [sections, current]);

  function jumpTo(id: string) {
    const state = scrollState.current;
    state.scrolling = true;
    state.settledY = null;
    if (state.timer !== null) window.clearTimeout(state.timer);
    state.timer = window.setTimeout(() => {
      state.scrolling = false;
      state.settledY = window.scrollY;
      state.timer = null;
    }, 300);
    setActive(id);
  }

  return (
    // Centered under the 1.125rem nav icon at px-3 (0.75rem + 0.5625rem = 1.3125rem): subtract half of border-l-2 (1px).
    <ul className="relative my-1 ml-[calc(1.3125rem-1px)] border-l-2 border-divider">
      <li
        aria-hidden="true"
        className="absolute top-0 -left-0.5 h-[1.625rem] w-0.5 rounded-full bg-text transition-transform duration-200 ease-out"
        style={{ transform: `translateY(${activeIndex * 1.625}rem)` }}
      />
      {visible.map((section) => (
        <li key={section.id}>
          <a
            href={`#${section.id}`}
            onClick={() => jumpTo(section.id)}
            aria-current={active === section.id ? "location" : undefined}
            className={`flex h-[1.625rem] items-center pl-4 text-[0.8125rem] focus-visible:-outline-offset-2 ${
              active === section.id ? "text-text" : "text-text-secondary hover:text-text"
            }`}
          >
            <span className="truncate">{labels[section.labelKey]}</span>
          </a>
        </li>
      ))}
    </ul>
  );
}
