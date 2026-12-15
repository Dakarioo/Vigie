/**
 * Recorded situations of the public demonstration, written by scripts/generate_demo_data.py.
 *
 * One situation is displayed at a time. Every page reads the files of that situation only, which
 * makes it impossible to mix two scenarios.
 */
import { useSyncExternalStore } from "react";

import type {
  CheckDetail,
  Incident,
  JournalEntry,
  MonitoringStatus,
  OverviewPage,
  ProtocolView,
  SchemaMutation,
  SchemaView,
  SignalsView,
  SourceDetail,
  SourceView,
  StructureComparison,
  SystemInfo,
} from "../../types/api";
import { ApiError } from "../errors";

export type StepKind = "event" | "acknowledge" | "approve" | "recovery" | "gap";

export interface Step {
  to: string;
  kind: StepKind;
  label: string;
}

export interface RecordedState {
  label: string;
  now: string;
  core: string;
  protocols: string;
  signals: Record<string, string>;
  checks: string[];
  reports: string;
  steps: Step[];
}

export interface Scenario {
  number: number;
  state: string;
  label: string;
  description: string;
  links: [string, string][];
}

export interface Manifest {
  format: number;
  vigie: string;
  generated_at: string;
  default: string;
  scenarios: Scenario[];
  states: Record<string, RecordedState>;
  files: Record<string, { bytes: number; sha256: string }>;
}

/** Lines of the CSV written by the engine, in the order of the elements. */
interface Lines {
  header: string;
  rows: string[];
}

export interface Core {
  now: string;
  info: SystemInfo;
  monitoring: MonitoringStatus;
  overview: Record<string, OverviewPage>;
  sources: { items: SourceView[]; orders: Record<string, string[]> };
  details: Record<string, SourceDetail>;
  schemas: Record<string, SchemaView>;
  comparisons: Record<string, Record<string, StructureComparison | null>>;
  incidents: { items: Incident[]; orders: Record<string, number[]>; csv: Lines };
  mutations: { items: SchemaMutation[]; csv: Lines };
  journal: JournalEntry[];
  checks_header: string;
}

export type RecordedCheck = CheckDetail & { csv: string };

/** Content of each kind of file. */
interface Files {
  core: Core;
  protocols: ProtocolView[];
  signals: Record<string, SignalsView>;
  checks: RecordedCheck[];
  reports: Record<string, string>;
}

const FORMAT = 1;
const PARAMETER = "scenario";
const FOLDER = `${import.meta.env.BASE_URL}demo/`;
const UNAVAILABLE =
  "Les résultats enregistrés de la démonstration n'ont pas pu être chargés. Vérifiez votre connexion, puis réessayez.";

let manifest: Manifest | null = null;
let current = "";
const pending = new Map<string, Promise<unknown>>();
const listeners = new Set<() => void>();

async function read(name: string, init?: RequestInit): Promise<unknown> {
  let response: Response;
  try {
    response = await fetch(FOLDER + name, init);
  } catch {
    throw new ApiError(0, "unreachable", UNAVAILABLE);
  }
  if (!response.ok) throw new ApiError(0, "unreachable", UNAVAILABLE);
  return response.json().catch(() => {
    throw new ApiError(500, "invalid_data", "Un fichier de la démonstration est illisible.");
  });
}

/** A file never changes under the same name: it is read once. A failure can be tried again. */
export function load<K extends keyof Files>(name: string): Promise<Files[K]> {
  let content = pending.get(name);
  if (!content) {
    content = read(name);
    pending.set(name, content);
    content.catch(() => pending.delete(name));
  }
  return content as Promise<Files[K]>;
}

function stateOf({ states }: Manifest, id: string): RecordedState {
  const state = states[id];
  if (!state) throw new ApiError(404, "not_found", "Ce scénario n'existe pas.");
  return state;
}

export async function openManifest(): Promise<Manifest> {
  // The only file that keeps its name when the demonstration is published again.
  const found = (await read("manifest.json", { cache: "no-cache" })) as Manifest;
  if (found.format !== FORMAT || !Object.hasOwn(found.states, found.default)) {
    throw new ApiError(500, "invalid_data", "Le manifeste de la démonstration est inconnu.");
  }
  const asked = new URLSearchParams(window.location.search).get(PARAMETER) ?? "";
  const id = Object.hasOwn(found.states, asked) ? asked : found.default;
  await load<"core">(stateOf(found, id).core);
  manifest = found;
  settle(id);
  return found;
}

/** The situation is part of the address: a link or a new reading of the page keeps it. */
function settle(id: string) {
  current = id;
  const url = new URL(window.location.href);
  if (id === manifest?.default) url.searchParams.delete(PARAMETER);
  else url.searchParams.set(PARAMETER, id);
  window.history.replaceState(window.history.state, "", url);
  for (const listener of listeners) listener();
}

export async function showState(id: string): Promise<void> {
  // Read before the change, so that the pages never wait on an empty screen.
  await load<"core">(stateOf(recorded(), id).core);
  settle(id);
}

export function recorded(): Manifest {
  if (!manifest) throw new ApiError(0, "unreachable", UNAVAILABLE);
  return manifest;
}

export const currentState = () => stateOf(recorded(), current);

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Situation displayed, and the scenario of the visit it belongs to. */
export function useRecorded() {
  const id = useSyncExternalStore(subscribe, () => current);
  const { scenarios } = recorded();
  const exact = scenarios.find((item) => item.state === id);
  // « mutation-acquittee » is a step of « mutation ».
  const scenario = exact ?? scenarios.find((item) => id.startsWith(`${item.state}-`));
  return { id, state: currentState(), scenario, scenarios, exact: !!exact };
}
