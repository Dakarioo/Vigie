import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";

import { actions, queries, useAction } from "../../api/queries";
import { formatDuration, plural } from "../../app/format";
import { INCIDENT_MARKS, labels, SEVERITY_MARKS } from "../../app/labels";
import { isRecorded } from "../../app/space";
import { ConfirmDialog } from "../../components/Dialog";
import { Timeline, type Event } from "../../components/Journal";
import { useSourceNames } from "../../components/SourceSelect";
import { ErrorNotice, QueryView } from "../../components/states";
import { useToast } from "../../components/Toast";
import { Badge, Button, Code, Definitions, Moment, Panel } from "../../components/ui";
import type { Incident, IncidentState } from "../../types/api";
import { Control } from "../config/FieldEditor";
import { Steps } from "../recorded/Steps";
import { readEvidence } from "./evidence";

type Decision = "acknowledge" | "close";

const STATE_TEXTS: Record<IncidentState, string> = {
  open: "L'incident sera résolu automatiquement quand le défaut aura disparu.",
  acknowledged:
    "L'écart reste présent. L'acquittement dit seulement que quelqu'un s'en occupe ; une aggravation rouvrirait l'incident.",
  resolved: "L'incident est terminé. Une récidive ouvrira un nouvel incident.",
};

export function IncidentDetail({ id }: { id: number }) {
  const incident = useQuery(queries.incident(id));
  return (
    <QueryView query={incident}>{(item) => <Detail key={item.id} incident={item} />}</QueryView>
  );
}

const events = (incident: Incident): Event[] =>
  (incident.events ?? []).map((event, index) => ({
    key: String(index),
    at: event.occurred_at,
    mark: INCIDENT_MARKS[event.to_state],
    title: labels.incidentEvents[event.kind],
    detail: event.note || undefined,
  }));

function Detail({ incident }: { incident: Incident }) {
  const [decision, setDecision] = useState<Decision | null>(null);
  const sources = useSourceNames();
  const evidence = readEvidence(incident.evidence ?? {});
  const end = incident.resolved_at ?? incident.last_observed_at;
  const observed = (Date.parse(end) - Date.parse(incident.first_detected_at)) / 1000;
  const facts: [ReactNode, ReactNode][] = [
    [
      "Source",
      <Link to={`/sources/${incident.source_id}`}>{sources.name(incident.source_id)}</Link>,
    ],
    ["Contrôle", labels.categories[incident.category]],
    ["Règle", <Code>{incident.rule}</Code>],
    ["Première détection", <Moment at={incident.first_detected_at} />],
    ["Dernière observation", <Moment at={incident.last_observed_at} />],
    ["Durée constatée", <span className="data">{formatDuration(observed)}</span>],
    ["Occurrences", <span className="data">{incident.occurrences}</span>],
  ];
  return (
    <>
      <Panel title={incident.title} className="incident">
        <p className="change-title">
          <Badge mark={INCIDENT_MARKS[incident.state]}>
            {labels.incidentStates[incident.state]}
          </Badge>
          <Badge mark={SEVERITY_MARKS[incident.severity]}>
            Gravité {labels.severities[incident.severity].toLowerCase()}
          </Badge>
        </p>
        <p>{incident.description}</p>
        <p className="muted">{STATE_TEXTS[incident.state]}</p>
        {evidence.length > 0 && (
          <>
            <h3>Preuves relevées</h3>
            <Definitions items={evidence} />
          </>
        )}
        <h3>Recommandation</h3>
        <p>{incident.recommendation}</p>
        {incident.category === "schema" && (
          <p>
            <Link to={`/mutations?source=${incident.source_id}`}>
              Comparer la structure et décider de la référence
            </Link>
          </p>
        )}
        {incident.state !== "resolved" && isRecorded && <Steps />}
        {incident.state !== "resolved" && !isRecorded && (
          <div className="decision">
            {incident.state === "open" && (
              <Button variant="primary" onClick={() => setDecision("acknowledge")}>
                Acquitter
              </Button>
            )}
            <Button onClick={() => setDecision("close")}>Clôturer manuellement</Button>
          </div>
        )}
      </Panel>
      <Panel title="Historique de l'incident" note="Heures UTC">
        <Timeline label="Transitions de l'incident" events={events(incident)} />
      </Panel>
      <Panel title="Faits">
        <Definitions items={facts} />
      </Panel>
      {decision && (
        <DecisionDialog incident={incident} decision={decision} onClose={() => setDecision(null)} />
      )}
    </>
  );
}

const DECISIONS = {
  acknowledge: {
    title: "Acquitter l'incident",
    confirm: "Acquitter",
    done: "Incident acquitté. L'écart reste présent.",
    text: "Acquitter indique que vous avez pris connaissance du défaut. L'incident reste actif, continue d'être observé et n'est pas résolu.",
  },
  close: {
    title: "Clôturer l'incident manuellement",
    confirm: "Clôturer l'incident",
    done: "Incident clôturé par votre décision.",
    text: "La clôture ne corrige rien : elle est enregistrée comme une décision manuelle. Si le défaut est toujours présent, la prochaine vérification ouvrira un nouvel incident.",
  },
};

function DecisionDialog({
  incident,
  decision,
  onClose,
}: {
  incident: Incident;
  decision: Decision;
  onClose: () => void;
}) {
  const [note, setNote] = useState("");
  const toast = useToast();
  const text = DECISIONS[decision];
  const apply = useAction(decision === "close" ? actions.closeIncident : actions.acknowledge, {
    onSuccess: () => {
      onClose();
      toast(text.done, "info");
    },
  });
  return (
    <ConfirmDialog
      title={text.title}
      confirm={text.confirm}
      busy={apply.isPending}
      onClose={onClose}
      onConfirm={() => apply.mutate({ id: incident.id, note })}
    >
      <p>
        <strong>{incident.title}</strong>, {plural(incident.occurrences, "occurrence")}
      </p>
      <p>{text.text}</p>
      <Control label="Note (facultative)" help="Conservée dans l'historique de l'incident.">
        {(props) => (
          <textarea
            {...props}
            rows={2}
            maxLength={500}
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
        )}
      </Control>
      <ErrorNotice error={apply.error} />
    </ConfirmDialog>
  );
}
