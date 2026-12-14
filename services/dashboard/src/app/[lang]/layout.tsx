import { Suspense } from "react";
import { notFound } from "next/navigation";
import HtmlLang from "@/components/HtmlLang";
import { isLocale } from "@/lib/locales";

export default function LocaleLayout(props: LayoutProps<"/[lang]">) {
  return (
    <Suspense fallback={null}>
      <LocaleContent {...props} />
    </Suspense>
  );
}

async function LocaleContent({ children, params }: LayoutProps<"/[lang]">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  return (
    <>
      <HtmlLang lang={lang} />
      {children}
    </>
  );
}
