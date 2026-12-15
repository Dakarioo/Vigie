import { describe, expect, it } from "vitest";

import {
  durationInput,
  formatBytes,
  formatDuration,
  formatMoment,
  formatRatio,
  formatSigned,
  plural,
} from "./format";

// Intl separates thousands and units with narrow or non-breaking spaces.
const plain = (text: string) => text.replace(/\s/g, " ");

describe("format", () => {
  it("never rounds an incomplete availability up to 100 %", () => {
    expect(plain(formatRatio(1))).toBe("100 %");
    expect(plain(formatRatio(0.99999))).toBe("99,99 %");
    expect(plain(formatRatio(0))).toBe("0 %");
  });

  it("writes every moment in UTC, with the day only when it is another one", () => {
    const now = "2026-12-15T18:00:00Z";
    expect(formatMoment("2026-12-15T00:05:00+01:00", now)).toContain("14 déc.");
    expect(formatMoment("2026-12-15T09:05:00Z", now)).toBe("09:05");
  });

  it("writes durations for a reader and for a field", () => {
    expect(formatDuration(59)).toBe("59 s");
    expect(formatDuration(3 * 3600 + 5 * 60)).toBe("3 h 05");
    expect(formatDuration(50 * 3600)).toBe("2 j 2 h");
    expect([90, 300, 3600, 172_800].map(durationInput)).toEqual(["90s", "5min", "1h", "2j"]);
  });

  it("writes sizes, signed values and plurals", () => {
    expect(plain(formatBytes(2048))).toBe("2 Ko");
    expect(formatSigned(-3)).toBe("−3");
    expect(formatSigned(0)).toBe("0");
    expect(plural(0, "source")).toBe("0 source");
    expect(plural(2, "vérification")).toBe("2 vérifications");
  });
});
