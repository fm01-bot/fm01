import { Suspense } from "react";
import ModulePlaceholder from "@/components/guild/ModulePlaceholder";

/** The logging page of a server. Not built yet. */
export default function Page({ params }: PageProps<"/[lang]/[guildId]/logging">) {
  return (
    <Suspense fallback={null}>
      <ModulePlaceholder params={params} index={3} />
    </Suspense>
  );
}
