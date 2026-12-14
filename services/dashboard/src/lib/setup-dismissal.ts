export const SETUP_CHECKS = [
  "mfa_required",
  "verification_enabled",
  "everyone_no_mod_perms",
  "everyone_read_history",
  "single_admin_role",
  "everyone_no_external_apps",
] as const;

export type SetupCheck = (typeof SETUP_CHECKS)[number];

export type SetupFlags = { is_setup: boolean } & Record<SetupCheck, boolean>;

const dismissedKey = (guildId: string) => `fm01:setup-dismissed:${guildId}`;
const warningHiddenKey = (guildId: string) => `fm01:setup-warning-hidden:${guildId}`;

export function allUndoneChecksDismissed(setup: SetupFlags, dismissed: readonly SetupCheck[]): boolean {
  return !setup.is_setup && SETUP_CHECKS.every((check) => setup[check] || dismissed.includes(check));
}

export function readDismissedChecks(guildId: string): SetupCheck[] {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(dismissedKey(guildId)) ?? "[]");
    return Array.isArray(stored) ? SETUP_CHECKS.filter((check) => stored.includes(check)) : [];
  } catch {
    return [];
  }
}

export function writeDismissedChecks(guildId: string, checks: readonly SetupCheck[]): void {
  try {
    localStorage.setItem(dismissedKey(guildId), JSON.stringify(checks));
  } catch {
    // Blocked storage still dismisses until the page is left.
  }
}

/** Hides the server-list `!` badge only while every unmet setup check is dismissed. */
export function syncSetupWarningHidden(guildId: string, setup: SetupFlags, dismissed: readonly SetupCheck[]): void {
  try {
    if (allUndoneChecksDismissed(setup, dismissed)) localStorage.setItem(warningHiddenKey(guildId), "1");
    else localStorage.removeItem(warningHiddenKey(guildId));
  } catch {
    // Blocked storage falls back to showing the badge.
  }
}

export function isSetupWarningHidden(guildId: string): boolean {
  try {
    return localStorage.getItem(warningHiddenKey(guildId)) === "1" || readDismissedChecks(guildId).length === SETUP_CHECKS.length;
  } catch {
    return false;
  }
}
