import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { PERIODS, queries } from "../api/queries";
import { plural } from "../app/format";
import { isDemo } from "../app/space";
import { ExportButtons } from "../components/ExportButtons";
import { SourceSelect, useSourceNames } from "../components/SourceSelect";
import { EmptyState, Loading, QueryView } from "../components/states";
import { ButtonLink, PageHeader, Panel, Select } from "../components/ui";
import {
  AvailabilityPanel,
  ContentPanel,
  FreshnessPanel,
  LatencySection,
  VolumePanel,
} from "../features/signals/panels";
import { useFilters } from "../hooks/useFilters";

export function SignalsPage() {
  const { get, set } = useFilters();
  const sources = useSourceNames();
  // The demonstration holds two hours of history.
  const period = get("periode", isDemo ? "2h" : "24h");
  // Every panel has something to say about a JSON or CSV source.
  const first = sources.items.find((item) => item.format !== "http") ?? sources.items[0];
  const id = get("source") || (first?.id ?? "");
  const signals = useQuery({ ...queries.signals(id, period), enabled: !!id });
  return (
    <>
      <PageHeader
        title="Signaux"
        intro={
          signals.data && (
            <>
              Mesures de{" "}
              <Link to={`/sources/${signals.data.source_id}`}>{signals.data.source_name}</Link>,{" "}
              {plural(signals.data.summary.checks, "vérification")} sur la période.
            </>
          )
        }
      >
        {id && (
          <>
            <SourceSelect value={id} onChange={(value) => set({ source: value })} />
            <Select
              label="Période"
              value={period}
              options={PERIODS}
              onChange={(value) => set({ periode: value })}
            />
            <ExportButtons
              label="Exporter les vérifications et leurs mesures"
              path="/api/v1/exports/checks"
              params={{ source_id: id, period }}
            />
          </>
        )}
      </PageHeader>
      {!sources.loaded ? (
        <Loading />
      ) : !id ? (
        <Panel>
          <EmptyState
            image="nouvelle-expedition"
            title="Aucune source à observer."
            actions={
              <ButtonLink to="/sources/nouvelle" variant="primary">
                Ajouter une source
              </ButtonLink>
            }
          />
        </Panel>
      ) : (
        <QueryView query={signals}>
          {(view) =>
            view.latest === null ? (
              <Panel>
                <EmptyState
                  image="journal-vierge"
                  title="Cette source n'a jamais été vérifiée."
                  actions={
                    <ButtonLink to={`/sources/${view.source_id}`}>Ouvrir la source</ButtonLink>
                  }
                >
                  <p>Ses mesures apparaîtront après la première vérification.</p>
                </EmptyState>
              </Panel>
            ) : (
              <>
                <AvailabilityPanel view={view} />
                <div className="pair">
                  <LatencySection view={view} />
                  <VolumePanel view={view} />
                </div>
                <div className="pair">
                  <FreshnessPanel view={view} />
                  <ContentPanel view={view} />
                </div>
              </>
            )
          }
        </QueryView>
      )}
    </>
  );
}
