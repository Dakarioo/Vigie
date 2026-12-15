/** Evidence kept with an incident, in the words of the interface. */
import type { ReactNode } from "react";

import { formatCount, formatDuration, formatFull, formatMs, formatNumber } from "../../app/format";
import { labels } from "../../app/labels";
import { Code } from "../../components/ui";
import { describeState } from "../mutations/state";

const data = (text: string) => <span className="data">{text}</span>;
const count = (value: unknown) => data(formatCount(value as number));
const duration = (value: unknown) => data(formatDuration(value as number));
const ms = (value: unknown) => data(formatMs(value as number));

const side = (value: unknown) => data(describeState(value));

const READERS: Record<string, [string, (value: unknown) => ReactNode]> = {
  error: [
    "Erreur",
    (value) => (labels.errors as Record<string, string>)[value as string] ?? data(String(value)),
  ],
  http_status: ["Statut HTTP", (value) => data(String(value))],
  attempts: ["Tentatives", count],
  latency_ms: ["Latence mesurée", ms],
  threshold_ms: ["Seuil dépassé", ms],
  threshold_seconds: ["Seuil dépassé", duration],
  unchanged_seconds: ["Contenu identique depuis", duration],
  age_seconds: ["Âge des données", duration],
  data_timestamp: ["Date des données", (value) => data(formatFull(value as string))],
  origin: ["Date lue dans", (value) => <Code>{String(value)}</Code>],
  records: ["Enregistrements", count],
  reference: ["Référence", (value) => data(formatNumber(value as number))],
  change_percent: ["Variation", (value) => data(`${formatNumber(value as number)} %`)],
  kind: [
    "Mutation",
    (value) => (labels.mutations as Record<string, string>)[value as string] ?? String(value),
  ],
  field: ["Champ", (value) => <Code>{String(value)}</Code>],
  previous: ["Avant", side],
  current: ["Après", side],
  mutations: ["Écarts", (value) => count((value as unknown[]).length)],
};

export function readEvidence(evidence: Record<string, unknown>): [ReactNode, ReactNode][] {
  return Object.entries(evidence)
    .filter(([, value]) => value !== null && value !== undefined)
    .map(([name, value]) => {
      const [label, read] = READERS[name] ?? [name, (item: unknown) => data(JSON.stringify(item))];
      return [label, read(value)];
    });
}
