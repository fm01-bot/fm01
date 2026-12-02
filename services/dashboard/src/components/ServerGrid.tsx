import ServerTile from "@/components/ServerTile";
import { format } from "@/lib/i18n";

type Guild = { id: string; name: string; icon: string | null; is_in_server: boolean; is_setup: boolean };

export type ServerGridCopy = {
  inviteLabel: string;
  setupLabel: string;
  setupHint: string;
  unavailable: string;
};

/**
 * The server selection grid from the design: six columns on wide screens, fewer on narrow ones. Servers the bot is
 * in link to their settings page. Servers it isn't in link to the invite.
 */
export default function ServerGrid({
  guilds,
  copy,
  inviteUrl,
}: {
  guilds: Guild[];
  copy: ServerGridCopy;
  /** The link that invites fm01 to a server, for servers the bot isn't in yet. */
  inviteUrl: (guildId: string) => string;
}) {
  return (
    <ul className="grid w-server-grid max-w-full grid-cols-2 justify-items-center gap-x-4 gap-y-5 px-7 py-3 max-h-[516px] overflow-y-auto sm:grid-cols-3 md:gap-x-server-gap lg:grid-cols-6">
      {guilds.map((guild) => (
        <li key={guild.id} className="relative hover:z-30">
          <ServerTile
            id={guild.id}
            name={guild.name}
            icon={guild.icon}
            initials={initialsOf(guild.name)}
            inServer={guild.is_in_server}
            setup={guild.is_setup}
            label={labelFor(guild, copy)}
            setupHint={copy.setupHint}
            href={guild.is_in_server ? `/${guild.id}` : inviteUrl(guild.id)}
            external={!guild.is_in_server}
          />
        </li>
      ))}
    </ul>
  );
}

function labelFor(guild: Guild, copy: ServerGridCopy): string {
  if (!guild.is_in_server) return format(copy.inviteLabel, { name: guild.name });
  if (!guild.is_setup) return format(copy.setupLabel, { name: guild.name });
  return guild.name;
}

/** Up to two capitals of the name, for servers without an icon. */
export function initialsOf(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  return words
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase() ?? "")
    .join("");
}
