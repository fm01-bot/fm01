import { Suspense } from "react";
import ModulePlaceholder from "@/components/guild/ModulePlaceholder";

/** The moderation page of a server. Not built yet. */
export default function Page({ params }: PageProps<"/[lang]/[guildId]/moderation">) {
  return (
    <Suspense fallback={null}>
      <ModulePlaceholder params={params} index={4} />
    </Suspense>
  );
}
