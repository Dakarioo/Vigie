/**
 * Link with the local server. The server says that something changed, the pages then read again
 * only what they display. Nothing here ever starts a verification.
 */
import { useQueryClient } from "@tanstack/react-query";
import { createContext, use, useEffect, useMemo, useState, type ReactNode } from "react";

import { apiPath } from "./space";
import type { MonitoringStatus } from "../types/api";

export type LinkState = "connecting" | "live" | "lost";

const REFRESH_MS = 2000;
const RETRY_MS = 4000;
/** The server sends a sign of life every 15 seconds. */
const SILENCE_MS = 40_000;

interface Live {
  link: LinkState;
  refreshedAt: Date | null;
}

const LiveContext = createContext<Live>({ link: "connecting", refreshedAt: null });

export const useLive = () => use(LiveContext);

export function LiveProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [link, setLink] = useState<LinkState>("connecting");
  const [refreshedAt, setRefreshedAt] = useState<Date | null>(null);

  useEffect(
    () =>
      client.getQueryCache().subscribe((event) => {
        if (event.type === "updated" && event.action.type === "success") {
          setRefreshedAt((current) => {
            const now = new Date();
            // One update per second is enough for a clock displayed to the second.
            return current && now.getTime() - current.getTime() < 1000 ? current : now;
          });
        }
      }),
    [client],
  );

  useEffect(() => {
    let source: EventSource | null = null;
    let retry = 0;
    let silence = 0;
    let pending = 0;
    let last = 0;
    let interrupted = false;

    const refresh = () => {
      if (pending) return;
      pending = window.setTimeout(
        () => {
          pending = 0;
          last = Date.now();
          void client.invalidateQueries({
            predicate: (query) => query.queryKey[0] !== "monitoring",
          });
        },
        Math.max(0, last + REFRESH_MS - Date.now()),
      );
    };
    const close = () => {
      window.clearTimeout(retry);
      window.clearTimeout(silence);
      source?.close();
      source = null;
    };
    const lose = () => {
      close();
      interrupted = true;
      setLink("lost");
      // Tells a stopped server from a renewed session, see SessionGate.
      void client.invalidateQueries({ queryKey: ["demo"] });
      retry = window.setTimeout(open, RETRY_MS);
    };
    const alive = () => {
      window.clearTimeout(silence);
      silence = window.setTimeout(lose, SILENCE_MS);
      setLink("live");
    };
    function open() {
      close();
      source = new EventSource(apiPath("/api/v1/events"));
      source.addEventListener("status", (event: MessageEvent<string>) => {
        alive();
        client.setQueryData(["monitoring"], JSON.parse(event.data) as MonitoringStatus);
        // Changes may have been missed while the link was down.
        if (interrupted) void client.invalidateQueries();
        interrupted = false;
      });
      source.addEventListener("data", () => {
        alive();
        refresh();
      });
      source.addEventListener("ping", alive);
      source.onerror = lose;
    }
    const onVisibility = () => {
      // A hidden tab releases its connection: browsers only allow a few per server.
      if (document.hidden) close();
      else {
        interrupted = true;
        open();
      }
    };

    if (!document.hidden) open();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      window.clearTimeout(pending);
      close();
    };
  }, [client]);

  const value = useMemo(() => ({ link, refreshedAt }), [link, refreshedAt]);
  return <LiveContext value={value}>{children}</LiveContext>;
}
