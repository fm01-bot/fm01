"use client";

import type { ReactNode } from "react";

export type Column<Row> = {
  key: string;
  header: ReactNode;
  cell: (row: Row) => ReactNode;
  /** Applied to the header and the cells, such as a width or `text-right`. */
  className?: string;
};

export function DataTable<Row>({
  columns,
  rows,
  rowKey,
  selectedKey,
  onRowClick,
  empty,
  "aria-label": label,
}: {
  columns: Column<Row>[];
  rows: Row[];
  rowKey: (row: Row) => string | number;
  selectedKey?: string | number | null;
  onRowClick?: (row: Row) => void;
  empty?: ReactNode;
  "aria-label"?: string;
}) {
  return (
    <div className="overflow-x-auto rounded-lg border border-field-border bg-field-fill">
      <table aria-label={label} className="w-full border-collapse text-left text-xs">
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.key} scope="col" className={`px-3 pt-2.5 pb-1.5 text-[0.6875rem] font-semibold whitespace-nowrap text-text-muted ${column.className ?? ""}`}>
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const key = rowKey(row);
            return (
              <tr
                key={key}
                tabIndex={onRowClick ? 0 : undefined}
                aria-selected={onRowClick ? key === selectedKey : undefined}
                onClick={
                  onRowClick &&
                  ((event) => {
                    // A control inside the row does its own job.
                    if (!(event.target as HTMLElement).closest("button, a, input, label")) onRowClick(row);
                  })
                }
                onKeyDown={
                  onRowClick &&
                  ((event) => {
                    if (event.target !== event.currentTarget || (event.key !== "Enter" && event.key !== " ")) return;
                    event.preventDefault();
                    onRowClick(row);
                  })
                }
                className={`border-t border-divider first:border-t-0 ${onRowClick ? "cursor-pointer hover:bg-fill" : ""} ${key === selectedKey ? "bg-fill" : ""}`}
              >
                {columns.map((column) => (
                  <td key={column.key} className={`h-9 px-3 py-1.5 ${column.className ?? ""}`}>
                    {column.cell(row)}
                  </td>
                ))}
              </tr>
            );
          })}
          {rows.length === 0 && (
            <tr>
              <td colSpan={columns.length} className="px-3 py-4 text-center text-text-muted">
                {empty}
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
