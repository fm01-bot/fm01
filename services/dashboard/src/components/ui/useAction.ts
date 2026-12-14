"use client";

import { useState, useTransition } from "react";
import type { ActionResult } from "@/lib/guild-actions";

/** Runs a Server Action, tracking whether it is in flight and why it failed. */
export function useAction(fallbackError = "Something went wrong. Try again.") {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);

  function run<T>(action: () => Promise<ActionResult<T>>, onSuccess?: (data: T) => void) {
    setError(null);
    start(async () => {
      try {
        const result = await action();
        if (result.ok) onSuccess?.(result.data);
        else setError(result.error);
      } catch {
        setError(fallbackError);
      }
    });
  }

  return { pending, error, setError, clearError: () => setError(null), run };
}
