/**
 * Parameters of the engine that can be changed in the interface, described once for the source
 * form, the protocol form and the reading of a protocol. The server remains the only judge of a
 * value: these descriptions only help to write it.
 */
import { defaults, labels } from "../../app/labels";
import type { IncidentCategory } from "../../types/api";

export type FieldKind =
  | "text"
  | "integer"
  | "decimal"
  | "ratio"
  | "duration"
  | "boolean"
  | "choice"
  | "list"
  | "integers";

export interface FieldDef {
  path: string;
  label: string;
  kind: FieldKind;
  help?: string;
  unit?: string;
  options?: { value: string; label: string }[];
  example?: string;
}

const options = (values: Record<string, string>) =>
  Object.entries(values).map(([value, label]) => ({ value, label }));
const severities = options(labels.severities);

const failures = (check: string): FieldDef => ({
  path: `checks.${check}.consecutive_failures`,
  label: "Anomalies consécutives avant incident",
  kind: "integer",
  help: "Plus ce nombre est élevé, plus l'alerte est tardive et plus les fausses alertes sont rares.",
});
const successes = (check: string): FieldDef => ({
  path: `checks.${check}.consecutive_successes`,
  label: "Succès consécutifs avant résolution",
  kind: "integer",
});

export interface CheckSection {
  id: IncidentCategory;
  title: string;
  explanation: string;
  consequence: string;
  fields: FieldDef[];
}

/** Explanations taken from METHODOLOGY.md. */
export const CHECKS: CheckSection[] = [
  {
    id: "availability",
    title: labels.categories.availability,
    explanation:
      "La source répond avec un statut accepté. Un délai dépassé, une erreur réseau ou un statut refusé compte comme un échec.",
    consequence:
      "Avec 2 échecs consécutifs, une coupure isolée reste visible dans les signaux sans ouvrir d'incident.",
    fields: [
      failures("availability"),
      successes("availability"),
      {
        path: "checks.availability.accepted_statuses",
        label: "Statuts HTTP acceptés",
        kind: "integers",
        help: "Séparés par des virgules. Vide : tous les statuts 2xx.",
        example: "200, 204",
      },
      {
        path: "checks.availability.severity",
        label: "Gravité de l'incident",
        kind: "choice",
        options: severities,
      },
    ],
  },
  {
    id: "latency",
    title: labels.categories.latency,
    explanation:
      "Temps entre l'envoi de la requête et le dernier octet reçu. Seules les réponses obtenues sont mesurées.",
    consequence:
      "Abaisser un seuil signale plus tôt un ralentissement, et plus souvent les variations normales du réseau.",
    fields: [
      {
        path: "checks.latency.warning_ms",
        label: "Seuil d'avertissement",
        kind: "integer",
        unit: "ms",
      },
      { path: "checks.latency.critical_ms", label: "Seuil critique", kind: "integer", unit: "ms" },
      failures("latency"),
      successes("latency"),
    ],
  },
  {
    id: "schema",
    title: labels.categories.schema,
    explanation:
      "Les champs et leurs types sont comparés à la référence approuvée. Un écart reste signalé tant qu'il dure.",
    consequence:
      "Une gravité minimale plus basse ouvre un incident pour des changements mineurs, comme un champ ajouté.",
    fields: [
      {
        path: "checks.schema.incident_min_severity",
        label: "Gravité minimale pour ouvrir un incident",
        kind: "choice",
        options: severities,
      },
      {
        path: "checks.schema.presence_tolerance",
        label: "Variation de présence tolérée",
        kind: "ratio",
        unit: "%",
        help: "Part des enregistrements qui contiennent un champ.",
      },
      {
        path: "checks.schema.max_individual_incidents",
        label: "Incidents séparés au maximum",
        kind: "integer",
        help: "Au-delà, un seul incident regroupe tous les écarts.",
      },
      failures("schema"),
      successes("schema"),
    ],
  },
  {
    id: "volume",
    title: labels.categories.volume,
    explanation:
      "Nombre d'enregistrements reçus, comparé à la médiane des derniers volumes acceptés. Seule la page reçue est comptée.",
    consequence:
      "Une baisse tolérée plus faible détecte les pertes partielles, au prix d'alertes sur les variations habituelles.",
    fields: [
      {
        path: "checks.volume.max_decrease_percent",
        label: "Baisse tolérée",
        kind: "decimal",
        unit: "%",
      },
      {
        path: "checks.volume.max_increase_percent",
        label: "Hausse tolérée",
        kind: "decimal",
        unit: "%",
      },
      { path: "checks.volume.min_records", label: "Minimum d'enregistrements", kind: "integer" },
      { path: "checks.volume.max_records", label: "Maximum d'enregistrements", kind: "integer" },
      {
        path: "checks.volume.measure",
        label: "Mesure surveillée",
        kind: "choice",
        options: [
          { value: "received", label: "Enregistrements reçus" },
          { value: "announced", label: "Total annoncé par la source" },
        ],
      },
      {
        path: "checks.volume.reference_window",
        label: "Volumes retenus pour la référence",
        kind: "integer",
      },
      {
        path: "checks.volume.severity",
        label: "Gravité de l'incident",
        kind: "choice",
        options: severities,
      },
      failures("volume"),
      successes("volume"),
    ],
  },
  {
    id: "freshness",
    title: labels.categories.freshness,
    explanation:
      "Âge des données selon une date fournie par la source. Sans date exploitable, la fraîcheur est non évaluable.",
    consequence: "Sans seuil, l'âge est affiché et n'alerte jamais.",
    fields: [
      {
        path: "checks.freshness.method",
        label: "Date de référence",
        kind: "choice",
        options: options(labels.freshnessMethods),
      },
      {
        path: "checks.freshness.path",
        label: "Chemin de la date",
        kind: "text",
        help: "Obligatoire pour une date lue dans les données. En CSV, le nom de la colonne.",
        example: "$.updated_at",
      },
      {
        path: "checks.freshness.date_format",
        label: "Format de la date",
        kind: "text",
        help: "iso8601, unix, unix_ms, ou un format comme %d/%m/%Y.",
      },
      {
        path: "checks.freshness.timezone",
        label: "Fuseau si la date n'en a pas",
        kind: "text",
        example: "Europe/Paris",
      },
      {
        path: "checks.freshness.warning_age_seconds",
        label: "Âge d'avertissement",
        kind: "duration",
        example: "30min",
      },
      {
        path: "checks.freshness.critical_age_seconds",
        label: "Âge critique",
        kind: "duration",
        example: "2h",
      },
      failures("freshness"),
      successes("freshness"),
    ],
  },
  {
    id: "content",
    title: labels.categories.content,
    explanation:
      "Une empreinte indique si les données ont changé. Un contenu modifié est une information, pas un incident.",
    consequence:
      "L'alerte d'inactivité parle d'une absence potentielle d'actualisation : beaucoup de sources restent légitimement identiques.",
    fields: [
      {
        path: "checks.content.unchanged_alert_after_seconds",
        label: "Alerter si rien ne change pendant",
        kind: "duration",
        example: "24h",
      },
      {
        path: "checks.content.volatile_paths",
        label: "Champs ignorés",
        kind: "list",
        help: "Un par ligne, par exemple une date de génération.",
        example: "$.generated_at",
      },
      failures("content"),
      successes("content"),
    ],
  },
];

export const INTERVAL: FieldDef = {
  path: "interval_seconds",
  label: "Fréquence de vérification",
  kind: "duration",
  help: `Au moins ${defaults.minIntervalSeconds} secondes. Exemples : 30s, 5min, 1h.`,
  example: "5min",
};

export const RETRY: FieldDef[] = [
  {
    path: "retry.max_attempts",
    label: "Tentatives au maximum",
    kind: "integer",
    help: "Seules les erreurs temporaires sont retentées.",
  },
  { path: "retry.base_delay_seconds", label: "Première attente", kind: "decimal", unit: "s" },
  { path: "retry.max_delay_seconds", label: "Attente maximale", kind: "decimal", unit: "s" },
];

export const PARSING_JSON: FieldDef[] = [
  {
    path: "parsing.records_path",
    label: "Chemin des enregistrements",
    kind: "text",
    example: "$.products",
    help: "Vide : détecté seulement s'il n'existe qu'un tableau possible.",
  },
  {
    path: "parsing.total_path",
    label: "Chemin du total annoncé",
    kind: "text",
    example: "$.total",
    help: "Pour une API paginée, distinct du nombre reçu.",
  },
  {
    path: "parsing.map_paths",
    label: "Objets servant de dictionnaire",
    kind: "list",
    example: "$.rates",
    help: "Un chemin par ligne : leurs clés sont des données, pas des champs.",
  },
  {
    path: "parsing.ignored_paths",
    label: "Champs exclus du schéma",
    kind: "list",
    example: "$.debug",
    help: "Un chemin par ligne.",
  },
];

export const PARSING_CSV: FieldDef[] = [
  {
    path: "parsing.csv.delimiter",
    label: "Séparateur",
    kind: "choice",
    options: [
      { value: ",", label: "Virgule" },
      { value: ";", label: "Point-virgule" },
      { value: "\t", label: "Tabulation" },
      { value: "|", label: "Barre verticale" },
    ],
    help: "Détecté automatiquement par défaut.",
  },
  { path: "parsing.csv.encoding", label: "Encodage", kind: "text", example: "utf-8" },
  { path: "parsing.csv.has_header", label: "Première ligne d'en-tête", kind: "boolean" },
  {
    path: "parsing.csv.decimal",
    label: "Séparateur décimal",
    kind: "choice",
    options: [
      { value: ".", label: "Point" },
      { value: ",", label: "Virgule" },
    ],
  },
  {
    path: "parsing.csv.max_malformed_percent",
    label: "Lignes mal formées tolérées",
    kind: "decimal",
    unit: "%",
  },
];
