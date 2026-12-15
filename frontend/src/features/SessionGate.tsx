import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { ApiError } from "../api/client";
import { queries } from "../api/queries";
import { EmptyState, ErrorText } from "../components/states";
import { Button } from "../components/ui";

/** Without a session, or without a server, explain what to do instead of showing empty pages. */
export function SessionGate({ children }: { children: ReactNode }) {
  const demo = useQuery(queries.demo());
  const error = demo.error instanceof ApiError ? demo.error : null;
  const closed = error?.status === 401;
  if (!error || (demo.data && !closed)) return children;
  return (
    <main className="gate">
      <EmptyState
        image="navigation-interrompue"
        title={closed ? "Session à ouvrir" : "Serveur injoignable"}
        actions={<Button onClick={() => void demo.refetch()}>Réessayer</Button>}
      >
        {closed ? (
          <>
            <p>
              Cette page n'a pas accès à vos données : la clé de la session manque ou a changé. Elle
              est renouvelée à chaque démarrage de Vigie.
            </p>
            <p>
              Ouvrez l'adresse complète affichée dans le terminal par <code>vigie app</code>.
            </p>
          </>
        ) : (
          <ErrorText error={error} />
        )}
      </EmptyState>
    </main>
  );
}
