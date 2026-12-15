import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, type ReactNode } from "react";

import { actions, queries } from "../../api/queries";
import { isDemo } from "../../app/space";
import { EmptyState, ErrorText } from "../../components/states";
import { Button } from "../../components/ui";

/** Prepare the demonstration when it is entered, and show the pages once it is ready. */
export function DemoGate({ children }: { children: ReactNode }) {
  return isDemo ? <Gate>{children}</Gate> : children;
}

function Gate({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const demo = useQuery({
    ...queries.demo(),
    refetchInterval: ({ state }) => (state.data?.state === "ready" ? false : 400),
  });
  const { mutate: start, error } = useMutation({
    mutationFn: actions.startDemo,
    onSuccess: (status) => client.setQueryData(["demo"], status),
  });
  const state = demo.data?.state;
  useEffect(() => {
    if (state === "off") start();
  }, [state, start]);

  if (state === "ready") return children;
  const failure =
    error ?? demo.error ?? (state === "error" ? new Error(demo.data?.error ?? "") : null);
  const progress = Math.round((demo.data?.progress ?? 0) * 100);
  return (
    <main className="gate">
      <EmptyState
        image={failure ? "navigation-interrompue" : "veille-en-cours"}
        title={failure ? "Démonstration indisponible" : "Préparation de la démonstration"}
        actions={
          <>
            {failure && (
              <Button variant="primary" onClick={() => start()}>
                Réessayer
              </Button>
            )}
            <a className="button button-secondary" href="/">
              Revenir à l'accueil
            </a>
          </>
        }
      >
        {failure ? (
          <ErrorText error={failure} />
        ) : (
          <>
            <p>
              Le moteur vérifie six sources simulées sur cet ordinateur, avec une horloge décalée,
              pour reconstituer deux heures de veille. Rien n'est envoyé sur Internet.
            </p>
            <progress value={progress} max={100} aria-label="Avancement de la préparation" />
            <p className="data">{progress} %</p>
          </>
        )}
      </EmptyState>
    </main>
  );
}
