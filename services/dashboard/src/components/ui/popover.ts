"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState, type FocusEvent, type KeyboardEvent } from "react";

/**
 * A dropdown that closes when focus leaves it, and the keyboard model of its listbox: arrows move, Enter picks,
 * Escape closes. Focus stays on the trigger or the search input, which names the active option.
 */
export function useListbox(count: number, pick: (index: number) => void) {
  const [open, setOpenState] = useState(false);
  const [active, setActive] = useState(0);
  const rootRef = useRef<HTMLDivElement>(null);
  const listId = useId();

  function setOpen(next: boolean) {
    setOpenState(next);
    if (next) setActive(0);
  }

  // Next.js hides pages instead of unmounting them; a dropdown shouldn't still be open on the way back.
  useLayoutEffect(() => () => setOpenState(false), []);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: PointerEvent) {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) setOpenState(false);
    }
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  const current = Math.min(active, Math.max(count - 1, 0));
  const optionId = (index: number) => `${listId}-${index}`;

  function onKeyDown(event: KeyboardEvent) {
    if (!open) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        setOpen(true);
      }
      return;
    }
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      setOpen(false);
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!count) return;
      const next = (current + (event.key === "ArrowDown" ? 1 : -1) + count) % count;
      setActive(next);
      document.getElementById(optionId(next))?.scrollIntoView({ block: "nearest" });
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (count) pick(current);
    }
  }

  function onBlur(event: FocusEvent) {
    // Only close when focus moves to another element; outside pointerdown handles taps on non-focusable targets and touch blur.
    if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) setOpenState(false);
  }

  return {
    open,
    setOpen,
    active: current,
    setActive,
    listId,
    optionId,
    onKeyDown,
    rootProps: { ref: rootRef, onBlur },
    activeId: open && count ? optionId(current) : undefined,
  };
}
