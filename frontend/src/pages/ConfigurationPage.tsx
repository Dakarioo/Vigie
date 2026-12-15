import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, download, unwrap } from "../api/client";
import { queries, useAction } from "../api/queries";
import { formatBytes, formatDuration, formatFull, formatNumber, plural } from "../app/format";
import { isDemo } from "../app/space";
import { ErrorNotice, Notice, QueryView } from "../components/states";
import { useToast } from "../components/Toast";
import { Button, Code, Definitions, PageHeader, Panel } from "../components/ui";
import { Control } from "../features/config/FieldEditor";
import { MonitoringPanel } from "../features/observatory/monitoring";
import type { ImportPreview } from "../types/api";

export function ConfigurationPage() {
  return (
    <>
      <PageHeader
        title="Configuration"
        intro="Sources et protocoles dans un fichier, fonctionnement du serveur local."
      />
      <div className="columns">
        <div className="column-main">
          <ImportPanel />
          <ExportPanel />
        </div>
        <div className="column-side">
          <MonitoringPanel />
          <SystemPanel />
        </div>
      </div>
    </>
  );
}

const EXAMPLE = `version: 1
sources:
  - name: Catalogue
    type: rest_api
    format: json
    url: https://exemple.org/catalogue.json
    protocol: complet`;

/** Nothing is written before the person has seen what the file changes. */
function ImportPanel() {
  const [content, setContent] = useState("");
  const toast = useToast();
  const preview = useMutation({
    mutationFn: (text: string) =>
      unwrap(api.POST("/api/v1/config/preview", { body: { content: text } })),
  });
  const apply = useAction(
    (text: string) => unwrap(api.POST("/api/v1/config/import", { body: { content: text } })),
    {
      onSuccess: () => {
        toast("Configuration importée.");
        edit("");
      },
    },
  );
  const edit = (text: string) => {
    setContent(text);
    preview.reset();
    apply.reset();
  };
  const result = preview.data;
  const changes = result
    ? result.added.length + result.updated.length + result.protocols.length
    : 0;
  return (
    <Panel title="Importer un fichier YAML">
      <div className="form">
        <Control
          label="Fichier"
          help="Le fichier est lu par votre navigateur et transmis au serveur local seulement."
        >
          {(props) => (
            <input
              {...props}
              type="file"
              accept=".yaml,.yml"
              onChange={(event) => {
                const input = event.target;
                const file = input.files?.[0];
                if (file) void file.text().then(edit);
                input.value = "";
              }}
            />
          )}
        </Control>
        <Control
          label="Contenu"
          help="N'écrivez aucun secret : utilisez ${NOM_DE_VARIABLE}, lue dans l'environnement du serveur."
        >
          {(props) => (
            <textarea
              {...props}
              className="data"
              rows={12}
              spellCheck={false}
              placeholder={EXAMPLE}
              value={content}
              onChange={(event) => edit(event.target.value)}
            />
          )}
        </Control>
        <ErrorNotice error={preview.error ?? apply.error} />
        {result && <Preview result={result} />}
        <div className="form-actions">
          <Button
            variant={result?.valid ? "secondary" : "primary"}
            disabled={!content.trim()}
            busy={preview.isPending}
            onClick={() => preview.mutate(content)}
          >
            Vérifier le fichier
          </Button>
          {result?.valid && changes > 0 && (
            <Button variant="primary" busy={apply.isPending} onClick={() => apply.mutate(content)}>
              Appliquer {plural(changes, "changement")}
            </Button>
          )}
        </div>
      </div>
    </Panel>
  );
}

function Preview({ result }: { result: ImportPreview }) {
  if (!result.valid) {
    return (
      <div className="notice notice-error" role="alert">
        <span aria-hidden="true">×</span>
        <div>
          <p>{result.message}</p>
          <ul>
            {result.problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        </div>
      </div>
    );
  }
  const groups: [string, string[] | undefined][] = [
    ["Sources ajoutées", result.added],
    ["Sources remplacées", result.updated],
    ["Sources identiques", result.unchanged],
    ["Protocoles enregistrés", result.protocols],
  ];
  return (
    <div role="status">
      <Notice tone={result.updated.length ? "warning" : "success"}>
        <p>
          Le fichier est valide. Rien n'est encore modifié.
          {!!result.updated.length &&
            " Les sources remplacées prendront les réglages du fichier ; leur historique est conservé."}
        </p>
        <ul>
          {groups.map(
            ([label, names]) =>
              !!names?.length && (
                <li key={label}>
                  {label} : {names.join(", ")}
                </li>
              ),
          )}
        </ul>
        {result.settings_ignored && (
          <p>
            La section « settings » du fichier ne s'applique pas ici : ces réglages sont lus au
            démarrage de Vigie.
          </p>
        )}
      </Notice>
    </div>
  );
}

const FILES = [
  ["Configuration (YAML)", "/api/v1/config/export", {}],
  ["Vérifications (CSV)", "/api/v1/exports/checks", { format: "csv" }],
  ["Vérifications (JSON)", "/api/v1/exports/checks", { format: "json" }],
  ["Mesures (CSV)", "/api/v1/exports/checks", { format: "csv", metrics: true }],
  ["Mutations (CSV)", "/api/v1/exports/mutations", { format: "csv" }],
  ["Incidents (CSV)", "/api/v1/exports/incidents", { format: "csv" }],
] as const;

function ExportPanel() {
  const toast = useToast();
  const run = useMutation({
    mutationFn: ([, path, params]: (typeof FILES)[number]) => download(path, params),
    onSuccess: (name) => toast(`${name} a été téléchargé.`),
  });
  return (
    <Panel title="Exporter">
      <p>
        Les exports contiennent tout l'historique conservé. Les secrets en sont retirés : seuls les
        noms de variables d'environnement restent.
      </p>
      <div className="exports">
        {FILES.map((file) => (
          <Button key={file[0]} busy={run.isPending} onClick={() => run.mutate(file)}>
            {file[0]}
          </Button>
        ))}
      </div>
      <p className="muted small">
        Les pages Signaux, Mutations et Incidents exportent leur propre sélection. Le rapport
        Markdown se télécharge depuis la page d'une source.
      </p>
      <ErrorNotice error={run.error} />
    </Panel>
  );
}

function SystemPanel() {
  const info = useQuery(queries.info());
  return (
    <Panel title="Serveur local">
      <QueryView query={info}>
        {(data) => (
          <Definitions
            items={[
              ["Version", <span className="data">{data.version}</span>],
              ["Python", <span className="data">{data.python}</span>],
              ["Démarré", <span className="data">{formatFull(data.started_at)}</span>],
              [
                "Base de données",
                <>
                  <Code>{data.database}</Code>{" "}
                  <span className="data">{formatBytes(data.database_bytes)}</span>
                  {isDemo && " (temporaire)"}
                </>,
              ],
              ["Conservation", <span className="data">{data.retention_days} jours</span>],
              [
                "Vérifications simultanées",
                <span className="data">{data.max_concurrent_checks}</span>,
              ],
              ["Par serveur distant", <span className="data">{data.max_concurrent_per_host}</span>],
              [
                "Délai par défaut",
                <span className="data">{formatDuration(data.default_timeout_seconds)}</span>,
              ],
              [
                "Taille maximale lue",
                <span className="data">{formatNumber(data.max_response_size_mb)} Mo</span>,
              ],
            ]}
          />
        )}
      </QueryView>
      <p className="muted small">
        {isDemo
          ? "La démonstration utilise des réglages fixes et une base temporaire."
          : "Ces réglages viennent de la section « settings » de vigie.yaml, lue au démarrage."}
      </p>
    </Panel>
  );
}
