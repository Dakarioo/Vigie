import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { api, unwrap } from "../api/client";
import { PERIODS, queries } from "../api/queries";
import { formatCount, formatRatio, formatTime, plural } from "../app/format";
import { isRecorded } from "../app/space";
import { AvailabilityStrip, SlotLegend, StripAxis } from "../charts/AvailabilityStrip";
import { Horizon } from "../charts/Horizon";
import { journalEvents, Timeline } from "../components/Journal";
import { EmptyState, QueryView } from "../components/states";
import { Button, ButtonLink, Figures, PageHeader, Panel, Select } from "../components/ui";
import { MonitoringActions, MonitoringPanel } from "../features/observatory/monitoring";
import { ScenarioPanel } from "../features/recorded/ScenarioPanel";
import { LatencyPanel } from "../features/signals/LatencyPanel";
import { useFilters } from "../hooks/useFilters";
import type { JournalKind, SourceView } from "../types/api";

const JOURNAL_PAGE = 9;

export function ObservatoryPage() {
  const { get, set } = useFilters();
  const period = get("periode", "2h");
  const overview = useQuery(queries.overview(period));
  return (
    <>
      <PageHeader title="Observatoire">
        <Select
          label="Période"
          value={period}
          options={PERIODS}
          onChange={(value) => set({ periode: value })}
        />
        {!isRecorded && <MonitoringActions />}
      </PageHeader>
      <QueryView query={overview}>
        {({ overview: counts, sources, shown_timelines }) =>
          counts.configured === 0 ? (
            <Panel>
              <EmptyState
                image="nouvelle-expedition"
                title="Ajoutez votre première source."
                actions={
                  <>
                    <ButtonLink to="/sources/nouvelle" variant="primary">
                      Ajouter une source
                    </ButtonLink>
                    <ButtonLink to="/configuration">Importer une configuration</ButtonLink>
                  </>
                }
              >
                <p>
                  Une source est une API ou un fichier JSON ou CSV accessible par une adresse web.
                  Vigie ne la contacte qu'à votre demande.
                </p>
              </EmptyState>
            </Panel>
          ) : (
            <>
              <Figures
                label="Situation actuelle"
                items={[
                  {
                    label: "Sources disponibles",
                    value: (
                      <>
                        {counts.available}
                        <span className="figure-unit"> / {counts.enabled}</span>
                      </>
                    ),
                    tone: counts.available > 0 ? "success" : undefined,
                    note:
                      [
                        counts.degraded && `${counts.degraded} à vérifier`,
                        counts.unavailable &&
                          plural(counts.unavailable, "indisponible", "indisponibles"),
                        counts.not_evaluated &&
                          plural(counts.not_evaluated, "non évaluée", "non évaluées"),
                        counts.configured > counts.enabled &&
                          plural(counts.configured - counts.enabled, "désactivée"),
                      ]
                        .filter(Boolean)
                        .join(" · ") || "aucun écart signalé",
                  },
                  {
                    label: "Incidents actifs",
                    value: formatCount(counts.incidents_open + counts.incidents_acknowledged),
                    tone: counts.incidents_open ? "error" : undefined,
                    note: `${plural(counts.incidents_open, "ouvert")} · ${plural(counts.incidents_acknowledged, "acquitté")}`,
                  },
                  {
                    label: "Latence médiane",
                    value:
                      counts.median_latency_ms === null
                        ? "n. d."
                        : formatCount(counts.median_latency_ms),
                    unit: counts.median_latency_ms === null ? undefined : "ms",
                    note: `dernier contrôle de ${plural(counts.measured_sources, "source")}`,
                  },
                  {
                    label: "Dernier contrôle",
                    value: counts.last_check_at ? formatTime(counts.last_check_at) : "jamais",
                    unit: counts.last_check_at ? "UTC" : undefined,
                    note: `${plural(counts.recent_mutations, "mutation")} sur la période`,
                  },
                ]}
              />
              <div className="columns">
                <div className="column-main">
                  <Panel
                    title="Horizon de surveillance"
                    note={plural(counts.enabled, "source active", "sources actives")}
                  >
                    <Horizon sources={sources} />
                  </Panel>
                  <AvailabilityPanel sources={sources} shown={shown_timelines} />
                  <LatencySelection sources={sources} period={period} />
                </div>
                <div className="column-side">
                  {isRecorded && <ScenarioPanel />}
                  <JournalPanel />
                  {!isRecorded && <MonitoringPanel />}
                </div>
              </div>
            </>
          )
        }
      </QueryView>
    </>
  );
}

function AvailabilityPanel({ sources, shown }: { sources: SourceView[]; shown: number }) {
  const rows = sources.filter((source) => source.timeline);
  const enabled = sources.filter((source) => source.enabled).length;
  const first = rows[0]?.timeline;
  return (
    <Panel title="Disponibilité observée" note={<SlotLegend />}>
      {!first ? (
        <EmptyState image="journal-vierge" title="Aucune source active" compact>
          <p>Activez une source pour suivre sa disponibilité.</p>
        </EmptyState>
      ) : (
        <div className="strips">
          {rows.map((source) => (
            <div key={source.id} className="strip-row">
              <Link to={`/signaux?source=${source.id}`}>{source.name}</Link>
              {source.timeline && (
                <AvailabilityStrip timeline={source.timeline} name={source.name} />
              )}
              <span className="data">
                {source.timeline?.availability == null
                  ? "Inconnue"
                  : formatRatio(source.timeline.availability)}
              </span>
            </div>
          ))}
          <div className="strip-row">
            <span />
            <StripAxis timeline={first} />
            <span className="data muted">UTC</span>
          </div>
          {shown < enabled && (
            <p className="muted small">
              {shown} sources affichées, les plus urgentes d'abord.{" "}
              <Link to="/sources">Voir les {enabled} sources actives</Link>
            </p>
          )}
        </div>
      )}
    </Panel>
  );
}

/** The most urgent measured source first, then the one the user chooses. */
function LatencySelection({ sources, period }: { sources: SourceView[]; period: string }) {
  const measured = sources.filter((source) => source.enabled && source.last_check);
  const [chosen, setChosen] = useState<string | null>(null);
  const slowest = [...measured].sort(
    (a, b) => (b.last_check?.latency_ms ?? 0) - (a.last_check?.latency_ms ?? 0),
  )[0];
  const source = measured.find((item) => item.id === chosen) ?? slowest;
  if (!source) return null;
  return (
    <LatencyPanel
      sourceId={source.id}
      period={period}
      action={
        <Select
          label="Source de la latence"
          value={source.id}
          options={[...measured]
            .sort((a, b) => a.name.localeCompare(b.name, "fr"))
            .map((item) => ({ value: item.id, label: item.name }))}
          onChange={setChosen}
        />
      }
    />
  );
}

const JOURNAL_FILTERS: { value: string; label: string; kinds: JournalKind[] }[] = [
  {
    value: "notable",
    label: "Événements",
    kinds: ["incident", "mutation", "baseline", "monitoring"],
  },
  { value: "all", label: "Tout", kinds: [] },
];

function JournalPanel() {
  const [filter, setFilter] = useState("notable");
  const kinds = JOURNAL_FILTERS.find((item) => item.value === filter)?.kinds ?? [];
  const journal = useInfiniteQuery({
    queryKey: ["journal", "pages", filter],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) =>
      unwrap(
        api.GET("/api/v1/journal", {
          params: {
            query: {
              kind: kinds,
              limit: JOURNAL_PAGE,
              ...(pageParam ? { before: pageParam } : {}),
            },
          },
          signal,
        }),
      ),
    getNextPageParam: (page) => page.next_before ?? undefined,
  });
  const entries = journal.data?.pages.flatMap((page) => page.entries) ?? [];
  return (
    <Panel
      title="Journal de bord"
      note={
        <Select
          label="Contenu du journal"
          value={filter}
          options={JOURNAL_FILTERS}
          onChange={setFilter}
        />
      }
    >
      <QueryView query={journal}>
        {() =>
          entries.length === 0 ? (
            <EmptyState image="journal-vierge" title="Le journal de surveillance est vide." compact>
              <p>
                {filter === "notable"
                  ? "Aucun incident, aucune mutation et aucun démarrage enregistré."
                  : "Lancez une première vérification pour commencer."}
              </p>
            </EmptyState>
          ) : (
            <>
              <Timeline
                events={journalEvents(entries)}
                label="Événements, du plus récent au plus ancien"
              />
              {journal.hasNextPage && (
                <Button
                  busy={journal.isFetchingNextPage}
                  onClick={() => void journal.fetchNextPage()}
                >
                  Voir plus ancien
                </Button>
              )}
            </>
          )
        }
      </QueryView>
    </Panel>
  );
}
