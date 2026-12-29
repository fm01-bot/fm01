"use client";

import { createContext, useContext, useId, type ReactNode } from "react";
import { AlertCircleIcon, CheckIcon } from "./Icons";

/** For screen readers: the navigation already shows the page's name. */
export function PageTitle({ children }: { children: ReactNode }) {
  return <h1 className="sr-only">{children}</h1>;
}

/** "3/5" beside a title. Hidden while there is nothing to count. */
export function Limit({ count, max }: { count: number; max: number }) {
  if (count === 0) return null;
  return <span className="ml-1.5 text-xs font-normal text-text-muted tabular-nums">{`${count}/${max}`}</span>;
}

type SectionProps = {
  /** The anchor the sidebar sub-navigation links to. */
  id?: string;
  title: ReactNode;
  description?: ReactNode;
  /** Right of the title, such as the section's master toggle. */
  action?: ReactNode;
  children?: ReactNode;
};

export function Section({ id, title, description, action, children }: SectionProps) {
  return (
    <section id={id} className="flex scroll-mt-20 flex-col gap-3">
      <div>
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">{title}</h2>
          {action}
        </div>
        {description && <p className="text-[0.8125rem] leading-snug text-text-secondary">{description}</p>}
      </div>
      {children}
    </section>
  );
}

export function SubSection({ title, description, action, children }: Omit<SectionProps, "id">) {
  return (
    <div className="flex flex-col gap-2.5">
      <div>
        <div className="flex items-center justify-between gap-3">
          <h3 className="text-sm font-semibold">{title}</h3>
          {action}
        </div>
        {description && <p className="text-xs text-text-secondary">{description}</p>}
      </div>
      {children}
    </div>
  );
}

type FieldIds = { id: string; labelId: string; describedBy?: string; invalid: boolean };
const FieldContext = createContext<FieldIds | null>(null);

/** The kit's controls read this, so a control inside a `Field` is labelled without passing ids. */
export const useField = () => useContext(FieldContext);

export function Field({ label, hint, error, children }: { label: ReactNode; hint?: ReactNode; error?: ReactNode; children: ReactNode }) {
  const id = useId();
  const note = error ?? hint;
  const noteId = note ? `${id}-note` : undefined;
  return (
    <FieldContext.Provider value={{ id, labelId: `${id}-label`, describedBy: noteId, invalid: !!error }}>
      <div className="flex min-w-0 flex-col gap-1.5">
        <label id={`${id}-label`} htmlFor={id} className="text-xs font-semibold text-text-nav">
          {label}
        </label>
        {children}
        {note && (
          <p id={noteId} className={`text-[0.6875rem] ${error ? "text-error" : "text-text-muted"}`}>
            {note}
          </p>
        )}
      </div>
    </FieldContext.Provider>
  );
}

export function Divider() {
  return <hr className="my-6 border-divider" />;
}

export function Card({ className = "", children }: { className?: string; children: ReactNode }) {
  return <div className={`flex flex-col gap-3 rounded-lg border border-field-border bg-field-fill p-3 ${className}`}>{children}</div>;
}

export function StatCard({ label, value }: { label: ReactNode; value: ReactNode }) {
  return (
    <div className="min-w-0 flex-1 rounded-lg border border-field-border bg-field-fill px-3 py-2.5">
      <div className="text-[0.6875rem] text-text-muted">{label}</div>
      <div className="truncate text-lg font-bold">{value}</div>
    </div>
  );
}

export function InlineNotice({ kind = "error", children }: { kind?: "error" | "success"; children: ReactNode }) {
  const Icon = kind === "error" ? AlertCircleIcon : CheckIcon;
  return (
    <p
      role={kind === "error" ? "alert" : "status"}
      className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-[0.8125rem] ${
        kind === "error" ? "border-error/40 bg-error/10 text-error" : "border-save-green/50 bg-save-green/15 text-text"
      }`}
    >
      <Icon />
      {children}
    </p>
  );
}
