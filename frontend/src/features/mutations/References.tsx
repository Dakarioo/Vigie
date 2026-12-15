import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { queries } from "../../api/queries";
import { labels } from "../../app/labels";
import { QueryView } from "../../components/states";
import { Button, Code, Definitions, Moment, Panel } from "../../components/ui";

/** Current reference, the decision that can replace it, and those it replaced. */
export function References({ id, onApprove }: { id: string; onApprove: (() => void) | null }) {
  const schema = useQuery(queries.schema(id));
  return (
    <Panel title="Référence approuvée">
      <QueryView query={schema}>
        {({ baseline, baselines, versions }) => {
          if (!baseline) return <p className="muted">Aucune référence pour le moment.</p>;
          const facts: [ReactNode, ReactNode][] = [
            ["Origine", labels.origins[baseline.origin]],
            ["Date", <Moment at={baseline.approved_at} />],
            ["Empreinte", <Code>{baseline.fingerprint.slice(0, 12)}</Code>],
            ["Champs", <span className="data">{baseline.fields}</span>],
            ["Versions observées", <span className="data">{versions.length}</span>],
          ];
          if (baseline.note) facts.push(["Note", baseline.note]);
          const previous = baselines.filter((item) => item.superseded_at !== null);
          return (
            <>
              <Definitions items={facts} />
              {onApprove && (
                <div className="decision">
                  <p>
                    La référence ne change que par votre décision. Les conséquences s'affichent
                    avant la confirmation.
                  </p>
                  <Button variant="primary" onClick={onApprove}>
                    Approuver la nouvelle structure
                  </Button>
                </div>
              )}
              {previous.length > 0 && (
                <details className="values-table">
                  <summary>Références précédentes ({previous.length})</summary>
                  <ul className="rows">
                    {previous.map((item) => (
                      <li key={item.id}>
                        <Code>{item.fingerprint.slice(0, 12)}</Code>
                        <span>
                          {labels.origins[item.origin]}, <Moment at={item.approved_at} />
                        </span>
                        {item.note && <span className="muted">{item.note}</span>}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </>
          );
        }}
      </QueryView>
    </Panel>
  );
}
