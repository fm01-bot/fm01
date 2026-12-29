export type TemplatePlaceholder = { token: string; description: string };
export type ActivePlaceholder = { openIndex: number; replaceEnd: number; query: string };
export type TextEdit = { value: string; cursorStart: number; cursorEnd: number };

const TOKEN_CHAR = /[a-zA-Z0-9_.]/;
const TOKEN_QUERY = /^[a-zA-Z0-9_.]*$/;

export function findActivePlaceholder(value: string, cursor: number): ActivePlaceholder | null {
  const pos = Math.min(Math.max(cursor, 0), value.length);
  let openIndex = -1;
  for (let i = pos - 1; i >= 0; i--) {
    const ch = value[i];
    if (ch === "{") {
      openIndex = i;
      break;
    }
    if (ch === "}" || /\s/.test(ch)) return null;
  }
  if (openIndex === -1) return null;

  let precedingBraces = 0;
  for (let i = openIndex - 1; i >= 0 && value[i] === "{"; i--) {
    precedingBraces++;
  }
  if (precedingBraces % 2 === 1) return null;

  const query = value.slice(openIndex + 1, pos);
  if (!TOKEN_QUERY.test(query)) return null;

  let afterToken = pos;
  while (afterToken < value.length && TOKEN_CHAR.test(value[afterToken])) {
    afterToken++;
  }
  const replaceEnd = value[afterToken] === "}" ? afterToken + 1 : afterToken;
  return { openIndex, replaceEnd, query };
}

export function filterPlaceholders(placeholders: readonly TemplatePlaceholder[], query: string): TemplatePlaceholder[] {
  if (!query) return [...placeholders];
  const needle = query.toLowerCase();
  const prefix: TemplatePlaceholder[] = [];
  const tokenSub: TemplatePlaceholder[] = [];
  const descSub: TemplatePlaceholder[] = [];
  for (const item of placeholders) {
    const token = item.token.toLowerCase();
    if (token.startsWith(needle)) prefix.push(item);
    else if (token.includes(needle)) tokenSub.push(item);
    else if (item.description.toLowerCase().includes(needle)) descSub.push(item);
  }
  return [...prefix, ...tokenSub, ...descSub];
}

export function applyPlaceholder(value: string, active: ActivePlaceholder, token: string): TextEdit {
  const inserted = `{${token}}`;
  const next = value.slice(0, active.openIndex) + inserted + value.slice(active.replaceEnd);
  const cursor = active.openIndex + inserted.length;
  return { value: next, cursorStart: cursor, cursorEnd: cursor };
}

export function handleBracketKey(
  value: string,
  selectionStart: number,
  selectionEnd: number,
  key: string,
  maxLength?: number,
): TextEdit | null {
  const collapsed = selectionStart === selectionEnd;
  if (key === "{") {
    if (maxLength !== undefined && value.length + 2 > maxLength) return null;
    const selected = value.slice(selectionStart, selectionEnd);
    const next = value.slice(0, selectionStart) + "{" + selected + "}" + value.slice(selectionEnd);
    return { value: next, cursorStart: selectionStart + 1, cursorEnd: selectionEnd + 1 };
  }
  if (key === "}") {
    if (collapsed && value[selectionStart] === "}") {
      return { value, cursorStart: selectionStart + 1, cursorEnd: selectionStart + 1 };
    }
    return null;
  }
  if (key === "Backspace") {
    if (collapsed && selectionStart > 0 && value[selectionStart - 1] === "{" && value[selectionStart] === "}") {
      const next = value.slice(0, selectionStart - 1) + value.slice(selectionStart + 1);
      return { value: next, cursorStart: selectionStart - 1, cursorEnd: selectionStart - 1 };
    }
    return null;
  }
  return null;
}
