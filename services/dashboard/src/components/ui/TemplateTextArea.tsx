"use client";

import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type FocusEvent,
  type KeyboardEvent,
  type TextareaHTMLAttributes,
} from "react";
import {
  applyPlaceholder,
  filterPlaceholders,
  findActivePlaceholder,
  handleBracketKey,
  type TextEdit,
} from "@/lib/template-autocomplete";
import { fieldBox } from "./Controls";
import { useField } from "./Field";

type TemplateTextAreaProps = Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "onChange" | "value"> & {
  value: string;
  onChange: (value: string) => void;
  /** The tokens the bot fills in, with what each one becomes. */
  placeholders: Record<string, string>;
  /** Takes no line breaks. */
  singleLine?: boolean;
};

const MIRROR_PROPS = [
  "boxSizing",
  "direction",
  "fontFamily",
  "fontSize",
  "fontStretch",
  "fontStyle",
  "fontVariant",
  "fontWeight",
  "letterSpacing",
  "lineHeight",
  "overflowWrap",
  "paddingBottom",
  "paddingLeft",
  "paddingRight",
  "paddingTop",
  "borderBottomWidth",
  "borderLeftWidth",
  "borderRightWidth",
  "borderTopWidth",
  "tabSize",
  "textAlign",
  "textIndent",
  "textTransform",
  "wordBreak",
  "wordSpacing",
] as const;

function measureCaretOffset(textarea: HTMLTextAreaElement, value: string, index: number): { top: number; left: number } {
  const computed = getComputedStyle(textarea);
  const mirror = document.createElement("div");
  mirror.style.position = "fixed";
  mirror.style.top = "0";
  mirror.style.left = "0";
  mirror.style.visibility = "hidden";
  mirror.style.pointerEvents = "none";
  mirror.style.whiteSpace = "pre-wrap";
  for (const prop of MIRROR_PROPS) {
    mirror.style[prop] = computed[prop];
  }
  const borderLeft = Number.parseFloat(computed.borderLeftWidth) || 0;
  const borderRight = Number.parseFloat(computed.borderRightWidth) || 0;
  const borderTop = Number.parseFloat(computed.borderTopWidth) || 0;
  mirror.style.boxSizing = "border-box";
  mirror.style.width = `${textarea.clientWidth + borderLeft + borderRight}px`;

  mirror.textContent = value.slice(0, index);
  const marker = document.createElement("span");
  marker.textContent = value[index] ?? "\u200b";
  mirror.appendChild(marker);
  document.body.appendChild(mirror);

  const lineHeight = Number.parseFloat(computed.lineHeight);
  const rowHeight = Number.isFinite(lineHeight) ? lineHeight : marker.offsetHeight;
  const left = marker.offsetLeft + borderLeft - textarea.scrollLeft;
  const top = marker.offsetTop + borderTop + rowHeight - textarea.scrollTop + 4;
  mirror.remove();
  return { top, left };
}

/** Message template input with `{}` auto-close and a caret-anchored placeholder picker. */
export function TemplateTextArea({
  value,
  onChange,
  placeholders,
  singleLine = false,
  id,
  className = "",
  onKeyDown,
  onSelect,
  onClick,
  onKeyUp,
  onBlur,
  ...props
}: TemplateTextAreaProps) {
  const tokens = Object.entries(placeholders).map(([token, description]) => ({ token, description }));
  const field = useField();
  const listId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const popupRef = useRef<HTMLUListElement>(null);
  const pendingSelectionRef = useRef<{ start: number; end: number; value: string } | null>(null);

  const [cursor, setCursor] = useState<number | null>(null);
  const [dismissedAt, setDismissedAt] = useState<number | null>(null);
  const [active, setActive] = useState(0);
  const [coords, setCoords] = useState({ top: 0, left: 0 });

  const activePlaceholder = cursor === null ? null : findActivePlaceholder(value, cursor);
  const openIndex = activePlaceholder?.openIndex ?? null;
  const suggestions =
    activePlaceholder && !props.readOnly && !props.disabled
      ? filterPlaceholders(tokens, activePlaceholder.query).filter(
          ({ token }) => applyPlaceholder(value, activePlaceholder, token).value.length <= (props.maxLength ?? Infinity),
        )
      : [];
  const dismissed = openIndex !== null && dismissedAt === openIndex;
  const open = activePlaceholder !== null && !dismissed && suggestions.length > 0;
  const currentIndex = Math.min(active, Math.max(suggestions.length - 1, 0));
  const optionId = (index: number) => `${listId}-${index}`;

  useLayoutEffect(() => {
    const pending = pendingSelectionRef.current;
    const el = textareaRef.current;
    if (!pending || !el) return;
    if (el.value === pending.value) {
      el.setSelectionRange(pending.start, pending.end);
    }
    pendingSelectionRef.current = null;
  }, [value]);

  // Next.js hides pages instead of unmounting them; close the popup on leave.
  useLayoutEffect(() => () => setCursor(null), []);

  useLayoutEffect(() => {
    if (!open || openIndex === null) return;
    const textarea = textareaRef.current;
    const wrapper = rootRef.current;
    const popup = popupRef.current;
    if (!textarea || !wrapper || !popup) return;
    const { top, left } = measureCaretOffset(textarea, value, openIndex);
    const maxLeft = Math.max(0, wrapper.clientWidth - popup.offsetWidth);
    const nextLeft = Math.min(Math.max(0, left), maxLeft);
    setCoords((prev) => (prev.top === top && prev.left === nextLeft ? prev : { top, left: nextLeft }));
  }, [open, openIndex, value, suggestions.length]);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: PointerEvent) {
      if (rootRef.current && event.target instanceof Node && !rootRef.current.contains(event.target)) {
        setCursor(null);
      }
    }
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  function commitEdit(el: HTMLTextAreaElement, edit: TextEdit) {
    setDismissedAt(null);
    setActive(0);
    setCursor(edit.cursorStart === edit.cursorEnd ? edit.cursorStart : null);
    if (edit.value === value) {
      el.setSelectionRange(edit.cursorStart, edit.cursorEnd);
      return;
    }
    pendingSelectionRef.current = { start: edit.cursorStart, end: edit.cursorEnd, value: edit.value };
    onChange(edit.value);
  }

  function syncCaret(el: HTMLTextAreaElement) {
    if (el.selectionStart !== el.selectionEnd) {
      setCursor(null);
      setDismissedAt(null);
      return;
    }
    const nextCursor = el.selectionStart;
    const nextActive = findActivePlaceholder(el.value, nextCursor);
    if (nextActive?.openIndex !== dismissedAt) setDismissedAt(null);
    if (nextActive?.openIndex !== openIndex) setActive(0);
    setCursor(nextCursor);
  }

  function pick(token: string) {
    const el = textareaRef.current;
    if (!el || !activePlaceholder) return;
    commitEdit(el, applyPlaceholder(value, activePlaceholder, token));
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.nativeEvent.isComposing) return;

    const noMod = !event.ctrlKey && !event.metaKey && !event.altKey;
    if (open && noMod) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const next = (currentIndex + (event.key === "ArrowDown" ? 1 : -1) + suggestions.length) % suggestions.length;
        setActive(next);
        document.getElementById(optionId(next))?.scrollIntoView({ block: "nearest" });
        return;
      }
      if ((event.key === "Enter" || event.key === "Tab") && !event.shiftKey) {
        const chosen = suggestions[currentIndex];
        if (chosen) {
          event.preventDefault();
          pick(chosen.token);
          return;
        }
      }
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        setDismissedAt(activePlaceholder.openIndex);
        return;
      }
    }

    onKeyDown?.(event);
    if (singleLine && event.key === "Enter") event.preventDefault();
    if (event.defaultPrevented) return;

    const allowBracketKey =
      event.key === "{" || event.key === "}"
        ? !event.metaKey && !(event.ctrlKey && !event.altKey)
        : noMod;
    if (allowBracketKey && !props.readOnly && !props.disabled) {
      const el = event.currentTarget;
      const edit = handleBracketKey(value, el.selectionStart, el.selectionEnd, event.key, props.maxLength);
      if (edit) {
        event.preventDefault();
        commitEdit(el, edit);
      }
    }
  }

  function handleBlur(event: FocusEvent<HTMLTextAreaElement>) {
    onBlur?.(event);
    if (!event.relatedTarget || !rootRef.current?.contains(event.relatedTarget)) {
      setCursor(null);
    }
  }

  return (
    <div ref={rootRef} className="relative flex min-w-0 flex-col">
      <textarea
        ref={textareaRef}
        id={id ?? field?.id}
        aria-describedby={field?.describedBy}
        aria-invalid={field?.invalid || undefined}
        aria-autocomplete="list"
        aria-controls={open ? listId : undefined}
        aria-activedescendant={open ? optionId(currentIndex) : undefined}
        rows={1}
        value={value}
        onChange={(event) => {
          setDismissedAt(null);
          setActive(0);
          syncCaret(event.currentTarget);
          onChange(singleLine ? event.target.value.replace(/[\r\n]+/g, " ") : event.target.value);
        }}
        onKeyDown={handleKeyDown}
        onSelect={(event) => {
          onSelect?.(event);
          syncCaret(event.currentTarget);
        }}
        onClick={(event) => {
          onClick?.(event);
          syncCaret(event.currentTarget);
        }}
        onKeyUp={(event) => {
          onKeyUp?.(event);
          syncCaret(event.currentTarget);
        }}
        onBlur={handleBlur}
        className={`field-sizing-content min-h-[2.375rem] w-full resize-none px-3 py-2 outline-none placeholder:text-text-muted ${fieldBox} focus:border-primary disabled:opacity-50 ${className}`}
        {...props}
      />
      {open && (
        <ul
          ref={popupRef}
          role="listbox"
          id={listId}
          onMouseDown={(event) => event.preventDefault()}
          style={{ top: coords.top, left: coords.left }}
          className="absolute z-30 max-h-60 w-72 max-w-full overflow-y-auto rounded-lg border border-field-border bg-menu p-1.5 shadow-2xl"
        >
          {suggestions.map((item, index) => (
            <li
              key={item.token}
              id={optionId(index)}
              role="option"
              aria-selected={index === currentIndex}
              onMouseEnter={() => setActive(index)}
              onClick={() => pick(item.token)}
              className={`flex min-h-8 cursor-pointer items-center justify-between gap-2 rounded-md px-2.5 py-1.5 ${
                index === currentIndex ? "bg-fill" : ""
              }`}
            >
              <code className="shrink-0 font-mono text-xs text-primary">{`{${item.token}}`}</code>
              <span className="truncate text-xs text-text-muted">{item.description}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
