import { labels, SOURCE_MARKS } from "../../app/labels";
import { Badge } from "../../components/ui";
import type { SourceView } from "../../types/api";

/** State of a source: the last known one, which says so when it is old. */
export function SourceBadge({ source }: { source: SourceView }) {
  return (
    <span className="source-state">
      <Badge mark={SOURCE_MARKS[source.status]}>{labels.sourceStatuses[source.status]}</Badge>
      {source.running ? (
        <span className="muted small">vérification en cours</span>
      ) : (
        source.stale && <span className="muted small">état ancien</span>
      )}
    </span>
  );
}
