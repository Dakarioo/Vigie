/** Every reading and every action of the interface, typed by the contract of the server. */
import {
  keepPreviousData,
  queryOptions,
  useMutation,
  useQueryClient,
  type QueryKey,
} from "@tanstack/react-query";

import type { paths } from "./schema";
import { api, unwrap } from "./client";

type Query<P extends keyof paths> = paths[P] extends { get: { parameters: { query?: infer Q } } }
  ? NonNullable<Q>
  : never;

export type SourceQuery = Query<"/api/v1/sources">;
export type IncidentQuery = Query<"/api/v1/incidents">;
export type MutationQuery = Query<"/api/v1/mutations">;
export type CheckQuery = Query<"/api/v1/sources/{source_id}/checks">;
export type JournalQuery = Query<"/api/v1/journal">;

export const PERIODS = [
  { value: "2h", label: "2 dernières heures" },
  { value: "24h", label: "24 dernières heures" },
  { value: "7d", label: "7 derniers jours" },
  { value: "30d", label: "30 derniers jours" },
  { value: "90d", label: "90 derniers jours" },
] as const;

const keep = { placeholderData: keepPreviousData } as const;

export const queries = {
  info: () =>
    queryOptions({
      queryKey: ["info"],
      queryFn: ({ signal }) => unwrap(api.GET("/api/v1/system/info", { signal })),
    }),
  monitoring: () =>
    queryOptions({
      queryKey: ["monitoring"],
      queryFn: ({ signal }) => unwrap(api.GET("/api/v1/monitoring", { signal })),
    }),
  overview: (period: string) =>
    queryOptions({
      queryKey: ["overview", period],
      queryFn: ({ signal }) =>
        unwrap(api.GET("/api/v1/overview", { params: { query: { period } }, signal })),
      ...keep,
    }),
  journal: (query: JournalQuery) =>
    queryOptions({
      queryKey: ["journal", query],
      queryFn: ({ signal }) => unwrap(api.GET("/api/v1/journal", { params: { query }, signal })),
      ...keep,
    }),
  sources: (query: SourceQuery) =>
    queryOptions({
      queryKey: ["sources", query],
      queryFn: ({ signal }) => unwrap(api.GET("/api/v1/sources", { params: { query }, signal })),
      ...keep,
    }),
  source: (source_id: string) =>
    queryOptions({
      queryKey: ["source", source_id],
      queryFn: ({ signal }) =>
        unwrap(api.GET("/api/v1/sources/{source_id}", { params: { path: { source_id } }, signal })),
    }),
  checks: (source_id: string, query: CheckQuery) =>
    queryOptions({
      queryKey: ["checks", source_id, query],
      queryFn: ({ signal }) =>
        unwrap(
          api.GET("/api/v1/sources/{source_id}/checks", {
            params: { path: { source_id }, query },
            signal,
          }),
        ),
      ...keep,
    }),
  check: (run_id: string) =>
    queryOptions({
      queryKey: ["check", run_id],
      queryFn: ({ signal }) =>
        unwrap(api.GET("/api/v1/checks/{run_id}", { params: { path: { run_id } }, signal })),
    }),
  signals: (source_id: string, period: string) =>
    queryOptions({
      queryKey: ["signals", source_id, period],
      queryFn: ({ signal }) =>
        unwrap(
          api.GET("/api/v1/sources/{source_id}/signals", {
            params: { path: { source_id }, query: { period } },
            signal,
          }),
        ),
      ...keep,
    }),
  schema: (source_id: string) =>
    queryOptions({
      queryKey: ["schema", source_id],
      queryFn: ({ signal }) =>
        unwrap(
          api.GET("/api/v1/sources/{source_id}/schema", {
            params: { path: { source_id } },
            signal,
          }),
        ),
    }),
  comparison: (source_id: string, against: "baseline" | "previous") =>
    queryOptions({
      queryKey: ["comparison", source_id, against],
      queryFn: ({ signal }) =>
        unwrap(
          api.GET("/api/v1/sources/{source_id}/schema/comparison", {
            params: { path: { source_id }, query: { against } },
            signal,
          }),
        ),
    }),
  mutations: (query: MutationQuery) =>
    queryOptions({
      queryKey: ["mutations", query],
      queryFn: ({ signal }) => unwrap(api.GET("/api/v1/mutations", { params: { query }, signal })),
      ...keep,
    }),
  incidents: (query: IncidentQuery) =>
    queryOptions({
      queryKey: ["incidents", query],
      queryFn: ({ signal }) => unwrap(api.GET("/api/v1/incidents", { params: { query }, signal })),
      ...keep,
    }),
  incidentSummary: (query: Query<"/api/v1/incidents/summary">) =>
    queryOptions({
      queryKey: ["incidents", "summary", query],
      queryFn: ({ signal }) =>
        unwrap(api.GET("/api/v1/incidents/summary", { params: { query }, signal })),
      ...keep,
    }),
  incident: (incident_id: number) =>
    queryOptions({
      queryKey: ["incident", incident_id],
      queryFn: ({ signal }) =>
        unwrap(
          api.GET("/api/v1/incidents/{incident_id}", { params: { path: { incident_id } }, signal }),
        ),
    }),
  protocols: () =>
    queryOptions({
      queryKey: ["protocols"],
      queryFn: ({ signal }) => unwrap(api.GET("/api/v1/protocols", { signal })),
    }),
  demo: () =>
    queryOptions({
      queryKey: ["demo"],
      queryFn: ({ signal }) => unwrap(api.GET("/api/v1/demo", { signal })),
    }),
};

/** An action, then a new reading of what is displayed. */
export function useAction<V, R>(
  action: (variables: V) => Promise<R>,
  options: { onSuccess?: (result: R, variables: V) => unknown; setData?: QueryKey } = {},
) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: action,
    onSuccess: async (result, variables) => {
      if (options.setData) client.setQueryData(options.setData, result);
      const refresh = client.invalidateQueries();
      await options.onSuccess?.(result, variables);
      await refresh;
    },
  });
}

const source = (source_id: string) => ({ params: { path: { source_id } } });

export const actions = {
  startMonitoring: () => unwrap(api.POST("/api/v1/monitoring/start")),
  stopMonitoring: () => unwrap(api.POST("/api/v1/monitoring/stop")),
  checkAll: () => unwrap(api.POST("/api/v1/monitoring/check-all")),
  check: (id: string) => unwrap(api.POST("/api/v1/sources/{source_id}/check", source(id))),
  enable: (id: string) => unwrap(api.POST("/api/v1/sources/{source_id}/enable", source(id))),
  disable: (id: string) => unwrap(api.POST("/api/v1/sources/{source_id}/disable", source(id))),
  deleteSource: (id: string) => unwrap(api.DELETE("/api/v1/sources/{source_id}", source(id))),
  approveSchema: (variables: { source: string; version: number; note: string }) =>
    unwrap(
      api.POST("/api/v1/sources/{source_id}/schema/approve", {
        ...source(variables.source),
        body: { version_id: variables.version, note: variables.note },
      }),
    ),
  approveVolume: (id: string) =>
    unwrap(api.POST("/api/v1/sources/{source_id}/volume/approve", source(id))),
  acknowledge: ({ id, note }: { id: number; note: string }) =>
    unwrap(
      api.POST("/api/v1/incidents/{incident_id}/acknowledge", {
        params: { path: { incident_id: id } },
        body: { note },
      }),
    ),
  closeIncident: ({ id, note }: { id: number; note: string }) =>
    unwrap(
      api.POST("/api/v1/incidents/{incident_id}/close", {
        params: { path: { incident_id: id } },
        body: { note },
      }),
    ),
  deleteProtocol: (protocol_id: string) =>
    unwrap(api.DELETE("/api/v1/protocols/{protocol_id}", { params: { path: { protocol_id } } })),
  startDemo: () => unwrap(api.POST("/api/v1/demo/start")),
  resetDemo: () => unwrap(api.POST("/api/v1/demo/reset")),
  stopDemo: () => unwrap(api.POST("/api/v1/demo/stop")),
  demoEvent: ({ id, active }: { id: string; active: boolean }) =>
    unwrap(
      api.POST("/api/v1/demo/events/{event_id}", {
        params: { path: { event_id: id } },
        body: { active },
      }),
    ),
};
