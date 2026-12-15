import type { ErrorInfo } from "../types/api";

/** Refusal explained by the server, or failure to reach it (status 0). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: ErrorInfo["details"] = [],
    readonly retryAfter?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Where the data come from: the same requests, answered by the local server or by the records. */
export type Provider = (request: Request) => Promise<Response>;
