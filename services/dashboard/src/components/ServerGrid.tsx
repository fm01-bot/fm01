import type { CSSProperties } from "react";
import ServerTile from "@/components/ServerTile";
import { discordInviteUrl } from "@/lib/discord";
import { format, type Dictionary } from "@/lib/i18n";

type Guild = { id: string; name: string; icon?: string | null; is_in_server: boolean; is_setup: boolean };

/** The server selection grid: up to six columns. Servers the bot is in open their settings, the others invite it. */
export default function ServerGrid({ guilds, copy }: { guilds: Guild[]; copy: Dictionary["home"] }) {
  return (
    <ul
      style={{ "--columns": Math.min(guilds.length, 6) } as CSSProperties}
      className="grid grid-cols-3 justify-center gap-x-2 gap-y-4 sm:grid-cols-[repeat(4,108px)] md:grid-cols-[repeat(var(--columns),108px)]"
    >
      {guilds.map((guild) => (
        <li key={guild.id} className="hover:z-10 focus-within:z-10">
          <ServerTile
            id={guild.id}
            name={guild.name}
            icon={guild.icon ?? null}
            inServer={guild.is_in_server}
            setup={guild.is_setup}
            label={labelFor(guild, copy)}
            setupHint={copy.setupHint}
            href={guild.is_in_server ? `/${guild.id}` : discordInviteUrl(guild.id)}
          />
        </li>
      ))}
    </ul>
  );
}

function labelFor(guild: Guild, copy: Dictionary["home"]): string {
  if (!guild.is_in_server) return format(copy.inviteLabel, { name: guild.name });
  if (!guild.is_setup) return format(copy.setupLabel, { name: guild.name });
  return guild.name;
}
