/**
 * The interface works on one of two spaces: the user's sources, or the demonstration. The address
 * decides once for the whole page, so that data of one space can never appear in the other.
 */
export const DEMO_BASE = "/demo";

/**
 * The public demonstration is another build of the same interface (`npm run build:demo`). It has
 * no server: it reads results recorded by the engine, see src/api/demo. The constant is replaced
 * during the build, so that each distribution only contains its own code.
 */
export const isRecorded = import.meta.env.VITE_APP_MODE === "demo";

export const isDemo = isRecorded || /^\/demo(\/|$)/.test(window.location.pathname);

export const basename = isDemo ? DEMO_BASE : "/";
export const spaceName = isDemo ? "Démonstration" : "Veille locale";

const CONTROL = /^\/api\/v1\/(demo|system\/health)/;

/** Address of the API for this space. The contract is the same for both. */
export function apiPath(path: string, demo = isDemo): string {
  return demo && !CONTROL.test(path) ? path.replace("/api/v1/", "/api/demo/v1/") : path;
}
