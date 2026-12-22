import { DASHBOARD_URL, DISCORD_CLIENT_ID } from "@/lib/config";

export const REDIRECT_URI = `${DASHBOARD_URL}/auth/callback`;

function authorizeUrl(params: Record<string, string>): string {
  return `https://discord.com/oauth2/authorize?${new URLSearchParams({ client_id: DISCORD_CLIENT_ID, ...params })}`;
}

export function discordAuthorizeUrl(state: string): string {
  return authorizeUrl({ response_type: "code", scope: "identify guilds", redirect_uri: REDIRECT_URI, state });
}

/** The `state` of an invite, which the callback must not take for a sign-in. */
export const INVITE_STATE = "invite";

/** Discord sends the owner back to the callback, which opens the server. */
export function discordInviteUrl(guildId: string): string {
  return authorizeUrl({
    scope: "bot applications.commands",
    response_type: "code",
    redirect_uri: REDIRECT_URI,
    state: INVITE_STATE,
    permissions: "8",
    guild_id: guildId,
    disable_guild_select: "true",
  });
}
