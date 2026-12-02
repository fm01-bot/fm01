"use client";

import { useCallback, useState, type KeyboardEvent } from "react";
import Image from "next/image";
import CommandDetails from "@/components/guild/CommandDetails";
import { demoCommands, type DemoCommand } from "@/lib/guild-commands";
import type { Dictionary } from "@/lib/i18n";
import type { Locale } from "@/lib/locales";

type Copy = Dictionary["guild"];
type AccessKind = "role" | "locked" | "user" | "perm";
type Access = { id: string; kind: AccessKind };

export type ConfigurationPageProps = {
  copy: Copy;
  lang: Locale;
  /** The signed-in owner's avatar, shown on the example messages and as a user access entry. */
  avatarSrc: string;
};

/** The languages fm01 can respond in, from the design: native name, English name, Hungarian name. */
const LANGUAGES: { code: string; native: string; english: string; hungarian: string }[] = [
  { code: "en", native: "English", english: "English", hungarian: "Angol" },
  { code: "hu", native: "Magyar", english: "Hungarian", hungarian: "Magyar" },
  { code: "de", native: "Deutsch", english: "German", hungarian: "Német" },
  { code: "es", native: "Español", english: "Spanish", hungarian: "Spanyol" },
  { code: "fr", native: "Français", english: "French", hungarian: "Francia" },
  { code: "it", native: "Italiano", english: "Italian", hungarian: "Olasz" },
  { code: "pl", native: "Polski", english: "Polish", hungarian: "Lengyel" },
  { code: "ro", native: "Română", english: "Romanian", hungarian: "Román" },
  { code: "sk", native: "Slovenčina", english: "Slovak", hungarian: "Szlovák" },
  { code: "uk", native: "Українська", english: "Ukrainian", hungarian: "Ukrán" },
];

/** Commands the bot always runs, so they can't be switched off. */
const DISABLED_IDS = new Set(demoCommands.filter((command) => command.disabled).map((command) => command.id));

const iconFieldClass = "box-border flex w-full items-center gap-3 rounded-xl border border-field-border bg-field-fill p-[15px]";

/**
 * The configuration page (`/<guildId>/config`), from the design. It holds the design's interactive state (prefixes,
 * language, access, command selection and details). Nothing is saved yet: the API has no configuration endpoints.
 */
export default function ConfigurationPage({ copy, lang, avatarSrc }: ConfigurationPageProps) {
  const [prefixes, setPrefixes] = useState<string[]>(["?!"]);
  const [prefixDraft, setPrefixDraft] = useState("");
  const [language, setLanguage] = useState<string | null>(null);
  const [langOpen, setLangOpen] = useState(false);
  const [langQuery, setLangQuery] = useState("");
  const [access, setAccess] = useState<Access[]>([
    { id: "role", kind: "role" },
    { id: "admin", kind: "locked" },
    { id: "user", kind: "user" },
    { id: "perm", kind: "perm" },
  ]);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string[]>(["kick"]);
  const [details, setDetails] = useState<string | null>(null);

  const index = lang === "hu" ? 1 : 0;
  const labelFor: Record<AccessKind, string> = {
    role: copy.accessRole,
    locked: copy.accessLocked,
    user: copy.accessUser,
    perm: copy.accessPerm,
  };

  // Commands
  const needle = query.trim().toLowerCase();
  const inView = demoCommands.filter((command) => !needle || command.name.toLowerCase().includes(needle) || command.id.includes(needle));
  const selectable = inView.filter((command) => !DISABLED_IDS.has(command.id)).map((command) => command.id);
  const allInViewSelected = selectable.length > 0 && selectable.every((id) => selected.includes(id));
  const toggleCommand = useCallback((id: string) => {
    if (DISABLED_IDS.has(id)) return;
    setSelected((current) => (current.includes(id) ? current.filter((x) => x !== id) : [...current, id]));
  }, []);
  const toggleAll = () => {
    setSelected((current) =>
      allInViewSelected ? current.filter((id) => !selectable.includes(id)) : Array.from(new Set([...current, ...selectable])),
    );
  };
  const selectAllLabel = needle
    ? allInViewSelected
      ? copy.deselectAllView
      : copy.selectAllView
    : allInViewSelected
      ? copy.deselectAll
      : copy.selectAll;

  const detailCommand: DemoCommand | undefined = details ? demoCommands.find((command) => command.id === details) : undefined;

  // Prefixes
  const addPrefix = (event: KeyboardEvent<HTMLInputElement>) => {
    const value = prefixDraft.trim();
    if (event.key === "Enter" && value && !prefixes.includes(value)) {
      setPrefixes((current) => [...current, value]);
      setPrefixDraft("");
    }
  };

  // Languages
  const langNeedle = langQuery.trim().toLowerCase();
  const langList = LANGUAGES.filter((item) => {
    if (!langNeedle) return true;
    return [item.native, item.english, item.hungarian].some((name) => name.toLowerCase().includes(langNeedle));
  });
  const currentLanguage = LANGUAGES.find((item) => item.code === language);
  const subtitleOf = (item: (typeof LANGUAGES)[number]) => (index === 1 ? item.hungarian : item.english);

  return (
    <>
      <h1 className="mb-10 text-4xl leading-tight font-bold">{copy.title}</h1>

      <div className="flex flex-col flex-wrap content-start gap-x-8 gap-y-10 max-[1100px]:flex-nowrap">
        <section aria-labelledby="sec-prefix" className="w-[min(580px,100%)]">
          <h2 id="sec-prefix" className="text-2xl leading-tight font-semibold">
            {copy.prefix}
          </h2>
          <p className="mt-0.5 mb-2 text-xl leading-tight text-text-muted">{copy.prefixDesc}</p>
          <div className={`${iconFieldClass} min-h-[72px] flex-wrap gap-2`}>
            {prefixes.map((value) => (
              <span key={value} className="inline-flex h-10 items-center gap-1.5 rounded-lg bg-fill pr-2 pl-2.5 text-xl font-bold">
                {value}
                <button
                  type="button"
                  onClick={() => setPrefixes((current) => current.filter((p) => p !== value))}
                  aria-label={copy.removeValue.replace("{value}", value)}
                  className="flex p-0.5 text-text-muted hover:text-text"
                >
                  <XIcon size={20} strokeWidth={3} />
                </button>
              </span>
            ))}
            <label htmlFor="prefix-input" className="sr-only">
              {copy.prefix}
            </label>
            <input
              id="prefix-input"
              type="text"
              maxLength={5}
              value={prefixDraft}
              onChange={(event) => setPrefixDraft(event.target.value)}
              onKeyDown={addPrefix}
              placeholder={copy.prefixPh}
              className="h-10 min-w-0 flex-[1_1_160px] bg-transparent text-xl text-text outline-none placeholder:text-text-muted"
            />
          </div>
        </section>

        <section aria-labelledby="sec-lang" className="w-[min(580px,100%)]">
          <h2 id="sec-lang" className="text-2xl leading-tight font-semibold">
            {copy.language}
          </h2>
          <p className="mt-0.5 mb-2 text-xl leading-tight text-text-muted">{copy.languageDesc}</p>
          <div className="relative">
            {currentLanguage ? (
              <div className="flex h-[72px] items-center gap-2 rounded-xl border border-field-border bg-field-fill pr-[7px] pl-[15px] text-xl">
                <button
                  type="button"
                  aria-haspopup="listbox"
                  aria-expanded={langOpen}
                  onClick={() => setLangOpen((open) => !open)}
                  className="flex h-full min-w-0 flex-1 items-baseline gap-2.5 bg-transparent text-left"
                >
                  <span>{currentLanguage.native}</span>
                  {subtitleOf(currentLanguage) !== currentLanguage.native && (
                    <span className="text-base text-text-muted">{subtitleOf(currentLanguage)}</span>
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => setLanguage(null)}
                  aria-label={copy.resetLanguage}
                  className="flex rounded-lg p-2 text-text-muted transition-all duration-200 hover:bg-fill hover:text-text"
                >
                  <XIcon size={24} strokeWidth={2.6} />
                </button>
                <button
                  type="button"
                  onClick={() => setLangOpen((open) => !open)}
                  aria-label={copy.openLanguages}
                  aria-haspopup="listbox"
                  aria-expanded={langOpen}
                  className="flex rounded-lg p-2 text-text-muted transition-all duration-200 hover:bg-fill hover:text-text"
                >
                  <ChevronIcon open={langOpen} />
                </button>
              </div>
            ) : (
              <button
                type="button"
                aria-haspopup="listbox"
                aria-expanded={langOpen}
                onClick={() => setLangOpen((open) => !open)}
                className="flex h-[72px] w-full items-center gap-3 rounded-xl border border-field-border bg-field-fill px-[15px] text-left text-xl text-text-muted"
              >
                <span className="flex-1">{copy.languagePh}</span>
                <ChevronIcon open={langOpen} />
              </button>
            )}

            {langOpen && (
              <div className="absolute inset-x-0 top-[calc(100%+8px)] z-20 box-border rounded-xl border border-[rgb(248_250_252/0.12)] bg-[#232425] p-2 shadow-[0_16px_40px_rgb(0_0_0/0.55)]">
                <div className="relative mb-1.5">
                  <label htmlFor="lang-search" className="sr-only">
                    {copy.searchLanguages}
                  </label>
                  <input
                    id="lang-search"
                    type="search"
                    value={langQuery}
                    onChange={(event) => setLangQuery(event.target.value)}
                    placeholder={copy.searchLanguages}
                    className="h-12 w-full rounded-lg bg-fill py-0 pr-12 pl-3.5 text-lg text-text placeholder:text-text-muted"
                  />
                </div>
                <ul role="listbox" aria-label={copy.language} className="max-h-[280px] overflow-y-auto">
                  {langList.map((item) => {
                    const selectedItem = item.code === language;
                    return (
                      <li key={item.code} role="option" aria-selected={selectedItem}>
                        <button
                          type="button"
                          onClick={() => {
                            setLanguage(item.code);
                            setLangOpen(false);
                            setLangQuery("");
                          }}
                          className={`flex min-h-12 w-full items-center gap-2.5 rounded-lg px-3.5 py-2.5 text-left text-xl text-text hover:bg-fill ${selectedItem ? "bg-primary/10" : ""}`}
                        >
                          <span>{item.native}</span>
                          <span className="flex-1 text-base text-text-muted">{subtitleOf(item) !== item.native ? subtitleOf(item) : ""}</span>
                          {selectedItem && (
                            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#6094eb" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                              <path d="m5 12.5 4.5 4.5L19 7.5" />
                            </svg>
                          )}
                        </button>
                      </li>
                    );
                  })}
                </ul>
                {langList.length === 0 && <p className="mx-3.5 my-2 text-lg text-text-secondary">{copy.noLanguages}</p>}
              </div>
            )}
          </div>
        </section>

        <section aria-labelledby="sec-access" className="w-[min(580px,100%)]">
          <h2 id="sec-access" className="text-2xl leading-tight font-semibold">
            {copy.access}
          </h2>
          <p className="mt-0.5 mb-2 text-xl leading-tight text-text-muted">{copy.accessDesc}</p>
          <div className={`${iconFieldClass} items-start`}>
            <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
              {access.map((entry) => {
                const isRole = entry.kind === "role";
                const isUser = entry.kind === "user";
                const removable = entry.kind !== "locked";
                return (
                  <span
                    key={entry.id}
                    className="inline-flex h-10 items-center gap-1.5 rounded-lg px-2 text-xl"
                    style={{
                      background: isRole ? "var(--color-role-sample-fill)" : "var(--color-fill)",
                      color: isRole ? "var(--color-role-sample)" : entry.kind === "locked" ? "var(--color-text-muted)" : "var(--color-text)",
                    }}
                  >
                    {isRole && <span aria-hidden="true" className="size-4 rounded-full bg-role-sample" />}
                    {isUser && <Image src={avatarSrc} alt="" width={24} height={24} className="size-6 rounded-full object-cover" />}
                    {labelFor[entry.kind]}
                    {removable && (
                      <button
                        type="button"
                        onClick={() => setAccess((current) => current.filter((x) => x.id !== entry.id))}
                        aria-label={copy.removeValue.replace("{value}", labelFor[entry.kind])}
                        className="flex p-0.5 opacity-80 hover:opacity-100"
                      >
                        <XIcon size={20} strokeWidth={3} />
                      </button>
                    )}
                  </span>
                );
              })}
              <label htmlFor="access-input" className="sr-only">
                {copy.access}
              </label>
              <input
                id="access-input"
                type="text"
                placeholder={copy.accessPh}
                className="h-10 min-w-0 flex-[1_1_100%] bg-transparent text-xl text-text outline-none placeholder:text-text-muted"
              />
            </div>
            <button
              type="button"
              onClick={() => setAccess([{ id: "admin", kind: "locked" }, { id: "perm", kind: "perm" }])}
              aria-label={copy.resetAccess}
              title={copy.resetAccess}
              className="flex shrink-0 self-center rounded-lg p-2 text-text-muted transition-all duration-200 hover:bg-fill hover:text-text"
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                <path d="M24 12C24 13.625 23.6823 15.1771 23.0469 16.6562C22.4115 18.1354 21.5573 19.4115 20.4844 20.4844C19.4115 21.5573 18.1354 22.4115 16.6562 23.0469C15.1771 23.6823 13.625 24 12 24C10.2083 24 8.50521 23.6224 6.89062 22.8672C5.27604 22.112 3.90104 21.0469 2.76562 19.6719C2.69271 19.5677 2.65885 19.4505 2.66406 19.3203C2.66927 19.1901 2.71354 19.0833 2.79688 19L4.9375 16.8438C5.04167 16.75 5.17188 16.7031 5.32812 16.7031C5.49479 16.724 5.61458 16.7865 5.6875 16.8906C6.44792 17.8802 7.38021 18.6458 8.48438 19.1875C9.58854 19.7292 10.7604 20 12 20C13.0833 20 14.1172 19.7891 15.1016 19.3672C16.0859 18.9453 16.9375 18.375 17.6562 17.6562C18.375 16.9375 18.9453 16.0859 19.3672 15.1016C19.7891 14.1172 20 13.0833 20 12C20 10.9167 19.7891 9.88281 19.3672 8.89844C18.9453 7.91406 18.375 7.0625 17.6562 6.34375C16.9375 5.625 16.0859 5.05469 15.1016 4.63281C14.1172 4.21094 13.0833 4 12 4C10.9792 4 10 4.1849 9.0625 4.55469C8.125 4.92448 7.29167 5.45312 6.5625 6.14062L8.70312 8.29688C9.02604 8.60938 9.09896 8.96875 8.92188 9.375C8.74479 9.79167 8.4375 10 8 10H1C0.729167 10 0.494792 9.90104 0.296875 9.70312C0.0989583 9.50521 0 9.27083 0 9V2C0 1.5625 0.208333 1.25521 0.625 1.07812C1.03125 0.901042 1.39062 0.973958 1.70312 1.29688L3.73438 3.3125C4.84896 2.26042 6.1224 1.44531 7.55469 0.867188C8.98698 0.289062 10.4688 0 12 0C13.625 0 15.1771 0.317708 16.6562 0.953125C18.1354 1.58854 19.4115 2.44271 20.4844 3.51562C21.5573 4.58854 22.4115 5.86458 23.0469 7.34375C23.6823 8.82292 24 10.375 24 12Z" />
              </svg>
            </button>
          </div>
        </section>

        <section aria-labelledby="sec-cmds" className="w-[min(580px,100%)]">
          <h2 id="sec-cmds" className="text-2xl leading-tight font-semibold">
            {copy.commands}
          </h2>
          <p className="mt-0.5 mb-2 text-xl leading-tight text-text-muted">{copy.commandsDesc}</p>
          <div className="mb-2 flex min-h-10 items-center gap-2.5">
            <button
              type="button"
              onClick={toggleAll}
              className="h-10 rounded-lg bg-secondary px-4 text-xl font-bold text-on-fill transition-colors hover:bg-secondary/90"
            >
              {selectAllLabel}
            </button>
            {selected.length > 0 && (
              <span className="inline-flex items-center gap-1 text-base text-text-secondary">
                {copy.selected.replace("{count}", String(selected.length))}
                <button
                  type="button"
                  onClick={() => setSelected([])}
                  aria-label={copy.clearSelection}
                  className="flex p-1.5 text-text-secondary hover:text-text"
                >
                  <XIcon size={16} strokeWidth={3} />
                </button>
              </span>
            )}
            <span className="flex-1" />
            <button type="button" aria-label={copy.bulkCooldown} className="flex rounded-lg p-1.5 text-text-muted hover:bg-fill hover:text-text">
              <svg width="20" height="20" viewBox="0 0 22 22" fill="currentColor" aria-hidden="true">
                <path d="M17.4442 6.77425L18.7458 5.47258C18.3333 5.00508 17.9208 4.58341 17.4533 4.18008L16.1517 5.50008C14.7308 4.34508 12.9433 3.66675 11 3.66675C8.81196 3.66675 6.71354 4.53594 5.16637 6.08312C3.61919 7.63029 2.75 9.72871 2.75 11.9167C2.75 14.1048 3.61919 16.2032 5.16637 17.7504C6.71354 19.2976 8.81196 20.1667 11 20.1667C15.5833 20.1667 19.25 16.4726 19.25 11.9167C19.25 9.97342 18.5717 8.18591 17.4442 6.77425ZM11.9167 12.8334H10.0833V6.41675H11.9167V12.8334ZM13.75 0.916748H8.25V2.75008H13.75V0.916748Z" />
              </svg>
            </button>
            <button type="button" aria-label={copy.bulkPermissions} className="flex rounded-lg p-1.5 text-text-muted hover:bg-fill hover:text-text">
              <svg width="20" height="20" viewBox="30 0 22 22" fill="currentColor" aria-hidden="true">
                <path d="M35.5 20.1667C34.9958 20.1667 34.5643 19.9874 34.2056 19.6287C33.8469 19.2699 33.6672 18.8382 33.6666 18.3334V9.16675C33.6666 8.66258 33.8463 8.23114 34.2056 7.87242C34.565 7.51369 34.9964 7.33403 35.5 7.33342H36.4166V5.50008C36.4166 4.23203 36.8637 3.15128 37.7577 2.25783C38.6518 1.36439 39.7325 0.91736 41 0.916749C42.2674 0.916138 43.3485 1.36317 44.2431 2.25783C45.1378 3.1525 45.5845 4.23325 45.5833 5.50008V7.33342H46.5C47.0041 7.33342 47.4359 7.51308 47.7952 7.87242C48.1545 8.23175 48.3339 8.66319 48.3333 9.16675V18.3334C48.3333 18.8376 48.1539 19.2693 47.7952 19.6287C47.4365 19.988 47.0047 20.1674 46.5 20.1667H35.5ZM42.2952 15.0453C42.6539 14.686 42.8333 14.2542 42.8333 13.7501C42.8333 13.2459 42.6539 12.8145 42.2952 12.4557C41.9365 12.097 41.5047 11.9174 41 11.9167C40.4952 11.9161 40.0637 12.0958 39.7056 12.4557C39.3475 12.8157 39.1678 13.2471 39.1666 13.7501C39.1654 14.253 39.3451 14.6848 39.7056 15.0453C40.0662 15.4059 40.4976 15.5852 41 15.5834C41.5023 15.5816 41.934 15.4022 42.2952 15.0453ZM38.25 7.33342H43.75V5.50008C43.75 4.73619 43.4826 4.08689 42.9479 3.55217C42.4132 3.01744 41.7638 2.75008 41 2.75008C40.2361 2.75008 39.5868 3.01744 39.052 3.55217C38.5173 4.08689 38.25 4.73619 38.25 5.50008V7.33342Z" />
              </svg>
            </button>
          </div>

          <div className="flex flex-col gap-1 rounded-lg border border-field-border bg-field-fill p-[15px]">
            <div className="relative mb-2">
              <label htmlFor="cmd-search" className="sr-only">
                {copy.search}
              </label>
              <input
                id="cmd-search"
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder={copy.search}
                className="h-14 w-full rounded-lg bg-fill py-0 pr-14 pl-4 text-xl text-text placeholder:text-text-muted"
              />
              <SearchIcon />
            </div>
            <div className="cmd-scroll -mr-2 flex max-h-[318px] flex-col gap-1 overflow-y-auto overscroll-contain pr-2" tabIndex={0} aria-label={copy.commands}>
              {inView.map((command) => {
                const disabled = DISABLED_IDS.has(command.id);
                const checked = !disabled && selected.includes(command.id);
                return (
                  <div
                    key={command.id}
                    onClick={(event) => {
                      const target = event.target as HTMLElement;
                      if (target.closest("button, input, label, a")) return;
                      toggleCommand(command.id);
                    }}
                    className={`-mx-2 flex min-h-[49px] items-center gap-2 rounded-lg px-2 transition-colors duration-150 hover:bg-[rgb(248_250_252/0.04)] ${disabled ? "cursor-not-allowed" : "cursor-pointer"}`}
                  >
                    <input
                      id={`cmd-${command.id}`}
                      type="checkbox"
                      checked={checked}
                      disabled={disabled}
                      onChange={() => toggleCommand(command.id)}
                      className="cmd-check m-0 size-6 shrink-0"
                    />
                    <label
                      htmlFor={`cmd-${command.id}`}
                      className={`min-w-0 flex-[0_1_auto] py-1 text-xl font-semibold ${disabled ? "text-text-muted" : "text-text"}`}
                    >
                      {command.name}
                    </label>
                    <button
                      type="button"
                      onClick={() => setDetails(command.id)}
                      aria-label={`${copy.about} ${command.name}`}
                      aria-haspopup="dialog"
                      className="info-btn -ml-0.5 flex size-[30px] items-center justify-center rounded-full text-text-muted hover:bg-fill hover:text-text"
                    >
                      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
                        <circle cx="12" cy="12" r="9.5" />
                        <path d="M12 11v5.5" />
                        <path d="M12 7.6h.01" strokeWidth="3" />
                      </svg>
                    </button>
                    <span className="flex-1" />
                    <div className={`flex items-center gap-0.5 ${disabled ? "opacity-35" : ""}`}>
                      <button type="button" aria-label={`${copy.response}: ${command.name}`} className="flex rounded-md p-1 text-text-muted hover:bg-fill hover:text-text">
                        <svg width="19" height="19" viewBox="0 0 21 21" fill="currentColor" aria-hidden="true">
                          <path d="M16.8 0H4.2C1.876 0 0 1.876 0 4.2V11.2C0 13.524 1.876 15.4 4.2 15.4V21L9.8 15.4H16.8C19.124 15.4 21 13.524 21 11.2V4.2C21 1.876 19.124 0 16.8 0Z" />
                        </svg>
                      </button>
                      <button type="button" aria-label={`${copy.cooldown}: ${command.name}`} className="flex rounded-md p-1 text-text-muted hover:bg-fill hover:text-text">
                        <svg width="20" height="20" viewBox="0 0 22 22" fill="currentColor" aria-hidden="true">
                          <path d="M17.4442 6.77425L18.7458 5.47258C18.3333 5.00508 17.9208 4.58341 17.4533 4.18008L16.1517 5.50008C14.7308 4.34508 12.9433 3.66675 11 3.66675C8.81196 3.66675 6.71354 4.53594 5.16637 6.08312C3.61919 7.63029 2.75 9.72871 2.75 11.9167C2.75 14.1048 3.61919 16.2032 5.16637 17.7504C6.71354 19.2976 8.81196 20.1667 11 20.1667C15.5833 20.1667 19.25 16.4726 19.25 11.9167C19.25 9.97342 18.5717 8.18591 17.4442 6.77425ZM11.9167 12.8334H10.0833V6.41675H11.9167V12.8334ZM13.75 0.916748H8.25V2.75008H13.75V0.916748Z" />
                        </svg>
                      </button>
                      <button type="button" aria-label={`${copy.permissions}: ${command.name}`} className="flex rounded-md p-1 text-text-muted hover:bg-fill hover:text-text">
                        <svg width="20" height="20" viewBox="30 0 22 22" fill="currentColor" aria-hidden="true">
                          <path d="M35.5 20.1667C34.9958 20.1667 34.5643 19.9874 34.2056 19.6287C33.8469 19.2699 33.6672 18.8382 33.6666 18.3334V9.16675C33.6666 8.66258 33.8463 8.23114 34.2056 7.87242C34.565 7.51369 34.9964 7.33403 35.5 7.33342H36.4166V5.50008C36.4166 4.23203 36.8637 3.15128 37.7577 2.25783C38.6518 1.36439 39.7325 0.91736 41 0.916749C42.2674 0.916138 43.3485 1.36317 44.2431 2.25783C45.1378 3.1525 45.5845 4.23325 45.5833 5.50008V7.33342H46.5C47.0041 7.33342 47.4359 7.51308 47.7952 7.87242C48.1545 8.23175 48.3339 8.66319 48.3333 9.16675V18.3334C48.3333 18.8376 48.1539 19.2693 47.7952 19.6287C47.4365 19.988 47.0047 20.1674 46.5 20.1667H35.5ZM42.2952 15.0453C42.6539 14.686 42.8333 14.2542 42.8333 13.7501C42.8333 13.2459 42.6539 12.8145 42.2952 12.4557C41.9365 12.097 41.5047 11.9174 41 11.9167C40.4952 11.9161 40.0637 12.0958 39.7056 12.4557C39.3475 12.8157 39.1678 13.2471 39.1666 13.7501C39.1654 14.253 39.3451 14.6848 39.7056 15.0453C40.0662 15.4059 40.4976 15.5852 41 15.5834C41.5023 15.5816 41.934 15.4022 42.2952 15.0453ZM38.25 7.33342H43.75V5.50008C43.75 4.73619 43.4826 4.08689 42.9479 3.55217C42.4132 3.01744 41.7638 2.75008 41 2.75008C40.2361 2.75008 39.5868 3.01744 39.052 3.55217C38.5173 4.08689 38.25 4.73619 38.25 5.50008V7.33342Z" />
                        </svg>
                      </button>
                    </div>
                  </div>
                );
              })}
              {inView.length === 0 && <p className="my-2 text-lg text-text-secondary">{copy.noResults}</p>}
            </div>
          </div>
        </section>
      </div>

      {detailCommand && (
        <CommandDetails
          command={detailCommand}
          prefix={prefixes[0] ?? "?!"}
          lang={lang}
          copy={copy}
          avatarSrc={avatarSrc}
          onClose={() => setDetails(null)}
        />
      )}
    </>
  );
}

function XIcon({ size, strokeWidth }: { size: number; strokeWidth: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" aria-hidden="true">
      <path d="M6 6l12 12M18 6 6 18" />
    </svg>
  );
}

function ChevronIcon({ open }: { open: boolean }) {
  return (
    <svg
      width="28"
      height="28"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.4"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={`transition-transform duration-200 ${open ? "rotate-180" : ""}`}
    >
      <path d="m5 9 7 7 7-7" />
    </svg>
  );
}

function SearchIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" className="pointer-events-none absolute top-[18px] right-[18px] text-text/50" aria-hidden="true">
      <path fillRule="evenodd" d="M10.287 3.429a6.857 6.857 0 1 0 0 13.714 6.857 6.857 0 0 0 0-13.714zM1.5 10.286a8.786 8.786 0 1 1 15.6 5.5l5.2 5.2a1.2 1.2 0 0 1-1.7 1.7l-5.2-5.2a8.786 8.786 0 0 1-13.9-6.2z" />
    </svg>
  );
}
