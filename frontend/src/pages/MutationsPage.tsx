import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { queries } from "../api/queries";
import { formatMoment } from "../app/format";
import { isRecorded } from "../app/space";
import { SourceSelect, useSourceNames } from "../components/SourceSelect";
import { EmptyState, Loading, QueryView } from "../components/states";
import { ButtonLink, Figures, FilterTabs, PageHeader, Panel } from "../components/ui";
import { ApproveDialog } from "../features/mutations/ApproveDialog";
import { ChangeDetail } from "../features/mutations/ChangeDetail";
import { bySeverity, Comparator } from "../features/mutations/Comparator";
import { MutationJournal } from "../features/mutations/MutationJournal";
import { References } from "../features/mutations/References";
import { Steps } from "../features/recorded/Steps";
import { useFilters } from "../hooks/useFilters";
import type { MutationKind, SchemaMutation, StructureComparison } from "../types/api";

type Against = "baseline" | "previous";

export function MutationsPage() {
  const { get, set } = useFilters();
  const sources = useSourceNames();
  // Without a choice, the source with the most recent lasting gap is the one to look at.
  const drift = useQuery(queries.mutations({ reference: "baseline", active: true, page_size: 1 }));
  const ready = sources.loaded && !drift.isPending;
  const id =
    get("source") ||
    (drift.data?.items[0]?.source_id ??
      sources.items.find((item) => item.format !== "http")?.id ??
      "");
  const against: Against = get("contre") === "precedente" ? "previous" : "baseline";
  return (
    <>
      <PageHeader
        title="Mutations"
        intro={
          ready &&
          id && (
            <>
              Structure de <Link to={`/sources/${id}`}>{sources.name(id)}</Link>
            </>
          )
        }
      >
        {ready && id && <SourceSelect value={id} onChange={(value) => set({ source: value })} />}
      </PageHeader>
      {!ready ? (
        <Loading />
      ) : id ? (
        <Structure key={`${id}-${against}`} id={id} name={sources.name(id)} against={against} />
      ) : (
        <Panel>
          <EmptyState
            image="nouvelle-expedition"
            title="Aucune structure à comparer."
            actions={
              <ButtonLink to="/sources/nouvelle" variant="primary">
                Ajouter une source
              </ButtonLink>
            }
          >
            <p>Les mutations concernent les sources JSON et CSV.</p>
          </EmptyState>
        </Panel>
      )}
      {sources.items.length > 0 && <MutationJournal />}
    </>
  );
}

const TEXTS = {
  baseline: {
    explanation:
      "La référence représente ce que vos traitements attendent. Un écart reste visible tant qu'il dure, et lui seul ouvre des incidents.",
    emptyTitle: "Aucune structure de référence.",
    empty: "La première observation valide et non vide devient la référence initiale.",
  },
  previous: {
    explanation:
      "La structure précédente montre le dernier changement observé, même s'il est ancien ou déjà approuvé.",
    emptyTitle: "Une seule structure observée.",
    empty: "La source n'a pas changé de structure depuis sa première observation.",
  },
};

function Structure({ id, name, against }: { id: string; name: string; against: Against }) {
  const { set } = useFilters();
  const comparison = useQuery(queries.comparison(id, against));
  const text = TEXTS[against];
  return (
    <>
      <div className="comparison-choice">
        <FilterTabs
          label="Comparer la dernière observation"
          value={against}
          items={[
            { value: "baseline", label: "À la référence approuvée" },
            { value: "previous", label: "À la structure précédente" },
          ]}
          onChange={(value) => set({ contre: value === "previous" ? "precedente" : null })}
        />
        <p className="muted">
          {text.explanation} <Link to="/methodologie#detection-des-mutations">Méthode</Link>
        </p>
      </div>
      <QueryView query={comparison}>
        {(data) =>
          data ? (
            <Result id={id} name={name} comparison={data} />
          ) : (
            <Panel>
              <EmptyState image="journal-vierge" title={text.emptyTitle} compact>
                <p>{text.empty}</p>
              </EmptyState>
            </Panel>
          )
        }
      </QueryView>
    </>
  );
}

const ADDED: MutationKind[] = ["field_added", "field_discovered"];
const REMOVED: MutationKind[] = ["field_removed"];
const CHANGED: MutationKind[] = [
  "type_changed",
  "type_added",
  "type_removed",
  "structure_changed",
  "nullability_changed",
  "presence_changed",
];
const key = (mutation: SchemaMutation) => `${mutation.kind}:${mutation.field}`;

function Result({
  id,
  name,
  comparison,
}: {
  id: string;
  name: string;
  comparison: StructureComparison;
}) {
  const [approving, setApproving] = useState(false);
  const [chosen, setChosen] = useState<string | null>(null);
  const { mutations, reference } = comparison;
  const selected =
    mutations.find((mutation) => key(mutation) === chosen) ?? [...mutations].sort(bySeverity)[0];
  const fields = (kinds: MutationKind[]) =>
    new Set(mutations.filter((item) => kinds.includes(item.kind)).map((item) => item.field)).size;
  const [changed, added, removed] = [fields(CHANGED), fields(ADDED), fields(REMOVED)];
  const first = mutations.map((item) => item.detected_at).sort()[0];
  return (
    <>
      <Figures
        label="Écarts constatés"
        items={[
          { label: "Champs modifiés", value: changed, tone: changed ? "warning" : undefined },
          { label: "Champs ajoutés", value: added, tone: added ? "info" : undefined },
          { label: "Champs supprimés", value: removed, tone: removed ? "error" : undefined },
          {
            label: "Premier constat",
            value: first ? formatMoment(first) : "aucun",
            unit: first ? "UTC" : undefined,
            note: `dernière observation : ${formatMoment(comparison.after_at)}`,
          },
        ]}
      />
      <div className="columns">
        <div className="column-main">
          <Panel title="Comparaison des champs">
            <Comparator
              comparison={comparison}
              selected={selected}
              onSelect={(mutation) => setChosen(key(mutation))}
            />
          </Panel>
        </div>
        <div className="column-side">
          <Panel title="Détail du changement">
            {selected ? (
              <ChangeDetail mutation={selected} />
            ) : (
              <EmptyState image="horizon-degage" title="Structure identique." compact>
                <p>
                  Aucun écart avec{" "}
                  {reference === "baseline" ? "la référence approuvée" : "la structure précédente"}.
                </p>
              </EmptyState>
            )}
          </Panel>
          <References
            id={id}
            onApprove={
              !isRecorded && reference === "baseline" && mutations.length > 0
                ? () => setApproving(true)
                : null
            }
          />
          {isRecorded && reference === "baseline" && mutations.length > 0 && (
            <Panel title="Décision">
              <Steps />
            </Panel>
          )}
        </div>
      </div>
      {approving && (
        <ApproveDialog
          source={{ id, name }}
          comparison={comparison}
          onClose={() => setApproving(false)}
        />
      )}
    </>
  );
}
