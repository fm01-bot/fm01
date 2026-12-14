"use client";

import { createContext, useContext } from "react";

// The kit's own words (mostly accessible names). `UiCopyProvider` gets `dictionary.ui`; English is the default.
const english = {
  add: "Add",
  apply: "Use",
  clear: "Clear",
  customEmoji: "Or type an emoji",
  decrease: "Decrease",
  genericError: "Something went wrong. Try again.",
  increase: "Increase",
  noResults: "No results",
  remove: "Remove {name}",
  retry: "Try again",
  search: "Search",
  select: "Select…",
};

export type UiCopyValues = typeof english;
const UiCopy = createContext<UiCopyValues>(english);
export const UiCopyProvider = UiCopy.Provider;
export const useUiCopy = () => useContext(UiCopy);
