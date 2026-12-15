import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link } from "react-router";

import { queries } from "../../api/queries";
import { formatCount, formatDuration, formatMs } from "../../app/format";
import { SeriesChart, type Threshold } from "../../charts/SeriesChart";
import { EmptyState, QueryView } from "../../components/states";
import { Panel } from "../../components/ui";
import type { SignalsView } from "../../types/api";

export function latencyThresholds(view: SignalsView): Threshold[] {
  const rule = view.effective.checks?.latency;
  if (!rule?.enabled) return [];
  return [
    ...(rule.warning_ms
      ? [{ value: rule.warning_ms, label: "Avertissement", tone: "warning" as const }]
      : []),
    ...(rule.critical_ms
      ? [{ value: rule.critical_ms, label: "Critique", tone: "error" as const }]
      : []),
  ];
}

export function ThresholdKeys({
  items,
  format,
}: {
  items: Threshold[];
  format: (value: number) => string;
}) {
  return (
    <>
      {items.map((item) => (
        <li key={item.label}>
          <span className={`line-key line-${item.tone}`} aria-hidden="true" />
          {item.label} <span className="data">{format(item.value)}</span>
        </li>
      ))}
    </>
  );
}

export function LatencyChart({ view }: { view: SignalsView }) {
  const bucket = view.series.bucket_seconds;
  return (
    <>
      <SeriesChart
        kind="line"
        name={`Latence de ${view.source_name}`}
        points={view.series.points}
        unobserved={view.series.unobserved}
        start={view.start}
        end={view.end}
        value={(point) => point.latency_ms}
        range={(point) =>
          point.latency_min_ms != null && point.latency_max_ms != null
            ? [point.latency_min_ms, point.latency_max_ms]
            : null
        }
        format={formatMs}
        axis={formatCount}
        valueLabel="Latence"
        thresholds={latencyThresholds(view)}
        peak
        pointNote={(point) =>
          point.latency_min_ms != null && point.latency_max_ms != null ? (
            <span>
              de {formatCount(point.latency_min_ms)} à {formatMs(point.latency_max_ms)}
            </span>
          ) : null
        }
      />
      {bucket && (
        <p className="muted small">
          Chaque point est la médiane de {formatDuration(bucket)}. Le trait vertical donne le
          minimum et le maximum.
        </p>
      )}
    </>
  );
}

/** Latency of one source, for the Observatory. */
export function LatencyPanel({
  sourceId,
  period,
  action,
}: {
  sourceId: string;
  period: string;
  action: ReactNode;
}) {
  const signals = useQuery(queries.signals(sourceId, period));
  return (
    <Panel title="Latence" note={action}>
      <QueryView query={signals}>
        {(view) =>
          view.summary.latency?.count ? (
            <>
              <ul className="legend">
                <li>
                  <span className="line-key line-series" aria-hidden="true" />
                  Réponse, en ms
                </li>
                <ThresholdKeys items={latencyThresholds(view)} format={formatMs} />
                <li>
                  <Link to={`/signaux?source=${sourceId}&periode=${period}`}>
                    Voir tous les signaux
                  </Link>
                </li>
              </ul>
              <LatencyChart view={view} />
            </>
          ) : (
            <EmptyState image="journal-vierge" title="Aucune mesure sur cette période" compact />
          )
        }
      </QueryView>
    </Panel>
  );
}
