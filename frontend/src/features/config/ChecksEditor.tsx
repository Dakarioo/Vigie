import { Badge } from "../../components/ui";
import { CHECKS, type FieldDef } from "./fields";
import { Fields, type EditorState } from "./FieldEditor";
import { getPath } from "./values";

const enabledField = (id: string, title: string): FieldDef => ({
  path: `checks.${id}.enabled`,
  label: `Contrôle ${title.toLowerCase()}`,
  kind: "boolean",
});

export const CHECK_FIELDS: FieldDef[] = CHECKS.flatMap((check) => [
  enabledField(check.id, check.title),
  ...check.fields,
]);

/** The six checks of the engine, with what a change of threshold implies. */
export function ChecksEditor({ editor, open }: { editor: EditorState; open: boolean }) {
  return (
    <div className="checks-editor">
      {CHECKS.map((check) => {
        const own = editor.values[`checks.${check.id}.enabled`];
        const enabled = own
          ? own === "true"
          : getPath(editor.inherited, `checks.${check.id}.enabled`) === true;
        const fields = [enabledField(check.id, check.title), ...check.fields];
        const changed = fields.some((field) => editor.values[field.path]);
        const wrong = fields.some((field) => editor.errors[field.path]);
        return (
          <details key={check.id} open={open || changed || wrong}>
            <summary>
              <span>{check.title}</span>
              <Badge
                mark={enabled ? { tone: "success", sign: "✓" } : { tone: "neutral", sign: "○" }}
              >
                {enabled ? "Actif" : "Inactif"}
              </Badge>
              {changed && <span className="muted small">réglages propres</span>}
            </summary>
            <p>{check.explanation}</p>
            <Fields fields={fields} editor={editor} />
            <p className="muted small">{check.consequence}</p>
          </details>
        );
      })}
    </div>
  );
}
