import { MAIN_SITE_URL } from "@/lib/config";
import type { Dictionary } from "@/lib/i18n";

/** The legal links at the foot of a full-screen state. They point at the website's legal pages. */
export default function LegalLinks({ dictionary }: { dictionary: Dictionary }) {
  const links = [
    { page: "tos", label: dictionary.legal.terms },
    { page: "privacy", label: dictionary.legal.privacy },
    { page: "cookies", label: dictionary.legal.cookies },
  ];
  return (
    <nav aria-label={dictionary.legal.label} className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-sm">
      {links.map((link) => (
        <a key={link.page} href={`${MAIN_SITE_URL}/legal/web/${link.page}`} className="text-primary hover:underline">
          {link.label}
        </a>
      ))}
    </nav>
  );
}
