/**
 * The interface works on one of two spaces: the user's sources, or the demonstration. The address
 * decides once for the whole page, so that data of one space can never appear in the other.
 */
export const DEMO_BASE = "/demo";

export const isDemo = /^\/demo(\/|$)/.test(window.location.pathname);

export const basename = isDemo ? DEMO_BASE : "/";
export const spaceName = isDemo ? "Démonstration" : "Veille locale";

const CONTROL = /^\/api\/v1\/(demo|system\/health)/;

/** Address of the API for this space. The contract is the same for both. */
export function apiPath(path: string, demo = isDemo): string {
  return demo && !CONTROL.test(path) ? path.replace("/api/v1/", "/api/demo/v1/") : path;
}
