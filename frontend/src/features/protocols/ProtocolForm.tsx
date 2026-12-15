import { useMutation } from "@tanstack/react-query";
import { useRef, useState, type SyntheticEvent } from "react";
import { Link } from "react-router";

import { plural } from "../../app/format";
import { defaults } from "../../app/labels";
import { ErrorNotice, Notice } from "../../components/states";
import { Button, Panel } from "../../components/ui";
import type { ProtocolConfig, ProtocolView } from "../../types/api";
import { CHECK_FIELDS, ChecksEditor } from "../config/ChecksEditor";
import { Control, Field, Fields, type EditorState } from "../config/FieldEditor";
import { INTERVAL, RETRY } from "../config/fields";
import { buildConfig, fieldErrors, merge, readValues, without } from "../config/values";

const ALL_FIELDS = [INTERVAL, ...RETRY, ...CHECK_FIELDS];

interface ProtocolFormProps {
  /** Explicit values: those of the modified protocol, or nothing for a new one. */
  initial?: ProtocolView;
  parent: string;
  protocols: ProtocolView[];
  save: (config: ProtocolConfig) => Promise<ProtocolView>;
  onSaved: (id: string) => void;
}

/** Inheritance is kept as it is: a protocol only stores what differs from its parent. */
export function ProtocolForm({ initial, parent, protocols, save, onSaved }: ProtocolFormProps) {
  const base = initial?.config ?? {};
  const [name, setName] = useState(initial?.effective.name ?? "");
  const [id, setId] = useState(initial?.effective.id ?? "");
  const [description, setDescription] = useState(initial?.effective.description ?? "");
  const [model, setModel] = useState(initial ? (initial.effective.extends ?? "") : parent);
  const [values, setValues] = useState(() => readValues(ALL_FIELDS, base));
  const [localErrors, setLocalErrors] = useState<Record<string, string>>({});
  const form = useRef<HTMLFormElement>(null);

  const chosen = protocols.find((item) => item.effective.id === model);
  const inherited = merge(
    { checks: defaults.checks, retry: defaults.retry },
    chosen?.effective ?? {},
  );
  inherited.interval_seconds ??= defaults.intervalSeconds;

  const submit = useMutation({
    mutationFn: save,
    onSuccess: (saved) => onSaved(saved.effective.id),
  });
  const errors = { ...fieldErrors(submit.error), ...localErrors };
  const editor: EditorState = {
    values,
    errors,
    inherited,
    onChange: (path, value) => {
      setValues((current) => ({ ...current, [path]: value }));
      setLocalErrors((current) => without(current, path));
    },
  };
  const onSubmit = (event: SyntheticEvent) => {
    event.preventDefault();
    if (submit.isPending) return;
    const { config, errors: found } = buildConfig(base, ALL_FIELDS, values);
    if (!name.trim()) found.name = "un nom est attendu";
    if (!/^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/.test(id)) {
      found.id = "minuscules, chiffres et tirets sont attendus";
    }
    setLocalErrors(found);
    if (Object.keys(found).length > 0) {
      window.setTimeout(() => form.current?.querySelector<HTMLElement>("[aria-invalid]")?.focus());
      return;
    }
    submit.mutate({
      ...config,
      id,
      name: name.trim(),
      description: description.trim(),
      extends: model || null,
    });
  };
  const users = initial?.used_by ?? [];

  return (
    <form ref={form} onSubmit={onSubmit} noValidate className="form">
      {users.length > 0 && (
        <Notice tone="warning">
          {plural(users.length, "source suit", "sources suivent")} ce protocole :{" "}
          {users.map((item) => item.name).join(", ")}. Les nouveaux seuils s'appliqueront à leur
          prochaine vérification, sauf pour les valeurs propres à une source.
        </Notice>
      )}
      <Panel title="Protocole">
        <div className="field-grid">
          <Control label="Nom" error={errors.name}>
            {(props) => (
              <input
                {...props}
                type="text"
                required
                maxLength={120}
                value={name}
                onChange={(event) => {
                  // The identifier follows the name until it is written by hand.
                  if (!initial && id === slug(name)) setId(slug(event.target.value));
                  setName(event.target.value);
                }}
              />
            )}
          </Control>
          <Control
            label="Identifiant"
            error={errors.id}
            help={initial ? "Il ne change pas." : "Minuscules, chiffres et tirets."}
          >
            {(props) => (
              <input
                {...props}
                type="text"
                className="data"
                readOnly={!!initial}
                value={id}
                onChange={(event) => setId(event.target.value)}
              />
            )}
          </Control>
          <Control
            label="Base"
            error={errors.extends}
            help="Les champs laissés vides suivent cette base, y compris si elle change plus tard."
          >
            {(props) => (
              <span className="select">
                <select {...props} value={model} onChange={(event) => setModel(event.target.value)}>
                  <option value="">Réglages par défaut du moteur</option>
                  {protocols
                    .filter((item) => item.effective.id !== initial?.effective.id)
                    .map((item) => (
                      <option key={item.effective.id} value={item.effective.id}>
                        {item.effective.name}
                      </option>
                    ))}
                </select>
              </span>
            )}
          </Control>
          <Field field={INTERVAL} editor={editor} />
          <div className="field-wide">
            <Control label="Description" error={errors.description}>
              {(props) => (
                <textarea
                  {...props}
                  rows={2}
                  maxLength={1000}
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                />
              )}
            </Control>
          </div>
        </div>
      </Panel>
      <Panel title="Contrôles">
        <ChecksEditor editor={editor} open={false} />
        <details className="advanced">
          <summary>Nouvelles tentatives</summary>
          <Fields fields={RETRY} editor={editor} />
        </details>
      </Panel>
      <ErrorNotice error={submit.error} />
      {Object.keys(localErrors).length > 0 && (
        <div className="notice notice-error" role="alert">
          <span aria-hidden="true">×</span>
          <p>Certains champs sont à corriger avant de continuer.</p>
        </div>
      )}
      <div className="form-actions">
        <Link className="button button-quiet" to="/protocoles">
          Annuler
        </Link>
        <Button type="submit" variant="primary" busy={submit.isPending}>
          {initial ? "Enregistrer les modifications" : "Créer le protocole"}
        </Button>
      </div>
    </form>
  );
}

const slug = (text: string) =>
  text
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
