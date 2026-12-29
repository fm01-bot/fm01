/** A named item of a draft. `savedName` is the name the server has it under, once it is renamed here. */
export type Renamable<T extends { name: string }> = T & { savedName?: string };

/** The saved version of a draft item, by its name or the one it had before it was renamed. */
export const savedVersion = <T extends { name: string }>(saved: Map<string, T>, item: Renamable<{ name: string }>) =>
  saved.get(item.name) ?? (item.savedName === undefined ? undefined : saved.get(item.savedName));

/** Whether a new item can't have `name`. A renamed item holds its old name until it is saved. */
export const nameTaken = (name: string, draft: Renamable<{ name: string }>[]) =>
  draft.some((item) => item.name === name || item.savedName === name);

/** The draft with `item` renamed, or `null` if another item has the name here or on the server. */
export function rename<T extends { name: string }>(
  draft: Renamable<T>[],
  item: Renamable<T>,
  name: string,
  savedNames: string[],
): Renamable<T>[] | null {
  const savedName = item.savedName ?? (savedNames.includes(item.name) ? item.name : undefined);
  // Renames are saved one by one, so a name only counts as free once the server has freed it.
  const taken = nameTaken(name, draft.filter((other) => other !== item)) || savedNames.includes(name);
  if (taken && name !== savedName) return null;
  return draft.map((other) => (other === item ? { ...item, name, savedName: name === savedName ? undefined : savedName } : other));
}
