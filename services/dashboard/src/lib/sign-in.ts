import { ApiError, dashboardApi } from "@/lib/api";
import { REDIRECT_URI } from "@/lib/discord";

/** A key of `signin.errors` in the dictionaries. */
export type SignInFailure =
  | "api_unavailable"
  | "blacklisted"
  | "denied"
  | "discord_unavailable"
  | "forbidden"
  | "generic"
  | "invalid_state"
  | "unauthorized";

export type SignInResult = { ok: true; token: string; expiresAt: Date } | { ok: false; failure: SignInFailure };

const API_FAILURES: readonly string[] = [
  "api_unavailable",
  "blacklisted",
  "discord_unavailable",
  "forbidden",
  "unauthorized",
] satisfies SignInFailure[];

/** Checks what Discord sent back to the callback and trades the code for a dashboard session. */
export async function finishSignIn({
  code,
  state,
  error,
  expectedState,
}: {
  code: string | null;
  state: string | null;
  error: string | null;
  expectedState: string | undefined;
}): Promise<SignInResult> {
  // The state comes first: without it, anyone could link to the callback with their own code or error.
  if (!state || !expectedState || state !== expectedState) return { ok: false, failure: "invalid_state" };
  if (error) return { ok: false, failure: error === "access_denied" ? "denied" : "generic" };
  if (!code) return { ok: false, failure: "generic" };
  try {
    const grant = await dashboardApi.exchange({ code, redirect_uri: REDIRECT_URI });
    return { ok: true, token: grant.token, expiresAt: new Date(grant.expires_at) };
  } catch (failure) {
    const known = failure instanceof ApiError && API_FAILURES.includes(failure.code);
    return { ok: false, failure: known ? (failure.code as SignInFailure) : "generic" };
  }
}
