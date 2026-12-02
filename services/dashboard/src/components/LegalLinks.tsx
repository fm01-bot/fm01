import type { Dictionary } from "@/lib/i18n";

/** The legal links at the foot of a full-screen state. They point at the website's legal pages. */
export default function LegalLinks({ dictionary }: { dictionary: Dictionary }) {
  const base = "https://fm01.bot/legal";
  const links = [
    { href: `${base}/web/tos`, label: dictionary.legal.terms },
    { href: `${base}/web/privacy`, label: dictionary.legal.privacy },
    { href: `${base}/web/cookies`, label: dictionary.legal.cookies },
  ];
  return (
    <nav aria-label={dictionary.legal.label} className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-xl">
      {links.map((link, index) => (
        <span key={link.href} className="contents">
          {index > 0 && (
            <span aria-hidden="true" className="text-text/30">
              ·
            </span>
          )}
          <a href={link.href} className="text-primary hover:underline">
            {link.label}
          </a>
        </span>
      ))}
    </nav>
  );
}
