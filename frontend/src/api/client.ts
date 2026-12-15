import createClient from "openapi-fetch";

import { apiPath } from "../app/space";
import type { ErrorInfo } from "../types/api";
import type { paths } from "./schema";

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

const UNREACHABLE =
  "Le serveur local de Vigie ne répond pas. Vérifiez que « vigie app » est lancé.";

async function send(request: Request): Promise<Response> {
  const url = new URL(request.url);
  const { method, headers, signal } = request;
  // The body is read first: copied with the request it would be streamed, which browsers refuse
  // without HTTP/2.
  const body = method === "GET" ? undefined : await request.text();
  try {
    return await fetch(url.origin + apiPath(url.pathname) + url.search, {
      method,
      headers,
      signal,
      ...(body && { body }),
    });
  } catch (error) {
    if (request.signal.aborted) throw error;
    throw new ApiError(0, "unreachable", UNREACHABLE);
  }
}

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: send,
  // Lists are sent as repeated parameters, the way FastAPI reads them.
  querySerializer: { array: { style: "form", explode: true } },
});

type Result<T> = { data?: T; error?: unknown; response: Response };

function toError(status: number, body: unknown, retryAfter: string | null): ApiError {
  const info = (body as { error?: ErrorInfo } | undefined)?.error;
  return new ApiError(
    status,
    info?.code ?? "unexpected",
    info?.message ?? `Réponse inattendue du serveur local (${status}).`,
    info?.details ?? [],
    retryAfter ? Number(retryAfter) : undefined,
  );
}

/** Content of an answer, or an ApiError. */
export async function unwrap<T>(pending: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await pending;
  if (!response.ok) throw toError(response.status, error, response.headers.get("Retry-After"));
  return data as T;
}

type DownloadParam = string | number | boolean | null | undefined;

/** Download a file prepared by the server, under the name it gives. */
export async function download(
  path: string,
  params: Record<string, DownloadParam | DownloadParam[]> = {},
): Promise<string> {
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(params)) {
    for (const item of Array.isArray(value) ? value : [value]) {
      if (item !== undefined && item !== null && item !== "" && item !== false) {
        query.append(name, String(item));
      }
    }
  }
  const response = await send(new Request(`${window.location.origin}${path}?${query.toString()}`));
  if (!response.ok) {
    throw toError(
      response.status,
      await response.json().catch(() => undefined),
      response.headers.get("Retry-After"),
    );
  }
  const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") ?? "")?.[1];
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name ?? "vigie";
  link.click();
  URL.revokeObjectURL(url);
  return link.download;
}
