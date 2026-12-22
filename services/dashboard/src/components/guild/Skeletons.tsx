import type { ReactNode } from "react";
import {
  CardSkeleton,
  DividerSkeleton,
  FieldSkeleton,
  PageTitleSkeleton,
  SectionSkeleton,
  Skeleton,
  StatCardsSkeleton,
  TableSkeleton,
  ToggleRowSkeleton,
} from "@/components/ui/Skeleton";

function PageFrame({ children }: { children: ReactNode }) {
  return <div aria-busy="true">{children}</div>;
}

export function ServerSelectionSkeleton() {
  return (
    <main aria-busy="true" className="flex min-h-screen flex-col items-center px-4 pt-16 pb-4 text-center">
      <div className="absolute top-3 right-3">
        <Skeleton className="h-9 w-24 rounded-lg" />
      </div>
      <div className="flex w-full flex-1 flex-col items-center justify-center gap-6">
        <div className="flex flex-col items-center gap-2">
          <Skeleton className="h-10 w-60 rounded-lg" />
          <Skeleton className="h-5 w-72 max-w-full" />
        </div>
        <ul className="grid grid-cols-3 justify-center gap-x-2 gap-y-4 sm:grid-cols-[repeat(4,108px)] md:grid-cols-[repeat(6,108px)]">
          {Array.from({ length: 6 }, (_, i) => (
            <li key={i} className="flex flex-col items-center gap-2">
              <Skeleton className="size-[4.5rem] rounded-2xl" />
              <Skeleton className="h-4 w-20" />
            </li>
          ))}
        </ul>
      </div>
      <div className="flex gap-4 pt-10">
        <Skeleton className="h-3.5 w-24" />
        <Skeleton className="h-3.5 w-24" />
        <Skeleton className="h-3.5 w-20" />
      </div>
    </main>
  );
}

export function SignInSkeleton() {
  return (
    <main aria-busy="true" className="flex min-h-screen flex-col items-center px-4 pt-16 pb-4 text-center">
      <div className="absolute top-3 right-3">
        <Skeleton className="h-9 w-24 rounded-lg" />
      </div>
      <div className="flex flex-1 flex-col items-center justify-center gap-4">
        <Skeleton className="h-10 w-36 rounded-lg" />
        <Skeleton className="h-5 w-72 max-w-full" />
        <Skeleton className="h-10 w-28 rounded-lg" />
      </div>
      <div className="flex gap-4">
        <Skeleton className="h-3.5 w-24" />
        <Skeleton className="h-3.5 w-24" />
      </div>
    </main>
  );
}

export function GuildShellSkeleton() {
  return (
    <div aria-busy="true" className="min-h-screen md:[--sidebar-width:4.125rem] xl:[--sidebar-width:15.5rem]">
      <aside className="fixed inset-y-0 left-0 z-20 hidden h-dvh w-[var(--sidebar-width)] flex-col overflow-clip bg-surface-sidebar py-3 md:flex">
        <div className="mx-3 mb-2 flex h-9 shrink-0 items-center justify-between px-2">
          <div className="hidden items-center gap-2 xl:flex">
            <Skeleton className="size-5 rounded-full" />
            <Skeleton className="h-4 w-28" />
          </div>
          <Skeleton className="ml-auto size-7 rounded-md" />
        </div>
        <div className="flex min-h-0 flex-1 flex-col gap-1 px-3">
          {Array.from({ length: 10 }, (_, i) => (
            <div key={i} className="flex h-9 items-center gap-2.5 px-3">
              <Skeleton className="size-[1.125rem] shrink-0 rounded" />
              <Skeleton className="hidden h-4 w-28 xl:block" />
            </div>
          ))}
        </div>
        <div className="flex shrink-0 flex-col gap-1 px-3 pt-3">
          <div className="flex h-9 items-center gap-2.5 px-3">
            <Skeleton className="size-[1.125rem] shrink-0 rounded" />
            <Skeleton className="hidden h-4 w-20 xl:block" />
          </div>
          <div className="flex h-9 items-center gap-2.5 px-3">
            <Skeleton className="size-[1.125rem] shrink-0 rounded" />
            <Skeleton className="hidden h-4 w-28 xl:block" />
          </div>
        </div>
      </aside>

      <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 bg-bg px-4 md:hidden">
        <div className="flex items-center gap-2">
          <Skeleton className="size-6 rounded-full" />
          <Skeleton className="h-4 w-32" />
        </div>
        <Skeleton className="size-8 rounded-md" />
      </header>

      <main className="md:pl-[var(--sidebar-width)]">
        <div className="mx-auto w-full max-w-[40rem] px-4 pt-4 pb-80 sm:px-6 md:pt-8">
          <HomeSkeleton />
        </div>
      </main>
    </div>
  );
}

export function HomeSkeleton() {
  return (
    <PageFrame>
      <PageTitleSkeleton width="w-28" />
      <SectionSkeleton titleWidth="w-36" descWidth="w-72">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <FieldSkeleton labelWidth="w-16" />
          <FieldSkeleton labelWidth="w-20" />
        </div>
        <FieldSkeleton labelWidth="w-28" />
        <FieldSkeleton labelWidth="w-24" />
        <ToggleRowSkeleton titleWidth="w-24" />
        <ToggleRowSkeleton titleWidth="w-24" />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-32" descWidth="w-80">
        <div className="flex flex-col gap-2.5">
          {Array.from({ length: 6 }, (_, i) => (
            <div key={i} className="flex items-center gap-2.5">
              <Skeleton className="size-4 shrink-0 rounded-full" />
              <Skeleton className="h-4 w-64 max-w-full" />
            </div>
          ))}
        </div>
      </SectionSkeleton>
    </PageFrame>
  );
}

export function ConfigSkeleton() {
  return (
    <PageFrame>
      <PageTitleSkeleton width="w-44" />
      <SectionSkeleton titleWidth="w-24" descWidth="w-64">
        <FieldSkeleton labelWidth="w-16" />
        <ToggleRowSkeleton titleWidth="w-36" />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-28" descWidth="w-56">
        <FieldSkeleton labelWidth="w-20" />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-28" descWidth="w-72" toggle>
        <FieldSkeleton labelWidth="w-20" />
        <FieldSkeleton labelWidth="w-20" tall />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-32" descWidth="w-64">
        <TableSkeleton rows={3} cols={4} />
        <CardSkeleton>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <FieldSkeleton labelWidth="w-20" />
            <FieldSkeleton labelWidth="w-16" />
          </div>
          <FieldSkeleton labelWidth="w-24" />
        </CardSkeleton>
      </SectionSkeleton>
    </PageFrame>
  );
}

export function EconomySkeleton() {
  return (
    <PageFrame>
      <PageTitleSkeleton width="w-36" />
      <SectionSkeleton titleWidth="w-20" descWidth="w-64">
        <TableSkeleton rows={3} cols={4} />
        <CardSkeleton>
          <Skeleton className="h-4 w-24" />
          <div className="grid grid-cols-2 gap-3">
            <FieldSkeleton labelWidth="w-16" />
            <FieldSkeleton labelWidth="w-14" />
          </div>
          <FieldSkeleton labelWidth="w-24" />
          <FieldSkeleton labelWidth="w-14" />
          <Skeleton className="h-8 w-24 rounded-lg" />
        </CardSkeleton>
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-36" descWidth="w-64">
        <FieldSkeleton labelWidth="w-20" />
        <StatCardsSkeleton count={3} />
        <div className="grid grid-cols-2 gap-3">
          <FieldSkeleton labelWidth="w-16" />
          <FieldSkeleton labelWidth="w-16" />
        </div>
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-32" descWidth="w-56">
        <TableSkeleton rows={4} cols={5} />
      </SectionSkeleton>
    </PageFrame>
  );
}

export function LoggingSkeleton() {
  return (
    <PageFrame>
      <PageTitleSkeleton width="w-32" />
      <SectionSkeleton titleWidth="w-28" descWidth="w-72" toggle>
        <FieldSkeleton labelWidth="w-28" />
        <FieldSkeleton labelWidth="w-24" />
        <FieldSkeleton labelWidth="w-36" />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-24" descWidth="w-64">
        <FieldSkeleton labelWidth="w-20" />
        {Array.from({ length: 4 }, (_, i) => (
          <div key={i} className="flex h-11 items-center justify-between rounded-lg border border-field-border bg-field-fill px-3.5">
            <Skeleton className="h-4 w-32" />
            <Skeleton className="h-4 w-12" />
          </div>
        ))}
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-40" descWidth="w-72">
        <TableSkeleton rows={3} cols={3} />
      </SectionSkeleton>
    </PageFrame>
  );
}

export function ModerationSkeleton() {
  return (
    <PageFrame>
      <PageTitleSkeleton width="w-40" />
      <SectionSkeleton titleWidth="w-24" descWidth="w-64">
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
          <FieldSkeleton labelWidth="w-14" />
          <FieldSkeleton labelWidth="w-14" />
          <FieldSkeleton labelWidth="w-16" />
        </div>
        <TableSkeleton rows={4} cols={5} />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-36" descWidth="w-72" toggle>
        <Skeleton className="h-8 w-24" />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-32" descWidth="w-72">
        <div className="h-[2.375rem] w-full animate-pulse rounded-lg border border-field-border bg-field-fill" />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-28" descWidth="w-72" toggle>
        <CardSkeleton>
          <ToggleRowSkeleton titleWidth="w-28" subtitle={false} />
          <div className="h-[2.375rem] w-full animate-pulse rounded-lg border border-field-border bg-field-fill" />
        </CardSkeleton>
        <CardSkeleton>
          <ToggleRowSkeleton titleWidth="w-28" subtitle={false} />
          <div className="h-[2.375rem] w-full animate-pulse rounded-lg border border-field-border bg-field-fill" />
        </CardSkeleton>
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-24" descWidth="w-64" toggle>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <FieldSkeleton labelWidth="w-20" />
          <FieldSkeleton labelWidth="w-24" />
          <FieldSkeleton labelWidth="w-24" />
          <FieldSkeleton labelWidth="w-20" />
        </div>
        <TableSkeleton rows={2} cols={4} />
      </SectionSkeleton>
    </PageFrame>
  );
}

export function RolesSkeleton() {
  return (
    <PageFrame>
      <PageTitleSkeleton width="w-24" />
      <SectionSkeleton titleWidth="w-28" descWidth="w-64">
        <FieldSkeleton labelWidth="w-20" />
        <FieldSkeleton labelWidth="w-16" />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-28" descWidth="w-72">
        <TableSkeleton rows={2} cols={3} />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <FieldSkeleton labelWidth="w-14" />
          <FieldSkeleton labelWidth="w-20" />
        </div>
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-36" descWidth="w-64">
        <TableSkeleton rows={3} cols={5} />
        <Skeleton className="h-7 w-24 rounded-lg" />
      </SectionSkeleton>
    </PageFrame>
  );
}

export function SocialsSkeleton() {
  return (
    <PageFrame>
      <PageTitleSkeleton width="w-56" />
      <SectionSkeleton titleWidth="w-24" descWidth="w-72">
        <TableSkeleton rows={3} cols={4} />
        <CardSkeleton>
          <Skeleton className="h-4 w-24" />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <FieldSkeleton labelWidth="w-20" />
            <FieldSkeleton labelWidth="w-20" />
          </div>
          <FieldSkeleton labelWidth="w-20" />
          <Skeleton className="h-8 w-24 rounded-lg" />
        </CardSkeleton>
      </SectionSkeleton>
    </PageFrame>
  );
}

export function ProtectionSkeleton() {
  return (
    <PageFrame>
      <PageTitleSkeleton width="w-36" />
      <SectionSkeleton titleWidth="w-32" descWidth="w-72" toggle>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <FieldSkeleton labelWidth="w-20" />
          <FieldSkeleton labelWidth="w-24" />
          <FieldSkeleton labelWidth="w-16" />
          <FieldSkeleton labelWidth="w-20" />
        </div>
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-24" descWidth="w-64" toggle>
        <FieldSkeleton labelWidth="w-28" />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-24" descWidth="w-72" toggle>
        <div className="h-[2.375rem] w-full animate-pulse rounded-lg border border-field-border bg-field-fill" />
      </SectionSkeleton>
    </PageFrame>
  );
}

export function LevelingSkeleton() {
  return (
    <PageFrame>
      <PageTitleSkeleton width="w-32" />
      <SectionSkeleton titleWidth="w-24" descWidth="w-64" toggle>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <FieldSkeleton labelWidth="w-16" />
          <FieldSkeleton labelWidth="w-16" />
          <FieldSkeleton labelWidth="w-20" />
          <FieldSkeleton labelWidth="w-24" />
        </div>
        <ToggleRowSkeleton titleWidth="w-28" />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-36" descWidth="w-64">
        <FieldSkeleton labelWidth="w-20" />
        <FieldSkeleton labelWidth="w-20" tall />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-24" descWidth="w-64">
        <TableSkeleton rows={3} cols={3} />
      </SectionSkeleton>
      <DividerSkeleton />
      <SectionSkeleton titleWidth="w-32" descWidth="w-56">
        <TableSkeleton rows={4} cols={5} />
      </SectionSkeleton>
    </PageFrame>
  );
}

export function SnapshotsSkeleton() {
  return (
    <PageFrame>
      <PageTitleSkeleton width="w-36" />
      <SectionSkeleton titleWidth="w-28" descWidth="w-80">
        <TableSkeleton rows={3} cols={5} />
        <Skeleton className="h-3.5 w-64 max-w-full" />
      </SectionSkeleton>
    </PageFrame>
  );
}
