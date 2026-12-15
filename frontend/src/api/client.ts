import createClient from "openapi-fetch";

import { isRecorded } from "../app/space";
import type { ErrorInfo } from "../types/api";
import { sendToRecords } from "./demo/provider";
import { ApiError, type Provider } from "./errors";
import { sendToServer } from "./local";
import type { paths } from "./schema";

export { ApiError };

/** Every page reads through this function: nothing else knows where the data come from. */
const send: Provider = isRecorded ? sendToRecords : sendToServer;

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
