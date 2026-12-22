"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { isEqual } from "@/lib/equal";

type GuardContextValue = {
  setDirty: (dirty: boolean) => void;
  highlighted: boolean;
  nudgeCount: number;
};

const UnsavedGuardContext = createContext<GuardContextValue | null>(null);

/**
 * Guards unsaved edits inside the guild shell:
 * - Leaving the page/tab (reload, close, external link) triggers the browser's built-in leave modal (`beforeunload`).
 * - Switching to another internal menu item blocks navigation, shakes the screen, and highlights the save popup.
 */
export function UnsavedGuardProvider({
  onBlocked,
  children,
}: {
  onBlocked: () => void;
  children: ReactNode;
}) {
  const dirtyRef = useRef(false);
  const blockedRef = useRef(onBlocked);
  const timerRef = useRef<number | null>(null);
  const [highlighted, setHighlighted] = useState(false);
  const [nudgeCount, setNudgeCount] = useState(0);

  useEffect(() => {
    blockedRef.current = onBlocked;
  }, [onBlocked]);

  const setDirty = useCallback((dirty: boolean) => {
    dirtyRef.current = dirty;
    if (!dirty) {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      setHighlighted(false);
    }
  }, []);

  useEffect(() => {
    function onBeforeUnload(event: BeforeUnloadEvent) {
      if (!dirtyRef.current) return;
      event.preventDefault();
      event.returnValue = "";
    }

    function onClick(event: MouseEvent) {
      if (!dirtyRef.current) return;
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const anchor = (event.target as Element | null)?.closest("a[href]");
      if (!anchor || anchor.getAttribute("target") === "_blank" || anchor.hasAttribute("download")) return;
      const href = anchor.getAttribute("href");
      if (!href || href.startsWith("#")) return;
      const target = new URL(href, window.location.href);
      // External links leave the site and trigger the browser's built-in beforeunload modal instead.
      if (target.origin !== window.location.origin) return;
      // Same-page hash anchors stay on the current form.
      if (target.pathname === window.location.pathname && target.search === window.location.search) return;

      event.preventDefault();
      event.stopPropagation();
      (anchor.closest("dialog") as HTMLDialogElement | null)?.close();
      blockedRef.current();
      setHighlighted(true);
      setNudgeCount((count) => count + 1);
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
      timerRef.current = window.setTimeout(() => {
        timerRef.current = null;
        setHighlighted(false);
      }, 750);
    }

    window.addEventListener("beforeunload", onBeforeUnload);
    document.addEventListener("click", onClick, true);
    return () => {
      window.removeEventListener("beforeunload", onBeforeUnload);
      document.removeEventListener("click", onClick, true);
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, []);

  const value = useMemo(() => ({ setDirty, highlighted, nudgeCount }), [setDirty, highlighted, nudgeCount]);
  return <UnsavedGuardContext.Provider value={value}>{children}</UnsavedGuardContext.Provider>;
}

/**
 * A form's draft against what is saved. When `initialValue` changes (the page was refreshed), an untouched draft
 * follows it and an edited one is kept. Pass `normalize` when values that mean the same thing (such as unordered ID
 * lists or trimmed text) should count as clean when reverted manually.
 */
export function useDirtyState<T>(initialValue: T, normalize?: (value: T) => unknown) {
  const same = (a: T, b: T) => (normalize ? isEqual(normalize(a), normalize(b)) : isEqual(a, b));
  const [state, setState] = useState({ source: initialValue, saved: initialValue, draft: initialValue });

  if (!same(state.source, initialValue)) {
    const untouched = same(state.draft, state.saved);
    setState({ source: initialValue, saved: initialValue, draft: untouched ? initialValue : state.draft });
  }

  return {
    draft: state.draft,
    setDraft: (next: T | ((draft: T) => T)) =>
      setState((current) => ({ ...current, draft: typeof next === "function" ? (next as (draft: T) => T)(current.draft) : next })),
    /** What the server has: diff the draft against this to send only what changed. */
    saved: state.saved,
    isDirty: !same(state.draft, state.saved),
    reset: () => setState((current) => ({ ...current, draft: current.saved })),
    /** Call after a successful save. Pass what was sent, so edits made while saving are kept. */
    markSaved: (next: T, sent?: T) =>
      setState((current) => ({
        ...current,
        saved: next,
        draft: sent === undefined || same(current.draft, sent) ? next : current.draft,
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
  const guard = useContext(UnsavedGuardContext);
  const barRef = useRef<HTMLDivElement>(null);
  const seenNudge = useRef(guard?.nudgeCount ?? 0);

  useEffect(() => {
    guard?.setDirty(dirty);
    return () => guard?.setDirty(false);
  }, [guard, dirty]);

  useEffect(() => {
    const count = guard?.nudgeCount ?? 0;
    if (count === seenNudge.current) return;
    seenNudge.current = count;
    const el = barRef.current;
    if (!el) return;
    el.classList.remove("fm-shake");
    void el.offsetWidth;
    el.classList.add("fm-shake");
  }, [guard?.nudgeCount]);

  const highlighted = dirty && !!guard?.highlighted;

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-4 z-30 flex justify-center px-3 md:pl-[var(--sidebar-width,0px)]">
      <div
        ref={barRef}
        aria-hidden={!dirty}
        inert={!dirty}
        data-highlighted={highlighted ? "true" : undefined}
        className={`relative flex w-full max-w-[40rem] items-center justify-between gap-4 rounded-xl border px-4 py-2.5 transition-[opacity,translate,scale,background-color,border-color,box-shadow] duration-200 ease-out sm:gap-6 ${
          highlighted
            ? "border-error bg-[#2a1518] ring-2 ring-error/45 shadow-[0_0_24px_rgba(248,113,113,0.35)]"
            : "border-white/10 bg-bar shadow-2xl"
        } ${
          dirty ? "pointer-events-auto translate-y-0 scale-100 opacity-100" : "pointer-events-none translate-y-4 scale-[0.98] opacity-0"
        }`}
      >
        <div className="min-w-0 text-[0.8125rem] font-semibold">
          <p>{copy.message}</p>
          {dirty && error && (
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
