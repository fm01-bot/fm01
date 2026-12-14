import type { Metadata } from "next";
import "./globals.css";

/**
 * The root layout is static: it reads no request data, so the not-found page can prerender. The locale is applied
 * in app/[lang]/layout.tsx, which sets <html lang> on the client once it mounts.
 */
export const metadata: Metadata = {
  title: "fm01 dashboard",
  description: "Configure fm01 for your Discord server.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full" data-scroll-behavior="smooth">
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
