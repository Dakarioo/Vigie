import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, use, useEffect, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";

import { actions, queries } from "../../api/queries";
import { isDemo } from "../../app/space";
import { EmptyState, ErrorText } from "../../components/states";
import { useToast } from "../../components/Toast";
import { Button } from "../../components/ui";

type Ending = "reset" | "leave";

const EndContext = createContext<(kind: Ending) => void>(() => undefined);

/** Start the demonstration again, or leave it. */
export const useEndDemo = () => use(EndContext);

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
  const toast = useToast();
  const [ending, setEnding] = useState<Ending | null>(null);
  const state = demo.data?.state;
  useEffect(() => {
    if (state === "off" && !ending) start();
  }, [state, start, ending]);

  const end = async (kind: Ending) => {
    // The pages are closed first: they would keep reading data that is being deleted, and the
    // demonstration that was just left would be prepared again.
    flushSync(() => setEnding(kind));
    const pages = {
      predicate: ({ queryKey }: { queryKey: readonly unknown[] }) => queryKey[0] !== "demo",
    };
    try {
      await client.cancelQueries(pages);
      if (kind === "leave") {
        await actions.stopDemo();
        window.location.assign("/observatoire");
        return;
      }
      const status = await actions.resetDemo();
      client.removeQueries(pages);
      client.setQueryData(["demo"], status);
    } catch (failure) {
      toast(failure instanceof Error ? failure.message : String(failure), "error");
    }
    setEnding(null);
  };

  if (state === "ready" && !ending) {
    return <EndContext value={(kind) => void end(kind)}>{children}</EndContext>;
  }
  if (ending === "leave") {
    return (
      <main className="gate">
        <EmptyState image="veille-en-cours" title="Fermeture de la démonstration">
          <p>Les données simulées sont supprimées. Vos sources s'affichent ensuite.</p>
        </EmptyState>
      </main>
    );
  }
  const failure =
    error ?? demo.error ?? (state === "error" ? new Error(demo.data?.error ?? "") : null);
  const progress = ending ? 0 : Math.round((demo.data?.progress ?? 0) * 100);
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
