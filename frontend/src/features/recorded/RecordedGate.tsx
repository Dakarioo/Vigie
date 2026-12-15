import { queryOptions, useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link } from "react-router";

import { openManifest } from "../../api/demo/recorded";
import { EmptyState, ErrorText, Loading } from "../../components/states";
import { Button } from "../../components/ui";

export const manifestQuery = queryOptions({
  queryKey: ["manifest"],
  queryFn: openManifest,
  staleTime: Infinity,
  gcTime: Infinity,
});

/** The pages open once the recorded situation is known. */
export function RecordedGate({ children }: { children: ReactNode }) {
  const manifest = useQuery(manifestQuery);
  if (manifest.data) return children;
  return (
    <main className="gate">
      {manifest.isError ? (
        <EmptyState
          image="navigation-interrompue"
          title="Démonstration indisponible"
          actions={
            <>
              <Button variant="primary" onClick={() => void manifest.refetch()}>
                Réessayer
              </Button>
              <Link className="button button-secondary" to="/">
                Revenir à l'accueil
              </Link>
            </>
          }
        >
          <ErrorText error={manifest.error} />
        </EmptyState>
      ) : (
        <Loading label="Lecture des résultats enregistrés…" />
      )}
    </main>
  );
}
