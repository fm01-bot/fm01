"use client";

import { Button, InlineNotice, useUiCopy } from "@/components/ui";

export default function GuildError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const ui = useUiCopy();
  return (
    <div className="flex flex-col items-start gap-4 py-8">
      <InlineNotice>{ui.genericError}</InlineNotice>
      <Button variant="outline" onClick={reset}>
        {ui.retry}
      </Button>
    </div>
  );
}
