import { Suspense } from "react";
import PageStub from "@/components/guild/PageStub";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/snapshots">) {
  return (
    <Suspense fallback={null}>
      <PageStub params={params} index={9} />
    </Suspense>
  );
}
