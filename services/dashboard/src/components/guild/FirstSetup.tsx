"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import type { components } from "@fm01/api";
import { channelOptions } from "@/components/guild/HomePage";
import {
  ArrowRightIcon,
  CheckIcon,
  EmojiGlyph,
  Field,
  InlineNotice,
  NumberStepper,
  RolePill,
  SearchIcon,
  Select,
  TagInput,
  TextInput,
  UiCopyProvider,
  useAction,
  useUiCopy,
  type UiCopyValues,
} from "@/components/ui";
import { AUTOMOD_FEATURES, parseAutoModSettings, type AutoModFeature } from "@/lib/automod";
import { finishFirstSetupAction } from "@/lib/guild-actions";
import { roleColorHex } from "@/lib/guilds";
import type { Dictionary, Locale } from "@/lib/i18n";
import { BOT_LANGUAGES, effectiveBotLocale } from "@/lib/locales";
import { ALL_LOG_EVENTS } from "@/lib/log-events";

type S = components["schemas"];
type VerificationMode = "code" | "image" | "audio";
type Step = {
  id:
    | "prefix"
    | "language"
    | "suggestions"
    | "logging"
    | "retention"
    | "tickets"
    | "autorole"
    | "automod"
    | "verification"
    | "leveling";
  title: string;
  description: string;
  /** Whether what's filled in can be saved. */
  ready: boolean;
  fields: ReactNode;
};
type StepId = Step["id"];

type Props = {
  guildId: string;
  lang: Locale;
  current: { prefix: S["Prefix"]; locale: S["DashboardLocale"]; retention: S["CaseRetention"]; levels: S["LevelConfig"] };
  channels: S["GuildChannel"][];
  roles: S["GuildRole"][];
  pages: Dictionary["pages"];
  common: Dictionary["common"];
  invalid: string;
  ui: UiCopyValues;
};

const SEARCH_FROM = 9;

type Tile<T extends string> = { value: T; label: string; description?: string; icon?: ReactNode };

/** The setup's choices as a grid of tiles: native radio buttons, or checkboxes with `multiple`. */
function Tiles<T extends string>({
  label,
  options,
  value,
  onChange,
  multiple = false,
  max = Infinity,
}: {
  label: string;
  options: Tile<T>[];
  value: readonly T[];
  onChange: (value: T[]) => void;
  multiple?: boolean;
  max?: number;
}) {
  const ui = useUiCopy();
  const [query, setQuery] = useState("");
  const shown = options.filter((option) => option.label.toLowerCase().includes(query.trim().toLowerCase()));

  return (
    <fieldset className="flex min-w-0 flex-col gap-2">
      <legend className="sr-only">{label}</legend>
      {options.length >= SEARCH_FROM && (
        <TextInput
          value={query}
          onChange={setQuery}
          prefix={<SearchIcon />}
          placeholder={ui.search}
          aria-label={ui.search}
          // Enter would submit the step.
          onKeyDown={(event) => event.key === "Enter" && event.preventDefault()}
        />
      )}
      <div className="grid max-h-[19.5rem] grid-cols-1 gap-2 overflow-y-auto sm:grid-cols-2">
        {shown.map((option) => {
          const checked = value.includes(option.value);
          return (
            <label
              key={option.value}
              className={`relative flex min-h-12 min-w-0 cursor-pointer items-center gap-2.5 rounded-lg border-2 px-3.5 py-2 transition-colors has-disabled:cursor-not-allowed has-disabled:opacity-50 has-focus-visible:border-primary ${
                checked ? "border-transparent bg-fill text-text" : "border-divider text-text-secondary hover:bg-field-fill hover:text-text"
              }`}
            >
              <input
                type={multiple ? "checkbox" : "radio"}
                name={label}
                checked={checked}
                disabled={multiple && !checked && value.length >= max}
                onChange={() =>
                  onChange(!multiple ? [option.value] : checked ? value.filter((item) => item !== option.value) : [...value, option.value])
                }
                className="absolute inset-0 cursor-[inherit] opacity-0"
              />
              {option.icon}
              <span className="min-w-0">
                <span className="block truncate text-base sm:text-lg sm:leading-snug">{option.label}</span>
                {option.description && <span className="block text-sm leading-snug">{option.description}</span>}
              </span>
            </label>
          );
        })}
        {!shown.length && <p className="px-1 text-sm text-text-muted">{ui.noResults}</p>}
      </div>
    </fieldset>
  );
}

/** Text channels as tiles, with the ones named for the job first. */
function channelTiles(channels: S["GuildChannel"][], types: string[], names: RegExp) {
  const tiles = channelOptions(channels, types).map(({ value, label }) => ({
    value,
    label: label.replace(/^# /, ""),
    icon: <span aria-hidden="true" className="text-lg">#</span>,
  }));
  const fits = tiles.filter(({ label }) => names.test(label));
  return { tiles: [...fits, ...tiles.filter((tile) => !fits.includes(tile))], suggested: fits.slice(0, 1).map(({ value }) => value) };
}

/** The fullscreen setup of a server the bot was just invited to. Only the steps confirmed with the arrow are saved. */
export default function FirstSetup({ guildId, lang, current, channels, roles, pages, common, invalid, ui }: Props) {
  const copy = pages.firstSetup;
  const action = useAction(ui.genericError);
  const heading = useRef<HTMLHeadingElement>(null);
  const [index, setIndex] = useState(0);
  const [confirmed, setConfirmed] = useState<ReadonlySet<StepId>>(new Set());

  const suggestionChannels = channelTiles(channels, ["text"], /suggest|ötlet|otlet|javaslat/i);
  const logChannels = channelTiles(channels, ["text", "news"], /(^|[^a-z])logs?([^a-z]|$)|logging|napló|naplo/i);

  const initialLanguage = effectiveBotLocale(current.locale);
  const [prefix, setPrefix] = useState(current.prefix.prefix ?? "?!");
  const [locale, setLocale] = useState(initialLanguage);
  const [suggestions, setSuggestions] = useState(suggestionChannels.suggested);
  const [logging, setLogging] = useState(logChannels.suggested);
  const [retention, setRetention] = useState(current.retention.retention ?? "keep");
  const [tickets, setTickets] = useState({
    panel_channel_id: null as string | null,
    category_id: null as string | null,
    log_channel_id: null as string | null,
    support_role_id: null as string | null,
  });
  const [roleIds, setRoleIds] = useState<string[]>([]);
  const [filters, setFilters] = useState<AutoModFeature[]>([]);
  const [phrases, setPhrases] = useState<string[]>([]);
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
  const level = (key: "min_xp" | "max_xp" | "cooldown" | "multiplier") => (value: number | null) =>
    value !== null && setLevels((old) => ({ ...old, [key]: value }));

  // The server ID is `@everyone`'s role ID.
  const sortedRoles = roles.filter((role) => role.id !== guildId).sort((a, b) => b.position - a.position);
  const assignable = sortedRoles.filter((role) => !role.managed);
  const roleOption = (role: S["GuildRole"]) => ({ value: role.id, label: role.name, content: <RolePill role={role} /> });
  const validRange = !levels.enabled || levels.min_xp <= levels.max_xp;

  const steps: Step[] = [
    {
      id: "prefix",
      title: pages.config.prefix,
      description: copy.prefixDescription,
      ready: prefix.trim() !== "",
      fields: (
        // The prefix sits in the middle and grows both ways, with the example command after it.
        <div className="grid grid-cols-[1fr_auto_1fr] items-baseline py-10 text-xl font-bold sm:py-14 sm:text-[2.5rem] sm:leading-none">
          <label className="relative col-start-2 min-w-[1ch] border-b-2 border-primary pb-1 whitespace-pre">
            <span className="sr-only">{pages.config.prefix}</span>
            {/* Sizes the box to the text. */}
            <span aria-hidden="true" className="invisible">
              {prefix || " "}
            </span>
            <input
              value={prefix}
              onChange={(event) => setPrefix(event.target.value)}
              maxLength={10}
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              className="absolute inset-0 w-full bg-transparent pb-1 outline-none"
            />
          </label>
          <span aria-hidden="true" className="min-w-0 truncate pb-1 pl-1 text-text-muted">
            {copy.prefixExample}
          </span>
        </div>
      ),
    },
    {
      id: "language",
      title: pages.config.language,
      description: copy.languageDescription,
      ready: true,
      fields: (
        <Tiles
          label={pages.config.language}
          options={BOT_LANGUAGES.map(({ code, flag, name }) => ({
            value: code,
            label: name[lang],
            icon: <EmojiGlyph emoji={flag} />,
          }))}
          value={[locale]}
          onChange={([value]) => setLocale(value)}
        />
      ),
    },
    {
      id: "suggestions",
      title: pages.config.suggestions,
      description: copy.suggestionsDescription,
      ready: suggestions.length > 0,
      fields: <Tiles label={common.channel} options={suggestionChannels.tiles} value={suggestions} onChange={setSuggestions} />,
    },
    {
      id: "logging",
      title: pages.logging.logging,
      description: copy.loggingDescription.replace("{count}", String(ALL_LOG_EVENTS.length)),
      ready: logging.length > 0,
      fields: <Tiles label={pages.logging.logChannel} options={logChannels.tiles} value={logging} onChange={setLogging} />,
    },
    {
      id: "retention",
      title: pages.moderation.retention,
      description: copy.retentionDescription,
      ready: true,
      fields: (
        <Tiles
          label={pages.moderation.retention}
          options={[
            { value: "keep", label: copy.keep, description: copy.keepDescription },
            { value: "delete", label: copy.remove, description: copy.removeDescription },
          ]}
          value={[retention]}
          onChange={([value]) => setRetention(value)}
        />
      ),
    },
    {
      id: "tickets",
      title: pages.moderation.tickets,
      description: pages.moderation.ticketsDescription,
      ready: true,
      fields: (
        <>
          <Field label={pages.moderation.panelChannel}>
            <Select
              options={channelOptions(channels, ["text", "news"])}
              value={tickets.panel_channel_id}
              onChange={(panel_channel_id) => setTickets({ ...tickets, panel_channel_id })}
              placeholder={common.selectChannel}
              clearable
              searchable
            />
          </Field>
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
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field label={pages.moderation.logChannel}>
              <Select
                options={channelOptions(channels, ["text", "news"])}
                value={tickets.log_channel_id}
                onChange={(log_channel_id) => setTickets({ ...tickets, log_channel_id })}
                placeholder={common.selectChannel}
                clearable
                searchable
              />
            </Field>
            <Field label={pages.moderation.supportRole}>
              <Select
                options={sortedRoles.map(roleOption)}
                value={tickets.support_role_id}
                onChange={(support_role_id) => setTickets({ ...tickets, support_role_id })}
                placeholder={common.selectRole}
                clearable
                searchable
              />
            </Field>
          </div>
        </>
      ),
    },
    {
      id: "autorole",
      title: pages.roles.autorole,
      description: copy.autoroleDescription,
      ready: roleIds.length > 0,
      fields: (
        <Tiles
          label={pages.roles.autorole}
          options={assignable.map((role) => ({
            value: role.id,
            label: role.name,
            icon: <span className="size-3 shrink-0 rounded-full" style={{ backgroundColor: roleColorHex(role.color) }} />,
          }))}
          value={roleIds}
          onChange={setRoleIds}
          multiple
          max={10}
        />
      ),
    },
    {
      id: "automod",
      title: pages.moderation.automod,
      description: copy.automodDescription,
      ready: filters.length > 0 && (!filters.includes("phrase") || phrases.length > 0),
      fields: (
        <>
          <Tiles
            label={pages.moderation.automod}
            options={AUTOMOD_FEATURES.map((feature) => ({
              value: feature,
              label: pages.moderation.features[feature],
              description: copy.filters[feature],
            }))}
            value={filters}
            onChange={setFilters}
            multiple
          />
          {filters.includes("phrase") && (
            <Field label={pages.moderation.features.phrase}>
              <TagInput value={phrases} onChange={setPhrases} placeholder={pages.moderation.addPhrase} max={500} />
            </Field>
          )}
        </>
      ),
    },
    {
      id: "verification",
      title: pages.protection.verification,
      description: pages.protection.verificationDescription,
      ready: verification.channel_id !== null && verification.role_id !== null,
      fields: (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field label={common.channel}>
              <Select
                options={channelOptions(channels, ["text"])}
                value={verification.channel_id}
                onChange={(channel_id) => setVerification({ ...verification, channel_id })}
                placeholder={common.selectChannel}
                clearable
                searchable
              />
            </Field>
            <Field label={pages.protection.verifiedRole}>
              <Select
                options={assignable.map(roleOption)}
                value={verification.role_id}
                onChange={(role_id) => setVerification({ ...verification, role_id })}
                placeholder={common.selectRole}
                clearable
                searchable
              />
            </Field>
          </div>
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
          <Tiles
            label={pages.levels.leveling}
            options={[
              { value: "on", label: common.on },
              { value: "off", label: copy.off },
            ]}
            value={[levels.enabled ? "on" : "off"]}
            onChange={([value]) => setLevels((old) => ({ ...old, enabled: value === "on" }))}
          />
          {levels.enabled && (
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
                <NumberStepper value={levels.multiplier} onChange={level("multiplier")} min={0} max={100} step={0.1} precision={2} trimZeros />
              </Field>
            </div>
          )}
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
    const rules = parseAutoModSettings(undefined).rules;
    action.run(() =>
      finishFirstSetupAction(guildId, {
        config: {
          ...(done.has("prefix") && { prefix: { ...current.prefix, prefix } }),
          // Left alone, the language keeps following the server's.
          ...(done.has("language") && locale !== initialLanguage && { locale }),
          ...(done.has("suggestions") && { suggestions: { channel_id: suggestions[0], threads: false } }),
        },
        ...(done.has("logging") && { logChannelId: logging[0] }),
        ...(done.has("retention") && { retention }),
        ...(done.has("tickets") && { tickets: { ...tickets, enabled: true } }),
        ...(done.has("autorole") && { roleIds }),
        ...(done.has("automod") && {
          automodRules: Object.fromEntries(
            filters.map((feature) => [feature, { ...rules[feature], enabled: true, ...(feature === "phrase" && { phrases }) }]),
          ),
        }),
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

  const quiet = "rounded-sm text-text-secondary transition-colors hover:text-text disabled:opacity-50";
  return (
    <UiCopyProvider value={ui}>
      <div className="flex min-h-dvh flex-col">
        <button type="button" disabled={action.pending} onClick={() => finish(confirmed)} className={`${quiet} m-3.5 self-end`}>
          {copy.skipSetup}
        </button>

        <main className="mx-auto my-auto w-full max-w-[50.5rem] px-4 pt-4 pb-6">
          <div className="flex items-baseline justify-between gap-4">
            <h1 className="text-lg sm:text-xl">
              {copy.title}{" "}
              <span className="ml-1 text-text-secondary">
                {index + 1}/{steps.length}
              </span>
            </h1>
            <div className="flex gap-4">
              {index > 0 && (
                <button type="button" disabled={action.pending} onClick={() => setIndex(index - 1)} className={quiet}>
                  {copy.back}
                </button>
              )}
              <button type="button" disabled={action.pending} onClick={() => leaveStep(false)} className={quiet}>
                {copy.skip}
              </button>
            </div>
          </div>
          <div aria-hidden="true" className="mt-1.5 h-1.5 bg-primary/50">
            <div className="h-full bg-primary transition-[width] duration-300 ease-out" style={{ width: `${((index + 1) / steps.length) * 100}%` }} />
          </div>

          <form
            onSubmit={(event) => {
              event.preventDefault();
              if (step.ready && !action.pending) leaveStep(true);
            }}
          >
            <section key={step.id} aria-labelledby="setup-step" className="fm-fade-in mt-7 flex flex-col gap-4">
              <div className="mb-2">
                <h2 id="setup-step" ref={heading} tabIndex={-1} className="text-2xl leading-tight font-bold outline-none sm:text-3xl">
                  {step.title}
                </h2>
                <p className="text-base leading-snug text-text-secondary sm:text-xl sm:leading-snug">{step.description}</p>
              </div>
              {step.fields}
            </section>

            <button
              type="submit"
              aria-label={action.pending ? copy.saving : last ? copy.finish : copy.next}
              disabled={!step.ready || action.pending}
              className="mt-7 flex h-10 w-full items-center justify-center rounded-lg bg-btn text-white transition-colors hover:bg-btn-hover disabled:cursor-not-allowed disabled:opacity-50 sm:h-9"
            >
              {last ? <CheckIcon className="size-5" /> : <ArrowRightIcon className="size-5" />}
            </button>
          </form>

          {action.error && (
            <div className="mt-4">
              <InlineNotice>{action.error}</InlineNotice>
            </div>
          )}
        </main>
      </div>
    </UiCopyProvider>
  );
}
