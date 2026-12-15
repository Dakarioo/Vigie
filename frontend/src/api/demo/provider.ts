/**
 * Demo mode: the routes of the API, answered from what the engine concluded during the recording.
 *
 * Only the selection happens here: filters, pages and periods. The orders, the CSV lines and every
 * conclusion come from the engine. The tests replay requests recorded on the real API and compare
 * both answers (frontend/demo-data/parity.json).
 */
import type { Incident, IncidentState, JournalEntry } from "../../types/api";
import type { Provider } from "../errors";
import { currentState, load, recorded, type Core, type RecordedCheck } from "./recorded";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const refuse = (status: number, code: string, message: string) =>
  json({ error: { code, message, details: [] } }, status);

const missing = (message: string) => refuse(404, "not_found", message);

const LOCAL_ONLY =
  "La démonstration se consulte seulement. Cette action demande la version locale de Vigie.";

const UNITS: Record<string, number> = { h: 3_600_000, d: 86_400_000 };

/** Start of a period written « 2h » or « 30d », from the moment of the recording. */
function since(query: URLSearchParams, now: string): number | null {
  const [, count, unit] = /^(\d+)([hd])$/.exec(query.get("period") ?? "") ?? [];
  return count && unit ? Date.parse(now) - Number(count) * (UNITS[unit] ?? 0) : null;
}

/** Comparison form of the engine for the sources: without case nor accents. */
const fold = (text: string) => text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();

/** Comparison form of SQLite for the incidents and the mutations: without case, in ASCII only. */
const lower = (text: string) => text.replace(/[A-Z]/g, (letter) => letter.toLowerCase());

/** Filter given as repeated parameters. Absent, it accepts everything. */
function among(query: URLSearchParams, name: string) {
  const wanted = query.getAll(name);
  return (value: string) => wanted.length === 0 || wanted.includes(value);
}

/** Filter on one value. */
const only = (query: URLSearchParams, name: string) => (value: string | null) =>
  !query.has(name) || query.get(name) === (value ?? "");

function page<T>(query: URLSearchParams, items: T[]) {
  const size = Number(query.get("page_size") ?? 25);
  const start = (Number(query.get("page") ?? 1) - 1) * size;
  return { items: items.slice(start, start + size), total: items.length };
}

function ordered<T extends { id?: string | number | null }>(items: T[], ids: (string | number)[]) {
  const positions = new Map(ids.map((id, index) => [id, index]));
  const position = (item: T) => positions.get(item.id ?? "") ?? ids.length;
  return [...items].sort((a, b) => position(a) - position(b));
}

const order = (query: URLSearchParams, sort: string, direction: string) =>
  `${query.get("sort") ?? sort}:${query.get("order") ?? direction}`;

function sources({ sources: { items, orders } }: Core, query: URLSearchParams) {
  const [status, format] = [among(query, "status"), among(query, "format")];
  const protocol = only(query, "protocol");
  const text = fold((query.get("q") ?? "").trim());
  const found = items.filter(
    (item) =>
      fold(`${item.id} ${item.name} ${item.url}`).includes(text) &&
      status(item.status) &&
      format(item.format) &&
      protocol(item.protocol),
  );
  const sorted = ordered(found, orders[order(query, "name", "asc")] ?? []);
  return { ...page(query, sorted), configured: items.length };
}

function incidents(core: Core, query: URLSearchParams): Incident[] {
  const [state, category, severity] = ["state", "category", "severity"].map((name) =>
    among(query, name),
  ) as [ReturnType<typeof among>, ReturnType<typeof among>, ReturnType<typeof among>];
  const source = only(query, "source_id");
  const text = lower((query.get("q") ?? "").trim());
  const from = since(query, core.now);
  const name = (id: string) => core.sources.items.find((item) => item.id === id)?.name ?? "";
  return core.incidents.items.filter(
    (item) =>
      source(item.source_id) &&
      state(item.state) &&
      category(item.category) &&
      severity(item.severity) &&
      (from === null || Date.parse(item.last_observed_at) >= from) &&
      [item.title, item.identity, name(item.source_id)].some((value) =>
        lower(value).includes(text),
      ),
  );
}

function summary(found: Incident[]) {
  const count = (key: "state" | "category" | "severity") => {
    const totals: Record<string, number> = {};
    for (const item of found) totals[item[key]] = (totals[item[key]] ?? 0) + 1;
    return totals;
  };
  return {
    by_state: count("state") as Record<IncidentState, number>,
    by_category: count("category"),
    by_severity: count("severity"),
  };
}

function mutations(core: Core, query: URLSearchParams) {
  const [severity, kind] = [among(query, "severity"), among(query, "kind")];
  const [source, reference] = [only(query, "source_id"), only(query, "reference")];
  const text = lower((query.get("q") ?? "").trim());
  const from = since(query, core.now);
  return core.mutations.items.filter(
    (item) =>
      source(item.source_id) &&
      reference(item.reference) &&
      (query.get("active") !== "true" || item.active) &&
      severity(item.severity) &&
      kind(item.kind) &&
      (from === null || Date.parse(item.last_seen_at ?? item.detected_at) >= from) &&
      lower(item.field).includes(text),
  );
}

/** Moments are written with zero to six decimals: the same length makes them comparable. */
const stamp = (moment: string) =>
  `${moment.slice(0, 19)}.${(/\.(\d+)/.exec(moment)?.[1] ?? "").padEnd(6, "0")}`;

function journal(core: Core, query: URLSearchParams) {
  const kind = among(query, "kind");
  const source = only(query, "source_id");
  const before = query.get("before");
  const limit = Number(query.get("limit") ?? 30);
  const found = core.journal.filter(
    (entry) =>
      kind(entry.kind) &&
      source(entry.source_id ?? null) &&
      (!before || stamp(entry.at) < stamp(before)),
  );
  const last = found[limit - 1]?.at;
  // Entries of the same instant are never split between two pages.
  const entries = found.filter((entry: JournalEntry, index) => index < limit || entry.at === last);
  return { entries, next_before: entries.length < found.length ? last : null };
}

async function checks(): Promise<RecordedCheck[]> {
  return (await Promise.all(currentState().checks.map((name) => load<"checks">(name)))).flat();
}

const stampOf = (now: string) => now.slice(0, 16).replace(/[-:]/g, "").replace("T", "-");

/** File made of the lines of the engine. It says by itself that its content is simulated. */
function file(
  name: string,
  core: Core,
  format: string | null,
  items: unknown[],
  header: string,
  rows: string[],
) {
  const title = `vigie-demonstration-${name}-${stampOf(core.now)}`;
  const [content, type, suffix] =
    format === "json"
      ? [
          `${JSON.stringify({ export_version: 1, provenance: provenance(), [name]: items }, null, 2)}\n`,
          "application/json",
          "json",
        ]
      : [
          [`${header},provenance`, ...rows.map((row) => `${row},demonstration`), ""].join("\n"),
          "text/csv",
          "csv",
        ];
  return attachment(content, `${title}.${suffix}`, type);
}

const provenance = () => ({
  kind: "demonstration",
  scenario: currentState().label,
  statement:
    "Sources simulées, résultats calculés à l'avance par le moteur Python de Vigie. Ces données ne décrivent aucun service réel.",
  vigie: recorded().vigie,
  generated_at: recorded().generated_at,
});

const attachment = (content: string, name: string, type: string) =>
  new Response(content, {
    headers: {
      "Content-Type": `${type}; charset=utf-8`,
      "Content-Disposition": `attachment; filename="${name}"`,
    },
  });

/** Indexes of the selected elements, to take the matching CSV lines. */
const rowsOf = <T>(items: T[], selected: T[], rows: string[]) => {
  const kept = new Set(selected);
  return rows.filter((_, index) => kept.has(items[index] as T));
};

async function exported(core: Core, name: string, query: URLSearchParams) {
  const format = query.get("format");
  if (name === "checks") {
    const source = only(query, "source_id");
    const from = since(query, core.now);
    const found = (await checks()).filter(
      ({ check }) =>
        source(check.source_id) && (from === null || Date.parse(check.started_at) >= from),
    );
    return file(
      name,
      core,
      format,
      found.map(({ check }) => check),
      core.checks_header,
      found.map(({ csv }) => csv),
    );
  }
  if (name === "incidents") {
    const { items, csv } = core.incidents;
    const found = incidents(core, query);
    return file(name, core, format, found, csv.header, rowsOf(items, found, csv.rows));
  }
  if (name === "mutations") {
    const { items, csv } = core.mutations;
    const found = mutations(core, query);
    return file(name, core, format, found, csv.header, rowsOf(items, found, csv.rows));
  }
  return missing("Cette route n'existe pas.");
}

async function source(core: Core, path: string[], query: URLSearchParams) {
  const [id = "", view, detail] = path;
  const found = core.details[id];
  if (!found) return missing(`La source « ${id} » n'existe pas.`);
  const state = currentState();
  if (!view) return json(found);
  if (view === "checks") {
    const outcome = among(query, "outcome");
    const items = (await checks())
      .map(({ check }) => check)
      .filter((check) => check.source_id === id && outcome(check.outcome));
    return json(page(query, items));
  }
  if (view === "signals") {
    const views = await load<"signals">(state.signals[id] ?? "");
    const period = views[query.get("period") ?? "24h"];
    return period ? json(period) : refuse(422, "invalid", "Cette période n'est pas enregistrée.");
  }
  if (view === "schema" && detail === "comparison") {
    return json(core.comparisons[id]?.[query.get("against") ?? "baseline"] ?? null);
  }
  if (view === "schema") return json(core.schemas[id]);
  if (view === "report") {
    const report = (await load<"reports">(state.reports))[id] ?? "";
    const { statement, scenario } = provenance();
    return attachment(
      `${report.trimEnd()}\n\n## Provenance\n\nScénario de démonstration : ${scenario}. ${statement}\n`,
      `vigie-demonstration-${id}.md`,
      "text/markdown",
    );
  }
  return missing("Cette route n'existe pas.");
}

async function answer(path: string[], query: URLSearchParams): Promise<Response> {
  const state = currentState();
  const core = await load<"core">(state.core);
  const [area, id] = path;
  switch (area) {
    case "system":
      return json(core.info);
    case "monitoring":
      return json(core.monitoring);
    case "overview": {
      const found = core.overview[query.get("period") ?? "24h"];
      return found ? json(found) : refuse(422, "invalid", "Cette période n'est pas enregistrée.");
    }
    case "journal":
      return json(journal(core, query));
    case "protocols":
      return json(await load<"protocols">(state.protocols));
    case "sources":
      return id ? source(core, path.slice(1), query) : json(sources(core, query));
    case "checks": {
      const found = (await checks()).find(({ check }) => check.run_id === id);
      if (!found) return missing("Cette vérification ne fait pas partie de ce scénario.");
      return json({ check: found.check, mutations: found.mutations });
    }
    case "incidents": {
      if (id === "summary") return json(summary(incidents(core, query)));
      if (id) {
        const found = core.incidents.items.find((item) => String(item.id) === id);
        return found ? json(found) : missing("Cet incident ne fait pas partie de ce scénario.");
      }
      const sorted = ordered(
        incidents(core, query),
        core.incidents.orders[order(query, "last_observed", "desc")] ?? [],
      );
      return json(page(query, sorted));
    }
    case "mutations":
      return json(page(query, mutations(core, query)));
    case "exports":
      return exported(core, id ?? "", query);
    default:
      return missing("Cette route n'existe pas.");
  }
}

export const sendToRecords: Provider = async (request) => {
  const url = new URL(request.url);
  if (request.method !== "GET") return refuse(403, "local_only", LOCAL_ONLY);
  const response = await answer(
    url.pathname
      .replace(/^\/api\/v1\//, "")
      .split("/")
      .map(decodeURIComponent),
    url.searchParams,
  );
  request.signal.throwIfAborted();
  return response;
};
