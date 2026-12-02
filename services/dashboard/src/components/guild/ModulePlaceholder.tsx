import { notFound } from "next/navigation";
import { getDictionary, isLocale } from "@/lib/i18n";

/** A server page whose module hasn't been built yet. It shows the module's sidebar label and a coming-soon note. */
export default async function ModulePlaceholder({ params, index }: { params: Promise<{ lang: string }>; index: number }) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dictionary = await getDictionary(lang);

  return (
    <>
      <h1 className="mb-10 text-4xl leading-tight font-bold">{dictionary.guild.nav[index]}</h1>
      <p className="text-xl text-text-secondary">{dictionary.guild.comingSoon}</p>
    </>
  );
}
