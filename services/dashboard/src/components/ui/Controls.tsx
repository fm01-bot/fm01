"use client";

import { useId, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type TextareaHTMLAttributes } from "react";
import { useUiCopy } from "./copy";
import { useField } from "./Field";
import { MinusIcon, PlusIcon, XIcon } from "./Icons";

/** The box every field control sits in. */
export const fieldBox =
  "rounded-lg border border-field-border bg-field-fill text-sm text-text transition-colors focus-within:border-primary has-[[aria-invalid=true]]:border-error";
const bareInput = "min-w-0 flex-1 bg-transparent outline-none placeholder:text-text-muted disabled:cursor-not-allowed";

type TextInputProps = Omit<InputHTMLAttributes<HTMLInputElement>, "prefix" | "onChange" | "value"> & {
  value: string;
  onChange: (value: string) => void;
  prefix?: ReactNode;
  suffix?: ReactNode;
  /** Shows a clear button while there is a value. */
  onClear?: () => void;
};

export function TextInput({ value, onChange, prefix, suffix, onClear, id, className = "", ...props }: TextInputProps) {
  const field = useField();
  const copy = useUiCopy();
  return (
    <div className={`flex h-[2.375rem] items-center gap-2 px-3 ${fieldBox} ${props.disabled ? "opacity-50" : ""} ${className}`}>
      {prefix && <span className="text-text-muted">{prefix}</span>}
      <input
        id={id ?? field?.id}
        aria-describedby={field?.describedBy}
        aria-invalid={field?.invalid || undefined}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={bareInput}
        {...props}
      />
      {suffix && <span className="text-text-muted">{suffix}</span>}
      {onClear && value && !props.disabled && (
        <button type="button" onClick={onClear} aria-label={copy.clear} className="text-text-muted hover:text-text">
          <XIcon />
        </button>
      )}
    </div>
  );
}

type TextAreaProps = Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "onChange" | "value"> & {
  value: string;
  onChange: (value: string) => void;
};

/** For message templates, which may hold line breaks. Looks like `TextInput` until the text wraps. */
export function TextArea({ value, onChange, id, className = "", ...props }: TextAreaProps) {
  const field = useField();
  return (
    <textarea
      id={id ?? field?.id}
      aria-describedby={field?.describedBy}
      aria-invalid={field?.invalid || undefined}
      rows={1}
      value={value}
      onChange={(event) => onChange(event.target.value)}
      className={`field-sizing-content min-h-[2.375rem] w-full resize-none px-3 py-2 outline-none placeholder:text-text-muted ${fieldBox} focus:border-primary disabled:opacity-50 ${className}`}
      {...props}
    />
  );
}

type NumberStepperProps = {
  value: number | null;
  onChange: (value: number | null) => void;
  min?: number;
  max?: number;
  step?: number;
  /** Decimal places shown and kept: `1` shows `1.0`. */
  precision?: number;
  /** Shows `1` and `0.5` instead of `1.00` and `0.50`. */
  trimZeros?: boolean;
  /** An empty box means `null`, explained by `placeholder` (such as "Any age"). */
  nullable?: boolean;
  placeholder?: string;
  disabled?: boolean;
  id?: string;
  "aria-label"?: string;
};

export function NumberStepper(props: NumberStepperProps) {
  const { value, onChange, min = -Infinity, max = Infinity, step = 1, precision = 0, trimZeros, nullable, disabled } = props;
  const field = useField();
  const copy = useUiCopy();
  // What is being typed. `null` shows the value, formatted.
  const [text, setText] = useState<string | null>(null);
  const clamp = (n: number) => Number(Math.min(max, Math.max(min, n)).toFixed(precision));

  function type(raw: string) {
    setText(raw);
    if (raw.trim() === "") {
      if (nullable) onChange(null);
      return;
    }
    const n = Number(raw);
    if (Number.isFinite(n) && n >= min && n <= max) onChange(Number(n.toFixed(precision)));
  }

  function leave() {
    if (text !== null && text.trim() !== "" && Number.isFinite(Number(text))) onChange(clamp(Number(text)));
    setText(null);
  }

  function nudge(direction: 1 | -1) {
    setText(null);
    onChange(value === null ? clamp(Number.isFinite(min) ? min : 0) : clamp(value + direction * step));
  }

  const button =
    "flex size-[1.625rem] items-center justify-center rounded-md bg-fill hover:bg-fill-hover disabled:opacity-40 disabled:cursor-not-allowed";
  return (
    <div className={`flex h-[2.375rem] items-center gap-1.5 pr-1.5 pl-3 ${fieldBox} ${disabled ? "opacity-50" : ""}`}>
      <input
        id={props.id ?? field?.id}
        aria-label={props["aria-label"]}
        aria-describedby={field?.describedBy}
        aria-invalid={field?.invalid || undefined}
        inputMode={precision ? "decimal" : "numeric"}
        value={text ?? (value === null ? "" : trimZeros ? String(value) : value.toFixed(precision))}
        placeholder={props.placeholder}
        disabled={disabled}
        onChange={(event) => type(event.target.value)}
        onBlur={leave}
        onKeyDown={(event) => {
          if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
          event.preventDefault();
          nudge(event.key === "ArrowUp" ? 1 : -1);
        }}
        className={bareInput}
      />
      <button type="button" aria-label={copy.decrease} disabled={disabled || (value !== null && value <= min)} onClick={() => nudge(-1)} className={button}>
        <MinusIcon className="size-3.5" />
      </button>
      <button type="button" aria-label={copy.increase} disabled={disabled || (value !== null && value >= max)} onClick={() => nudge(1)} className={button}>
        <PlusIcon className="size-3.5" />
      </button>
    </div>
  );
}

type ToggleProps = {
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
  "aria-label"?: string;
  "aria-labelledby"?: string;
  "aria-describedby"?: string;
};

export function Toggle({ checked, onChange, ...props }: ToggleProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className={`relative h-5 w-9 shrink-0 rounded-full transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${checked ? "bg-btn" : "bg-white/40"}`}
      {...props}
    >
      <span className={`absolute top-0.5 left-0.5 size-4 rounded-full bg-text transition-transform ${checked ? "translate-x-4" : ""}`} />
    </button>
  );
}

export function ToggleRow({ title, subtitle, ...toggle }: { title: ReactNode; subtitle?: ReactNode } & ToggleProps) {
  const id = useId();
  return (
    <div className="flex items-center justify-between gap-4">
      <div className="min-w-0">
        <div id={`${id}-title`} className="text-sm">
          {title}
        </div>
        {subtitle && (
          <div id={`${id}-subtitle`} className="text-xs leading-snug text-text-secondary">
            {subtitle}
          </div>
        )}
      </div>
      <Toggle aria-labelledby={`${id}-title`} aria-describedby={subtitle ? `${id}-subtitle` : undefined} {...toggle} />
    </div>
  );
}

export function Checkbox({
  checked,
  onChange,
  disabled,
  children,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
  children: ReactNode;
}) {
  return (
    <label className="inline-flex items-center gap-2 text-[0.8125rem]">
      <input type="checkbox" className="fm-check" checked={checked} disabled={disabled} onChange={(event) => onChange(event.target.checked)} />
      {children}
    </label>
  );
}

const variants = {
  primary: "bg-btn text-white hover:bg-btn-hover border-transparent",
  outline: "border-btn text-primary hover:bg-btn/15",
  ghost: "border-transparent text-primary hover:bg-fill",
  danger: "border-error/60 text-error hover:bg-error/10",
  save: "bg-save-green text-white hover:bg-save-green-hover border-transparent",
};

export function Button({
  variant = "primary",
  size = "md",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof variants; size?: "sm" | "md" }) {
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-1.5 rounded-lg border font-semibold transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${
        size === "sm" ? "h-7 px-2.5 text-xs" : "h-8 px-3.5 text-[0.8125rem]"
      } ${variants[variant]} ${className}`}
      {...props}
    />
  );
}

/** The square `+` next to a table's inline add row. */
export function AddButton({ label, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { label?: string }) {
  const copy = useUiCopy();
  return (
    <button
      type="button"
      aria-label={label ?? copy.add}
      className="flex size-[2.375rem] shrink-0 items-center justify-center rounded-lg bg-btn text-white hover:bg-btn-hover disabled:opacity-50 disabled:cursor-not-allowed"
      {...props}
    >
      <PlusIcon />
    </button>
  );
}
