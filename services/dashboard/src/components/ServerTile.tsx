"use client";

import { useSyncExternalStore } from "react";
import Image from "next/image";
import Link from "next/link";
import { PlusIcon, WarningTooltip } from "@/components/ui";
import { guildIconUrl } from "@/lib/avatar";
import { isSetupWarningHidden } from "@/lib/setup-dismissal";

function subscribeStorage(onChange: () => void) {
  window.addEventListener("storage", onChange);
  return () => window.removeEventListener("storage", onChange);
}

const serverHidden = () => false;

type Props = {
  id: string;
  name: string;
  icon: string | null;
  /** The bot is in the server (`false`: the invite state). */
  inServer: boolean;
  /** Only meaningful when the bot is in the server. */
  setup: boolean;
  /** Accessible name of the tile, including its state. */
  label: string;
  setupHint: string;
  href: string;
};

/** One server in the selection grid: open its settings, or invite the bot. */
export default function ServerTile({ id, name, icon, inServer, setup, label, setupHint, href }: Props) {
  const warningHidden = useSyncExternalStore(
    subscribeStorage,
    () => (inServer && !setup ? isSetupWarningHidden(id) : false),
    serverHidden,
  );
  const showWarning = inServer && !setup && !warningHidden;
  const content = (
    <>
      <span className="relative block size-[4.5rem] overflow-hidden rounded-2xl transition-transform group-hover:-translate-y-1">
        {icon ? (
          <Image
            src={guildIconUrl(id, icon)}
            alt=""
            width={72}
            height={72}
            className={`size-full object-cover ${inServer ? "" : "scale-110 blur-[6px] brightness-75"}`}
          />
        ) : (
          <span aria-hidden="true" className={`flex size-full items-center justify-center bg-fill text-2xl font-bold ${inServer ? "" : "blur-[5px]"}`}>
            {initialsOf(name)}
          </span>
        )}
        {!inServer && (
          <span aria-hidden="true" className="absolute inset-0 flex items-center justify-center">
            <span className="flex size-8 items-center justify-center rounded-full bg-primary ring-1 ring-bg">
              <PlusIcon className="size-5" strokeWidth="3" />
            </span>
          </span>
        )}
      </span>
      <span className={`line-clamp-2 w-full text-center text-sm leading-snug break-words ${inServer ? "" : "text-text-muted"}`}>{name}</span>
    </>
  );
  const className = "group flex w-full flex-col items-center gap-2 rounded-2xl";

  return (
    <div className="relative">
      {inServer ? (
        <Link href={href} aria-label={showWarning ? label : name} className={className}>
          {content}
        </Link>
      ) : (
        <a href={href} target="_blank" rel="noopener noreferrer" aria-label={label} className={className}>
          {content}
        </a>
      )}
      {showWarning && (
        <WarningTooltip content={setupHint} className="!absolute -top-1.5 right-3">
          <span tabIndex={0} role="img" aria-label={setupHint} className="flex size-5 items-center justify-center rounded-full bg-warning text-xs font-bold text-bg ring-2 ring-bg">
            !
          </span>
        </WarningTooltip>
      )}
    </div>
  );
}

/** Up to two capitals of the name, for servers without an icon. */
function initialsOf(name: string): string {
  return name
    .split(/\s+/)
    .filter((word) => /^[\p{L}\p{N}]/u.test(word))
    .slice(0, 2)
    .map((word) => word[0].toUpperCase())
    .join("");
}
