"use client";

import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { useUiCopy } from "./copy";
import { fieldBox } from "./Controls";
import { useField } from "./Field";
import { CheckIcon, ChevronDownIcon, SearchIcon, XIcon } from "./Icons";
import { useListbox } from "./popover";

export type SelectOption<T> = {
  value: T;
  /** The option's text: searched, and shown unless there is `content`. */
  label: string;
  /** Rich rendering, such as a role pill or a flag with a language. */
  content?: ReactNode;
  disabled?: boolean;
};

const matches = (label: string, query: string) => label.toLowerCase().includes(query.trim().toLowerCase());

function OptionList<T extends string | number>({
  options,
  selected,
  listbox,
  onPick,
  labelledBy,
}: {
  options: SelectOption<T>[];
  selected: (value: T) => boolean;
  listbox: ReturnType<typeof useListbox>;
  onPick: (index: number) => void;
  labelledBy?: string;
}) {
  const copy = useUiCopy();
  const listRef = useRef<HTMLUListElement>(null);
  const [overlayScroll, setOverlayScroll] = useState(false);

  // Overlay scrollbars (Firefox/Zen, macOS) paint over padding-right without shrinking clientWidth; reserve matching room.
  useLayoutEffect(() => {
    const el = listRef.current;
    if (!el) return;
    setOverlayScroll(el.scrollHeight > el.clientHeight && el.offsetWidth === el.clientWidth);
  }, [options.length]);

  return (
    <ul
      ref={listRef}
      role="listbox"
      id={listbox.listId}
      aria-labelledby={labelledBy}
      className={`max-h-60 overflow-y-auto p-1.5 ${overlayScroll ? "pr-3" : ""}`}
    >
      {options.map((option, index) => (
        <li
          key={option.value}
          id={listbox.optionId(index)}
          role="option"
          aria-selected={selected(option.value)}
          aria-disabled={option.disabled}
          // Keep focus where it is, or the dropdown closes before the click lands.
          onMouseDown={(event) => event.preventDefault()}
          onMouseEnter={() => listbox.setActive(index)}
          onClick={() => onPick(index)}
          className={`flex min-h-8 cursor-pointer items-center justify-between gap-2 rounded-md px-2.5 py-1.5 text-sm has-[[data-chip]]:p-1 ${
            index === listbox.active ? "bg-fill" : ""
          } ${option.disabled ? "cursor-not-allowed opacity-40" : ""}`}
        >
          <span className="min-w-0 truncate has-[[data-chip]]:flex">{option.content ?? option.label}</span>
          {selected(option.value) && <CheckIcon className="mr-1 size-3.5 shrink-0 text-primary" />}
        </li>
      ))}
      {options.length === 0 && <li className="px-2.5 py-2 text-[0.8125rem] text-text-muted">{copy.noResults}</li>}
    </ul>
  );
}

const popup = "absolute top-full right-0 left-0 z-30 mt-1 min-w-40 rounded-lg border border-field-border bg-menu shadow-2xl";

type SelectProps<T> = {
  options: SelectOption<T>[];
  value: T | null;
  onChange: (value: T | null) => void;
  placeholder?: string;
  /** Adds a clear button that sets the value to `null`. */
  clearable?: boolean;
  searchable?: boolean;
  disabled?: boolean;
  "aria-label"?: string;
};

export function Select<T extends string | number>(props: SelectProps<T>) {
  const { options, value, onChange, disabled } = props;
  const copy = useUiCopy();
  const field = useField();
  const [query, setQuery] = useState("");
  const shown = props.searchable ? options.filter((option) => matches(option.label, query)) : options;
  const listbox = useListbox(shown.length, pick);
  const selected = options.find((option) => option.value === value);
  const valueId = `${listbox.listId}-value`;

  function pick(index: number) {
    const option = shown[index];
    if (!option || option.disabled) return;
    onChange(option.value);
    listbox.setOpen(false);
    document.getElementById(field?.id ?? `${listbox.listId}-trigger`)?.focus();
  }

  function toggle() {
    setQuery("");
    listbox.setOpen(!listbox.open);
  }

  return (
    <div className="relative min-w-0" {...listbox.rootProps} onKeyDown={listbox.onKeyDown}>
      <div className={`flex h-[2.375rem] items-center gap-2 pr-3 ${fieldBox} ${disabled ? "opacity-50" : ""}`}>
        <button
          type="button"
          id={field?.id ?? `${listbox.listId}-trigger`}
          role="combobox"
          aria-expanded={listbox.open}
          aria-controls={listbox.listId}
          aria-activedescendant={props.searchable ? undefined : listbox.activeId}
          aria-label={props["aria-label"]}
          aria-labelledby={field ? `${field.labelId} ${valueId}` : undefined}
          aria-describedby={field?.describedBy}
          aria-invalid={field?.invalid || undefined}
          disabled={disabled}
          onClick={(event) => {
            event.currentTarget.focus();
            toggle();
          }}
          className="flex h-full min-w-0 flex-1 items-center pl-3 text-left outline-none has-[[data-chip]]:pl-[0.3125rem] disabled:cursor-not-allowed"
        >
          <span id={valueId} className={`truncate has-[[data-chip]]:flex ${selected ? "" : "text-text-muted"}`}>
            {selected ? (selected.content ?? selected.label) : (props.placeholder ?? copy.select)}
          </span>
        </button>
        {props.clearable && value !== null && !disabled && (
          <button type="button" onClick={() => onChange(null)} aria-label={copy.clear} className="text-text-muted hover:text-text">
            <XIcon />
          </button>
        )}
        <ChevronDownIcon className="pointer-events-none size-4 text-text-muted" />
      </div>
      {listbox.open && (
        <div className={popup}>
          {props.searchable && (
            <div className="flex items-center gap-2 border-b border-divider px-3 py-2">
              <input
                autoFocus
                value={query}
                onChange={(event) => {
                  setQuery(event.target.value);
                  listbox.setActive(0);
                }}
                aria-label={copy.search}
                aria-controls={listbox.listId}
                aria-activedescendant={listbox.activeId}
                placeholder={copy.search}
                className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-text-muted"
              />
              <SearchIcon className="size-4 text-text-muted" />
            </div>
          )}
          <OptionList options={shown} selected={(v) => v === value} listbox={listbox} onPick={pick} labelledBy={field?.labelId} />
        </div>
      )}
    </div>
  );
}

type MultiSelectProps<T> = {
  options: SelectOption<T>[];
  value: T[];
  onChange: (value: T[]) => void;
  placeholder?: string;
  /** The chip of a chosen value, such as `RolePill`. Defaults to a `TagChip`-like pill with the option's label. */
  renderChip?: (value: T, onRemove: () => void) => ReactNode;
  /** Below `sm`, the chips sit above the input instead of inside it. */
  mobileChipsAbove?: boolean;
  /** Also accepts a pasted Discord ID, for members the dashboard doesn't know. */
  allowCustomInput?: boolean;
  max?: number;
  disabled?: boolean;
  "aria-label"?: string;
};

export function MultiSelect<T extends string | number>(props: MultiSelectProps<T>) {
  const { options, value, onChange, disabled, mobileChipsAbove = true, max = Infinity } = props;
  const copy = useUiCopy();
  const field = useField();
  const [query, setQuery] = useState("");
  const full = value.length >= max;

  const shown = full ? [] : options.filter((option) => !value.includes(option.value) && matches(option.label, query));
  const pasted = query.trim();
  if (props.allowCustomInput && !full && /^\d{17,20}$/.test(pasted) && !value.includes(pasted as T)) {
    if (!shown.some((option) => option.value === pasted)) shown.push({ value: pasted as T, label: pasted });
  }
  const listbox = useListbox(shown.length, pick);

  function pick(index: number) {
    const option = shown[index];
    if (!option || option.disabled) return;
    onChange([...value, option.value]);
    setQuery("");
    listbox.setActive(0);
  }

  const chips = value.map((item) => {
    const remove = () => onChange(value.filter((other) => other !== item));
    const label = options.find((option) => option.value === item)?.label ?? String(item);
    return (
      <span key={item} className="inline-flex max-w-full">
        {props.renderChip ? (
          props.renderChip(item, remove)
        ) : (
          <span data-chip="" className="inline-flex h-[1.625rem] items-center gap-1.5 rounded-md bg-fill px-2 text-[0.8125rem]">
            <span className="truncate">{label}</span>
            <button type="button" onClick={remove} aria-label={copy.remove.replace("{name}", label)} className="text-text-muted hover:text-text">
              <XIcon className="size-3" />
            </button>
          </span>
        )}
      </span>
    );
  });

  return (
    <div className="relative flex min-w-0 flex-col gap-2" {...listbox.rootProps}>
      {mobileChipsAbove && value.length > 0 && <div className="flex flex-wrap gap-1.5 sm:hidden">{chips}</div>}
      <div className={`flex min-h-[2.375rem] items-center gap-2 py-[0.3125rem] pr-3 pl-[0.3125rem] ${fieldBox} ${disabled ? "pointer-events-none opacity-50" : ""}`}>
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5">
          <span className={mobileChipsAbove ? "hidden sm:contents" : "contents"}>{chips}</span>
          <input
            id={field?.id}
            role="combobox"
            aria-expanded={listbox.open}
            aria-controls={listbox.listId}
            aria-activedescendant={listbox.activeId}
            aria-label={props["aria-label"]}
            aria-describedby={field?.describedBy}
            aria-invalid={field?.invalid || undefined}
            disabled={disabled}
            value={query}
            placeholder={props.placeholder}
            onChange={(event) => {
              setQuery(event.target.value);
              listbox.setOpen(true);
            }}
            onClick={() => listbox.setOpen(true)}
            onKeyDown={(event) => {
              if (event.key === "Backspace" && !query && value.length) onChange(value.slice(0, -1));
              else listbox.onKeyDown(event);
            }}
            className="h-[1.625rem] min-w-24 flex-1 bg-transparent pl-1.5 outline-none placeholder:text-text-muted"
          />
        </div>
        {value.length > 0 && !disabled && (
          <button type="button" onClick={() => onChange([])} aria-label={copy.clear} className="text-text-muted hover:text-text">
            <XIcon />
          </button>
        )}
        <button
          type="button"
          tabIndex={-1}
          aria-hidden="true"
          onClick={(event) => {
            event.currentTarget.parentElement?.querySelector("input")?.focus();
            listbox.setOpen(!listbox.open);
          }}
          className="text-text-muted hover:text-text"
        >
          <ChevronDownIcon />
        </button>
      </div>
      {listbox.open && (
        <div className={popup}>
          <OptionList options={shown} selected={() => false} listbox={listbox} onPick={pick} labelledBy={field?.labelId} />
        </div>
      )}
    </div>
  );
}
