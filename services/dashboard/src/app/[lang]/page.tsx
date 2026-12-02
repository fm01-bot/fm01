import { Suspense } from "react";
import Image from "next/image";
import { redirect } from "next/navigation";
import LanguageSelector from "@/components/LanguageSelector";
import LegalLinks from "@/components/LegalLinks";
import ServerGrid from "@/components/ServerGrid";
import { logOut } from "@/lib/actions";
import { avatarUrl } from "@/lib/avatar";
import { ApiError, dashboardApi } from "@/lib/api";
import { MAIN_SITE_URL } from "@/lib/config";
import { discordInviteUrl } from "@/lib/discord";
import { sortGuilds } from "@/lib/guilds";
import { getDictionary } from "@/lib/i18n";
import { isLocale, type Locale } from "@/lib/locales";
import { getSession } from "@/lib/session";

/** The signed-in home page: the server selection, a full-screen state. Reads the session and guilds on every request. */
export default function Home({ params }: PageProps<"/[lang]">) {
  return (
    <Suspense fallback={null}>
      <HomeContent params={params} />
    </Suspense>
  );
}

async function HomeContent({ params }: { params: PageProps<"/[lang]">["params"] }) {
  const { lang } = await params;
  if (!isLocale(lang)) redirect("/");

  const session = await getSession();
  // No session: the proxy has already sent this owner to Discord, so this only runs for a rejected session.
  if (!session) redirect("/auth/signin?error=session_expired");

  const dictionary = await getDictionary(lang as Locale);
  const guilds = await dashboardApi.guilds(session.token).catch((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) redirect("/auth/signin?error=session_expired");
    throw error;
  });

  const names = { en: dictionary.language.en, hu: dictionary.language.hu };
  const copy = {
    inviteLabel: dictionary.home.inviteLabel,
    setupLabel: dictionary.home.setupLabel,
    setupHint: dictionary.home.setupHint,
    unavailable: dictionary.home.unavailable,
  };

  return (
    <main className="relative flex flex-col items-center justify-center gap-8 px-4 pt-24 pb-10 text-center h-screen max-h-screen">
      <header className="absolute right-4 top-4 flex flex-wrap items-center justify-end gap-3">
        <form action={logOut}>
          <button
            type="submit"
            className="inline-flex items-center gap-2 h-button px-3 rounded-lg bg-fill text-text text-xl hover:bg-text/20 transition-all duration-200"
          >
            <Image
              src={avatarUrl(session.user)}
              alt=""
              width={24}
              height={24}
              className="size-6 rounded-full object-cover"
            />
            {dictionary.home.logout}
          </button>
        </form>
      </header>

      <div className="flex flex-col items-center justify-center h-full">
        <div className="flex flex-col items-center gap-1">
          <h1 className="text-5xl font-bold leading-none">{dictionary.home.title}</h1>
          <p className="max-w-3xl text-2xl leading-[1.4] text-text-secondary">{dictionary.home.lead}</p>
        </div>

        {guilds.length === 0 ? (
          <p className="text-xl text-text-muted max-w-xl">{dictionary.home.noGuilds}</p>
        ) : (
          <ServerGrid guilds={sortGuilds(guilds, lang)} copy={copy} inviteUrl={discordInviteUrl} />
        )}
      </div>

      <div className="mt-auto pt-10">
        <LegalLinks dictionary={dictionary} />
      </div>
    </main>
  );
}
