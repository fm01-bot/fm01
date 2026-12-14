"use client";

import { useState, useTransition } from "react";
import { DataTable, InlineNotice, MemberChip, PageTitle, Section } from "@/components/ui";
import type { MemberSummary } from "@/lib/dev-preview";
import { deleteSnapshotAction } from "@/lib/guild-actions";
import type { Dictionary } from "@/lib/i18n";

type Props = {
  guildId: string;
  title: string;
  copy: Dictionary["pages"]["snapshots"];
  common: Dictionary["common"];
  snapshots: { code: string; name: string; authorId: string; created: string }[];
  members: MemberSummary[];
};

const link = "hover:underline disabled:opacity-50";

export default function SnapshotsPage({ guildId, title, copy, common, snapshots, members }: Props) {
  const [confirming, setConfirming] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();

  function remove(code: string) {
    start(async () => {
      const result = await deleteSnapshotAction(guildId, code);
      setError(result.ok ? null : result.error);
      setConfirming(null);
    });
  }

  return (
    <>
      <PageTitle>{title}</PageTitle>
      <Section id="snapshots" title={copy.snapshots} description={copy.description}>
        <DataTable
          aria-label={copy.snapshots}
          rows={snapshots}
          rowKey={(row) => row.code}
          empty={copy.none}
          columns={[
            { key: "name", header: common.name, cell: (row) => row.name },
            { key: "code", header: copy.code, cell: (row) => <span className="select-text font-mono uppercase">{row.code}</span> },
            {
              key: "author",
              header: copy.author,
              cell: (row) => <MemberChip id={row.authorId} member={members.find((member) => member.id === row.authorId)} />,
            },
            { key: "created", header: copy.created, className: "whitespace-nowrap", cell: (row) => row.created },
            {
              key: "delete",
              header: <span className="sr-only">{common.delete}</span>,
              className: "w-36 text-right whitespace-nowrap",
              // The first click only arms the delete. Cancel lands where Delete was, so a double click can't confirm.
              cell: (row) =>
                confirming === row.code ? (
                  <span className="inline-flex gap-3">
                    <button key="confirm" type="button" disabled={pending} onClick={() => remove(row.code)} className={`${link} font-semibold text-error`}>
                      {common.delete}
                    </button>
                    <button key="cancel" type="button" disabled={pending} onClick={() => setConfirming(null)} className={`${link} text-text-secondary`}>
                      {common.cancel}
                    </button>
                  </span>
                ) : (
                  <button key="delete" type="button" disabled={pending} onClick={() => setConfirming(row.code)} className={`${link} text-primary`}>
                    {common.delete}
                  </button>
                ),
            },
          ]}
        />
        <p className="text-xs text-text-muted">{copy.warning}</p>
        {error && <InlineNotice>{error}</InlineNotice>}
      </Section>
    </>
  );
}
