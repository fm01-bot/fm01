"use client";

import { useEffect, type ReactNode } from "react";
import Image from "next/image";
import type { Dictionary } from "@/lib/i18n";
import type { DemoCommand } from "@/lib/guild-commands";
import type { Locale } from "@/lib/locales";

type Copy = Dictionary["guild"];

/** The details dialog for one command. Escape and the backdrop close it. */
export default function CommandDetails({
  command,
  prefix,
  lang,
  copy,
  avatarSrc,
  onClose,
}: {
  command: DemoCommand;
  prefix: string;
  lang: Locale;
  copy: Copy;
  avatarSrc: string;
  onClose: () => void;
}) {
  const index = lang === "hu" ? 1 : 0;
  const usage = prefix + command.name + command.args.map((arg) => (arg.required ? ` [${arg.name}]` : ` (${arg.name})`)).join("");
  const replyLines = command.reply[index].split("\n");
  const [replyFirst, ...replyFields] = replyLines;

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[rgb(5_5_6/0.72)] p-6 backdrop-blur-[4px]"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="cmd-modal-title"
        onClick={(event) => event.stopPropagation()}
        className="flex max-h-[calc(100vh-48px)] w-[min(720px,100%)] flex-col gap-6 overflow-y-auto rounded-2xl border border-field-border bg-bg p-8 text-text shadow-[0_24px_64px_rgb(0_0_0/0.6)]"
      >
        <div className="flex items-start gap-4">
          <div className="min-w-0 flex-1">
            <h2 id="cmd-modal-title" className="text-left text-[32px] leading-tight font-bold">
              {prefix}
              {command.name}
            </h2>
            <p className="mt-2 text-left text-xl leading-snug text-text/70">{command.desc[index]}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={copy.close}
            autoFocus
            className="-mt-1.5 -mr-2.5 flex size-11 shrink-0 items-center justify-center rounded-lg text-text/60 transition-all duration-200 hover:bg-fill hover:text-text"
          >
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" aria-hidden="true">
              <path d="M6 6l12 12M18 6 6 18" />
            </svg>
          </button>
        </div>

        <Section title={copy.usage}>
          <code className="block overflow-x-auto rounded-lg border border-field-border bg-field-fill px-4 py-3 font-mono text-lg whitespace-nowrap text-text">
            {usage}
          </code>
        </Section>

        <Section title={copy.arguments}>
          {command.args.length > 0 ? (
            <div className="flex flex-col overflow-hidden rounded-lg border border-field-border">
              {command.args.map((arg, position) => (
                <div
                  key={arg.name}
                  className={`flex flex-wrap items-baseline gap-x-3 gap-y-1 bg-field-fill px-4 py-3 ${position > 0 ? "border-t border-field-border" : ""}`}
                >
                  <code className="font-mono text-lg font-semibold text-text">{arg.name}</code>
                  <span className="text-[15px] text-primary">{arg.type[index]}</span>
                  <span className={`text-[15px] ${arg.required ? "text-[#ffb650]" : "text-text-muted"}`}>
                    {arg.required ? copy.required : copy.optional}
                  </span>
                  <span className="w-full text-lg leading-snug text-text/70">{arg.desc[index]}</span>
                  {arg.def && (
                    <span className="w-full text-base text-text/55">
                      {copy.defaultLabel}:{" "}
                      <code className="rounded bg-fill px-1.5 py-px font-mono text-[15px] text-text">{arg.def[index]}</code>
                    </span>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-lg text-text-secondary">{copy.noArgs}</p>
          )}
        </Section>

        <Section title={copy.dataLabel}>
          <dl className="grid grid-cols-3 gap-2">
            <DataItem label={copy.statusLabel} value={command.disabled ? copy.disabledStatus : copy.enabledStatus} />
            <DataItem label={copy.cooldownLabel} value={command.cooldown} />
            <DataItem label={copy.permissionShort} value={command.perm[index]} />
          </dl>
        </Section>

        {command.example && (
          <Section title={copy.example}>
            <div className="rounded-xl bg-[#2b2d31] p-3">
              <div className="flex gap-2.5">
                <Image src={avatarSrc} alt="" width={36} height={36} className="size-9 shrink-0 rounded-full object-cover" />
                <div className="min-w-0">
                  <div className="flex items-center gap-1 text-base">
                    <span className="font-semibold text-text">Adam</span>
                    <span className="ml-0.5 text-xs text-text-muted">{copy.exampleTime}</span>
                  </div>
                  <p className="text-base break-words">
                    <Mentions text={`${prefix}${command.name} ${command.example}`} />
                  </p>
                </div>
              </div>
              <div className="mt-3 flex gap-2.5">
                <span aria-hidden="true" className="flex size-9 shrink-0 items-center justify-center rounded-full bg-secondary text-xs font-bold text-on-fill">
                  fm
                </span>
                <div className="min-w-0">
                  <div className="flex items-center gap-1 text-base">
                    <span className="font-semibold text-text">fm01</span>
                    <span className="rounded bg-[#5865f2] px-1.5 text-xs leading-5 font-bold text-on-fill">✓ APP</span>
                    <span className="ml-0.5 text-xs text-text-muted">{copy.exampleTime}</span>
                  </div>
                  {command.plainReply ? (
                    <p className="text-base">{replyFirst}</p>
                  ) : (
                    <div className="mt-1 flex w-fit max-w-full flex-col gap-1 rounded-md border-l-[6px] border-primary bg-black/20 p-3">
                      <span className="font-bold">{command.title[index]}</span>
                      <span className="text-sm leading-snug font-light">
                        <Mentions text={replyFirst} />
                      </span>
                      {replyFields.map((line) => {
                        const split = line.indexOf(": ");
                        const name = split > 0 ? line.slice(0, split) : "";
                        const value = split > 0 ? line.slice(split + 2) : line;
                        return (
                          <span key={line} className="text-sm leading-snug">
                            {name && <b className="block font-semibold">{name}</b>}
                            <Mentions text={value} />
                          </span>
                        );
                      })}
                      <span className="text-xs text-text-muted">1234567891234 • {copy.exampleTime}</span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </Section>
        )}
      </div>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="text-base font-semibold tracking-wide text-text-secondary uppercase">{title}</h3>
      {children}
    </section>
  );
}

function DataItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-field-border bg-field-fill px-4 py-3">
      <dt className="text-[15px] text-text-secondary">{label}</dt>
      <dd className="mt-1 text-lg font-semibold">{value}</dd>
    </div>
  );
}

/** Highlights `@user` and `#channel` mentions in an example reply, as Discord does. */
function Mentions({ text }: { text: string }) {
  const parts = text.split(/([@#][\wÀ-ɏ-]+)/);
  return (
    <>
      {parts.map((part, index) =>
        /^[@#][\wÀ-ɏ-]+$/.test(part) ? (
          <span key={index} className="rounded-lg bg-primary/10 px-1 py-0.5 text-primary">
            {part}
          </span>
        ) : (
          <span key={index}>{part}</span>
        ),
      )}
    </>
  );
}
