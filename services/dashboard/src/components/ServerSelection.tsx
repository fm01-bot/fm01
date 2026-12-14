import Image from "next/image";
import LegalLinks from "@/components/LegalLinks";
import ServerGrid from "@/components/ServerGrid";
import { logOut } from "@/lib/actions";
import { avatarUrl } from "@/lib/avatar";
import { sortGuilds } from "@/lib/guilds";
import type { Dictionary, Locale } from "@/lib/i18n";

/** The full-screen server selection, shared by the home page and the dev preview. */
export default function ServerSelection({
  user,
  guilds,
  dictionary,
  locale,
}: {
  user: { id: string; avatar?: string | null };
  guilds: Parameters<typeof ServerGrid>[0]["guilds"];
  dictionary: Dictionary;
  locale: Locale;
}) {
  return (
    <main className="flex min-h-screen flex-col items-center px-4 pt-16 pb-4 text-center">
      <form action={logOut} className="absolute top-3 right-3">
        <button type="submit" className="flex h-9 items-center gap-2 rounded-lg bg-fill px-3 text-sm hover:bg-fill-hover">
          <Image src={avatarUrl(user)} alt="" width={20} height={20} className="size-5 rounded-full" />
          {dictionary.home.logout}
        </button>
      </form>

      <div className="flex w-full flex-1 flex-col items-center justify-center gap-6">
        <div>
          <h1 className="text-4xl font-bold">{dictionary.home.title}</h1>
          <p className="text-lg leading-snug text-text-secondary">{dictionary.home.lead}</p>
        </div>
        {guilds.length === 0 ? (
          <p className="max-w-xl text-sm text-text-muted">{dictionary.home.noGuilds}</p>
        ) : (
          <ServerGrid guilds={sortGuilds(guilds, locale)} copy={dictionary.home} />
        )}
      </div>

      <div className="pt-10">
        <LegalLinks dictionary={dictionary} />
      </div>
    </main>
  );
}
