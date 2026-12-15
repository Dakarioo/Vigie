import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link } from "react-router";

import { queries } from "../../api/queries";
import { formatBytes, formatCount, formatDuration, formatFull, formatMs } from "../../app/format";
import { CHECK_MARKS, labels, OUTCOME_MARKS } from "../../app/labels";
import { Dialog } from "../../components/Dialog";
import { QueryView } from "../../components/states";
import { Badge, Code, Definitions, Moment } from "../../components/ui";
import type { CheckResult } from "../../types/api";

const METRICS: Record<string, [string, (value: number) => string]> = {
  latency_ms: ["Latence", formatMs],
  ttfb_ms: ["Premier octet reçu après", formatMs],
  response_bytes: ["Taille de la réponse", formatBytes],
  transferred_bytes: ["Octets transférés", formatBytes],
  record_count: ["Enregistrements reçus", formatCount],
  announced_total: ["Total annoncé par la source", formatCount],
  column_count: ["Colonnes", formatCount],
  field_count: ["Champs de la structure", formatCount],
  data_age_seconds: ["Âge des données", formatDuration],
};

/** Conclusions of each check. There is deliberately no global score. */
export function Verdicts({ check }: { check: CheckResult }) {
  if (!check.checks?.length) return null;
  return (
    <ul className="verdicts">
      {check.checks.map((verdict) => (
        <li key={verdict.check}>
          <span>{labels.categories[verdict.check]}</span>
          <Badge mark={CHECK_MARKS[verdict.status]}>{labels.checkStatuses[verdict.status]}</Badge>
          <p>{verdict.message}</p>
        </li>
      ))}
    </ul>
  );
}

export function CheckDialog({ runId, onClose }: { runId: string; onClose: () => void }) {
  const detail = useQuery(queries.check(runId));
  return (
    <Dialog title="Détail de la vérification" onClose={onClose} wide>
      <QueryView query={detail}>
        {({ check, mutations }) => {
          const facts: [ReactNode, ReactNode][] = [
            ["Déclenchement", labels.triggers[check.trigger]],
            ["Statut HTTP", <span className="data">{check.http_status ?? "n. d."}</span>],
          ];
          const measured = new Map(check.metrics?.map((metric) => [metric.name, metric.value]));
          for (const [name, [label, format]] of Object.entries(METRICS)) {
            const value = measured.get(name);
            if (value !== undefined)
              facts.push([label, <span className="data">{format(value)}</span>]);
          }
          if (check.content_state)
            facts.push(["Contenu", labels.contentStates[check.content_state]]);
          if (check.not_modified) facts.push(["Réponse 304", "contenu certifié identique"]);
          facts.push(["Identifiant", <Code>{check.run_id}</Code>]);
          return (
            <>
              <p>
                <Badge mark={OUTCOME_MARKS[check.outcome]}>{labels.outcomes[check.outcome]}</Badge>{" "}
                {check.source_name}, le {formatFull(check.started_at)}
              </p>
              {check.message && (
                <p className="code-block data">
                  {check.error && <strong>{labels.errors[check.error]}</strong>} {check.message}
                </p>
              )}
              <Definitions items={facts} />
              <h3>Contrôles</h3>
              {check.checks?.length ? (
                <Verdicts check={check} />
              ) : (
                <p>Aucun contrôle n'a pu être évalué.</p>
              )}
              {(check.attempts?.length ?? 0) > 1 && (
                <>
                  <h3>Tentatives</h3>
                  <ol className="attempts">
                    {check.attempts?.map((attempt) => (
                      <li key={attempt.number}>
                        <Moment at={attempt.started_at} seconds />{" "}
                        {attempt.error ? labels.errors[attempt.error] : "Réponse reçue"}
                        {attempt.http_status && (
                          <span className="data"> {attempt.http_status}</span>
                        )}
                      </li>
                    ))}
                  </ol>
                </>
              )}
              {mutations.length > 0 && (
                <>
                  <h3>Mutations détectées</h3>
                  <ul>
                    {mutations.map((mutation) => (
                      <li key={mutation.id}>{mutation.description}</li>
                    ))}
                  </ul>
                  <Link to={`/mutations?source=${check.source_id}`}>Voir les écarts</Link>
                </>
              )}
            </>
          );
        }}
      </QueryView>
    </Dialog>
  );
}
