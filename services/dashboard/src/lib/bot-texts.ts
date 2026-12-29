import "server-only";
import en from "@shared/localization/responses/en.l10n.json";
import { withFallback, type Locale } from "@/lib/locales";

/** The texts the bot uses where a server set none, to show as placeholders. */
export async function getBotTexts(locale: Locale) {
  const { automod, ticket }: Pick<typeof en, "automod" | "ticket"> = withFallback(
    en,
    (await import(`@shared/localization/responses/${locale}.l10n.json`)).default,
  );
  return {
    automodReasons: automod.reasons,
    ticketPanel: { title: ticket.panel_title, description: ticket.panel_description, button: ticket.buttons.open },
  };
}
