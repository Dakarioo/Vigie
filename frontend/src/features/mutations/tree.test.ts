import { describe, expect, it } from "vitest";

import { answer } from "../../test/server";
import type { StructureComparison } from "../../types/api";
import { buildRows, changedRows, documentChanges, segments } from "./tree";

const comparison = answer(
  "/sources/catalogue/schema/comparison?against=baseline",
) as StructureComparison;

describe("schema comparator", () => {
  it("splits JSON paths, quoted keys included, and leaves CSV columns whole", () => {
    expect(segments("$.products[].price")).toEqual(["products", "[]", "price"]);
    expect(segments("$['a.b']['l\\'eau']")).toEqual(["a.b", "l'eau"]);
    expect(segments("prix.ht")).toEqual(["prix.ht"]);
  });

  it("merges both structures and attaches each change to its field", () => {
    const rows = buildRows(comparison);
    const row = (path: string) => rows.find((item) => item.path === path);
    expect(rows).toHaveLength(12);
    expect(row("$.products[].price")?.mutations.map((item) => item.kind)).toEqual(["type_changed"]);
    expect(row("$.products[].currency")?.before).toBeUndefined();
    // A parent always comes before its children.
    const paths = rows.map((item) => item.path);
    expect(paths.indexOf("$.products[]")).toBeLessThan(paths.indexOf("$.products[].price"));
  });

  it("keeps the ancestors of the changed fields", () => {
    expect(changedRows(buildRows(comparison)).map((row) => row.path)).toEqual([
      "$",
      "$.products",
      "$.products[]",
      "$.products[].currency",
      "$.products[].price",
    ]);
  });

  it("explains a missing field by its removed ancestor, reported once by the engine", () => {
    const removed = structuredClone(comparison);
    const [first] = removed.mutations;
    if (!first) throw new Error("the recorded comparison has no change");
    removed.after.fields = removed.after.fields.filter((field) => !field.path.includes("stock"));
    removed.mutations = [{ ...first, kind: "field_removed", field: "$.products[].stock" }];
    const child = buildRows(removed).find((row) => row.path === "$.products[].stock.quantity");
    expect(child?.covered).toBe("$.products[].stock");
  });

  it("separates the changes of the file from those of its fields", () => {
    const [first] = comparison.mutations;
    if (!first) throw new Error("the recorded comparison has no change");
    const order = { ...first, kind: "column_order_changed", field: "(colonnes)" } as const;
    expect(documentChanges({ ...comparison, mutations: [first, order] })).toEqual([order]);
  });
});
