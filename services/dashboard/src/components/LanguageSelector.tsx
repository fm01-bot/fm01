"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { setLocale } from "@/lib/actions";
import { locales, type Locale } from "@/lib/locales";

type Props = {
  current: Locale;
  label: string;
  names: Record<Locale, string>;
};

/**
 * Language switcher. Saves the choice with the `setLocale` server function, then refreshes the route so the proxy
 * serves the new locale. A native `<select>` keeps it keyboard- and screen-reader-friendly.
 */
export default function LanguageSelector({ current, label, names }: Props) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [failed, setFailed] = useState(false);

  function choose(next: Locale) {
    if (next === current) return;
    setFailed(false);
    startTransition(async () => {
      try {
        await setLocale(next);
        router.refresh();
      } catch {
        setFailed(true);
      }
    });
  }

  return (
    <label className="inline-flex items-center gap-2 text-xl text-text-secondary">
      <span className="sr-only">{label}</span>
      <select
        value={current}
        disabled={pending}
        onChange={(event) => choose(event.target.value as Locale)}
        aria-invalid={failed || undefined}
        className="h-chip rounded-md border border-field-border bg-field-fill px-2 text-xl text-text disabled:opacity-50 disabled:cursor-wait"
      >
        {locales.map((locale) => (
          <option key={locale} value={locale} lang={locale}>
            {names[locale]}
          </option>
        ))}
      </select>
    </label>
  );
}
