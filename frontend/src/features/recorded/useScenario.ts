import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useLocation, useNavigate } from "react-router";

import { currentState, showState, useRecorded } from "../../api/demo/recorded";
import { useToast } from "../../components/Toast";

const pages = {
  predicate: ({ queryKey }: { queryKey: readonly unknown[] }) => queryKey[0] !== "manifest",
};

/**
 * Change of recorded situation. The readings in progress are cancelled, then every page starts
 * again from nothing: no value of the previous situation can stay on the screen.
 */
export function useScenario() {
  const client = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const current = useRecorded();
  const change = useMutation({
    mutationFn: async (id: string) => {
      // A step continues the same history: the incident on the screen still exists. Another
      // scenario has its own incidents and verifications.
      const step = currentState().steps.some((item) => item.to === id);
      await client.cancelQueries(pages);
      await showState(id);
      return step;
    },
    onSuccess: (step) => {
      const params = new URLSearchParams(search);
      params.delete("controle");
      params.delete("page");
      const place = !step && pathname.startsWith("/incidents/") ? "/incidents" : pathname;
      void navigate(
        { pathname: place, search: params.toString() },
        { replace: true, preventScrollReset: true },
      );
      toast("Scénario affiché dans tous les modules.", "info");
      return client.resetQueries(pages);
    },
    onError: (error) => toast(error.message, "error"),
  });
  return { ...current, busy: change.isPending, show: change.mutate };
}
