import { Suspense } from "react";
import { redirect } from "next/navigation";
import HtmlLang from "@/components/HtmlLang";
import ServerSelection from "@/components/ServerSelection";
import { ServerSelectionSkeleton } from "@/components/guild/Skeletons";
import { ApiError, dashboardApi } from "@/lib/api";
import { getDictionary, isLocale } from "@/lib/i18n";
import { requireSession } from "@/lib/session";

/** The signed-in home page: the server selection. Reads the session and guilds on every request. */
export default function Home({ params }: PageProps<"/[lang]">) {
  return (
    <Suspense fallback={<ServerSelectionSkeleton />}>
      <HomeContent params={params} />
    </Suspense>
  );
}

async function HomeContent({ params }: { params: PageProps<"/[lang]">["params"] }) {
  const { lang } = await params;
  if (!isLocale(lang)) redirect("/");

  // No session: the proxy has already sent this owner to Discord, so only a rejected session is redirected here.
  const session = await requireSession();
  const guilds = await dashboardApi.guilds(session.token).catch((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) redirect("/auth/signin?error=session_expired");
    throw error;
  });

  return (
    <>
      <HtmlLang lang={lang} />
      <ServerSelection user={session.user} guilds={guilds} dictionary={await getDictionary(lang)} locale={lang} />
    </>
  );
}
