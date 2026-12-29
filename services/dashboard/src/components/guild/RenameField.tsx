"use client";

import { useState } from "react";
import { Field, TextInput } from "@/components/ui";

// The API's rule for starboard and role panel names (`shared/schemas/api`).
export const ITEM_NAME = /^[a-z0-9_-]{1,32}$/;

/** The name of an existing item. The draft gets it on Enter or when the field is left, and only if it can be saved. */
export function RenameField({
  label,
  name,
  invalid,
  taken,
  onRename,
}: {
  label: string;
  name: string;
  /** Shown when the name has other characters than the API allows. */
  invalid: string;
  /** Shown when another item has the name. */
  taken: string;
  /** Returns whether the name was free. */
  onRename: (name: string) => boolean;
}) {
  const [text, setText] = useState(name);
  const [error, setError] = useState<string>();

  function commit() {
    if (text === name) return setError(undefined);
    setError(!ITEM_NAME.test(text) ? invalid : onRename(text) ? undefined : taken);
  }

  return (
    <Field label={label} error={error}>
      <TextInput
        value={text}
        onChange={setText}
        maxLength={32}
        onBlur={commit}
        onKeyDown={(event) => event.key === "Enter" && commit()}
      />
    </Field>
  );
}
