import { Suspense } from "react";
import PageStub from "@/components/guild/PageStub";

export default function Page({ params }: PageProps<"/[lang]/[guildId]/levels">) {
  return (
    <Suspense fallback={null}>
      <PageStub params={params} index={8} />
    </Suspense>
  );
}
