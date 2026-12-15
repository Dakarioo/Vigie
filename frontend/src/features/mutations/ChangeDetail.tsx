import type { ReactNode } from "react";

import { labels, SEVERITY_MARKS } from "../../app/labels";
import { Notice } from "../../components/states";
import { Badge, Code, Definitions, Moment } from "../../components/ui";
import type { SchemaMutation } from "../../types/api";
import { describeState } from "./state";

export function ChangeDetail({ mutation }: { mutation: SchemaMutation }) {
  const lasting = mutation.reference === "baseline";
  const facts: [ReactNode, ReactNode][] = [
    ["Impact possible", mutation.potential_impact],
    ["Recommandation", mutation.recommendation],
    ["Constatée", <Moment at={mutation.detected_at} />],
  ];
  return (
    <>
      <p className="change-title">
        <Badge mark={SEVERITY_MARKS[mutation.severity]}>
          Gravité {labels.severities[mutation.severity].toLowerCase()}
        </Badge>
        <Code>{mutation.field}</Code>
      </p>
      <p>{mutation.description}</p>
      {mutation.hypothesis && (
        <Notice>C'est une hypothèse. La suppression et l'ajout restent signalés séparément.</Notice>
      )}
      <div className="before-after">
        <div>
          <p className="muted small">{lasting ? "Référence" : "Structure précédente"}</p>
          <span className="data">{describeState(mutation.previous)}</span>
        </div>
        <span aria-hidden="true">→</span>
        <div>
          <p className="muted small">Dernière observation</p>
          <span className="data">{describeState(mutation.current)}</span>
        </div>
      </div>
      <Definitions items={facts} />
    </>
  );
}
