"use client";

import { useState } from "react";
import { isEqual } from "@/lib/equal";

/**
 * A form's draft against what is saved. When `initialValue` changes (the page was refreshed), an untouched draft
 * follows it and an edited one is kept.
 */
export function useDirtyState<T>(initialValue: T) {
  const [state, setState] = useState({ source: initialValue, saved: initialValue, draft: initialValue });

  if (!isEqual(state.source, initialValue)) {
    const untouched = isEqual(state.draft, state.saved);
    setState({ source: initialValue, saved: initialValue, draft: untouched ? initialValue : state.draft });
  }

  return {
    draft: state.draft,
    setDraft: (next: T | ((draft: T) => T)) =>
      setState((current) => ({ ...current, draft: typeof next === "function" ? (next as (draft: T) => T)(current.draft) : next })),
    /** What the server has: diff the draft against this to send only what changed. */
    saved: state.saved,
    isDirty: !isEqual(state.draft, state.saved),
    reset: () => setState((current) => ({ ...current, draft: current.saved })),
    /** Call after a successful save. Pass what was sent, so edits made while saving are kept. */
    markSaved: (next: T, sent?: T) =>
      setState((current) => ({
        ...current,
        saved: next,
        draft: sent === undefined || isEqual(current.draft, sent) ? next : current.draft,
      })),
  };
}

export type UnsavedCopy = { message: string; reset: string; save: string; saving: string };

export function UnsavedChangesBar({
  dirty,
  saving,
  error,
  copy,
  onReset,
  onSave,
}: {
  dirty: boolean;
  saving?: boolean;
  error?: string | null;
  /** `dictionary.unsaved`. */
  copy: UnsavedCopy;
  onReset: () => void;
  onSave: () => void;
}) {
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-4 z-30 flex justify-center px-3 md:pl-[var(--sidebar-width,0px)]">
      <div
        aria-hidden={!dirty}
        inert={!dirty}
        className={`flex w-full max-w-[40rem] items-center justify-between gap-4 rounded-xl border border-white/10 bg-bar px-4 py-2.5 shadow-2xl transition-[opacity,translate,scale] duration-200 ease-out sm:gap-6 ${
          dirty ? "pointer-events-auto translate-y-0 scale-100 opacity-100" : "pointer-events-none translate-y-4 scale-[0.98] opacity-0"
        }`}
      >
        <div className="min-w-0 text-[0.8125rem] font-semibold">
          <p>{copy.message}</p>
          {error && (
            <p role="alert" className="font-normal text-error">
              {error}
            </p>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-3">
          <button type="button" onClick={onReset} disabled={saving} className="text-[0.8125rem] text-primary hover:underline disabled:opacity-50">
            {copy.reset}
          </button>
          <button
            type="button"
            onClick={onSave}
            disabled={saving}
            className="h-8 rounded-lg bg-save-green px-3.5 text-[0.8125rem] font-semibold text-white hover:bg-save-green-hover disabled:opacity-60"
          >
            {saving ? copy.saving : copy.save}
          </button>
        </div>
      </div>
    </div>
  );
}
