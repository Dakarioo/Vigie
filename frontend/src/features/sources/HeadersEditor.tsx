import { Button } from "../../components/ui";

export interface HeaderLine {
  key: number;
  name: string;
  value: string;
}

/** Headers of the request. A secret is only ever written as a reference to a variable. */
export function HeadersEditor({
  lines,
  onChange,
  error,
}: {
  lines: HeaderLine[];
  onChange: (lines: HeaderLine[]) => void;
  error?: string | undefined;
}) {
  const update = (key: number, change: Partial<HeaderLine>) =>
    onChange(lines.map((line) => (line.key === key ? { ...line, ...change } : line)));
  return (
    <fieldset className="headers-editor">
      <legend>En-têtes HTTP</legend>
      <p className="field-help">
        N'écrivez jamais une clé ici. Définissez une variable d'environnement avant de lancer Vigie,
        puis citez son nom : <code>Bearer {"${MON_JETON}"}</code>. Sa valeur n'est ni affichée, ni
        enregistrée, ni exportée.
      </p>
      {lines.map((line, index) => (
        <div key={line.key} className="header-line">
          <input
            className="data"
            aria-label={`Nom de l'en-tête ${index + 1}`}
            placeholder="Authorization"
            value={line.name}
            onChange={(event) => update(line.key, { name: event.target.value })}
          />
          <input
            className="data"
            aria-label={`Valeur de l'en-tête ${index + 1}`}
            placeholder={"Bearer ${MON_JETON}"}
            autoComplete="off"
            value={line.value}
            onChange={(event) => update(line.key, { value: event.target.value })}
          />
          <Button
            variant="quiet"
            aria-label={`Retirer l'en-tête ${line.name || index + 1}`}
            onClick={() => onChange(lines.filter((item) => item.key !== line.key))}
          >
            Retirer
          </Button>
        </div>
      ))}
      <Button
        onClick={() =>
          onChange([
            ...lines,
            { key: Math.max(0, ...lines.map((line) => line.key)) + 1, name: "", value: "" },
          ])
        }
      >
        Ajouter un en-tête
      </Button>
      {error && (
        <p className="field-error" role="alert">
          <span aria-hidden="true">× </span>
          {error}
        </p>
      )}
    </fieldset>
  );
}
