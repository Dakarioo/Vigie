import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { queries, type MutationQuery } from "../../api/queries";
import { labels, SEVERITY_MARKS } from "../../app/labels";
import { ExportButtons } from "../../components/ExportButtons";
import { allOr, SourceSelect, useSourceNames } from "../../components/SourceSelect";
import { EmptyState, QueryView } from "../../components/states";
import { Badge, Code, Moment, Pagination, Panel, Select } from "../../components/ui";
import { useFilters } from "../../hooks/useFilters";
import { changeMark } from "./Comparator";

const PAGE_SIZE = 15;
/** The same gap can be recorded twice: it just appeared, and it differs from the reference. */
const NATURES: Record<string, { label: string; query: MutationQuery }> = {
  "": { label: "Récentes et persistantes", query: {} },
  recentes: { label: "Récentes : changements observés", query: { reference: "previous" } },
  persistantes: {
    label: "Persistantes : écarts encore présents",
    query: { reference: "baseline", active: true },
  },
  reference: { label: "Écarts à la référence, terminés inclus", query: { reference: "baseline" } },
};

export function MutationJournal() {
  const { get, set, page, setPage } = useFilters();
  const sources = useSourceNames();
  const criteria = {
    ...NATURES[get("nature")]?.query,
    ...(get("de") && { source_id: get("de") }),
    ...(get("gravite") && { severity: [get("gravite")] }),
    ...(get("type") && { kind: [get("type")] }),
    ...(get("depuis") && { period: get("depuis") }),
  } as MutationQuery;
  const list = useQuery(queries.mutations({ ...criteria, page, page_size: PAGE_SIZE }));
  return (
    <Panel
      title="Journal des mutations"
      note={
        <ExportButtons
          label="Exporter les mutations filtrées"
          path="/api/v1/exports/mutations"
          params={criteria}
        />
      }
    >
      <div className="filters">
        <SourceSelect
          all="Toutes les sources"
          value={get("de")}
          onChange={(value) => set({ de: value })}
        />
        <Select
          label="Nature"
          value={get("nature")}
          options={Object.entries(NATURES).map(([value, { label }]) => ({ value, label }))}
          onChange={(value) => set({ nature: value })}
        />
        <Select
          label="Type"
          value={get("type")}
          options={allOr("Tous les types", labels.mutations)}
          onChange={(value) => set({ type: value })}
        />
        <Select
          label="Gravité"
          value={get("gravite")}
          options={allOr("Toutes les gravités", labels.severities)}
          onChange={(value) => set({ gravite: value })}
        />
        <Select
          label="Depuis"
          value={get("depuis")}
          options={allOr("Toutes les dates", {
            "24h": "Depuis 24 heures",
            "7d": "Depuis 7 jours",
            "30d": "Depuis 30 jours",
          })}
          onChange={(value) => set({ depuis: value })}
        />
      </div>
      <QueryView query={list}>
        {({ items, total }) =>
          items.length === 0 ? (
            <EmptyState
              image="journal-vierge"
              title="Aucune mutation ne correspond à ces filtres."
              compact
            />
          ) : (
            <>
              <div className="table-scroll">
                <table className="table table-stacked">
                  <caption className="sr-only">
                    Mutations, de la plus récente à la plus ancienne
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Constatée (UTC)</th>
                      <th scope="col">Source</th>
                      <th scope="col">Changement</th>
                      <th scope="col">Champ</th>
                      <th scope="col">Gravité</th>
                      <th scope="col">Comparée à</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((mutation) => (
                      <tr key={mutation.id}>
                        <td data-label="Constatée">
                          <Moment at={mutation.detected_at} />
                        </td>
                        <td data-label="Source">
                          <Link to={`/mutations?source=${mutation.source_id}`}>
                            {sources.name(mutation.source_id)}
                          </Link>
                        </td>
                        <td data-label="Changement" title={mutation.description}>
                          <Badge mark={changeMark(mutation)}>
                            {labels.mutations[mutation.kind]}
                          </Badge>
                        </td>
                        <td data-label="Champ" className="cell-wrap">
                          <Code>{mutation.field}</Code>
                        </td>
                        <td data-label="Gravité">
                          <Badge mark={SEVERITY_MARKS[mutation.severity]}>
                            {labels.severities[mutation.severity]}
                          </Badge>
                        </td>
                        <td data-label="Comparée à">
                          {mutation.reference === "previous" ? (
                            "observation précédente"
                          ) : (
                            <>
                              référence
                              <span className="cell-detail">
                                {mutation.active ? "toujours présent" : "terminé"}
                              </span>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                label="Pages du journal des mutations"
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
