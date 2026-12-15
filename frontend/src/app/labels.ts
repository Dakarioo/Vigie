/** Labels come from the engine (reporting/labels.py): the command line and the pages agree. */
import contract from "../api/contract.json";
import type {
  CheckStatus,
  IncidentState,
  JournalLevel,
  Outcome,
  Severity,
  SourceStatus,
} from "../types/api";

export const { labels, defaults } = contract;

export type Tone = "success" | "warning" | "error" | "info" | "neutral";
/** A state is always a sign, a word and a colour, in this order of importance. */
export interface Mark {
  tone: Tone;
  sign: string;
}

export const SOURCE_MARKS: Record<SourceStatus, Mark> = {
  available: { tone: "success", sign: "✓" },
  degraded: { tone: "warning", sign: "△" },
  unavailable: { tone: "error", sign: "×" },
  not_evaluated: { tone: "neutral", sign: "–" },
  disabled: { tone: "neutral", sign: "○" },
};
export const OUTCOME_MARKS: Record<Outcome, Mark> = {
  available: { tone: "success", sign: "✓" },
  available_invalid: { tone: "warning", sign: "△" },
  unavailable: { tone: "error", sign: "×" },
  not_performed: { tone: "neutral", sign: "–" },
  unknown: { tone: "neutral", sign: "?" },
};
export const CHECK_MARKS: Record<CheckStatus, Mark> = {
  ok: { tone: "success", sign: "✓" },
  warning: { tone: "warning", sign: "△" },
  failed: { tone: "error", sign: "×" },
  not_evaluable: { tone: "neutral", sign: "–" },
};
export const INCIDENT_MARKS: Record<IncidentState, Mark> = {
  open: { tone: "error", sign: "×" },
  acknowledged: { tone: "info", sign: "◇" },
  resolved: { tone: "success", sign: "✓" },
};
export const SEVERITY_MARKS: Record<Severity, Mark> = {
  info: { tone: "neutral", sign: "·" },
  low: { tone: "info", sign: "◇" },
  medium: { tone: "warning", sign: "△" },
  high: { tone: "warning", sign: "▲" },
  critical: { tone: "error", sign: "×" },
};
export const JOURNAL_MARKS: Record<JournalLevel, Mark> = {
  success: { tone: "success", sign: "✓" },
  warning: { tone: "warning", sign: "!" },
  error: { tone: "error", sign: "×" },
  info: { tone: "info", sign: "◇" },
  neutral: { tone: "neutral", sign: "–" },
};

export const typeLabel = (types: string[]): string =>
  types.map((name) => (labels.fieldTypes as Record<string, string>)[name] ?? name).join(" ou ") ||
  "inconnu";
