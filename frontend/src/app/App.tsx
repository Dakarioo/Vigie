import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { ApiError } from "../api/client";
import { ToastProvider } from "../components/Toast";
import { DemoGate } from "../features/demo/DemoGate";
import { SessionGate } from "../features/SessionGate";
import { LiveProvider } from "./live";
import { isRecorded } from "./space";

export const createQueryClient = () =>
  new QueryClient({
    defaultOptions: {
      queries: {
        // The change feed says when to read again: a delay would only add requests.
        staleTime: 60_000,
        refetchOnWindowFocus: false,
        retry: (count, error) => error instanceof ApiError && error.status === 0 && count < 2,
        retryDelay: 800,
        // The server is on this computer: it answers without a connection to the Internet.
        networkMode: "always",
      },
      mutations: { networkMode: "always" },
    },
  });

export function App({ client, children }: { client: QueryClient; children: ReactNode }) {
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>
        {isRecorded ? (
          children
        ) : (
          <SessionGate>
            <DemoGate>
              <LiveProvider>{children}</LiveProvider>
            </DemoGate>
          </SessionGate>
        )}
      </ToastProvider>
    </QueryClientProvider>
  );
}
