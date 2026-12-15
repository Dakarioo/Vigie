import { useId, type ReactNode } from "react";

import type { FieldDef } from "./fields";
import { toDisplay, type FieldValues } from "./values";
import { getPath } from "./values";

export interface EditorState {
  values: FieldValues;
  errors: FieldValues;
  inherited: unknown;
  onChange: (path: string, value: string) => void;
}

interface ControlProps {
  label: string;
  help?: ReactNode;
  error?: string | undefined;
  children: (props: {
    id: string;
    "aria-describedby": string | undefined;
    "aria-invalid": true | undefined;
  }) => ReactNode;
}

/** Label above, help below, then the error with its sign: the same order everywhere. */
export function Control({ label, help, error, children }: ControlProps) {
  const id = useId();
  const described = [help && `${id}-aide`, error && `${id}-erreur`].filter(Boolean).join(" ");
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children({
        id,
        "aria-describedby": described || undefined,
        "aria-invalid": error ? true : undefined,
      })}
      {help && (
        <p id={`${id}-aide`} className="field-help">
          {help}
        </p>
      )}
      {error && (
        <p id={`${id}-erreur`} className="field-error">
          <span aria-hidden="true">× </span>
          {error}
        </p>
      )}
    </div>
  );
}

export function Field({ field, editor }: { field: FieldDef; editor: EditorState }) {
  const value = editor.values[field.path] ?? "";
  const change = (next: string) => editor.onChange(field.path, next);
  const default_ = toDisplay(field, getPath(editor.inherited, field.path));
  const choices =
    field.kind === "boolean"
      ? [
          { value: "true", label: "Oui" },
          { value: "false", label: "Non" },
        ]
      : field.options;
  return (
    <Control
      label={field.unit ? `${field.label} (${field.unit})` : field.label}
      help={
        <>
          {field.help} {!choices && <>Par défaut : {default_}.</>}
        </>
      }
      error={editor.errors[field.path]}
    >
      {(props) =>
        choices ? (
          <span className="select">
            <select {...props} value={value} onChange={(event) => change(event.target.value)}>
              <option value="">Par défaut : {default_}</option>
              {choices.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </span>
        ) : field.kind === "list" ? (
          <textarea
            {...props}
            rows={3}
            className="data"
            value={value}
            placeholder={field.example}
            onChange={(event) => change(event.target.value)}
          />
        ) : (
          <input
            {...props}
            type="text"
            className="data"
            inputMode={
              field.kind === "integer"
                ? "numeric"
                : field.kind === "decimal" || field.kind === "ratio"
                  ? "decimal"
                  : undefined
            }
            value={value}
            placeholder={field.example ?? default_}
            onChange={(event) => change(event.target.value)}
          />
        )
      }
    </Control>
  );
}

export function Fields({ fields, editor }: { fields: FieldDef[]; editor: EditorState }) {
  return (
    <div className="field-grid">
      {fields.map((field) => (
        <Field key={field.path} field={field} editor={editor} />
      ))}
    </div>
  );
}
