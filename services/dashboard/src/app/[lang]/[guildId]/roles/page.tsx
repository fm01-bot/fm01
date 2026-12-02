import { Suspense } from "react";
import ModulePlaceholder from "@/components/guild/ModulePlaceholder";

/** The roles page of a server. Not built yet. */
export default function Page({ params }: PageProps<"/[lang]/[guildId]/roles">) {
  return (
    <Suspense fallback={null}>
      <ModulePlaceholder params={params} index={5} />
    </Suspense>
  );
}
