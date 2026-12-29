import { Suspense } from "react";
import { notFound, redirect } from "next/navigation";
import HtmlLang from "@/components/HtmlLang";
import LanguageSelector from "@/components/LanguageSelector";
import LegalLinks from "@/components/LegalLinks";
import { SignInSkeleton } from "@/components/guild/Skeletons";
import { signOut } from "@/lib/actions";
import { getDictionary, isLocale } from "@/lib/i18n";

/**
 * Shown only after a failed sign-in or an expired session. Signed-out visitors never see it: the proxy sends them to
 * Discord. The button signs out (clearing any stale cookie) and goes to `/`, which starts the sign-in again.
 */
export default function SignIn(props: PageProps<"/[lang]/auth/signin">) {
  return (
    <Suspense fallback={<SignInSkeleton />}>
      <SignInContent {...props} />
    </Suspense>
  );
}

async function SignInContent({ params, searchParams }: PageProps<"/[lang]/auth/signin">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();

  const { error } = await searchParams;
  const dictionary = await getDictionary(lang);
  const errors: Record<string, string> = dictionary.signin.errors;
  const message = typeof error === "string" && Object.hasOwn(errors, error) ? errors[error] : undefined;
  // Without a known error there is nothing to show: send the owner to the dashboard, which signs them in.
  if (!message) redirect("/");

  return (
    <main className="flex min-h-screen flex-col items-center px-4 pt-16 pb-4 text-center">
      <HtmlLang lang={lang} />
      <div className="absolute top-3 right-3">
        <LanguageSelector current={lang} label={dictionary.language.label} names={{ en: dictionary.language.en, hu: dictionary.language.hu }} />
      </div>
      <div className="flex flex-1 flex-col items-center justify-center gap-4">
        <h1 className="text-4xl font-bold">{dictionary.signin.title}</h1>
        <p role="alert" className="max-w-md text-lg leading-snug text-text-secondary">
          {message}
        </p>
        <form action={signOut}>
          <button type="submit" className="h-10 rounded-lg bg-btn px-5 text-sm font-semibold text-white hover:bg-btn-hover">
            {dictionary.signin.retry}
          </button>
        </form>
      </div>
      <LegalLinks dictionary={dictionary} />
    </main>
  );
}
