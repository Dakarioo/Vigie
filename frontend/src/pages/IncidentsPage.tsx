import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";

import { queries, type IncidentQuery } from "../api/queries";
import { formatCount, plural } from "../app/format";
import { INCIDENT_MARKS, labels, SEVERITY_MARKS } from "../app/labels";
import { ExportButtons } from "../components/ExportButtons";
import { allOr, SourceSelect, useSourceNames } from "../components/SourceSelect";
import { EmptyState, QueryView } from "../components/states";
import {
  Badge,
  Button,
  cx,
  Figures,
  FilterTabs,
  Moment,
  PageHeader,
  Pagination,
  Panel,
  Select,
} from "../components/ui";
import { IncidentDetail } from "../features/incidents/IncidentDetail";
import { useDebounced } from "../hooks/useDebounced";
import { useFilters } from "../hooks/useFilters";
import type { Incident, IncidentState } from "../types/api";

const PAGE_SIZE = 12;
const SORTS = {
  last_observed: "Dernière observation",
  first_detected: "Première détection",
  severity: "Gravité",
  occurrences: "Occurrences",
  source: "Source",
};
const STATES: Record<string, { label: string; states: IncidentState[] }> = {
  actifs: { label: "Actifs", states: ["open", "acknowledged"] },
  ouverts: { label: "Ouverts", states: ["open"] },
  acquittes: { label: "Acquittés", states: ["acknowledged"] },
  resolus: { label: "Résolus", states: ["resolved"] },
  tous: { label: "Tous", states: [] },
};

export function IncidentsPage() {
  const { id } = useParams();
  const { search } = useLocation();
  const navigate = useNavigate();
  const { get, set, page, setPage } = useFilters();
  const sources = useSourceNames();
  const [text, setText] = useState(get("q"));
  const searched = useDebounced(text.trim());

  const selection = {
    ...(get("source") && { source_id: get("source") }),
    ...(get("categorie") && { category: [get("categorie")] }),
    ...(get("gravite") && { severity: [get("gravite")] }),
    ...(searched && { q: searched }),
  } as IncidentQuery;
  // A direct link to an incident must show it in the list, whatever its state.
  const tab = get("etat", id ? "tous" : "actifs");
  const states = STATES[tab]?.states ?? [];
  const sort = get("tri") in SORTS ? get("tri") : "last_observed";
  const list = useQuery(
    queries.incidents({
      ...selection,
      ...(states.length > 0 && { state: states }),
      sort,
      order: sort === "source" ? "asc" : "desc",
      page,
      page_size: PAGE_SIZE,
    } as IncidentQuery),
  );
  const summary = useQuery(queries.incidentSummary(selection));
  const total = (names: IncidentState[]) =>
    names.reduce((sum, name) => sum + (summary.data?.by_state[name] ?? 0), 0);
  const filtered = !!(text || get("source") || get("categorie") || get("gravite"));
  const selected = id ?? (list.data?.items[0] ? String(list.data.items[0].id) : undefined);
  const open = (incident: Incident) =>
    void navigate({ pathname: `/incidents/${incident.id}`, search });

  return (
    <>
      <PageHeader
        title="Incidents"
        intro="Un incident correspond à une règle, sur une source, pour un défaut précis."
      >
        <ExportButtons
          label="Exporter les incidents filtrés"
          path="/api/v1/exports/incidents"
          params={{ ...selection, ...(states.length > 0 && { state: states }) }}
        />
      </PageHeader>
      <Figures
        label="Synthèse des incidents de la sélection"
        items={[
          { label: "Ouverts", value: total(["open"]), tone: total(["open"]) ? "error" : undefined },
          { label: "Acquittés", value: total(["acknowledged"]), note: "toujours actifs" },
          { label: "Résolus", value: total(["resolved"]) },
          {
            label: "Total",
            value: summary.data
              ? formatCount(total(["open", "acknowledged", "resolved"]))
              : "n. d.",
            note: <Breakdown names={labels.severities} counts={summary.data?.by_severity} />,
          },
          {
            label: "Contrôles concernés",
            value: Object.values(summary.data?.by_category ?? {}).filter(Boolean).length,
            note: <Breakdown names={labels.categories} counts={summary.data?.by_category} />,
          },
        ]}
      />
      <div className="filters" role="search">
        <label htmlFor="recherche-incident" className="sr-only">
          Rechercher un incident
        </label>
        <input
          id="recherche-incident"
          type="search"
          placeholder="Rechercher un incident"
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            set({ q: event.target.value.trim() || null });
          }}
        />
        <SourceSelect
          all="Toutes les sources"
          value={get("source")}
          onChange={(value) => set({ source: value })}
        />
        <Select
          label="Contrôle"
          value={get("categorie")}
          options={allOr("Tous les contrôles", labels.categories)}
          onChange={(value) => set({ categorie: value })}
        />
        <Select
          label="Gravité"
          value={get("gravite")}
          options={allOr("Toutes les gravités", labels.severities)}
          onChange={(value) => set({ gravite: value })}
        />
        <Select
          label="Trier par"
          value={sort}
          options={Object.entries(SORTS).map(([value, label]) => ({
            value,
            label: `Tri : ${label}`,
          }))}
          onChange={(value) => set({ tri: value === "last_observed" ? null : value })}
        />
        {filtered && (
          <Button
            variant="quiet"
            onClick={() => {
              setText("");
              set({ q: null, source: null, categorie: null, gravite: null });
            }}
          >
            Effacer les filtres
          </Button>
        )}
      </div>
      <div className="columns">
        <div className="column-main">
          <Panel
            title="Journal des incidents"
            note={list.data && plural(list.data.total, "incident")}
          >
            <FilterTabs
              label="État des incidents"
              value={tab}
              items={Object.entries(STATES).map(([value, item]) => ({
                value,
                label: (
                  <>
                    {item.label}
                    {summary.data && (
                      <span className="data">
                        {" "}
                        {total(
                          item.states.length ? item.states : ["open", "acknowledged", "resolved"],
                        )}
                      </span>
                    )}
                  </>
                ),
              }))}
              onChange={(value) => set({ etat: value })}
            />
            <QueryView query={list}>
              {({ items, total: count }) =>
                items.length === 0 ? (
                  <NoIncident filtered={filtered} active={tab === "actifs"} />
                ) : (
                  <>
                    <div className="table-scroll">
                      <table className="table table-stacked">
                        <caption className="sr-only">Incidents de la sélection</caption>
                        <thead>
                          <tr>
                            <th scope="col">Incident</th>
                            <th scope="col">Source</th>
                            <th scope="col">Gravité</th>
                            <th scope="col">État</th>
                            <th scope="col">Dernière observation</th>
                            <th scope="col" className="cell-number">
                              Occurrences
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {items.map((incident) => (
                            <tr
                              key={incident.id}
                              className={cx(String(incident.id) === selected && "row-selected")}
                            >
                              <td data-label="Incident" className="cell-wrap">
                                <button
                                  type="button"
                                  className="link"
                                  aria-current={String(incident.id) === selected || undefined}
                                  onClick={() => open(incident)}
                                >
                                  {incident.title}
                                </button>
                                <span className="cell-detail">
                                  {labels.categories[incident.category]}
                                </span>
                              </td>
                              <td data-label="Source">{sources.name(incident.source_id)}</td>
                              <td data-label="Gravité">
                                <Badge mark={SEVERITY_MARKS[incident.severity]}>
                                  {labels.severities[incident.severity]}
                                </Badge>
                              </td>
                              <td data-label="État">
                                <Badge mark={INCIDENT_MARKS[incident.state]}>
                                  {labels.incidentStates[incident.state]}
                                </Badge>
                              </td>
                              <td data-label="Dernière observation">
                                <Moment at={incident.last_observed_at} />
                              </td>
                              <td data-label="Occurrences" className="cell-number data">
                                {formatCount(incident.occurrences)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <Pagination
                      label="Pages d'incidents"
                      page={page}
                      pageSize={PAGE_SIZE}
                      total={count}
                      onChange={setPage}
                    />
                  </>
                )
              }
            </QueryView>
          </Panel>
        </div>
        <div className="column-side">{selected && <IncidentDetail id={Number(selected)} />}</div>
      </div>
    </>
  );
}

function Breakdown({
  names,
  counts,
}: {
  names: Record<string, string>;
  counts: Record<string, number> | undefined;
}) {
  const found = Object.entries(names).filter(([key]) => counts?.[key]);
  return <>{found.map(([key, label]) => `${label}\u00a0${counts?.[key]}`).join(", ") || "aucun"}</>;
}

/** « Horizon dégagé » needs evidence: without any verification, nothing is known. */
function NoIncident({ filtered, active }: { filtered: boolean; active: boolean }) {
  const { data: status } = useQuery(queries.monitoring());
  if (filtered || !active) {
    return (
      <EmptyState
        image="journal-vierge"
        title="Aucun incident ne correspond à ces filtres."
        compact
      />
    );
  }
  if (!status?.last_check_at) {
    return (
      <EmptyState image="journal-vierge" title="Aucun incident enregistré." compact>
        <p>
          Aucune source n'a encore été vérifiée : leur état est inconnu.{" "}
          <Link to="/observatoire">Ouvrir l'Observatoire</Link>
        </p>
      </EmptyState>
    );
  }
  return (
    <EmptyState image="horizon-degage" title="Horizon dégagé. Aucun incident actif." compact>
      <p>
        Dernière vérification : <Moment at={status.last_check_at} /> UTC.
      </p>
    </EmptyState>
  );
}
