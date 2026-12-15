import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { download } from "../api/client";
import { actions, queries, useAction } from "../api/queries";
import {
  formatCount,
  formatDuration,
  formatMoment,
  formatMs,
  formatRatio,
  plural,
} from "../app/format";
import { INCIDENT_MARKS, labels, OUTCOME_MARKS, SEVERITY_MARKS } from "../app/labels";
import { AvailabilityStrip, SlotLegend, StripAxis } from "../charts/AvailabilityStrip";
import { isRecorded } from "../app/space";
import { allOr } from "../components/SourceSelect";
import { EmptyState, ErrorNotice, Notice, QueryView } from "../components/states";
import { useToast } from "../components/Toast";
import {
  Badge,
  Button,
  ButtonLink,
  Code,
  Definitions,
  Figures,
  Missing,
  Moment,
  PageHeader,
  Pagination,
  Panel,
  Select,
} from "../components/ui";
import { CheckDialog, Verdicts } from "../features/sources/CheckDialog";
import { DeleteSource } from "../features/sources/DeleteSource";
import { SourceBadge } from "../features/sources/status";
import { useFilters } from "../hooks/useFilters";
import type { Outcome, SourceDetail } from "../types/api";

const PAGE_SIZE = 10;

export function SourcePage() {
  const { id = "" } = useParams();
  const source = useQuery(queries.source(id));
  return <QueryView query={source}>{(detail) => <Detail key={id} detail={detail} />}</QueryView>;
}

function Detail({ detail }: { detail: SourceDetail }) {
  const { source } = detail;
  const { get, set } = useFilters();
  const navigate = useNavigate();
  const toast = useToast();
  const [deleting, setDeleting] = useState(false);
  const check = useAction(actions.check, {
    onSuccess: (result) =>
      toast(
        `Vérification terminée : ${labels.outcomes[result.outcome].toLowerCase()}.`,
        result.outcome === "available" ? "success" : "warning",
      ),
  });
  const toggle = useAction(source.enabled ? actions.disable : actions.enable, {
    onSuccess: () =>
      toast(
        source.enabled
          ? "Source désactivée. Son historique est conservé."
          : "Source activée. Elle sera vérifiée pendant la surveillance.",
        "info",
      ),
  });
  const report = useAction(() =>
    download(`/api/v1/sources/${source.id}/report`, { period: "30d" }),
  );
  const last = source.last_check;
  const running = check.isPending || source.running;

  return (
    <>
      <p className="breadcrumb">
        <Link to="/sources">Sources</Link>
      </p>
      <PageHeader title={source.name} intro={source.description}>
        <SourceBadge source={source} />
        {!isRecorded && (
          <>
            <ButtonLink to={`/sources/${source.id}/modifier`}>Modifier</ButtonLink>
            <Button variant="primary" busy={running} onClick={() => check.mutate(source.id)}>
              {running ? "Vérification en cours" : "Vérifier maintenant"}
            </Button>
          </>
        )}
      </PageHeader>
      <ErrorNotice error={check.error ?? toggle.error ?? report.error} />
      {!source.enabled && (
        <Notice>
          Cette source est désactivée : la surveillance l'ignore. Vous pouvez toujours la vérifier à
          la demande.
        </Notice>
      )}
      <Figures
        label="Mesures de la source"
        items={[
          {
            label: "Disponibilité sur 24 h",
            value:
              source.timeline?.availability == null
                ? "Inconnue"
                : formatRatio(source.timeline.availability),
            note: source.timeline?.evaluable
              ? `${source.timeline.reachable} sur ${plural(source.timeline.evaluable, "vérification")}`
              : "aucune vérification évaluable",
          },
          {
            label: "Dernière latence",
            value: last?.latency_ms == null ? "n. d." : formatCount(last.latency_ms),
            unit: last?.latency_ms == null ? undefined : "ms",
            note: last
              ? last.http_status
                ? `HTTP ${last.http_status}`
                : last.message
              : "jamais vérifiée",
          },
          {
            label: "Incidents actifs",
            value: source.active_incidents,
            tone: source.active_incidents ? "error" : undefined,
            note: <Link to={`/incidents?source=${source.id}`}>Voir les incidents</Link>,
          },
          {
            label: "Dernier contrôle",
            value: last ? formatMoment(last.at) : "jamais",
            unit: last ? "UTC" : undefined,
            note: source.next_check_at
              ? `prochain à ${formatMoment(source.next_check_at)}`
              : isRecorded
                ? "résultat enregistré"
                : "aucun contrôle planifié",
          },
        ]}
      />
      {source.timeline && (
        <Panel title="Disponibilité sur 24 heures" note={<SlotLegend invalid />}>
          <AvailabilityStrip timeline={source.timeline} name={source.name} tall />
          <StripAxis timeline={source.timeline} ticks={5} />
          <p>
            <Link to={`/signaux?source=${source.id}&periode=24h`}>Voir tous les signaux</Link>
          </p>
        </Panel>
      )}
      <div className="columns">
        <div className="column-main">
          <LastCheck detail={detail} />
          <History
            sourceId={source.id}
            onOpen={(run) => set({ controle: run }, { keepPage: true })}
          />
          <RecentIncidents sourceId={source.id} />
        </div>
        <div className="column-side">
          <ConfigurationPanel detail={detail} />
          <ReferencePanel sourceId={source.id} />
          <Panel title="Actions">
            <div className="stack">
              <Button busy={report.isPending} onClick={() => report.mutate(undefined)}>
                Télécharger le rapport (30 jours)
              </Button>
              {!isRecorded && (
                <>
                  <Button busy={toggle.isPending} onClick={() => toggle.mutate(source.id)}>
                    {source.enabled ? "Désactiver la source" : "Activer la source"}
                  </Button>
                  <Button variant="danger" onClick={() => setDeleting(true)}>
                    Supprimer la source
                  </Button>
                </>
              )}
            </div>
          </Panel>
        </div>
      </div>
      {deleting && (
        <DeleteSource
          id={source.id}
          name={source.name}
          onClose={() => setDeleting(false)}
          onDeleted={() => void navigate("/sources", { replace: true })}
        />
      )}
      {get("controle") && (
        <CheckDialog
          runId={get("controle")}
          onClose={() => set({ controle: null }, { keepPage: true })}
        />
      )}
    </>
  );
}

function LastCheck({ detail }: { detail: SourceDetail }) {
  const last = detail.source.last_check;
  const latest = useQuery({ ...queries.check(last?.run_id ?? ""), enabled: !!last });
  return (
    <Panel title="Dernier contrôle" note={last && <Moment at={last.at} seconds />}>
      {last ? (
        <QueryView query={latest}>
          {({ check }) => (
            <>
              {check.message && <p className="code-block data">{check.message}</p>}
              <Verdicts check={check} />
            </>
          )}
        </QueryView>
      ) : (
        <EmptyState image="journal-vierge" title="Cette source n'a jamais été vérifiée." compact>
          <p>Son état est inconnu. Lancez une première vérification.</p>
        </EmptyState>
      )}
    </Panel>
  );
}

function ConfigurationPanel({ detail: { source, effective } }: { detail: SourceDetail }) {
  const protocols = useQuery(queries.protocols());
  const protocol = protocols.data?.find((item) => item.effective.id === source.protocol);
  return (
    <Panel title="Configuration">
      <Definitions
        items={[
          ["Adresse", <Code>{source.url}</Code>],
          ["Type", labels.sourceTypes[source.type]],
          ["Méthode", <Code>{effective.method}</Code>],
          [
            "Protocole",
            source.protocol ? (
              <Link to={`/protocoles?protocole=${source.protocol}`}>
                {protocol?.effective.name ?? source.protocol}
              </Link>
            ) : (
              "réglages par défaut"
            ),
          ],
          ["Fréquence", <span className="data">{formatDuration(source.interval_seconds)}</span>],
          [
            "Délai maximal",
            <span className="data">
              {effective.timeout_seconds ? formatDuration(effective.timeout_seconds) : "par défaut"}
            </span>,
          ],
          ["Tentatives", <span className="data">{effective.retry?.max_attempts}</span>],
          ["En-têtes", Object.keys(effective.headers ?? {}).join(", ") || "aucun"],
          ["Identifiant", <Code>{source.id}</Code>],
          ["Créée", <Moment at={source.created_at} />],
          ["Modifiée", <Moment at={source.updated_at} />],
        ]}
      />
    </Panel>
  );
}

function History({ sourceId, onOpen }: { sourceId: string; onOpen: (run: string) => void }) {
  const { get, set, page, setPage } = useFilters();
  const outcome = get("resultat");
  const checks = useQuery(
    queries.checks(sourceId, {
      page,
      page_size: PAGE_SIZE,
      ...(outcome && { outcome: [outcome as Outcome] }),
    }),
  );
  return (
    <Panel
      title="Historique des vérifications"
      note={
        <Select
          label="Résultat"
          value={outcome}
          options={allOr("Tous les résultats", labels.outcomes)}
          onChange={(value) => set({ resultat: value })}
        />
      }
    >
      <QueryView query={checks}>
        {({ items, total }) =>
          items.length === 0 ? (
            <EmptyState image="journal-vierge" title="Aucune vérification enregistrée." compact />
          ) : (
            <>
              <div className="table-scroll">
                <table className="table">
                  <caption className="sr-only">
                    Vérifications, de la plus récente à la plus ancienne
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Date (UTC)</th>
                      <th scope="col">Résultat</th>
                      <th scope="col">Détail</th>
                      <th scope="col" className="cell-number">
                        Latence
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((item) => (
                      <tr key={item.run_id}>
                        <td>
                          <button
                            type="button"
                            className="link"
                            onClick={() => onOpen(item.run_id)}
                          >
                            <Moment at={item.started_at} seconds />
                          </button>
                        </td>
                        <td>
                          <Badge mark={OUTCOME_MARKS[item.outcome]}>
                            {labels.outcomes[item.outcome]}
                          </Badge>
                        </td>
                        <td className="cell-wrap">
                          {item.message || (item.http_status ? `HTTP ${item.http_status}` : "")}
                        </td>
                        <td className="cell-number data">
                          {item.latency_ms == null ? <Missing /> : formatMs(item.latency_ms)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                label="Pages de l'historique"
                page={page}
                pageSize={PAGE_SIZE}
                total={total}
                onChange={setPage}
              />
            </>
          )
        }
      </QueryView>
    </Panel>
  );
}

function RecentIncidents({ sourceId }: { sourceId: string }) {
  const incidents = useQuery(queries.incidents({ source_id: sourceId, page_size: 5 }));
  return (
    <Panel
      title="Incidents"
      note={<Link to={`/incidents?source=${sourceId}`}>Tous les incidents</Link>}
    >
      <QueryView query={incidents}>
        {({ items }) =>
          items.length === 0 ? (
            <p className="muted">Aucun incident enregistré pour cette source.</p>
          ) : (
            <ul className="rows">
              {items.map((item) => (
                <li key={item.id}>
                  <Link to={`/incidents/${item.id}`}>{item.title}</Link>
                  <Badge mark={SEVERITY_MARKS[item.severity]}>
                    {labels.severities[item.severity]}
                  </Badge>
                  <Badge mark={INCIDENT_MARKS[item.state]}>
                    {labels.incidentStates[item.state]}
                  </Badge>
                  <Moment at={item.first_detected_at} />
                </li>
              ))}
            </ul>
          )
        }
      </QueryView>
    </Panel>
  );
}

function ReferencePanel({ sourceId }: { sourceId: string }) {
  const schema = useQuery(queries.schema(sourceId));
  const drift = useQuery(queries.mutations({ source_id: sourceId, active: true, page_size: 1 }));
  const gaps = drift.data?.total;
  return (
    <Panel title="Schéma de référence">
      <QueryView query={schema}>
        {({ baseline, versions }) =>
          baseline ? (
            <>
              <Definitions
                items={[
                  ["Origine", labels.origins[baseline.origin]],
                  ["Approuvée", <Moment at={baseline.approved_at} />],
                  ["Champs", <span className="data">{baseline.fields}</span>],
                  ["Versions observées", <span className="data">{versions.length}</span>],
                  [
                    "Écarts actuels",
                    <span className={gaps ? "data text-warning" : "data"}>{gaps ?? "n. d."}</span>,
                  ],
                ]}
              />
              <p>
                <Link to={`/mutations?source=${sourceId}`}>Comparer</Link>
              </p>
            </>
          ) : (
            <p className="muted">
              Aucune référence. La première observation valide et non vide deviendra la référence
              initiale.
            </p>
          )
        }
      </QueryView>
    </Panel>
  );
}
