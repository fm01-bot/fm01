"use client";

import { useRef, useState, useTransition } from "react";
import { Button, DataTable, InlineNotice, MemberChip, PageTitle, Section } from "@/components/ui";
import type { MemberSummary } from "@/lib/members";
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

export default function SnapshotsPage({ guildId, title, copy, common, snapshots, members }: Props) {
  const [confirming, setConfirming] = useState<Props["snapshots"][number] | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();

  function remove(code: string) {
    start(async () => {
      const result = await deleteSnapshotAction(guildId, code);
      setError(result.ok ? null : result.error);
      dialog.current?.close();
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
              className: "w-20 text-right",
              cell: (row) => (
                <button
                  type="button"
                  disabled={pending}
                  onClick={() => {
                    setConfirming(row);
                    dialog.current?.showModal();
                  }}
                  className="text-primary hover:underline disabled:opacity-50"
                >
                  {common.delete}
                </button>
              ),
            },
          ]}
        />
        {error && <InlineNotice>{error}</InlineNotice>}
      </Section>

      <dialog
        ref={dialog}
        aria-labelledby="delete-snapshot"
        onClose={() => setConfirming(null)}
        className="m-auto w-[min(26rem,calc(100vw-2rem))] rounded-xl border border-field-border bg-menu p-5 text-text backdrop:bg-black/60"
      >
        <h2 id="delete-snapshot" className="text-lg font-semibold break-words">
          {copy.deleteTitle.replace("{name}", () => confirming?.name ?? "")}
        </h2>
        <p className="mt-1 text-sm text-text-secondary">{copy.deleteWarning}</p>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => dialog.current?.close()} disabled={pending}>
            {common.cancel}
          </Button>
          <Button variant="danger" onClick={() => confirming && remove(confirming.code)} disabled={pending}>
            {common.delete}
          </Button>
        </div>
      </dialog>
    </>
  );
}
