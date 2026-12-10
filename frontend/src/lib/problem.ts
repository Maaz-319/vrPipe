export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export function problemMessage(error: unknown, fallback = "Something went wrong."): string {
  if (typeof error === "object" && error !== null && "detail" in error) {
    if (typeof error.detail === "string") return error.detail;
  }
  if (error instanceof Error) return error.message;
  return fallback;
}

/** Returns the response data, or throws an `ApiError` carrying the problem `detail` and HTTP status. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.data !== undefined) return result.data;
  throw new ApiError(problemMessage(result.error), result.response.status);
}
