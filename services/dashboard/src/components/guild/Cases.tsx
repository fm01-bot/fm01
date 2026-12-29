"use client";

import { useRef, useState, useTransition, type ReactNode } from "react";
import type { components } from "@fm01/api";
import {
  Card,
  DataTable,
  Field,
  InlineNotice,
  MemberChip,
  MultiSelect,
  Section,
  Select,
  TableSkeleton,
  TextInput,
} from "@/components/ui";
import type { CaseQuery } from "@/lib/api";
import type { MemberSummary } from "@/lib/members";
import { fetchCasesAction } from "@/lib/guild-actions";
import { formatShortDate } from "@/lib/guilds";
import { format, type Dictionary } from "@/lib/i18n";

type S = components["schemas"];
type Copy = Dictionary["pages"]["moderation"];
type Common = Dictionary["common"];
export type Members = Map<string, MemberSummary>;

/** `null` shows the server's rows, which refresh after every save. */
export type CaseResult = { filter: CaseQuery; rows: S["CaseRecord"][] } | null;

const CASE_TYPES = ["warn", "mute", "kick", "ban", "softban"] as const;
const FILTERS = ["open", "active", "expired", "all"] as const;

/** Case IDs are message IDs, too long for a table column. */
const shortId = (id: string) => (id.length > 8 ? `…${id.slice(-5)}` : id);

export function Cases({
  guildId,
  lang,
  cases,
  copy,
  common,
  byId,
  onMembers,
  result,
  setResult,
  reasonEdits,
  onReason,
  children,
}: {
  guildId: string;
  lang: string;
  cases: S["CaseRecord"][];
  copy: Copy;
  common: Common;
  byId: Members;
  onMembers: (users: MemberSummary[]) => void;
  result: CaseResult;
  setResult: (result: CaseResult) => void;
  reasonEdits: Record<string, string>;
  onReason: (item: S["CaseRecord"], reason: string) => void;
  children?: ReactNode;
}) {
  const [filter, setFilter] = useState<CaseQuery>({ which: "open", limit: 50 });
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filtering, startTransition] = useTransition();
  const latest = useRef(0);

  const rows = result?.rows ?? cases;
  const current = rows.find((row) => row.case_id === selected);
  const typeName = (type: number) => (CASE_TYPES[type - 1] ? copy.types[CASE_TYPES[type - 1]] : String(type));
  const name = (id: string) => byId.get(id)?.username ?? id;
  const memberIds = [...new Set([...byId.keys(), ...cases.map((c) => c.user_id), ...rows.map((c) => c.user_id)])];

  function apply(patch: Partial<CaseQuery>) {
    const next = { ...filter, ...patch };
    const request = ++latest.current;
    setFilter(next);
    setError(null);
    startTransition(async () => {
      const response = await fetchCasesAction(guildId, next);
      if (request !== latest.current) return;
      if (response.ok) {
        onMembers(response.data.users);
        setResult({ filter: next, rows: response.data.cases });
      } else {
        // The filters must keep describing the rows below them.
        setFilter(result?.filter ?? { which: "open", limit: 50 });
        setError(response.error);
      }
    });
  }

  return (
    <Section id="cases" title={copy.cases} description={copy.casesDescription}>
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
        <Field label={copy.show}>
          <Select
            options={FILTERS.map((which) => ({ value: which as string, label: copy.filters[which] }))}
            value={filter.which ?? "open"}
            onChange={(which) => apply({ which: (which ?? "open") as CaseQuery["which"] })}
          />
        </Field>
        <Field label={copy.type}>
          <Select
            options={[
              { value: 0, label: copy.allTypes },
              ...CASE_TYPES.map((type, i) => ({ value: i + 1, label: copy.types[type] })),
            ]}
            value={filter.type ?? 0}
            onChange={(type) => apply({ type: type || undefined })}
          />
        </Field>
        <Field label={common.member}>
          {/* A one-value MultiSelect, because it accepts a pasted ID. */}
          <MultiSelect
            max={1}
            allowCustomInput
            mobileChipsAbove={false}
            options={memberIds.map((id) => ({ value: id, label: name(id), content: <MemberChip id={id} member={byId.get(id)} /> }))}
            value={filter.user_id ? [filter.user_id] : []}
            onChange={([userId]) => apply({ user_id: userId })}
            renderChip={(id, onRemove) => <MemberChip id={id} member={byId.get(id)} onRemove={onRemove} />}
            placeholder={filter.user_id ? undefined : copy.anyMember}
          />
        </Field>
      </div>
      {error && <InlineNotice>{error}</InlineNotice>}
      {filtering ? (
        <TableSkeleton rows={4} cols={5} />
      ) : (
        <DataTable
          aria-label={copy.cases}
          rows={rows}
          rowKey={(row) => row.case_id}
          selectedKey={selected}
          onRowClick={(row) => setSelected(row.case_id)}
          empty={copy.noCases}
          columns={[
            { key: "id", header: "#", cell: (row) => <span title={row.case_id}>{shortId(row.case_id)}</span> },
            {
              key: "type",
              header: copy.type,
              cell: (row) => <span className={row.type === 4 ? "font-semibold text-primary" : ""}>{typeName(row.type)}</span>,
            },
            {
              key: "member",
              header: common.member,
              cell: (row) => <MemberChip id={row.user_id} member={byId.get(row.user_id)} />,
            },
            {
              key: "reason",
              header: copy.reason,
              cell: (row) => <span className="line-clamp-2 break-words">{row.reason || common.none}</span>,
            },
            { key: "date", header: copy.date, className: "whitespace-nowrap", cell: (row) => formatShortDate(row.created, lang) },
          ]}
        />
      )}
      {current && (
        <Card>
          <div>
            <h3 className="text-sm font-semibold break-words">
              {format(copy.caseTitle, { id: current.case_id, type: typeName(current.type) })}
            </h3>
            <p className="text-[0.6875rem] text-text-muted">
              {format(copy.moderatedBy, {
                member: name(current.user_id),
                moderator: name(current.moderator_id),
                date: formatShortDate(current.created, lang),
              })}
            </p>
          </div>
          <Field label={copy.reason}>
            <TextInput
              value={reasonEdits[current.case_id] ?? current.reason ?? ""}
              onChange={(reason) => onReason(current, reason)}
            />
          </Field>
        </Card>
      )}
      {children}
    </Section>
  );
}
