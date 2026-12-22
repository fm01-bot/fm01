import type { ReactNode } from "react";

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`animate-pulse rounded-md bg-fill ${className}`} />;
}

export function PageTitleSkeleton({ width = "w-44" }: { width?: string }) {
  return <Skeleton className={`mb-6 h-[1.95rem] rounded-lg ${width}`} />;
}

export function DividerSkeleton() {
  return <hr className="my-6 border-divider" />;
}

export function SectionSkeleton({
  titleWidth = "w-36",
  descWidth = "w-72",
  toggle = false,
  children,
}: {
  titleWidth?: string;
  descWidth?: string;
  toggle?: boolean;
  children?: ReactNode;
}) {
  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-col gap-1.5">
        <div className="flex items-center justify-between gap-3">
          <Skeleton className={`h-6 ${titleWidth}`} />
          {toggle && <Skeleton className="h-5 w-9 shrink-0 rounded-full" />}
        </div>
        {descWidth && <Skeleton className={`h-3.5 max-w-full ${descWidth}`} />}
      </div>
      {children}
    </section>
  );
}

export function FieldSkeleton({ labelWidth = "w-24", tall = false }: { labelWidth?: string; tall?: boolean }) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <Skeleton className={`h-3.5 ${labelWidth}`} />
      <div className={`w-full animate-pulse rounded-lg border border-field-border bg-field-fill ${tall ? "h-20" : "h-[2.375rem]"}`} />
    </div>
  );
}

export function ToggleRowSkeleton({ titleWidth = "w-32", subtitle = true }: { titleWidth?: string; subtitle?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-4 py-0.5">
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <Skeleton className={`h-4 ${titleWidth}`} />
        {subtitle && <Skeleton className="h-3 w-56 max-w-full" />}
      </div>
      <Skeleton className="h-5 w-9 shrink-0 rounded-full" />
    </div>
  );
}

export function TableSkeleton({ rows = 3, cols = 4 }: { rows?: number; cols?: number }) {
  const widths = ["w-28", "w-20", "w-24", "w-16", "w-14"];
  return (
    <div className="overflow-hidden rounded-lg border border-field-border bg-field-fill">
      <div className="flex items-center gap-4 px-3.5 py-2.5">
        {Array.from({ length: cols }, (_, col) => (
          <Skeleton key={col} className={`h-3 ${widths[col % widths.length]} ${col === 0 ? "flex-1 max-w-36" : ""}`} />
        ))}
      </div>
      {Array.from({ length: rows }, (_, row) => (
        <div key={row} className="flex items-center gap-4 border-t border-divider px-3.5 py-3">
          {Array.from({ length: cols }, (_, col) => (
            <Skeleton key={col} className={`h-4 ${widths[(col + row) % widths.length]} ${col === 0 ? "flex-1 max-w-44" : ""}`} />
          ))}
        </div>
      ))}
    </div>
  );
}

export function CardSkeleton({ children }: { children?: ReactNode }) {
  return <div className="flex flex-col gap-3 rounded-lg border border-field-border bg-field-fill p-3">{children}</div>;
}

export function StatCardsSkeleton({ count = 3 }: { count?: number }) {
  return (
    <div className={`grid grid-cols-1 gap-3 ${count === 3 ? "sm:grid-cols-3" : ""}`}>
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="flex min-w-0 flex-1 flex-col gap-2 rounded-lg border border-field-border bg-field-fill px-3 py-2.5">
          <Skeleton className="h-3 w-14" />
          <Skeleton className="h-6 w-24" />
        </div>
      ))}
    </div>
  );
}
