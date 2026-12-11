import type { Problem } from "@/lib/api/client";

export type ProblemCode = Problem["code"];

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: ProblemCode | null = null,
    readonly title: string | null = null,
  ) {
    super(message);
  }
}

function isProblem(value: unknown): value is Problem {
  return (
    typeof value === "object" &&
    value !== null &&
    "detail" in value &&
    typeof value.detail === "string" &&
    "code" in value &&
    typeof value.code === "string" &&
    "title" in value &&
    typeof value.title === "string"
  );
}

export function problemMessage(error: unknown, fallback = "Something went wrong."): string {
  if (typeof error === "object" && error !== null && "detail" in error) {
    if (typeof error.detail === "string") return error.detail;
  }
  if (error instanceof Error) return error.message;
  return fallback;
}

/** Returns the response data, or throws an `ApiError` carrying the problem `detail`, `code`, `title` and HTTP status. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.data !== undefined) return result.data;
  const problem = isProblem(result.error) ? result.error : null;
  throw new ApiError(
    problem?.detail ?? problemMessage(result.error),
    result.response.status,
    problem?.code ?? null,
    problem?.title ?? null,
  );
}

export function isApiError(error: unknown, ...codes: ProblemCode[]): error is ApiError {
  return error instanceof ApiError && (codes.length === 0 || (error.code !== null && codes.includes(error.code)));
}
