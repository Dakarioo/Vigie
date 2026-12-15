import { describe, expect, it } from "vitest";

import { nearest, niceTicks, segments, timeTicks } from "./scale";

describe("scale", () => {
  it("always starts at zero and covers the maximum", () => {
    for (const maximum of [0.3, 7, 249, 1999, 48_000]) {
      const ticks = niceTicks(maximum);
      expect(ticks[0]).toBe(0);
      expect(ticks.at(-1)).toBeGreaterThanOrEqual(maximum);
      expect(ticks.length).toBeLessThanOrEqual(6);
    }
    expect(niceTicks(0)).toEqual([0, 1]);
  });

  it("labels hours within two days and dates beyond", () => {
    const day = 86_400_000;
    const start = Date.parse("2026-12-01T00:00:00Z");
    expect(timeTicks(start, start + day, 3).map((tick) => tick.label)).toEqual([
      "00:00",
      "12:00",
      "00:00",
    ]);
    expect(timeTicks(start, start + 30 * day, 2)[1]?.label).toBe("31 déc.");
  });

  it("finds the closest point", () => {
    expect([-5, 4, 6, 99].map((target) => nearest([0, 10, 20], target))).toEqual([0, 0, 1, 2]);
  });

  it("breaks the line on a missing value and on an unobserved period", () => {
    const points = [1, 2, null, 4, 5, 6].map((value, index) => ({ at: index * 10, value }));
    const groups = segments(points, [{ start: 41, end: 48 }]);
    expect(groups.map((group) => group.map((point) => point.value))).toEqual([[1, 2], [4, 5], [6]]);
  });
});
