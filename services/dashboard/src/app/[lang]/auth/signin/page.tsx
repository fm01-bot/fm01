import { Suspense } from "react";
import { notFound, redirect } from "next/navigation";
import LanguageSelector from "@/components/LanguageSelector";
import LegalLinks from "@/components/LegalLinks";
import { signOut } from "@/lib/actions";
import { getDictionary } from "@/lib/i18n";
import { isLocale, type Locale } from "@/lib/locales";

/**
 * Shown only after a failed sign-in or an expired session. Signed-out visitors never see it: the proxy sends them to
 * Discord. The hero button signs out (clearing any stale cookie) and goes to `/`, which starts the sign-in again.
 */
export default function SignIn(props: PageProps<"/[lang]/auth/signin">) {
  return (
    <Suspense fallback={null}>
      <SignInContent {...props} />
    </Suspense>
  );
}

async function SignInContent({ params, searchParams }: PageProps<"/[lang]/auth/signin">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();

  const { error } = await searchParams;
  const dictionary = await getDictionary(lang as Locale);
  const names = { en: dictionary.language.en, hu: dictionary.language.hu };
  const errors = dictionary.signin.errors as Record<string, string>;
  const message = typeof error === "string" && error in errors ? errors[error] : undefined;
  // Without a known error there is nothing to show: send the owner to the dashboard, which signs them in.
  if (!message) redirect("/");

  return (
    <main className="relative flex flex-1 flex-col items-center justify-center gap-8 px-4 pt-24 pb-10 text-center">
      <header className="absolute right-4 top-4">
        <LanguageSelector current={lang as Locale} label={dictionary.language.label} names={names} />
      </header>
      <h1 className="text-5xl font-bold leading-none">{dictionary.signin.title}</h1>
      <p role="alert" className="text-xl text-text-secondary max-w-xl leading-[1.4]">
        {message}
      </p>
      <form action={signOut}>
        <button
          type="submit"
          className="inline-flex items-center justify-center h-hero px-6 rounded-lg bg-secondary text-on-fill-soft text-3xl font-extrabold shadow-[0_0_12px_var(--color-glow-secondary)] hover:brightness-110 transition-all duration-200"
        >
          {dictionary.signin.retry}
        </button>
      </form>
      <div className="mt-auto pt-10">
        <LegalLinks dictionary={dictionary} />
      </div>
    </main>
  );
}
