import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE, STATE_COOKIE, stateCookieOptions } from "@/lib/cookies";
import { discordAuthorizeUrl } from "@/lib/discord";
import { negotiate } from "@/lib/i18n";
import { isLocale, LOCALE_COOKIE, locales, type Locale } from "@/lib/locales";
import { devPreviewEnabled, DEV_PREVIEW_PATH } from "@/lib/dev-preview";
import { finishSignIn } from "@/lib/sign-in";

/**
 * Runs before every page request. It does two things:
 *
 * 1. Sign-in: a request without a session cookie goes straight to Discord, from any route. The callback
 *    (`/auth/callback`) finishes the sign-in here too: it checks the state, exchanges the code with the API and sets
 *    the session cookie. Pages can't set cookies, so the callback lives in the proxy and needs no client JavaScript.
 * 2. Locale routing, as on the website: URLs carry no locale. The `locale` cookie wins, then `Accept-Language`, and
 *    the request is rewritten to `app/[lang]/...`. Legacy `/hu/...` URLs redirect to the bare path and set the cookie.
 *
 * `x-locale` is forwarded so the root layout and the pages know the locale.
 */
export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  const prefixed = locales.find((locale) => pathname === `/${locale}` || pathname.startsWith(`/${locale}/`));
  if (prefixed) {
    const url = request.nextUrl.clone();
    url.pathname = pathname.slice(prefixed.length + 1) || "/";
    url.search = search;
    const response = NextResponse.redirect(url, 307);
    setLocaleCookie(response, prefixed);
    return response;
  }

  if (pathname === "/auth/callback") {
    return completeSignIn(request);
  }

  // An expired session: the pages send the owner here. Drop the stale cookie and go straight to Discord.
  if (isExpiredSession(request.nextUrl)) {
    const response = startDiscordSignIn();
    response.cookies.delete({ name: SESSION_COOKIE, path: "/" });
    return response;
  }

  if (!request.cookies.get(SESSION_COOKIE)?.value && !isSignInRoute(request.nextUrl) && !isDevPreview(request.nextUrl)) {
    return startDiscordSignIn();
  }

  const saved = request.cookies.get(LOCALE_COOKIE)?.value;
  const locale: Locale = isLocale(saved) ? saved : negotiate(request.headers.get("accept-language"));

  const headers = new Headers(request.headers);
  headers.set("x-locale", locale);

  const rewritten = request.nextUrl.clone();
  rewritten.pathname = `/${locale}${pathname === "/" ? "" : pathname}`;
  return NextResponse.rewrite(rewritten, { request: { headers } });
}

/** The dev-only preview route, so the front end can be worked on without signing in. */
function isExpiredSession(url: URL): boolean {
  return url.pathname === "/auth/signin" && url.searchParams.get("error") === "session_expired";
}

function isDevPreview(url: URL): boolean {
  return devPreviewEnabled() && (url.pathname === DEV_PREVIEW_PATH || url.pathname.startsWith(`${DEV_PREVIEW_PATH}/`));
}

/** Routes a signed-out visitor may reach: the page that shows a failed sign-in or an expired session. */
function isSignInRoute(url: URL): boolean {
  return url.pathname === "/auth/signin" && url.searchParams.has("error");
}

/**
 * Discord sent the owner back. Success stores the session cookie and goes home; a failure goes to the sign-in page
 * with the reason. The state cookie is single-use, so it's cleared either way.
 */
async function completeSignIn(request: NextRequest): Promise<NextResponse> {
  const { searchParams } = request.nextUrl;
  const result = await finishSignIn({
    code: searchParams.get("code"),
    state: searchParams.get("state"),
    error: searchParams.get("error"),
    expectedState: request.cookies.get(STATE_COOKIE)?.value,
  });

  const response = result.ok
    ? NextResponse.redirect(new URL("/", request.nextUrl), 303)
    : NextResponse.redirect(new URL(`/auth/signin?error=${result.failure}`, request.nextUrl), 303);
  response.cookies.delete({ name: STATE_COOKIE, path: stateCookieOptions().path });
  if (result.ok) {
    response.cookies.set(SESSION_COOKIE, result.token, {
      httpOnly: true,
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production",
      path: "/",
      expires: result.expiresAt,
    });
  }
  return response;
}

function startDiscordSignIn(): NextResponse {
  const state = crypto.randomUUID();
  const response = NextResponse.redirect(discordAuthorizeUrl(state));
  response.cookies.set(STATE_COOKIE, state, stateCookieOptions());
  return response;
}

function setLocaleCookie(response: NextResponse, locale: Locale) {
  response.cookies.set(LOCALE_COOKIE, locale, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: 60 * 60 * 24 * 365,
  });
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|public|fonts).*)"],
};
