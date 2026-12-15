/** Rows of the schema comparator: two lists of paths merged into one tree. */
import type { FieldProfile, SchemaMutation, StructureComparison } from "../../types/api";

export interface Row {
  path: string;
  /** Last segment, which is what distinguishes the field from its neighbours. */
  name: string;
  depth: number;
  before: FieldProfile | undefined;
  after: FieldProfile | undefined;
  mutations: SchemaMutation[];
  /** Ancestor whose mutation explains this difference. The engine reports it only once. */
  covered: string | undefined;
}

const SEGMENT = /\.([^.[\]{}]+)|\['((?:\\.|[^'\\])*)'\]|\[\]|\{\}/y;

/** « $.products[].price » gives « products », « [] », « price ». */
export function segments(path: string): string[] {
  if (!path.startsWith("$")) return [path]; // a CSV column, whatever its name contains
  const found: string[] = [];
  SEGMENT.lastIndex = 1;
  for (let match = SEGMENT.exec(path); match; match = SEGMENT.exec(path)) {
    found.push(match[1] ?? match[2]?.replace(/\\(.)/g, "$1") ?? match[0]);
  }
  return found;
}

const isInside = (parts: string[], ancestor: string[]) =>
  parts.length > ancestor.length && ancestor.every((part, index) => parts[index] === part);

function compare(a: string[], b: string[]): number {
  for (let index = 0; index < Math.min(a.length, b.length); index += 1) {
    const [left = "", right = ""] = [a[index], b[index]];
    if (left !== right) return left < right ? -1 : 1;
  }
  return a.length - b.length;
}

export function buildRows({ before, after, mutations }: StructureComparison): Row[] {
  const old = new Map(before.fields.map((field) => [field.path, field]));
  const current = new Map(after.fields.map((field) => [field.path, field]));
  const byPath = new Map<string, SchemaMutation[]>();
  for (const mutation of mutations) {
    byPath.set(mutation.field, [...(byPath.get(mutation.field) ?? []), mutation]);
  }
  // A CSV file keeps the order of its columns, the removed ones first.
  const columns = [...new Set([...(before.column_order ?? []), ...(after.column_order ?? [])])];
  const parts = new Map([...old.keys(), ...current.keys()].map((path) => [path, segments(path)]));
  const of = (path: string) => parts.get(path) ?? [];
  const paths = [...parts.keys()].sort((a, b) =>
    columns.length ? columns.indexOf(a) - columns.indexOf(b) : compare(of(a), of(b)),
  );
  return paths.map((path) => {
    const found = byPath.get(path) ?? [];
    const oneSide = !old.has(path) || !current.has(path);
    const ancestors = [...byPath.keys()].filter((key) => isInside(of(path), segments(key)));
    return {
      path,
      name: of(path).at(-1) ?? path,
      depth: Math.max(0, of(path).length - 1),
      before: old.get(path),
      after: current.get(path),
      mutations: found,
      covered:
        oneSide && found.length === 0
          ? ancestors.sort((a, b) => b.length - a.length)[0]
          : undefined,
    };
  });
}

/** Changes about the file itself: column order, delimiter, encoding, format. */
export function documentChanges({
  before,
  after,
  mutations,
}: StructureComparison): SchemaMutation[] {
  const known = new Set([...before.fields, ...after.fields].map((field) => field.path));
  return mutations.filter((mutation) => !known.has(mutation.field));
}

/** Rows to keep when only the differences are displayed: they stay under their ancestors. */
export function changedRows(rows: Row[]): Row[] {
  const changed = rows.filter((row) => row.mutations.length > 0 || row.covered);
  return rows.filter(
    (row) =>
      changed.includes(row) ||
      changed.some((other) => isInside(segments(other.path), segments(row.path))),
  );
}
