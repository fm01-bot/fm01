import { Suspense } from "react";
import { redirect } from "next/navigation";
import ConfigurationPage from "@/components/guild/ConfigurationPage";
import { avatarUrl } from "@/lib/avatar";
import { getDictionary, isLocale, type Locale } from "@/lib/i18n";
import { getSession } from "@/lib/session";

/** The configuration page of a server, from the design. */
export default function Page({ params }: PageProps<"/[lang]/[guildId]/config">) {
  return (
    <Suspense fallback={null}>
      <ConfigurationContent params={params} />
    </Suspense>
  );
}

async function ConfigurationContent({ params }: { params: PageProps<"/[lang]/[guildId]/config">["params"] }) {
  const { lang } = await params;
  if (!isLocale(lang)) return null;

  const session = await getSession();
  if (!session) redirect("/auth/signin?error=session_expired");
  const dictionary = await getDictionary(lang as Locale);

  return <ConfigurationPage copy={dictionary.guild} lang={lang as Locale} avatarSrc={avatarUrl(session.user)} />;
}
