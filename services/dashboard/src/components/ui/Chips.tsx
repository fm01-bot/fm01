"use client";

import { useState, type ReactNode } from "react";
import Image from "next/image";
import { avatarUrl, customEmojiUrl } from "@/lib/avatar";
import type { MemberSummary } from "@/lib/dev-preview";
import { roleColorHex } from "@/lib/guilds";
import { useUiCopy } from "./copy";
import { fieldBox } from "./Controls";
import { useField } from "./Field";
import { ChevronDownIcon, XIcon } from "./Icons";
import { useListbox } from "./popover";

const chip = "inline-flex h-[1.625rem] max-w-full items-center gap-1.5 rounded-md px-2 text-[0.8125rem]";

function RemoveButton({ name, onRemove }: { name: string; onRemove: () => void }) {
  const copy = useUiCopy();
  return (
    <button type="button" onClick={onRemove} aria-label={copy.remove.replace("{name}", name)} className="opacity-60 hover:opacity-100">
      <XIcon className="size-3" />
    </button>
  );
}

export function RolePill({ role, onRemove }: { role: { name: string; color?: number }; onRemove?: () => void }) {
  const color = roleColorHex(role.color);
  return (
    <span data-chip="" className={chip} style={{ color, backgroundColor: `${color}1f` }}>
      <span className="size-2.5 shrink-0 rounded-full bg-current" />
      <span className="truncate">{role.name}</span>
      {onRemove && <RemoveButton name={role.name} onRemove={onRemove} />}
    </span>
  );
}

/** A member by name and avatar, or by ID when the dashboard doesn't know them. */
export function MemberChip({ member, id, onRemove }: { member?: MemberSummary; id: string; onRemove?: () => void }) {
  const name = member?.username ?? id;
  return (
    <span data-chip="" className={`${chip} bg-fill`}>
      <Image src={avatarUrl({ id, avatar: member?.avatar })} alt="" width={16} height={16} className="size-4 shrink-0 rounded-full" />
      <span className="truncate">{name}</span>
      {onRemove && <RemoveButton name={name} onRemove={onRemove} />}
    </span>
  );
}

export function TagChip({ children, name, onRemove }: { children: ReactNode; name?: string; onRemove?: () => void }) {
  return (
    <span data-chip="" className={`${chip} bg-fill`}>
      <span className="truncate">{children}</span>
      {onRemove && <RemoveButton name={name ?? (typeof children === "string" ? children : "")} onRemove={onRemove} />}
    </span>
  );
}

export function TagInput({
  value,
  onChange,
  placeholder,
  max = Infinity,
  disabled,
  ...props
}: {
  value: string[];
  onChange: (value: string[]) => void;
  placeholder?: string;
  max?: number;
  disabled?: boolean;
  "aria-label"?: string;
}) {
  const field = useField();
  const [text, setText] = useState("");

  function add() {
    const tag = text.trim();
    setText("");
    if (tag && !value.includes(tag) && value.length < max) onChange([...value, tag]);
  }

  return (
    <div className={`flex min-h-[2.375rem] flex-wrap items-center gap-1.5 p-[0.3125rem] ${fieldBox} ${disabled ? "pointer-events-none opacity-50" : ""}`}>
      {value.map((tag) => (
        <TagChip key={tag} onRemove={() => onChange(value.filter((other) => other !== tag))}>
          {tag}
        </TagChip>
      ))}
      <input
        id={field?.id}
        aria-label={props["aria-label"]}
        aria-describedby={field?.describedBy}
        disabled={disabled}
        value={text}
        placeholder={placeholder}
        onChange={(event) => setText(event.target.value)}
        onBlur={add}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === ",") {
            event.preventDefault();
            add();
          } else if (event.key === "Backspace" && !text && value.length) onChange(value.slice(0, -1));
        }}
        className="h-[1.625rem] min-w-28 flex-1 bg-transparent pl-1.5 outline-none placeholder:text-text-muted"
      />
    </div>
  );
}

type CustomEmoji = { id: string; name: string; animated?: boolean; available?: boolean };

/** A stored emoji: a unicode character, or the ID of one of the server's emojis. */
export function EmojiGlyph({ emoji, emojis = [] }: { emoji: string; emojis?: CustomEmoji[] }) {
  if (!/^\d{15,21}$/.test(emoji))
    return (
      <span style={{ fontFamily: "var(--font-emoji)" }} className="inline-block leading-none">
        {emoji}
      </span>
    );
  const custom = emojis.find((item) => item.id === emoji);
  return (
    <Image
      src={customEmojiUrl(emoji, custom?.animated)}
      alt={custom?.name ?? emoji}
      width={18}
      height={18}
      unoptimized={custom?.animated}
      className="inline-block size-[1.125rem]"
    />
  );
}

const COMMON_EMOJIS = "⭐ 🌟 ✨ 🔥 💯 ❤️ 👍 👎 😂 🤣 😍 🥳 😎 🤔 👀 🙏 👏 🎉 🎮 🎲 🎵 🎨 📢 🔔 📌 📚 💡 🏆 👑 💎 🍕 ☕ 🐱 🐶 🌈 ⚡ ✅ ❌ ❓ 🔵 🔴 🟢 🟡 🟣 🟠".split(" ");

export function EmojiPicker({
  value,
  onChange,
  emojis = [],
  placeholder,
  clearable = false,
  disabled,
  ...props
}: {
  value: string | null;
  onChange: (value: string | null) => void;
  emojis?: CustomEmoji[];
  placeholder?: string;
  /** Adds a clear button that sets the value to `null`. */
  clearable?: boolean;
  disabled?: boolean;
  "aria-label"?: string;
}) {
  const copy = useUiCopy();
  const field = useField();
  const listbox = useListbox(0, () => {});
  const [custom, setCustom] = useState("");

  function pick(emoji: string) {
    onChange(emoji);
    listbox.setOpen(false);
    setCustom("");
  }

  const cell = "flex size-8 items-center justify-center rounded-md text-lg hover:bg-fill";
  return (
    <div
      className="relative min-w-0"
      {...listbox.rootProps}
      onKeyDown={(event) => {
        if (event.key === "Escape") listbox.setOpen(false);
      }}
    >
      <div className={`flex h-[2.375rem] items-center gap-2 pr-3 ${fieldBox} ${disabled ? "opacity-50" : ""}`}>
        <button
          type="button"
          id={field?.id}
          aria-label={props["aria-label"]}
          aria-expanded={listbox.open}
          aria-haspopup="dialog"
          disabled={disabled}
          onClick={(event) => {
            event.currentTarget.focus();
            listbox.setOpen(!listbox.open);
          }}
          className="flex h-full min-w-0 flex-1 items-center pl-3 text-left outline-none disabled:cursor-not-allowed"
        >
          {value ? <EmojiGlyph emoji={value} emojis={emojis} /> : <span className="truncate text-text-muted">{placeholder ?? copy.select}</span>}
        </button>
        {clearable && value !== null && !disabled && (
          <button
            type="button"
            onClick={() => {
              onChange(null);
              listbox.setOpen(false);
            }}
            aria-label={copy.clear}
            className="text-text-muted hover:text-text"
          >
            <XIcon />
          </button>
        )}
        <ChevronDownIcon className="pointer-events-none size-4 text-text-muted" />
      </div>
      {listbox.open && (
        <div role="dialog" className="absolute top-full left-0 z-30 mt-1 w-64 rounded-lg border border-field-border bg-menu p-2 shadow-2xl">
          <div className="grid max-h-48 grid-cols-7 overflow-y-auto">
            {emojis
              .filter((item) => item.available !== false)
              .map((item) => (
                <button key={item.id} type="button" title={item.name} aria-label={item.name} onMouseDown={(e) => e.preventDefault()} onClick={() => pick(item.id)} className={cell}>
                  <EmojiGlyph emoji={item.id} emojis={emojis} />
                </button>
              ))}
            {COMMON_EMOJIS.map((emoji) => (
              <button key={emoji} type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => pick(emoji)} className={cell}>
                <EmojiGlyph emoji={emoji} />
              </button>
            ))}
          </div>
          <div className="mt-2 flex items-center gap-1.5">
            {custom.trim() && <EmojiGlyph emoji={custom.trim()} emojis={emojis} />}
            <input
              value={custom}
              onChange={(event) => setCustom(event.target.value)}
              onKeyDown={(event) => {
                if (event.key !== "Enter") return;
                event.preventDefault();
                if (custom.trim()) pick(custom.trim());
              }}
              aria-label={copy.customEmoji}
              placeholder={copy.customEmoji}
              maxLength={16}
              className="h-8 min-w-0 flex-1 rounded-md border border-field-border bg-field-fill px-2 text-sm outline-none focus:border-primary"
            />
            <button type="button" disabled={!custom.trim()} onClick={() => pick(custom.trim())} className="h-8 rounded-md bg-btn px-2.5 text-xs font-semibold text-white disabled:opacity-50">
              {copy.apply}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
