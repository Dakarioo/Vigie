import { useState } from "react";

import { formatFull, formatRatio, plural } from "../../app/format";
import { labels, SEVERITY_MARKS, typeLabel, type Mark } from "../../app/labels";
import { EmptyState } from "../../components/states";
import { Badge, cx, Missing } from "../../components/ui";
import type {
  FieldProfile,
  MutationKind,
  SchemaMutation,
  StructureComparison,
} from "../../types/api";
import { buildRows, changedRows, documentChanges, type Row } from "./tree";

/** Direction of a change, written before its name. */
const CHANGE_SIGNS: Record<MutationKind, string> = {
  field_added: "+",
  field_discovered: "+",
  field_removed: "−",
  type_added: "→",
  type_removed: "→",
  type_changed: "→",
  structure_changed: "→",
  nullability_changed: "→",
  presence_changed: "→",
  column_order_changed: "↕",
  rename_suspected: "?",
  format_changed: "→",
};

const ORDER = ["critical", "high", "medium", "low", "info"];
export const bySeverity = (a: SchemaMutation, b: SchemaMutation) =>
  ORDER.indexOf(a.severity) - ORDER.indexOf(b.severity);

export const changeMark = (mutation: SchemaMutation): Mark => ({
  tone: SEVERITY_MARKS[mutation.severity].tone,
  sign: CHANGE_SIGNS[mutation.kind],
});

function Profile({ field }: { field: FieldProfile | undefined }) {
  if (!field) return <Missing>absent</Missing>;
  const presence = field.observations ? field.present / field.observations : 1;
  const nulls = field.present ? field.nulls / field.present : 0;
  const notes = [
    presence < 1 && `présent à ${formatRatio(presence)}`,
    nulls > 0 && (nulls === 1 ? "toujours nul" : `nul à ${formatRatio(nulls)}`),
  ].filter(Boolean);
  return (
    <>
      <span className="data">{typeLabel(field.types)}</span>
      {notes.length > 0 && <span className="cell-detail">{notes.join(", ")}</span>}
    </>
  );
}

interface Selection {
  selected: SchemaMutation | undefined;
  onSelect: (mutation: SchemaMutation) => void;
}

export function Comparator({
  comparison,
  ...selection
}: Selection & { comparison: StructureComparison }) {
  const rows = buildRows(comparison);
  const others = documentChanges(comparison);
  const count = comparison.mutations.length;
  const [choice, setChoice] = useState<boolean | null>(null);
  // A long document is first reduced to what matters.
  const onlyChanges = choice ?? (count > 0 && rows.length > 30);
  const shown = onlyChanges ? changedRows(rows) : rows;
  const reference =
    comparison.reference === "baseline" ? "Référence approuvée" : "Structure précédente";
  return (
    <>
      <div className="comparator-tools">
        <p className="muted">
          {plural(rows.length, "champ")}, {count ? plural(count, "écart") : "aucun écart"}
        </p>
        <label className="check">
          <input
            type="checkbox"
            checked={onlyChanges}
            disabled={count === 0}
            onChange={(event) => setChoice(event.target.checked)}
          />
          Seulement les écarts
        </label>
      </div>
      {others.length > 0 && (
        <ul className="rows">
          {others.map((mutation) => (
            <li key={mutation.kind + mutation.field}>
              <ChangeButton mutation={mutation} {...selection} />
              <span>{mutation.description}</span>
            </li>
          ))}
        </ul>
      )}
      {rows.length === 0 ? (
        <EmptyState image="journal-vierge" title="Aucun champ à comparer" compact />
      ) : (
        <div className="table-scroll">
          <table className="table comparator">
            <caption className="sr-only">
              Comparaison des champs entre {reference.toLowerCase()} et la dernière observation
            </caption>
            <thead>
              <tr>
                <th scope="col">Champ</th>
                <th scope="col" title={formatFull(comparison.before_at)}>
                  {reference}
                </th>
                <th scope="col" title={formatFull(comparison.after_at)}>
                  Dernière observation
                </th>
                <th scope="col">Écart</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((row) => (
                <FieldRow key={row.path} row={row} {...selection} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function FieldRow({ row, ...selection }: Selection & { row: Row }) {
  const main = [...row.mutations].sort(bySeverity)[0];
  return (
    <tr className={cx(main && `change-${changeMark(main).tone}`, row.covered && "change-covered")}>
      <th scope="row" title={row.path}>
        <span className="data tree-name" data-depth={Math.min(row.depth, 6)}>
          {row.name}
        </span>
        {row.depth > 0 && <span className="sr-only">, chemin {row.path}</span>}
      </th>
      <td>
        <Profile field={row.before} />
      </td>
      <td>
        <Profile field={row.after} />
      </td>
      <td>
        {row.mutations.map((mutation) => (
          <ChangeButton key={mutation.kind} mutation={mutation} {...selection} />
        ))}
        {row.covered && <span className="muted small">inclus dans {row.covered}</span>}
        {!main && !row.covered && <span className="muted small">identique</span>}
      </td>
    </tr>
  );
}

function ChangeButton({ mutation, selected, onSelect }: Selection & { mutation: SchemaMutation }) {
  return (
    <button
      type="button"
      className="change"
      aria-pressed={mutation === selected}
      onClick={() => onSelect(mutation)}
    >
      <Badge mark={changeMark(mutation)}>{labels.mutations[mutation.kind]}</Badge>
      <span className="sr-only">
        , gravité {labels.severities[mutation.severity].toLowerCase()}
      </span>
    </button>
  );
}
