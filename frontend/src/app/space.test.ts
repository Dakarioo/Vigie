import { expect, it } from "vitest";

import { apiPath, isDemo } from "./space";

it("sends the requests of the demonstration to its own API", () => {
  expect(isDemo).toBe(false);
  expect(apiPath("/api/v1/sources", true)).toBe("/api/demo/v1/sources");
  expect(apiPath("/api/v1/sources", false)).toBe("/api/v1/sources");
  // The control of the demonstration belongs to the server, not to the simulated data.
  expect(apiPath("/api/v1/demo/stop", true)).toBe("/api/v1/demo/stop");
});
