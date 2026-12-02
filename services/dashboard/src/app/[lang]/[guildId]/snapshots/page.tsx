import { Suspense } from "react";
import ModulePlaceholder from "@/components/guild/ModulePlaceholder";

/** The snapshots page of a server. Not built yet. */
export default function Page({ params }: PageProps<"/[lang]/[guildId]/snapshots">) {
  return (
    <Suspense fallback={null}>
      <ModulePlaceholder params={params} index={9} />
    </Suspense>
  );
}
