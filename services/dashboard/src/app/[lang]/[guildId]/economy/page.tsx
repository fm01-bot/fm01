import { Suspense } from "react";
import ModulePlaceholder from "@/components/guild/ModulePlaceholder";

/** The economy page of a server. Not built yet. */
export default function Page({ params }: PageProps<"/[lang]/[guildId]/economy">) {
  return (
    <Suspense fallback={null}>
      <ModulePlaceholder params={params} index={2} />
    </Suspense>
  );
}
