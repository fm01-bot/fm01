"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import type { components } from "@fm01/api";
import { GuildName } from "@/components/guild/GuildShell";
import { channelOptions, languageOptions } from "@/components/guild/HomePage";
import { AutoModRuleInputs, type SetRule } from "@/components/guild/ProtectionPage";
import {
  Button,
  Card,
  Field,
  InlineNotice,
  MultiSelect,
  NumberStepper,
  RolePill,
  Select,
  TextInput,
  ToggleRow,
  UiCopyProvider,
  useAction,
  type UiCopyValues,
} from "@/components/ui";
import { AUTOMOD_FEATURES, parseAutoModSettings } from "@/lib/automod";
import { finishFirstSetupAction } from "@/lib/guild-actions";
import type { Dictionary } from "@/lib/i18n";
import { BOT_LANGUAGES } from "@/lib/locales";

type S = components["schemas"];
type VerificationMode = "code" | "image" | "audio";
type StepId =
  | "basics"
  | "suggestions"
  | "logging"
  | "retention"
  | "tickets"
  | "autorole"
  | "automod"
  | "verification"
  | "leveling";
type Step = {
  id: StepId;
  title: string;
  description: string;
  skippable?: boolean;
  /** Whether what's filled in can be saved. */
  ready: boolean;
  fields: ReactNode;
};

type Props = {
  guild: { id: string; name: string; icon: string | null };
  current: { prefix: S["Prefix"]; locale: S["DashboardLocale"]; retention: S["CaseRetention"]; levels: S["LevelConfig"] };
  channels: S["GuildChannel"][];
  roles: S["GuildRole"][];
  pages: Dictionary["pages"];
  common: Dictionary["common"];
  invalid: string;
  ui: UiCopyValues;
};

/** The bot's own rule: the override, else the server's language, else English. */
function effectiveLanguage({ locale, server_locale }: S["DashboardLocale"]): string {
  const language = locale ?? server_locale?.split("-")[0];
  return BOT_LANGUAGES.find(({ code }) => code === language)?.code ?? "en";
}

/** The fullscreen setup of a server the bot was just invited to. Only the steps confirmed with Next are saved. */
export default function FirstSetup({ guild, current, channels, roles, pages, common, invalid, ui }: Props) {
  const copy = pages.firstSetup;
  const action = useAction(ui.genericError);
  const heading = useRef<HTMLHeadingElement>(null);
  const [index, setIndex] = useState(0);
  const [confirmed, setConfirmed] = useState<ReadonlySet<StepId>>(new Set());

  const initialLanguage = effectiveLanguage(current.locale);
  const [prefix, setPrefix] = useState(current.prefix.prefix ?? "?!");
  const [locale, setLocale] = useState(initialLanguage);
  const [suggestions, setSuggestions] = useState({ channel_id: null as string | null, threads: false });
  const [logChannelId, setLogChannelId] = useState<string | null>(null);
  const [retention, setRetention] = useState(current.retention.retention ?? "keep");
  const [tickets, setTickets] = useState({
    category_id: null as string | null,
    log_channel_id: null as string | null,
    support_role_id: null as string | null,
  });
  const [roleIds, setRoleIds] = useState<string[]>([]);
  const [rules, setRules] = useState(() => parseAutoModSettings(undefined).rules);
  const [verification, setVerification] = useState({
    channel_id: null as string | null,
    role_id: null as string | null,
    mode: "code" as VerificationMode,
  });
  const [levels, setLevels] = useState({
    enabled: current.levels.enabled ?? true,
    min_xp: current.levels.min_xp ?? 15,
    max_xp: current.levels.max_xp ?? 25,
    cooldown: current.levels.cooldown ?? 60,
    multiplier: current.levels.multiplier ?? 1,
  });

  const setRule: SetRule = (feature, patch) => setRules((old) => ({ ...old, [feature]: { ...old[feature], ...patch } }));
  const level = (key: "min_xp" | "max_xp" | "cooldown" | "multiplier") => (value: number | null) =>
    value !== null && setLevels((old) => ({ ...old, [key]: value }));

  // The server ID is `@everyone`'s role ID.
  const roleOptions = (includeManaged: boolean) =>
    roles
      .filter((role) => role.id !== guild.id && (includeManaged || !role.managed))
      .sort((a, b) => b.position - a.position)
      .map((role) => ({ value: role.id, label: role.name, content: <RolePill role={role} /> }));
  const textChannels = channelOptions(channels, ["text"]);
  const postChannels = channelOptions(channels, ["text", "news"]);
  const validRange = levels.min_xp <= levels.max_xp;

  const steps: Step[] = [
    {
      id: "basics",
      title: copy.basics,
      description: copy.basicsDescription,
      ready: prefix.trim() !== "",
      fields: (
        <>
          <Field label={pages.config.prefix} hint={pages.config.prefixDescription}>
            <TextInput value={prefix} onChange={setPrefix} maxLength={10} />
          </Field>
          <Field label={pages.config.language} hint={pages.config.languageDescription}>
            <Select options={languageOptions} value={locale} onChange={(value) => value && setLocale(value)} />
          </Field>
        </>
      ),
    },
    {
      id: "suggestions",
      title: pages.config.suggestions,
      description: pages.config.suggestionsDescription,
      skippable: true,
      ready: suggestions.channel_id !== null,
      fields: (
        <>
          <Field label={common.channel}>
            <Select
              options={textChannels}
              value={suggestions.channel_id}
              onChange={(channel_id) => setSuggestions({ ...suggestions, channel_id })}
              placeholder={common.selectChannel}
              clearable
              searchable
            />
          </Field>
          <ToggleRow
            title={pages.config.threads}
            checked={suggestions.threads}
            onChange={(threads) => setSuggestions({ ...suggestions, threads })}
          />
        </>
      ),
    },
    {
      id: "logging",
      title: pages.logging.logging,
      description: copy.loggingDescription,
      skippable: true,
      ready: logChannelId !== null,
      fields: (
        <Field label={pages.logging.logChannel}>
          <Select
            options={postChannels}
            value={logChannelId}
            onChange={setLogChannelId}
            placeholder={common.selectChannel}
            clearable
            searchable
          />
        </Field>
      ),
    },
    {
      id: "retention",
      title: pages.moderation.retention,
      description: pages.moderation.retentionDescription,
      ready: true,
      fields: (
        <Select
          aria-label={pages.moderation.retention}
          options={[
            { value: "keep" as const, label: pages.moderation.keep },
            { value: "delete" as const, label: pages.moderation.remove },
          ]}
          value={retention}
          onChange={(value) => value && setRetention(value)}
        />
      ),
    },
    {
      id: "tickets",
      title: pages.moderation.tickets,
      description: pages.moderation.ticketsDescription,
      skippable: true,
      ready: true,
      fields: (
        <>
          <Field label={pages.moderation.category}>
            <Select
              options={channels
                .filter((channel) => channel.type === "category")
                .sort((a, b) => a.position - b.position)
                .map((channel) => ({ value: channel.id, label: channel.name }))}
              value={tickets.category_id}
              onChange={(category_id) => setTickets({ ...tickets, category_id })}
              clearable
              searchable
            />
          </Field>
          <Field label={pages.moderation.logChannel}>
            <Select
              options={postChannels}
              value={tickets.log_channel_id}
              onChange={(log_channel_id) => setTickets({ ...tickets, log_channel_id })}
              placeholder={common.selectChannel}
              clearable
              searchable
            />
          </Field>
          <Field label={pages.moderation.supportRole}>
            <Select
              options={roleOptions(true)}
              value={tickets.support_role_id}
              onChange={(support_role_id) => setTickets({ ...tickets, support_role_id })}
              placeholder={common.selectRole}
              clearable
              searchable
            />
          </Field>
        </>
      ),
    },
    {
      id: "autorole",
      title: pages.roles.autorole,
      description: pages.roles.autoroleDescription,
      skippable: true,
      ready: roleIds.length > 0,
      fields: (
        <Field label={pages.home.rolesOnJoin}>
          <MultiSelect
            options={roleOptions(false)}
            value={roleIds}
            onChange={setRoleIds}
            placeholder={common.addRole}
            renderChip={(id, onRemove) => <RolePill role={roles.find((role) => role.id === id) ?? { name: id }} onRemove={onRemove} />}
            mobileChipsAbove
            max={10}
          />
        </Field>
      ),
    },
    {
      id: "automod",
      title: pages.protection.automod,
      description: copy.automodDescription,
      skippable: true,
      ready: AUTOMOD_FEATURES.some((feature) => rules[feature].enabled),
      fields: AUTOMOD_FEATURES.map((feature) => (
        <Card key={feature}>
          <ToggleRow
            title={pages.protection.features[feature]}
            checked={rules[feature].enabled}
            onChange={(enabled) => setRule(feature, { enabled })}
          />
          {rules[feature].enabled && <AutoModRuleInputs feature={feature} rules={rules} setRule={setRule} copy={pages.protection} />}
        </Card>
      )),
    },
    {
      id: "verification",
      title: pages.protection.verification,
      description: pages.protection.verificationDescription,
      skippable: true,
      ready: verification.channel_id !== null && verification.role_id !== null,
      fields: (
        <>
          <Field label={common.channel}>
            <Select
              options={textChannels}
              value={verification.channel_id}
              onChange={(channel_id) => setVerification({ ...verification, channel_id })}
              placeholder={common.selectChannel}
              clearable
              searchable
            />
          </Field>
          <Field label={pages.protection.verifiedRole}>
            <Select
              options={roleOptions(false)}
              value={verification.role_id}
              onChange={(role_id) => setVerification({ ...verification, role_id })}
              placeholder={common.selectRole}
              clearable
              searchable
            />
          </Field>
          <Field label={pages.protection.type}>
            <Select
              options={(["code", "image", "audio"] as const).map((value) => ({ value, label: pages.protection.modes[value] }))}
              value={verification.mode}
              onChange={(mode) => mode && setVerification({ ...verification, mode })}
            />
          </Field>
        </>
      ),
    },
    {
      id: "leveling",
      title: pages.levels.leveling,
      description: pages.levels.levelingDescription,
      ready: validRange,
      fields: (
        <>
          <ToggleRow
            title={pages.levels.leveling}
            checked={levels.enabled}
            onChange={(enabled) => setLevels((old) => ({ ...old, enabled }))}
          />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field label={pages.levels.minXp}>
              <NumberStepper value={levels.min_xp} onChange={level("min_xp")} min={0} max={100_000} />
            </Field>
            <Field label={pages.levels.maxXp}>
              <NumberStepper value={levels.max_xp} onChange={level("max_xp")} min={0} max={100_000} />
            </Field>
            <Field label={pages.levels.cooldown}>
              <NumberStepper value={levels.cooldown} onChange={level("cooldown")} min={0} max={86_400} />
            </Field>
            <Field label={pages.levels.multiplier}>
              <NumberStepper value={levels.multiplier} onChange={level("multiplier")} min={0} max={100} step={0.1} precision={1} />
            </Field>
          </div>
          {!validRange && <InlineNotice>{invalid}</InlineNotice>}
        </>
      ),
    },
  ];
  const step = steps[index];
  const last = index === steps.length - 1;

  // Screen readers announce the new step, and a long one before it doesn't leave the page scrolled down.
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [index]);

  /** Once this succeeds the layout renders the server's pages in place of the setup. */
  function finish(done: ReadonlySet<StepId>) {
    action.run(() =>
      finishFirstSetupAction(guild.id, {
        config: {
          ...(done.has("basics") && {
            prefix: { ...current.prefix, prefix },
            // Left alone, the language keeps following the server's.
            ...(locale !== initialLanguage && { locale }),
          }),
          ...(done.has("suggestions") && { suggestions }),
        },
        ...(done.has("logging") && logChannelId && { logChannelId }),
        ...(done.has("retention") && { retention }),
        ...(done.has("tickets") && { tickets: { ...tickets, enabled: true } }),
        ...(done.has("autorole") && { roleIds }),
        ...(done.has("automod") && { automodRules: rules }),
        ...(done.has("verification") && { verification: { ...verification, enabled: true, max_attempts: 3 } }),
        ...(done.has("leveling") && { levels }),
      }),
    );
  }

  function leaveStep(confirm: boolean) {
    const next = new Set(confirmed);
    if (confirm) next.add(step.id);
    else next.delete(step.id);
    setConfirmed(next);
    if (last) finish(next);
    else setIndex(index + 1);
  }

  return (
    <UiCopyProvider value={ui}>
      <div className="flex min-h-dvh flex-col">
        <header className="flex h-16 shrink-0 items-center justify-between gap-4 px-4 sm:px-6">
          <GuildName guild={guild} iconSize="size-6" />
          <Button variant="ghost" className="shrink-0" disabled={action.pending} onClick={() => finish(confirmed)}>
            {confirmed.size ? copy.skipRest : copy.skipSetup}
          </Button>
        </header>

        <main className="mx-auto flex w-full max-w-[32rem] flex-1 flex-col px-4 pt-6 pb-16 sm:px-6 sm:pt-[12vh]">
          <h1 className="text-sm font-semibold text-text-secondary">{copy.title}</h1>
          <div
            role="progressbar"
            aria-label={copy.title}
            aria-valuemin={1}
            aria-valuemax={steps.length}
            aria-valuenow={index + 1}
            aria-valuetext={copy.progress.replace("{step}", String(index + 1)).replace("{total}", String(steps.length))}
            className="mt-3 mb-8 flex gap-1.5"
          >
            {steps.map(({ id }, i) => (
              <span key={id} className={`h-1 flex-1 rounded-full transition-colors ${i <= index ? "bg-btn" : "bg-fill"}`} />
            ))}
          </div>

          <section key={step.id} aria-labelledby="setup-step" className="fm-fade-in flex flex-col gap-4">
            <div>
              <h2 id="setup-step" ref={heading} tabIndex={-1} className="text-[1.625rem] leading-tight font-bold outline-none">
                {step.title}
              </h2>
              <p className="mt-1 text-sm leading-snug text-text-secondary">{step.description}</p>
            </div>
            {step.fields}
          </section>

          {action.error && (
            <div className="mt-4">
              <InlineNotice>{action.error}</InlineNotice>
            </div>
          )}

          <div className="mt-8 flex items-center gap-2">
            {index > 0 && (
              <Button variant="ghost" disabled={action.pending} onClick={() => setIndex(index - 1)}>
                {copy.back}
              </Button>
            )}
            <div className="ml-auto flex gap-2">
              {step.skippable && (
                <Button variant="outline" disabled={action.pending} onClick={() => leaveStep(false)}>
                  {copy.skip}
                </Button>
              )}
              <Button disabled={!step.ready || action.pending} onClick={() => leaveStep(true)}>
                {action.pending ? copy.saving : last ? copy.finish : copy.next}
              </Button>
            </div>
          </div>
        </main>
      </div>
    </UiCopyProvider>
  );
}
