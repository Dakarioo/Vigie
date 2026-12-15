import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { actions, queries, type SourceQuery } from "../api/queries";
import { plural } from "../app/format";
import { labels } from "../app/labels";
import { isRecorded } from "../app/space";
import { allOr } from "../components/SourceSelect";
import { EmptyState, ErrorNotice, QueryView } from "../components/states";
import { useToast } from "../components/Toast";
import { Button, ButtonLink, PageHeader, Pagination, Panel, Select } from "../components/ui";
import { SourceRow } from "../features/sources/SourceRow";
import { useDebounced } from "../hooks/useDebounced";
import { useFilters } from "../hooks/useFilters";

const PAGE_SIZE = 20;
const SORTS = {
  name: "Source",
  status: "État",
  interval: "Fréquence et protocole",
  last_check: "Dernier contrôle",
  latency: "Latence",
  availability: "Disponibilité 24 h",
  incidents: "Incidents",
} as const;
type Sort = keyof typeof SORTS;

/** Applied one by one: each result is a real answer of the engine. */
const BULK = {
  check: { label: "Vérifier", action: actions.check, done: "vérifiée" },
  enable: { label: "Activer", action: actions.enable, done: "activée" },
  disable: { label: "Désactiver", action: actions.disable, done: "désactivée" },
};

const toggled = (selection: ReadonlySet<string>, ids: string[], selected: boolean) => {
  const next = new Set(selection);
  for (const id of ids) {
    if (selected) next.add(id);
    else next.delete(id);
  }
  return next;
};

export function SourcesPage() {
  const { get, set, page, setPage } = useFilters();
  const [text, setText] = useState(get("q"));
  const search = useDebounced(text.trim());
  const [selection, setSelection] = useState<ReadonlySet<string>>(new Set());
  const protocols = useQuery(queries.protocols());
  const names = new Map(protocols.data?.map((item) => [item.effective.id, item.effective.name]));

  const sort = (get("tri") in SORTS ? get("tri") : "name") as Sort;
  const descending = get("ordre") === "desc";
  const filtered = !!(text || get("etat") || get("format") || get("protocole"));
  const query = {
    page,
    page_size: PAGE_SIZE,
    sort,
    order: descending ? "desc" : "asc",
    ...(search && { q: search }),
    ...(get("etat") && { status: [get("etat")] }),
    ...(get("format") && { format: [get("format")] }),
    ...(get("protocole") && { protocol: get("protocole") }),
  } as SourceQuery;
  const sources = useQuery(queries.sources(query));

  const header = (key: Sort, className?: string) => (
    <th
      scope="col"
      className={className}
      aria-sort={sort === key ? (descending ? "descending" : "ascending") : undefined}
    >
      <button
        type="button"
        className="sort"
        onClick={() => set({ tri: key, ordre: sort === key && !descending ? "desc" : null })}
      >
        {SORTS[key]}
        <span aria-hidden="true">{sort === key ? (descending ? "↓" : "↑") : "↕"}</span>
      </button>
    </th>
  );

  return (
    <>
      <PageHeader title="Sources">
        {isRecorded ? (
          <ButtonLink to="/installer">Surveiller vos propres sources</ButtonLink>
        ) : (
          <>
            <ButtonLink to="/configuration">Importer</ButtonLink>
            <ButtonLink to="/sources/nouvelle" variant="primary">
              Ajouter une source
            </ButtonLink>
          </>
        )}
      </PageHeader>
      <div className="filters" role="search">
        <label htmlFor="recherche" className="sr-only">
          Rechercher une source
        </label>
        <input
          id="recherche"
          type="search"
          placeholder="Rechercher une source"
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            set({ q: event.target.value.trim() || null });
          }}
        />
        <Select
          label="État"
          value={get("etat")}
          options={allOr("Tous les états", labels.sourceStatuses)}
          onChange={(value) => set({ etat: value })}
        />
        <Select
          label="Format"
          value={get("format")}
          options={allOr("Tous les formats", labels.formats)}
          onChange={(value) => set({ format: value })}
        />
        <Select
          label="Protocole"
          value={get("protocole")}
          options={allOr("Tous les protocoles", Object.fromEntries(names))}
          onChange={(value) => set({ protocole: value })}
        />
        {filtered && (
          <Button
            variant="quiet"
            onClick={() => {
              setText("");
              set({ q: null, etat: null, format: null, protocole: null });
            }}
          >
            Effacer les filtres
          </Button>
        )}
      </div>
      <Panel
        title="Sources surveillées"
        note={sources.data && `${plural(sources.data.total, "source")} · Heures UTC`}
      >
        <QueryView query={sources}>
          {({ items, total, configured }) => {
            if (configured === 0) {
              return (
                <EmptyState
                  image="nouvelle-expedition"
                  title="Ajoutez votre première source."
                  actions={
                    <ButtonLink to="/sources/nouvelle" variant="primary">
                      Ajouter une source
                    </ButtonLink>
                  }
                >
                  <p>Une API ou un fichier JSON ou CSV accessible par une adresse web.</p>
                </EmptyState>
              );
            }
            if (items.length === 0) {
              return (
                <EmptyState
                  image="journal-vierge"
                  title="Aucune source ne correspond à ces filtres."
                />
              );
            }
            const ids = items.map((item) => item.id);
            return (
              <>
                <Selection selection={selection} onClear={() => setSelection(new Set())} />
                <div className="table-scroll">
                  <table className="table table-stacked">
                    <caption className="sr-only">
                      Sources, état et mesures de leur dernier contrôle
                    </caption>
                    <thead>
                      <tr>
                        {!isRecorded && (
                          <th scope="col" className="cell-select">
                            <input
                              type="checkbox"
                              aria-label="Sélectionner toutes les sources de la page"
                              checked={ids.every((id) => selection.has(id))}
                              onChange={(event) =>
                                setSelection(toggled(selection, ids, event.target.checked))
                              }
                            />
                          </th>
                        )}
                        {header("name")}
                        {header("status")}
                        {header("interval")}
                        {header("last_check")}
                        {header("availability")}
                        {header("latency", "cell-number")}
                        {header("incidents", "cell-number")}
                        {!isRecorded && (
                          <th scope="col">
                            <span className="sr-only">Actions</span>
                          </th>
                        )}
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((source) => (
                        <SourceRow
                          key={source.id}
                          source={source}
                          protocol={
                            source.protocol
                              ? (names.get(source.protocol) ?? source.protocol)
                              : "Par défaut"
                          }
                          selected={selection.has(source.id)}
                          onSelect={(selected) =>
                            setSelection(toggled(selection, [source.id], selected))
                          }
                        />
                      ))}
                    </tbody>
                  </table>
                </div>
                <Pagination
                  label="Pages de sources"
                  page={page}
                  pageSize={PAGE_SIZE}
                  total={total}
                  onChange={setPage}
                />
              </>
            );
          }}
        </QueryView>
      </Panel>
    </>
  );
}

function Selection({
  selection,
  onClear,
}: {
  selection: ReadonlySet<string>;
  onClear: () => void;
}) {
  const client = useQueryClient();
  const toast = useToast();
  const apply = useMutation({
    mutationFn: async (name: keyof typeof BULK) => {
      for (const id of selection) await BULK[name].action(id);
      return name;
    },
    onSuccess: (name) =>
      toast(
        plural(selection.size, `source ${BULK[name].done}`, `sources ${BULK[name].done}s`) + ".",
      ),
    onSettled: () => client.invalidateQueries(),
  });
  if (selection.size === 0) return null;
  return (
    <div className="selection" role="group" aria-label="Actions sur la sélection">
      <p>{plural(selection.size, "source sélectionnée", "sources sélectionnées")}</p>
      {(Object.keys(BULK) as (keyof typeof BULK)[]).map((name) => (
        <Button key={name} busy={apply.isPending} onClick={() => apply.mutate(name)}>
          {BULK[name].label}
        </Button>
      ))}
      <Button variant="quiet" onClick={onClear}>
        Annuler la sélection
      </Button>
      <ErrorNotice error={apply.error} />
    </div>
  );
}
