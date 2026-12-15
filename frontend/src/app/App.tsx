import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { ApiError } from "../api/client";
import { ToastProvider } from "../components/Toast";
import { DemoGate } from "../features/demo/DemoGate";
import { SessionGate } from "../features/SessionGate";
import { LiveProvider } from "./live";

export const createQueryClient = () =>
  new QueryClient({
    defaultOptions: {
      queries: {
        // The change feed says when to read again: a delay would only add requests.
        staleTime: 60_000,
        refetchOnWindowFocus: false,
        retry: (count, error) => error instanceof ApiError && error.status === 0 && count < 2,
        retryDelay: 800,
      },
    },
  });

export function App({ client, children }: { client: QueryClient; children: ReactNode }) {
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>
        <SessionGate>
          <DemoGate>
            <LiveProvider>{children}</LiveProvider>
          </DemoGate>
        </SessionGate>
      </ToastProvider>
    </QueryClientProvider>
  );
}
