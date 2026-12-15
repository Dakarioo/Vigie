import { describe, expect, it } from "vitest";

import { ApiError } from "../../api/client";
import type { FieldDef } from "./fields";
import { buildConfig, fieldErrors, merge, readValues, toDisplay } from "./values";

const ratio: FieldDef = { path: "checks.volume.drop_ratio", label: "Baisse", kind: "ratio" };
const interval: FieldDef = { path: "interval_seconds", label: "Fréquence", kind: "duration" };
const statuses: FieldDef = { path: "checks.statuses", label: "Statuts", kind: "integers" };
const enabled: FieldDef = { path: "checks.volume.enabled", label: "Actif", kind: "boolean" };
const fields = [ratio, interval, statuses, enabled];

describe("configuration fields", () => {
  it("gives back the configuration it has read", () => {
    const config = {
      interval_seconds: 300,
      checks: { volume: { drop_ratio: 0.5, enabled: false }, statuses: [200, 206] },
    };
    const values = readValues(fields, config);
    expect(values["checks.volume.drop_ratio"]).toBe("50");
    expect(buildConfig({}, fields, values)).toEqual({
      config: { ...config, interval_seconds: "5min" },
      errors: {},
    });
  });

  it("does not send an empty field, so that inheritance is kept", () => {
    const base = { checks: { volume: { drop_ratio: 0.3 } }, parsing: { records_path: "$.a" } };
    const { config } = buildConfig(base, fields, {});
    expect(config).toEqual({ parsing: { records_path: "$.a" } });
    expect(base.checks.volume.drop_ratio).toBe(0.3);
  });

  it("reads French decimals and refuses what is not a value", () => {
    const { config, errors } = buildConfig({}, fields, {
      "checks.volume.drop_ratio": "12,5",
      interval_seconds: "souvent",
      "checks.statuses": "200, ok",
    });
    expect(config).toEqual({ checks: { volume: { drop_ratio: 0.125 } } });
    expect(Object.keys(errors)).toEqual(["interval_seconds", "checks.statuses"]);
  });

  it("displays a value with its unit, and says when there is none", () => {
    expect(toDisplay(interval, 300)).toBe("5 min");
    expect(toDisplay({ ...ratio, unit: "%" }, 0.5)).toBe("50 %");
    expect(toDisplay(ratio, null)).toBe("aucun");
    expect(toDisplay(enabled, false)).toBe("non");
  });

  it("merges inherited values without changing them", () => {
    const base = { a: { b: 1, c: 2 }, d: [1] };
    expect(merge(base, { a: { c: 3 }, d: [2] })).toEqual({ a: { b: 1, c: 3 }, d: [2] });
    expect(base.a.c).toBe(2);
  });

  it("places the refusals of the server under their field", () => {
    const refusal = new ApiError(422, "invalid", "refusé", [
      { field: "url", message: "interdite" },
    ]);
    expect(fieldErrors(refusal)).toEqual({ url: "interdite" });
    expect(fieldErrors(new Error("autre"))).toEqual({});
  });
});
