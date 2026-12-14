import { DASHBOARD_URL, DISCORD_CLIENT_ID } from "@/lib/config";

export const REDIRECT_URI = `${DASHBOARD_URL}/auth/callback`;

function authorizeUrl(params: Record<string, string>): string {
  return `https://discord.com/oauth2/authorize?${new URLSearchParams({ client_id: DISCORD_CLIENT_ID, ...params })}`;
}

export function discordAuthorizeUrl(state: string): string {
  return authorizeUrl({ response_type: "code", scope: "identify guilds", redirect_uri: REDIRECT_URI, state });
}

export function discordInviteUrl(guildId: string): string {
  return authorizeUrl({
    scope: "bot applications.commands",
    permissions: "8",
    guild_id: guildId,
    disable_guild_select: "true",
  });
}
