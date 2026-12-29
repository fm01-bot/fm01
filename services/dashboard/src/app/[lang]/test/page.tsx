import { Suspense } from "react";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import HtmlLang from "@/components/HtmlLang";
import ServerSelection from "@/components/ServerSelection";
import { ServerSelectionSkeleton } from "@/components/guild/Skeletons";
import { dashboardApi } from "@/lib/api";
import { devPreviewEnabled, devPreviewSession } from "@/lib/dev-preview";
import { getDictionary, isLocale } from "@/lib/i18n";

/** The server selection with fixture data (`DASHBOARD_DEV_PREVIEW=1`). Returns 404 in production. */
export default function TestPage(props: PageProps<"/[lang]/test">) {
  return (
    <Suspense fallback={<ServerSelectionSkeleton />}>
      <TestContent {...props} />
    </Suspense>
  );
}

async function TestContent({ params }: PageProps<"/[lang]/test">) {
  await connection();
  const { lang } = await params;
  if (!devPreviewEnabled() || !isLocale(lang)) notFound();

  const guilds = await dashboardApi.guilds(devPreviewSession.token);
  return (
    <>
      <HtmlLang lang={lang} />
      <ServerSelection user={devPreviewSession.user} guilds={guilds} dictionary={await getDictionary(lang)} locale={lang} />
    </>
  );
}
