import { Suspense } from "react";
import ModulePlaceholder from "@/components/guild/ModulePlaceholder";

/** The socials page of a server. Not built yet. */
export default function Page({ params }: PageProps<"/[lang]/[guildId]/socials">) {
  return (
    <Suspense fallback={null}>
      <ModulePlaceholder params={params} index={6} />
    </Suspense>
  );
}
