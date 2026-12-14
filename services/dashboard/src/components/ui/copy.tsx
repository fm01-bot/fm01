"use client";

import { createContext, useContext } from "react";

// The kit's own words (mostly accessible names). `UiCopyProvider` gets `dictionary.ui`; English is the default.
const english = {
  add: "Add",
  apply: "Use",
  clear: "Clear",
  customEmoji: "Or type an emoji",
  decrease: "Decrease",
  increase: "Increase",
  noResults: "No results",
  remove: "Remove {name}",
  search: "Search",
  select: "Select…",
};

const UiCopy = createContext(english);
export const UiCopyProvider = UiCopy.Provider;
export const useUiCopy = () => useContext(UiCopy);
