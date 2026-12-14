import { notFound } from "next/navigation";
import { PageTitle } from "@/components/ui";
import { getDictionary, isLocale } from "@/lib/i18n";

/** A server page that isn't built yet: its title. `index` is its position in the sidebar. */
export default async function PageStub({ params, index }: { params: Promise<{ lang: string }>; index: number }) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  return <PageTitle>{(await getDictionary(lang)).guild.nav[index]}</PageTitle>;
}
