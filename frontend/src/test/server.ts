/** Local server of the tests: it repeats the answers recorded by scripts/record_fixtures.py. */
import { vi } from "vitest";

import type { ErrorInfo } from "../types/api";
import recorded from "./recorded.json";

type Answers = typeof recorded;
const answers = recorded as Record<string, unknown>;

/** Moment of the recording. */
export const NOW = new Date(recorded["/monitoring"].server_time);

export const answer = <K extends keyof Answers>(path: K): Answers[K] =>
  structuredClone(recorded[path]);

export interface Call {
  method: string;
  path: string;
  query: URLSearchParams;
  body: unknown;
}

/** Content of the answer, refusal, or function of the request that gives one of them. */
type Override = unknown;

/** Refusal in the form used by the real server. */
export class Refusal {
  constructor(
    readonly status: number,
    readonly error: ErrorInfo,
  ) {}
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

/** « /sources » or « GET /sources »: the overrides first, then the recorded answers. */
export function serve(overrides: Record<string, Override> = {}) {
  const calls: Call[] = [];
  const fetch = vi.fn(async (address: string, init: RequestInit = {}) => {
    await Promise.resolve();
    const url = new URL(address);
    const path = url.pathname.replace(/^\/api(\/demo)?\/v1/, "");
    const call: Call = {
      method: init.method ?? "GET",
      path,
      query: url.searchParams,
      body: typeof init.body === "string" ? (JSON.parse(init.body) as unknown) : undefined,
    };
    calls.push(call);
    const key = `${call.method} ${path}`;
    let reply: unknown;
    if (key in overrides) {
      const override = overrides[key];
      reply =
        typeof override === "function" ? (override as (call: Call) => unknown)(call) : override;
    } else if (call.method === "GET") {
      const similar = Object.keys(answers).find((name) => name.startsWith(`${path}?`));
      reply = answers[path + url.search] ?? answers[path] ?? answers[similar ?? ""];
    }
    if (reply instanceof Error) throw reply;
    if (reply instanceof Refusal) return json(reply.status, { error: reply.error });
    if (reply instanceof Response) return reply;
    return reply === undefined
      ? json(404, {
          error: { code: "not_found", message: `Adresse inconnue : ${key}`, details: [] },
        })
      : json(200, reply);
  });
  vi.stubGlobal("fetch", fetch);
  return {
    calls,
    last: (method: string, path: string) =>
      calls.findLast((call) => call.method === method && call.path === path),
    count: (method: string, path: string) =>
      calls.filter((call) => call.method === method && call.path === path).length,
  };
}
