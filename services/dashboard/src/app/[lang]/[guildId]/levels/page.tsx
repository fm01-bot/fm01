import { Suspense } from "react";
import ModulePlaceholder from "@/components/guild/ModulePlaceholder";

/** The levels page of a server. Not built yet. */
export default function Page({ params }: PageProps<"/[lang]/[guildId]/levels">) {
  return (
    <Suspense fallback={null}>
      <ModulePlaceholder params={params} index={8} />
    </Suspense>
  );
}
