import { Suspense } from "react";
import { notFound } from "next/navigation";
import HtmlLang from "@/components/HtmlLang";
import { isLocale } from "@/lib/locales";

export default function LocaleLayout({ children, params }: LayoutProps<"/[lang]">) {
  return (
    <>
      <Suspense fallback={null}>
        <LocaleTag params={params} />
      </Suspense>
      {children}
    </>
  );
}

async function LocaleTag({ params }: Pick<LayoutProps<"/[lang]">, "params">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  return <HtmlLang lang={lang} />;
}
