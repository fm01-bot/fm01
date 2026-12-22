"use client";

import { useEffect } from "react";
import type { Locale } from "@/lib/locales";

/** Keeps `<html lang>` in step with the locale the page is rendered in. */
export default function HtmlLang({ lang }: { lang: Locale }) {
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  return null;
}
