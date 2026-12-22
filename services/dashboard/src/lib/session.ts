import "server-only";
import { cache } from "react";
import type { components } from "@fm01/api";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { ApiError, dashboardApi } from "@/lib/api";
import { SESSION_COOKIE } from "@/lib/cookies";
import { devPreviewEnabled, devPreviewSession } from "@/lib/dev-preview";

export type Session = { token: string; user: components["schemas"]["DashboardUser"] };

/** The signed-in user, or `null` without a usable session. An unreachable API throws. */
export const getSession = cache(async (): Promise<Session | null> => {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return devPreviewEnabled() ? devPreviewSession : null;
  try {
    return { token, user: await dashboardApi.me(token) };
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) return null;
    throw error;
  }
});

export async function requireSession(): Promise<Session> {
  return (await getSession()) ?? redirect("/auth/signin?error=session_expired");
}
