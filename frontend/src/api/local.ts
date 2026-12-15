import { apiPath } from "../app/space";
import { ApiError, type Provider } from "./errors";

const UNREACHABLE =
  "Le serveur local de Vigie ne répond pas. Vérifiez que « vigie app » est lancé.";

/** Local mode: the server started by « vigie app », on this computer. */
export const sendToServer: Provider = async (request) => {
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
};
