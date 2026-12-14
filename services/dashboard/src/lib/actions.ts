"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { dashboardApi } from "@/lib/api";
import { MAIN_SITE_URL } from "@/lib/config";
import { SESSION_COOKIE } from "@/lib/cookies";
import { isLocale, LOCALE_COOKIE } from "@/lib/locales";

/** Ends the session at the API (best effort) and drops the cookie. */
async function endSession() {
  const store = await cookies();
  const token = store.get(SESSION_COOKIE)?.value;
  if (token) await dashboardApi.logout(token).catch(() => {});
  store.delete(SESSION_COOKIE);
}

/** The "Log out" button. Leaves the dashboard, which would otherwise start a new sign-in right away. */
export async function logOut() {
  await endSession();
  redirect(MAIN_SITE_URL);
}

/** Drops a stale session and goes home, which starts the sign-in again. */
export async function signOut() {
  await endSession();
  redirect("/");
}

export async function setLocale(locale: string) {
  if (!isLocale(locale)) return;
  (await cookies()).set(LOCALE_COOKIE, locale, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: 60 * 60 * 24 * 365,
  });
}
