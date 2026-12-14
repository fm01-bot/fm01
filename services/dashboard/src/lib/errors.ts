import type { components } from "@fm01/api";

export type ErrorCode = components["schemas"]["ErrorCode"] | "api_unavailable";

/** A failed Dashboard API call. Branch on `code`; `message` is for logs. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: ErrorCode,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}
