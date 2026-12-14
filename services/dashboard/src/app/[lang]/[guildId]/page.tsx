import { Suspense } from "react";
import PageStub from "@/components/guild/PageStub";

export default function Page({ params }: PageProps<"/[lang]/[guildId]">) {
  return (
    <Suspense fallback={null}>
      <PageStub params={params} index={0} />
    </Suspense>
  );
}
