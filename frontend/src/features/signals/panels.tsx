/** One panel per signal. Every figure comes from the summary computed by the engine. */
import type { ReactNode } from "react";
import { Link } from "react-router";

import { actions, useAction } from "../../api/queries";
import {
  formatCount,
  formatDuration,
  formatFull,
  formatMoment,
  formatMs,
  formatNumber,
  formatRatio,
  formatSigned,
  plural,
} from "../../app/format";
import { CHECK_MARKS, labels } from "../../app/labels";
import { isRecorded } from "../../app/space";
import { AvailabilityStrip, SlotLegend, StripAxis } from "../../charts/AvailabilityStrip";
import { FreshnessGauge } from "../../charts/FreshnessGauge";
import { SeriesChart, type Threshold } from "../../charts/SeriesChart";
import { EmptyState, ErrorNotice } from "../../components/states";
import { useToast } from "../../components/Toast";
import { Badge, Button, Code, Definitions, Missing, Moment, Panel } from "../../components/ui";
import type { IncidentCategory, SignalsView } from "../../types/api";
import { LatencyChart, latencyThresholds, ThresholdKeys } from "./LatencyPanel";

const data = (value: ReactNode) => <span className="data">{value}</span>;

const verdictOf = (view: SignalsView, check: IncidentCategory) =>
  view.latest?.checks?.find((item) => item.check === check);

const metricOf = (view: SignalsView, name: string) =>
  view.latest?.metrics?.find((item) => item.name === name)?.value;

function VerdictBadge({ view, check }: { view: SignalsView; check: IncidentCategory }) {
  const verdict = verdictOf(view, check);
  return verdict ? (
    <Badge mark={CHECK_MARKS[verdict.status]}>{labels.checkStatuses[verdict.status]}</Badge>
  ) : (
    <Badge mark={{ tone: "neutral", sign: "○" }}>Non contrôlée</Badge>
  );
}

export function AvailabilityPanel({ view }: { view: SignalsView }) {
  const { summary, timeline } = view;
  const missed = (summary.gaps ?? []).reduce((total, gap) => total + gap.missed_checks, 0);
  return (
    <Panel title="Disponibilité observée" note={<SlotLegend invalid />}>
      <div className="availability">
        <p className="figure-value">
          {summary.availability == null ? "Inconnue" : formatRatio(summary.availability)}
        </p>
        <div>
          <AvailabilityStrip timeline={timeline} name={view.source_name} tall />
          <StripAxis timeline={timeline} ticks={5} />
        </div>
        <p className="data">
          {formatCount(summary.reachable)} / {formatCount(summary.evaluable)}
        </p>
      </div>
      <Definitions
        wide
        items={[
          ["Vérifications évaluables", data(formatCount(summary.evaluable))],
          ["Réponses exploitables", data(formatCount(summary.available))],
          ["Contenu invalide", data(formatCount(summary.available_invalid))],
          ["Échecs", data(formatCount(summary.unavailable))],
          ["Non évaluables", data(formatCount(summary.not_evaluable))],
          ["Vérifications manquées", data(formatCount(missed))],
        ]}
      />
      <p className="muted small">
        {timeline.states.length} créneaux de {formatDuration(timeline.slot_seconds)}. Taux =
        vérifications joignables / vérifications évaluables. Les périodes non observées sont
        exclues. <Link to="/methodologie#disponibilite">Méthode</Link>
      </p>
      {summary.downtimes && summary.downtimes.length > 0 && (
        <details className="values-table">
          <summary>
            {plural(summary.downtimes.length, "interruption relevée", "interruptions relevées")}
          </summary>
          <ul className="rows">
            {summary.downtimes.map((item) => (
              <li key={item.started_at}>
                <span>
                  Du <Moment at={item.started_at} /> au <Moment at={item.last_failure_at} />
                </span>
                <span>{plural(item.failed_checks, "échec")}</span>
                <span className="muted">
                  durée entre {formatDuration(item.observed_seconds)} et{" "}
                  {item.maximum_seconds === null
                    ? "une borne inconnue"
                    : formatDuration(item.maximum_seconds)}
                  {item.recovered_at === null && ", toujours en cours"}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </Panel>
  );
}

export function LatencySection({ view }: { view: SignalsView }) {
  const stats = view.summary.latency;
  const indicative = (reliable: boolean | undefined) =>
    reliable ? null : <span className="muted"> indicatif</span>;
  const value = (amount: number | null | undefined, extra?: ReactNode) =>
    amount == null ? (
      <Missing />
    ) : (
      data(
        <>
          {formatMs(amount)}
          {extra}
        </>,
      )
    );
  return (
    <Panel title="Latence" note={<VerdictBadge view={view} check="latency" />}>
      {stats?.count ? (
        <>
          <ul className="legend">
            <li>
              <span className="line-key line-series" aria-hidden="true" />
              Réponse, en ms
            </li>
            <ThresholdKeys items={latencyThresholds(view)} format={formatMs} />
          </ul>
          <LatencyChart view={view} />
          <Definitions
            items={[
              ["Dernière", value(view.latest?.latency_ms)],
              ["Moyenne", value(stats.mean_ms)],
              ["Médiane", value(stats.median_ms)],
              ["Minimum", value(stats.min_ms)],
              ["Maximum", value(stats.max_ms)],
              ["P95", value(stats.p95_ms, indicative(stats.p95_reliable))],
              ["P99", value(stats.p99_ms, indicative(stats.p99_reliable))],
              ["Mesures", data(formatCount(stats.count))],
            ]}
          />
          <p className="muted small">
            Un percentile est indicatif sous 20 mesures pour P95 et 100 pour P99. Les échecs n'ont
            pas de latence : lisez-la avec la disponibilité.
          </p>
        </>
      ) : (
        <EmptyState
          image="journal-vierge"
          title="Aucune latence mesurée sur cette période"
          compact
        />
      )}
    </Panel>
  );
}

export function VolumePanel({ view }: { view: SignalsView }) {
  const toast = useToast();
  const approve = useAction(actions.approveVolume, {
    onSuccess: (result) =>
      toast(`${plural(result.value, "enregistrement")} : nouvelle référence de volume.`),
  });
  const rule = view.effective.checks?.volume;
  const verdict = verdictOf(view, "volume");
  const last = metricOf(view, "record_count");
  const announced = metricOf(view, "announced_total");
  const reference = view.volume_reference.value;
  const details = (verdict?.details ?? {}) as Record<string, unknown>;
  // Both variations are those of the last verdict: nothing is computed again here.
  const gap = typeof details.change === "number" ? details.change : null;
  const variation = typeof details.change_percent === "number" ? details.change_percent : null;
  const thresholds: Threshold[] = [
    ...(reference !== null
      ? [{ value: reference, label: "Référence", tone: "info" as const }]
      : []),
    ...(rule?.min_records
      ? [{ value: rule.min_records, label: "Minimum", tone: "warning" as const }]
      : []),
  ];
  const anomaly = verdict?.status === "failed" || verdict?.status === "warning";
  return (
    <Panel title="Volumétrie" note={<VerdictBadge view={view} check="volume" />}>
      {view.format === "http" ? (
        <p className="muted">
          Le format HTTP ne décrit que la réponse : aucun enregistrement n'est compté.
        </p>
      ) : !view.summary.volume?.count ? (
        <EmptyState image="journal-vierge" title="Volume inconnu sur cette période" compact>
          <p>
            Vigie ne compte que les cas sans ambiguïté. Indiquez le chemin des enregistrements dans
            la configuration de la source.
          </p>
        </EmptyState>
      ) : (
        <>
          <ul className="legend">
            <li>
              <span className="slot slot-series" aria-hidden="true" />
              Enregistrements reçus
            </li>
            <ThresholdKeys items={thresholds} format={formatNumber} />
          </ul>
          <SeriesChart
            kind="bars"
            name={`Volume de ${view.source_name}`}
            points={view.series.points}
            unobserved={view.series.unobserved}
            start={view.start}
            end={view.end}
            value={(point) => point.record_count}
            format={(value) => plural(Math.round(value), "enregistrement")}
            axis={formatCount}
            valueLabel="Enregistrements"
            thresholds={thresholds}
          />
          <Definitions
            items={[
              [
                "Dernier volume reçu",
                last == null ? <Missing>non mesuré</Missing> : data(formatCount(last)),
              ],
              [
                "Référence",
                reference === null ? (
                  <Missing>inconnue</Missing>
                ) : (
                  data(
                    <>
                      {formatNumber(reference)}
                      <span className="muted"> médiane de {view.volume_reference.samples}</span>
                    </>,
                  )
                ),
              ],
              ["Écart absolu", gap === null ? <Missing /> : data(formatSigned(gap))],
              [
                "Variation relative",
                variation === null ? <Missing /> : data(formatSigned(variation, " %")),
              ],
              [
                "Total annoncé",
                announced == null ? <Missing>non lu</Missing> : data(formatCount(announced)),
              ],
              [
                "Étendue",
                data(
                  `${formatCount(view.summary.volume.minimum ?? 0)} à ${formatCount(view.summary.volume.maximum ?? 0)}`,
                ),
              ],
            ]}
          />
          <p className="muted small">
            Le volume reçu est celui de la réponse lue. Pour une API paginée, ce n'est pas le total
            de la source.
          </p>
          {anomaly && (
            <div className="decision">
              <p>{verdict.message}</p>
              {!isRecorded && (
                <Button busy={approve.isPending} onClick={() => approve.mutate(view.source_id)}>
                  Accepter ce volume comme référence
                </Button>
              )}
              <ErrorNotice error={approve.error} />
            </div>
          )}
        </>
      )}
    </Panel>
  );
}

export function FreshnessPanel({ view }: { view: SignalsView }) {
  const rule = view.effective.checks?.freshness;
  const verdict = verdictOf(view, "freshness");
  const details = (verdict?.details ?? {}) as Record<string, unknown>;
  const age = metricOf(view, "data_age_seconds");
  const timestamp = typeof details.data_timestamp === "string" ? details.data_timestamp : null;
  const measured = view.series.points.filter((point) => point.data_age_seconds != null).length;
  const thresholds: Threshold[] = rule?.enabled
    ? [
        ...(rule.warning_age_seconds
          ? [{ value: rule.warning_age_seconds, label: "Avertissement", tone: "warning" as const }]
          : []),
        ...(rule.critical_age_seconds
          ? [{ value: rule.critical_age_seconds, label: "Critique", tone: "error" as const }]
          : []),
      ]
    : [];
  return (
    <Panel title="Fraîcheur" note={<VerdictBadge view={view} check="freshness" />}>
      {age == null ? (
        <EmptyState image="signal-repere" title="Fraîcheur non évaluable" compact>
          <p>
            {rule?.enabled
              ? (verdict?.message ?? "La dernière vérification n'a pas fourni de date exploitable.")
              : "Le contrôle de fraîcheur n'est pas activé pour cette source."}
          </p>
          <p>Vigie n'utilise jamais la date de collecte à la place de celle de la source.</p>
        </EmptyState>
      ) : (
        <>
          <p className="figure-value">{formatDuration(age)}</p>
          <p className="muted">
            Âge des données au dernier contrôle
            {timestamp && <> : datées du {formatFull(timestamp)}</>}.
          </p>
          <FreshnessGauge
            age={age}
            warning={rule?.enabled ? rule.warning_age_seconds : null}
            critical={rule?.enabled ? rule.critical_age_seconds : null}
            tone={verdict ? CHECK_MARKS[verdict.status].tone : "info"}
          />
          {measured > 1 && (
            <SeriesChart
              kind="line"
              name={`Âge des données de ${view.source_name}`}
              points={view.series.points}
              unobserved={view.series.unobserved}
              start={view.start}
              end={view.end}
              value={(point) => point.data_age_seconds}
              format={formatDuration}
              valueLabel="Âge des données"
              thresholds={thresholds}
              height={150}
            />
          )}
        </>
      )}
    </Panel>
  );
}

export function ContentPanel({ view }: { view: SignalsView }) {
  const { content, latest } = view;
  return (
    <Panel title="Contenu" note={<VerdictBadge view={view} check="content" />}>
      <p>
        {latest?.content_state
          ? `Dernier contrôle : ${labels.contentStates[latest.content_state].toLowerCase()}.`
          : "Le contenu n'a pas été comparé lors du dernier contrôle."}
      </p>
      <Definitions
        items={[
          ["Données modifiées", data(formatCount(content.data_changed))],
          ["Structure modifiée", data(formatCount(content.structure_changed))],
          ["Contenu identique", data(formatCount(content.unchanged))],
          [
            "Dernier changement",
            content.last_change_at ? (
              data(`${formatMoment(content.last_change_at)} UTC`)
            ) : (
              <Missing>aucun</Missing>
            ),
          ],
          [
            "Empreinte de structure",
            latest?.schema_fingerprint ? (
              <Code>{latest.schema_fingerprint.slice(0, 12)}</Code>
            ) : (
              <Missing />
            ),
          ],
        ]}
      />
      <p className="muted small">
        Vigie compare des empreintes et ne conserve jamais le contenu. Un contenu modifié est une
        information, pas un incident.
      </p>
      <p>
        <Link to={`/mutations?source=${view.source_id}`}>Comparer la structure à sa référence</Link>
      </p>
    </Panel>
  );
}
