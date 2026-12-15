import { formatBytes, formatCount, formatMoment, formatMs, plural } from "../../app/format";
import { labels, OUTCOME_MARKS, typeLabel } from "../../app/labels";
import { Badge, Code, Definitions, Missing } from "../../components/ui";
import type { ProbeResult } from "../../types/api";

const SHOWN_FIELDS = 12;

/** Result of a trial: it is displayed, never recorded. */
export function ProbePanel({ result }: { result: ProbeResult }) {
  const fields = result.fields ?? [];
  return (
    <section className="probe" aria-label="Résultat du test" aria-live="polite">
      <p>
        <Badge mark={OUTCOME_MARKS[result.outcome]}>{labels.outcomes[result.outcome]}</Badge>{" "}
        {result.error && <strong>{labels.errors[result.error]}. </strong>}
        {result.message}
      </p>
      <Definitions
        items={[
          ["Statut HTTP", <span className="data">{result.http_status ?? "n. d."}</span>],
          [
            "Latence",
            result.latency_ms == null ? (
              <Missing />
            ) : (
              <span className="data">{formatMs(result.latency_ms)}</span>
            ),
          ],
          [
            "Taille",
            result.response_bytes == null ? (
              <Missing />
            ) : (
              <span className="data">{formatBytes(result.response_bytes)}</span>
            ),
          ],
          [
            "Enregistrements reçus",
            result.record_count == null ? (
              <Missing>inconnu</Missing>
            ) : (
              <span className="data">
                {formatCount(result.record_count)}
                {result.records_path && ` (${result.records_path})`}
              </span>
            ),
          ],
          [
            "Total annoncé",
            result.announced_total == null ? (
              <Missing>non lu</Missing>
            ) : (
              <span className="data">{formatCount(result.announced_total)}</span>
            ),
          ],
          [
            "Date des données",
            result.data_timestamp ? (
              <span className="data">{formatMoment(result.data_timestamp)} UTC</span>
            ) : (
              <Missing>non lue</Missing>
            ),
          ],
        ]}
      />
      {result.notes && result.notes.length > 0 && (
        <ul>
          {result.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      {fields.length > 0 && (
        <>
          <p>{plural(fields.length, "champ lu", "champs lus")} :</p>
          <ul className="probe-fields">
            {fields.slice(0, SHOWN_FIELDS).map((field) => (
              <li key={field.path}>
                <Code>{field.path}</Code> {typeLabel(field.types)}
              </li>
            ))}
          </ul>
          {fields.length > SHOWN_FIELDS && (
            <p className="muted">et {fields.length - SHOWN_FIELDS} autres.</p>
          )}
        </>
      )}
      <p className="muted small">Test ponctuel : rien n'a été enregistré.</p>
    </section>
  );
}
