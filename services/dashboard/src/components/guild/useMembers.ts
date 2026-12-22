"use client";

import { useRef, useState } from "react";
import type { MemberSummary } from "@/lib/dev-preview";
import { lookupUsersAction } from "@/lib/guild-actions";
import { isSnowflake } from "@/lib/guilds";

/** Tracks known member profiles on a guild page and resolves newly pasted or fetched IDs on demand. */
export function useMembers(initial: MemberSummary[]) {
  const [extra, setExtra] = useState<MemberSummary[]>([]);
  const attempted = useRef(new Set<string>());

  const byId = new Map<string, MemberSummary>();
  for (const member of initial) byId.set(member.id, member);
  for (const member of extra) byId.set(member.id, member);

  function merge(users: MemberSummary[]) {
    if (!users.length) return;
    setExtra((prev) => {
      const next = new Map(prev.map((member) => [member.id, member]));
      for (const user of users) next.set(user.id, user);
      return [...next.values()];
    });
  }

  async function resolve(ids: string[]) {
    const missing = [...new Set(ids)].filter((id) => isSnowflake(id) && !byId.has(id) && !attempted.current.has(id));
    if (!missing.length) return;
    for (const id of missing) attempted.current.add(id);
    try {
      const result = await lookupUsersAction(missing);
      if (result.ok) merge(result.data);
      else for (const id of missing) attempted.current.delete(id);
    } catch {
      for (const id of missing) attempted.current.delete(id);
    }
  }

  return { byId, merge, resolve };
}
