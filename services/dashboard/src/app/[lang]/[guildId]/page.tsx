import { Suspense } from "react";
import ModulePlaceholder from "@/components/guild/ModulePlaceholder";

/** `/<guildId>`: the server's overview. Not built yet. */
export default function Page({ params }: PageProps<"/[lang]/[guildId]">) {
  return (
    <Suspense fallback={null}>
      <ModulePlaceholder params={params} index={0} />
    </Suspense>
  );
}
