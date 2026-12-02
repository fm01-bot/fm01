import Image from "next/image";

type Props = {
  id: string;
  name: string;
  icon: string | null;
  /** Shown instead of the icon when the server has none. */
  initials: string;
  /** The bot is in the server (`false`: show the invite state). */
  inServer: boolean;
  /** The server has finished setup. Only meaningful when the bot is in it. */
  setup: boolean;
  /** Accessible name of the tile, including its state. */
  label: string;
  setupHint: string;
  /** Where the tile goes. Without one, the tile is a plain element. */
  href?: string;
  /** The link leaves the dashboard (the Discord invite), so it opens in a new tab. */
  external?: boolean;
};

/**
 * One server in the selection grid, following the design. Three states:
 * - the bot is in the server and setup is finished: the icon, dimmed until hovered;
 * - the bot is in the server, but setup isn't finished: the icon with its corner cut and a warning badge;
 * - the bot isn't in the server: the icon in grey with a plus. The plus links to the invite.
 * The hover effect matches the design: the tile lifts, the icon comes to full strength (and colour, for invites),
 * and the name appears.
 */
export default function ServerTile({ id, name, icon, initials, inServer, setup, label, setupHint, href, external }: Props) {
  const invite = !inServer;
  const needsSetup = inServer && !setup;

  const content = (
    <>
      <span className="relative block w-server-icon h-server-icon transition-transform duration-250 group-hover:-translate-y-1.5 group-hover:scale-[1.04]">
        {icon ? (
          <Image
            src={`https://cdn.discordapp.com/icons/${id}/${icon}.png?size=128`}
            alt=""
            width={96}
            height={96}
            className={`w-server-icon h-server-icon rounded-xl object-cover opacity-60 transition-all duration-200 group-hover:opacity-100 ${invite ? "grayscale group-hover:grayscale-0" : ""}`}
          />
        ) : (
          <span
            aria-hidden="true"
            className={`flex w-server-icon h-server-icon items-center justify-center rounded-xl bg-fill text-3xl font-bold text-text opacity-60 transition-all duration-200 group-hover:opacity-100 ${invite ? "grayscale group-hover:grayscale-0" : ""}`}
          >
            {initials}
          </span>
        )}

        {invite && (
          <span className="absolute inset-0 flex items-center justify-center rounded-xl bg-bg/45 backdrop-blur-[6px]">
            <span
              aria-hidden="true"
              className="flex size-11 items-center justify-center rounded-full bg-primary shadow-[0_0_0_2px_var(--color-bg)]"
            >
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#ffffff" strokeWidth="3" strokeLinecap="round">
                <path d="M12 5v14M5 12h14" />
              </svg>
            </span>
          </span>
        )}

        {needsSetup && (
          <span className="group/warn absolute -top-1 -right-1 flex size-[22px]">
            <svg width="22" height="22" viewBox="0 0 28 28" aria-hidden="true">
              <path
                fillRule="evenodd"
                fill="var(--color-warning)"
                d="M14 0a14 14 0 1 0 0 28a14 14 0 1 0 0-28zM12.5 7.5a1.5 1.5 0 0 1 3 0v8a1.5 1.5 0 0 1-3 0zM14 18.4a1.8 1.8 0 1 0 0 3.6a1.8 1.8 0 1 0 0-3.6z"
              />
            </svg>
            <span
              role="tooltip"
              className="invisible absolute left-[calc(100%+10px)] top-0 z-30 w-60 rounded-lg border border-warning-border bg-surface-sidebar p-3 text-left text-base leading-snug text-text opacity-0 shadow-lg transition-all duration-150 group-hover/warn:visible group-hover/warn:opacity-100"
            >
              {setupHint}
            </span>
          </span>
        )}
      </span>

      <span className="line-clamp-2 w-[140px] -mx-[22px] text-center text-lg leading-[22px] text-text opacity-0 -translate-y-1 transition-all duration-300 group-hover:translate-y-0 group-hover:opacity-100 pointer-coarse:translate-y-0 pointer-coarse:opacity-100">
        {name}
      </span>
    </>
  );

  const className = "group flex flex-col items-center gap-2 w-server-icon rounded-xl";

  if (href) {
    return (
      <a
        href={href}
        {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}
        aria-label={label}
        className={className}
      >
        {content}
      </a>
    );
  }

  return (
    <div aria-label={label} className={className}>
      {content}
    </div>
  );
}
