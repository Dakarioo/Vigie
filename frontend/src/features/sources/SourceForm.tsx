import { useMutation } from "@tanstack/react-query";
import { useRef, useState, type SyntheticEvent } from "react";
import { Link } from "react-router";

import { api, unwrap } from "../../api/client";
import { defaults, labels } from "../../app/labels";
import { ErrorNotice } from "../../components/states";
import { Button, Panel } from "../../components/ui";
import type { ProtocolView, SourceConfig, SourceType } from "../../types/api";
import { CHECK_FIELDS, ChecksEditor } from "../config/ChecksEditor";
import { Control, Field, Fields, type EditorState } from "../config/FieldEditor";
import { INTERVAL, PARSING_CSV, PARSING_JSON, RETRY, type FieldDef } from "../config/fields";
import {
  buildConfig,
  fieldErrors,
  merge,
  readValues,
  type Config,
  without,
} from "../config/values";
import { HeadersEditor, type HeaderLine } from "./HeadersEditor";
import { ProbePanel } from "./ProbePanel";

const FORMATS = {
  rest_api: "json",
  json_file: "json",
  csv_file: "csv",
  http_endpoint: "http",
} as const;
const TIMEOUT: FieldDef = {
  path: "timeout_seconds",
  label: "Délai maximal",
  kind: "decimal",
  unit: "s",
  help: "Au-delà, la source est considérée comme ne répondant pas.",
};
const CONDITIONAL: FieldDef = {
  path: "conditional_requests",
  label: "Requêtes conditionnelles",
  kind: "boolean",
  help: "Évite de retélécharger un contenu inchangé (ETag, Last-Modified).",
};
const ALL_FIELDS = [
  INTERVAL,
  TIMEOUT,
  CONDITIONAL,
  ...RETRY,
  ...PARSING_JSON,
  ...PARSING_CSV,
  ...CHECK_FIELDS,
];

interface SourceFormProps {
  /** Explicit values of an existing source, or nothing for a creation. */
  initial?: Config;
  protocols: ProtocolView[];
  defaultTimeout: number;
  save: (config: SourceConfig) => Promise<unknown>;
  onSaved: (id: string) => void;
  cancelTo: string;
}

export function SourceForm({
  initial,
  protocols,
  defaultTimeout,
  save,
  onSaved,
  cancelTo,
}: SourceFormProps) {
  const base = initial ?? {};
  const text = (key: string) => (typeof base[key] === "string" ? base[key] : "");
  const [name, setName] = useState(text("name"));
  const [id, setId] = useState(text("id"));
  const [description, setDescription] = useState(text("description"));
  const [url, setUrl] = useState(text("url"));
  const [type, setType] = useState<SourceType>((text("type") || "rest_api") as SourceType);
  const [method, setMethod] = useState(text("method") || "GET");
  const [protocol, setProtocol] = useState(initial ? text("protocol") : "complet");
  const [headers, setHeaders] = useState<HeaderLine[]>(() =>
    Object.entries((base.headers ?? {}) as Record<string, string>).map(([key, value], index) => ({
      key: index,
      name: key,
      value,
    })),
  );
  const [values, setValues] = useState(() => readValues(ALL_FIELDS, base));
  const [localErrors, setLocalErrors] = useState<Record<string, string>>({});
  const form = useRef<HTMLFormElement>(null);

  const format = FORMATS[type];
  const chosen = protocols.find((item) => item.effective.id === protocol);
  const inherited = merge(
    {
      checks: defaults.checks,
      retry: defaults.retry,
      parsing: defaults.parsing,
      interval_seconds: defaults.intervalSeconds,
      timeout_seconds: defaultTimeout,
      conditional_requests: true,
    },
    chosen?.effective ?? {},
  );
  // A protocol without frequency leaves the default one.
  inherited.interval_seconds ??= defaults.intervalSeconds;

  const build = (): SourceConfig | null => {
    const { config, errors } = buildConfig(base, ALL_FIELDS, values);
    const missing = {
      ...(!name.trim() && { name: "un nom est attendu" }),
      ...(!url.trim() && { url: "une adresse est attendue" }),
    };
    const found = { ...errors, ...missing };
    setLocalErrors(found);
    if (Object.keys(found).length > 0) {
      window.setTimeout(() => form.current?.querySelector<HTMLElement>("[aria-invalid]")?.focus());
      return null;
    }
    const optional = { description: description.trim(), id: id.trim(), protocol };
    for (const [key, value] of Object.entries(optional)) {
      if (value) config[key] = value;
      else Reflect.deleteProperty(config, key);
    }
    const lines = headers.filter((line) => line.name.trim());
    if (lines.length) {
      config.headers = Object.fromEntries(lines.map((line) => [line.name.trim(), line.value]));
    } else Reflect.deleteProperty(config, "headers");
    const parsing = config.parsing as Config | undefined;
    if (format !== "csv" && parsing) Reflect.deleteProperty(parsing, "csv");
    return {
      ...config,
      name: name.trim(),
      url: url.trim(),
      type,
      format,
      method: format === "http" ? method : "GET",
      // The server derives the identifier from the name when it is missing.
    } as SourceConfig;
  };

  const probe = useMutation({
    mutationFn: (config: SourceConfig) =>
      unwrap(api.POST("/api/v1/sources/probe", { body: config })),
  });
  const submit = useMutation({
    mutationFn: save,
    onSuccess: (result) => onSaved((result as { source: { id: string } }).source.id),
  });
  const error = submit.error ?? probe.error;
  const errors = { ...fieldErrors(error), ...localErrors };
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
    probe.reset();
    const config = build();
    if (config) submit.mutate(config);
  };
  const parsing = format === "json" ? PARSING_JSON : format === "csv" ? PARSING_CSV : [];

  return (
    <form ref={form} onSubmit={onSubmit} noValidate className="form">
      <Panel title="Source">
        <div className="field-grid">
          <Control label="Nom" error={errors.name}>
            {(props) => (
              <input
                {...props}
                type="text"
                required
                maxLength={120}
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            )}
          </Control>
          <Control
            label="Identifiant"
            error={errors.id}
            help={
              initial
                ? "L'identifiant relie la source à son historique : il ne change pas."
                : "Facultatif. Déduit du nom : minuscules, chiffres et tirets."
            }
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
          <Control label="Type" error={errors.type ?? errors.format}>
            {(props) => (
              <span className="select">
                <select
                  {...props}
                  value={type}
                  onChange={(event) => setType(event.target.value as SourceType)}
                >
                  {Object.entries(labels.sourceTypes).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </span>
            )}
          </Control>
          {format === "http" && (
            <Control label="Méthode" error={errors.method}>
              {(props) => (
                <span className="select">
                  <select
                    {...props}
                    value={method}
                    onChange={(event) => setMethod(event.target.value)}
                  >
                    <option>GET</option>
                    <option>HEAD</option>
                  </select>
                </span>
              )}
            </Control>
          )}
          <div className="field-wide">
            <Control
              label="Adresse"
              error={errors.url}
              help="http ou https. Les adresses locales et privées sont refusées. Un paramètre secret s'écrit avec une variable d'environnement : ?api_key=${MA_CLE}."
            >
              {(props) => (
                <input
                  {...props}
                  type="url"
                  required
                  className="data"
                  placeholder="https://exemple.org/donnees.json"
                  value={url}
                  onChange={(event) => setUrl(event.target.value)}
                />
              )}
            </Control>
          </div>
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
        <HeadersEditor lines={headers} onChange={setHeaders} error={errors.headers} />
      </Panel>

      <Panel title="Surveillance">
        <div className="field-grid">
          <Control
            label="Protocole"
            error={errors.protocol}
            help={
              chosen
                ? chosen.effective.description
                : "Les réglages par défaut du moteur s'appliquent."
            }
          >
            {(props) => (
              <span className="select">
                <select
                  {...props}
                  value={protocol}
                  onChange={(event) => setProtocol(event.target.value)}
                >
                  <option value="">Réglages par défaut</option>
                  {protocols.map((item) => (
                    <option key={item.effective.id} value={item.effective.id}>
                      {item.effective.name}
                    </option>
                  ))}
                </select>
              </span>
            )}
          </Control>
          <Field field={INTERVAL} editor={editor} />
          <Field field={TIMEOUT} editor={editor} />
          <Field field={CONDITIONAL} editor={editor} />
        </div>
        <h3 className="panel-subtitle">Contrôles</h3>
        <p className="muted">
          Un champ vide suit le protocole. Une valeur saisie ici ne concerne que cette source.
        </p>
        <ChecksEditor editor={editor} open={false} />
        <details className="advanced">
          <summary>Nouvelles tentatives</summary>
          <Fields fields={RETRY} editor={editor} />
        </details>
      </Panel>

      {parsing.length > 0 && (
        <Panel title={format === "json" ? "Lecture du JSON" : "Lecture du CSV"}>
          <Fields fields={parsing} editor={editor} />
        </Panel>
      )}

      {probe.data && <ProbePanel result={probe.data} />}
      <ErrorNotice error={error} />
      {Object.keys(localErrors).length > 0 && (
        <div className="notice notice-error" role="alert">
          <span aria-hidden="true">×</span>
          <p>Certains champs sont à corriger avant de continuer.</p>
        </div>
      )}
      <div className="form-actions">
        <Link className="button button-quiet" to={cancelTo}>
          Annuler
        </Link>
        <Button
          busy={probe.isPending}
          onClick={() => {
            submit.reset();
            const config = build();
            if (config) probe.mutate(config);
          }}
        >
          {probe.isPending ? "Test en cours" : "Tester sans enregistrer"}
        </Button>
        <Button type="submit" variant="primary" busy={submit.isPending}>
          {initial ? "Enregistrer les modifications" : "Enregistrer la source"}
        </Button>
      </div>
    </form>
  );
}
