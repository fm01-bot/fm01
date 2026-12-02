import { Suspense } from "react";
import ModulePlaceholder from "@/components/guild/ModulePlaceholder";

/** The protection page of a server. Not built yet. */
export default function Page({ params }: PageProps<"/[lang]/[guildId]/protection">) {
  return (
    <Suspense fallback={null}>
      <ModulePlaceholder params={params} index={7} />
    </Suspense>
  );
}
