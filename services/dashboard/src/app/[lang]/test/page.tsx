import { Suspense } from "react";
import { notFound } from "next/navigation";
import LanguageSelector from "@/components/LanguageSelector";
import LegalLinks from "@/components/LegalLinks";
import ServerGrid from "@/components/ServerGrid";
import { discordInviteUrl } from "@/lib/discord";
import { dummyGuilds, devPreviewEnabled } from "@/lib/dev-preview";
import { sortGuilds } from "@/lib/guilds";
import { getDictionary } from "@/lib/i18n";
import { isLocale, type Locale } from "@/lib/locales";

/** Dev-only preview of the server selection with dummy data. Returns 404 in production. */
export default function TestPage(props: PageProps<"/[lang]/test">) {
  return (
    <Suspense fallback={null}>
      <TestContent {...props} />
    </Suspense>
  );
}

async function TestContent({ params }: PageProps<"/[lang]/test">) {
  if (!devPreviewEnabled()) notFound();
  const { lang } = await params;
  if (!isLocale(lang)) notFound();

  const dictionary = await getDictionary(lang as Locale);
  const names = { en: dictionary.language.en, hu: dictionary.language.hu };
  const copy = {
    inviteLabel: dictionary.home.inviteLabel,
    setupLabel: dictionary.home.setupLabel,
    setupHint: dictionary.home.setupHint,
    unavailable: dictionary.home.unavailable,
  };

  return (
    <main className="relative flex flex-1 flex-col items-center justify-center gap-8 px-4 pt-24 pb-10 text-center">
      <header className="absolute right-4 top-4 flex flex-wrap items-center justify-end gap-3">
        <LanguageSelector current={lang as Locale} label={dictionary.language.label} names={names} />
        <span className="inline-flex items-center h-button px-3.5 rounded-lg bg-secondary text-on-fill text-xl font-bold">
          {dictionary.home.home}
        </span>
        <span className="inline-flex items-center h-button px-3 rounded-lg bg-fill text-text-muted text-xl">
          {dictionary.home.logout}
        </span>
      </header>

      <div className="flex flex-col items-center gap-1">
        <h1 className="text-5xl font-bold leading-none">{dictionary.home.title}</h1>
        <p className="max-w-3xl text-2xl leading-[1.4] text-text-secondary">{dictionary.home.lead}</p>
      </div>

      <ServerGrid guilds={sortGuilds(dummyGuilds, lang)} copy={copy} inviteUrl={discordInviteUrl} />

      <div className="mt-auto pt-10">
        <LegalLinks dictionary={dictionary} />
      </div>
    </main>
  );
}
