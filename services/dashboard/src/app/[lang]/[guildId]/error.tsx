"use client";

import { useTransition } from "react";
import { useRouter } from "next/navigation";
import { Button, InlineNotice, useUiCopy } from "@/components/ui";

export default function GuildError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const ui = useUiCopy();

  function retry() {
    startTransition(() => {
      router.refresh();
      reset();
    });
  }

  return (
    <div className="flex flex-col items-start gap-4 py-8">
      <InlineNotice>{ui.genericError}</InlineNotice>
      <Button variant="outline" disabled={pending} onClick={retry}>
        {ui.retry}
      </Button>
    </div>
  );
}
