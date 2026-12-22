export const SESSION_COOKIE = "fm01_session";
export const STATE_COOKIE = "fm01_oauth_state";

/** The OAuth2 state cookie: short-lived and only sent back to the callback. */
export function stateCookieOptions() {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production",
    path: "/auth/callback",
    maxAge: 600,
  };
}
