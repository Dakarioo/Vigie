import { formatCount, formatRatio } from "../../app/format";
import { typeLabel } from "../../app/labels";

const DELIMITERS: Record<string, string> = {
  ",": "virgule",
  ";": "point-virgule",
  "\t": "tabulation",
  "|": "barre verticale",
};

function read(name: string, value: unknown): string {
  switch (name) {
    case "types":
      return typeLabel(value as string[]);
    case "presence_ratio":
      return `présent à ${formatRatio(value as number)}`;
    case "null_ratio":
      return `nul à ${formatRatio(value as number)}`;
    case "observations":
      return `sur ${formatCount(value as number)} observations`;
    case "order":
      return (value as string[]).join(", ");
    case "delimiter":
      return DELIMITERS[value as string] ?? String(value);
    default:
      return String(value);
  }
}

/** One side of a mutation, as the engine recorded it. Nothing recorded means an absent field. */
export function describeState(values: unknown): string {
  if (typeof values !== "object" || values === null) return "absent";
  return (
    Object.entries(values)
      .map(([name, value]) => read(name, value))
      .join(", ") || "absent"
  );
}
