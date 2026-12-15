import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";

import { actions } from "../../api/queries";
import { formatDuration, formatMs, formatRatio, plural } from "../../app/format";
import { labels } from "../../app/labels";
import { isRecorded } from "../../app/space";
import { AvailabilityStrip } from "../../charts/AvailabilityStrip";
import { useToast } from "../../components/Toast";
import { Button, Missing, Moment } from "../../components/ui";
import type { SourceView } from "../../types/api";
import { SourceBadge } from "./status";

interface SourceRowProps {
  source: SourceView;
  protocol: string;
  selected: boolean;
  onSelect: (selected: boolean) => void;
}

export function SourceRow({ source, protocol, selected, onSelect }: SourceRowProps) {
  const toast = useToast();
  const client = useQueryClient();
  const check = useMutation({
    mutationFn: () => actions.check(source.id),
    onSuccess: (result) => {
      const detail = result.message ? `, ${result.message}` : "";
      toast(
        `${source.name} : ${labels.outcomes[result.outcome].toLowerCase()}${detail}`,
        result.outcome === "available" ? "success" : "warning",
      );
      return client.invalidateQueries();
    },
    onError: (error) => toast(error.message, "error"),
  });
  const last = source.last_check;
  const running = check.isPending || source.running;
  return (
    <tr className={source.enabled ? undefined : "row-disabled"}>
      {!isRecorded && (
        <td className="cell-select">
          <input
            type="checkbox"
            aria-label={`Sélectionner ${source.name}`}
            checked={selected}
            onChange={(event) => onSelect(event.target.checked)}
          />
        </td>
      )}
      <th scope="row">
        <Link to={`/sources/${source.id}`}>{source.name}</Link>
        <span className="cell-url data" title={source.url}>
          {labels.formats[source.format]} · {source.url}
        </span>
      </th>
      <td data-label="État">
        <SourceBadge source={source} />
      </td>
      <td data-label="Fréquence">
        <span className="data">{formatDuration(source.interval_seconds)}</span>
        <span className="cell-detail">{protocol}</span>
      </td>
      <td data-label="Dernier contrôle">
        {last ? <Moment at={last.at} /> : <Missing>jamais</Missing>}
        {source.next_check_at && (
          <span className="cell-detail">
            prochain <Moment at={source.next_check_at} />
          </span>
        )}
      </td>
      <td data-label="Disponibilité 24 h" className="cell-strip">
        <span className="data">
          {source.timeline?.availability == null
            ? "Inconnue"
            : formatRatio(source.timeline.availability)}
        </span>
        {source.timeline && <AvailabilityStrip timeline={source.timeline} name={source.name} />}
      </td>
      <td data-label="Latence" className="cell-number data">
        {last?.latency_ms == null ? <Missing /> : formatMs(last.latency_ms)}
      </td>
      <td data-label="Incidents" className="cell-number data">
        {source.active_incidents ? (
          <Link
            to={`/incidents?source=${source.id}`}
            aria-label={plural(source.active_incidents, "incident actif", "incidents actifs")}
          >
            {source.active_incidents}
          </Link>
        ) : (
          0
        )}
      </td>
      {!isRecorded && (
        <td className="cell-action">
          <Button
            busy={running}
            aria-label={`${running ? "En cours" : "Vérifier"} : ${source.name}`}
            onClick={() => check.mutate()}
          >
            {running ? "En cours" : "Vérifier"}
          </Button>
        </td>
      )}
    </tr>
  );
}
